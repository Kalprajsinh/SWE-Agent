"""
tests/test_v2.py — Verification suite for v2: Docker Sandbox Execution.

Tests:
1. Docker availability and Sandbox container initialization
2. Isolated Linux execution (uname -a shows Linux even on Windows host)
3. Non-root user execution (whoami shows 'agent')
4. Safe volume mounting: host directory mounted to /work
5. Resource bounds and timeout enforcement
6. Automatic container cleanup via context manager and on exception
7. shell.run_command delegation to sandbox when ctx.sandbox is present
8. Tool node injection of ctx into shell commands
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.sandbox import Sandbox, is_docker_available, cleanup_stale_containers
from agent.core.context import create_run_context
from agent.tools import shell, filesystem
from agent.graph.nodes import tool_node
from agent.graph.state import AgentState


class TestV2Sandbox(unittest.TestCase):
    """Test real Docker sandbox container lifecycle and execution."""

    @classmethod
    def setUpClass(cls):
        cls.docker_active = is_docker_available()

    def setUp(self):
        if not self.docker_active:
            self.skipTest("Docker daemon is not reachable in this environment")
        self.run_id = "v2_test_run"
        self.test_dir = filesystem.WORKSPACE_ROOT / "runs" / self.run_id / "repo"
        self.test_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        cleanup_stale_containers(prefix=f"swe-run-{self.run_id}")
        import shutil
        run_root = filesystem.WORKSPACE_ROOT / "runs" / self.run_id
        if run_root.exists():
            shutil.rmtree(run_root, ignore_errors=True)

    def test_sandbox_executes_linux_commands(self):
        """Commands run inside the sandbox report Linux kernel and container identity."""
        with Sandbox(self.run_id, str(self.test_dir)) as sb:
            # 1. uname -a must report Linux
            code, out = sb.exec("uname -a")
            self.assertEqual(code, 0)
            self.assertIn("Linux", out)

            # 2. whoami must report non-root user 'agent'
            code, out = sb.exec("whoami")
            self.assertEqual(code, 0)
            self.assertEqual(out.strip(), "agent")

            # 3. pwd must be /work
            code, out = sb.exec("pwd")
            self.assertEqual(code, 0)
            self.assertEqual(out.strip(), "/work")

    def test_sandbox_volume_bidirectional_sync(self):
        """Files created on host are visible in sandbox /work and vice-versa."""
        test_file = self.test_dir / "host_created.txt"
        test_file.write_text("hello from host", encoding="utf-8")

        with Sandbox(self.run_id, str(self.test_dir)) as sb:
            # Container reads host-created file
            code, out = sb.exec("cat host_created.txt")
            self.assertEqual(code, 0)
            self.assertEqual(out.strip(), "hello from host")

            # Container writes a file
            code, _ = sb.exec("echo 'written from container' > container_created.txt")
            self.assertEqual(code, 0)

        # Host sees container-written file
        created_on_host = self.test_dir / "container_created.txt"
        self.assertTrue(created_on_host.exists())
        self.assertIn("written from container", created_on_host.read_text(encoding="utf-8"))

    def test_sandbox_timeout_enforcement(self):
        """Long-running or infinite loops are terminated by timeout."""
        with Sandbox(self.run_id, str(self.test_dir)) as sb:
            code, out = sb.exec("while true; do true; done", timeout=2)
            # timeout command exits with 124 or non-zero on timeout
            self.assertNotEqual(code, 0)

    def test_sandbox_cleanup_on_exception(self):
        """Container is stopped and removed even when an exception is raised inside context manager."""
        import docker
        client = docker.from_env()
        container_name = f"swe-run-{self.run_id}"

        try:
            with Sandbox(self.run_id, str(self.test_dir)) as sb:
                # Confirm container is alive
                c = client.containers.get(container_name)
                self.assertEqual(c.status, "running")
                raise RuntimeError("Simulated failure inside sandbox context")
        except RuntimeError:
            pass

        # Container must have been removed
        with self.assertRaises(docker.errors.NotFound):
            client.containers.get(container_name)


class TestV2ShellWithSandbox(unittest.TestCase):
    """Test shell.run_command routing through Sandbox when active."""

    def test_shell_run_command_delegates_to_sandbox(self):
        """run_command calls sandbox.exec when ctx.sandbox is present."""
        mock_sandbox = MagicMock()
        mock_sandbox.exec.return_value = (0, "Linux sandbox-host 6.6.0\n")

        mock_ctx = MagicMock()
        mock_ctx.sandbox = mock_sandbox

        output = shell.run_command("uname -a", ctx=mock_ctx)

        mock_sandbox.exec.assert_called_once_with("uname -a", timeout=300)
        self.assertIn("Linux sandbox-host", output)

    def test_shell_run_command_with_repo_dir_in_sandbox(self):
        """run_command cds into repo_dir before executing inside sandbox."""
        mock_sandbox = MagicMock()
        mock_sandbox.exec.return_value = (0, "build success")

        mock_ctx = MagicMock()
        mock_ctx.sandbox = mock_sandbox

        output = shell.run_command("npm run build", repo_dir="client", ctx=mock_ctx)

        mock_sandbox.exec.assert_called_once_with("cd client && npm run build", timeout=300)
        self.assertEqual(output, "build success")

    def test_tool_node_injects_ctx_into_shell(self):
        """tool_node passes state['ctx'] into run_command."""
        mock_sandbox = MagicMock()
        mock_sandbox.exec.return_value = (0, "Linux injected-ctx\n")

        ctx = create_run_context(github_pat="pat_123", run_id="v2_ctx_test")
        ctx.sandbox = mock_sandbox

        state: AgentState = {
            "messages": [
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "tc_1",
                            "type": "function",
                            "function": {
                                "name": "run_command",
                                "arguments": '{"cmd": "uname -a"}',
                            },
                        }
                    ],
                }
            ],
            "task": "Check kernel",
            "repo": "owner/repo",
            "steps": 1,
            "final_answer": "",
            "done": False,
            "last_tool": "",
            "ctx": ctx,
        }

        res = tool_node(state)
        new_msgs = res.get("messages", [])
        self.assertEqual(len(new_msgs), 1)
        self.assertEqual(new_msgs[0]["role"], "tool")
        self.assertIn("Linux injected-ctx", new_msgs[0]["content"])
        mock_sandbox.exec.assert_called_once_with("uname -a", timeout=300)


if __name__ == "__main__":
    unittest.main()
