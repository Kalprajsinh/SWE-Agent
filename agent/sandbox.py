"""
agent/sandbox.py — Docker sandbox wrapper for isolated execution.

Provides an isolated Linux container environment per run.
- Limits: 2GB memory, 2 CPUs, 256 PIDs, drops all capabilities.
- Mounts host repo directory to /work.
- Executes commands via sandbox.exec(cmd, timeout).
- Ensures container is forcefully removed on close or exception.
"""

import os
from typing import Optional, Tuple
import docker


class Sandbox:
    """
    Manages an isolated Docker container for a single agent run.
    """

    def __init__(self, run_id: str, host_dir: str, image: Optional[str] = None):
        self.run_id = run_id
        self.host_dir = os.path.abspath(host_dir)
        self.image = image or os.getenv("SANDBOX_IMAGE", "swe-sandbox:latest")
        self.container_name = f"swe-run-{run_id}"
        self.client = docker.from_env()
        self.c = None

        # Ensure directory exists on host before mounting
        os.makedirs(self.host_dir, exist_ok=True)

        # Clean up existing container with same name if left from previous crashed run
        try:
            old = self.client.containers.get(self.container_name)
            old.remove(force=True)
        except Exception:
            pass

        self.c = self.client.containers.run(
            self.image,
            "sleep infinity",
            detach=True,
            name=self.container_name,
            working_dir="/work",
            user="1000:1000",
            mem_limit="2g",
            nano_cpus=2_000_000_000,
            pids_limit=256,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            volumes={self.host_dir: {"bind": "/work", "mode": "rw"}},
        )

    def exec(self, cmd: str, timeout: int = 300) -> Tuple[int, str]:
        """
        Execute command inside the sandbox container.
        Returns (exit_code, output_str).
        """
        if not self.c:
            raise RuntimeError("Sandbox container is not running.")

        exec_res = self.c.exec_run(
            ["timeout", str(timeout), "bash", "-lc", cmd],
            workdir="/work",
        )
        exit_code = exec_res.exit_code
        output = exec_res.output or b""
        decoded = output.decode("utf-8", "replace")
        return exit_code, decoded

    def close(self):
        """Force-stop and remove the container."""
        if self.c:
            try:
                self.c.remove(force=True)
            except Exception:
                pass
            self.c = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def is_docker_available() -> bool:
    """Check if Docker daemon is accessible."""
    try:
        client = docker.from_env()
        client.ping()
        return True
    except Exception:
        return False


def cleanup_stale_containers(prefix: str = "swe-run-"):
    """Remove any orphaned sandbox containers."""
    try:
        client = docker.from_env()
        for c in client.containers.list(all=True):
            if c.name and c.name.startswith(prefix):
                try:
                    c.remove(force=True)
                except Exception:
                    pass
    except Exception:
        pass
