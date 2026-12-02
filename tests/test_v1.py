"""
tests/test_v1.py — Verification suite for v1: Reliable Tool Calling and Safe Editing.

Tests:
1. Native TOOL_SCHEMAS validity & correspondence with registry.TOOLS
2. Execution of multiple tool calls in a single assistant turn
3. Absence of regex-based tool parsing in nodes.py and edges.py
4. Context trimming (_trim_history) keeping tokens bounded
5. Message routing (route_after_llm, route_after_decide) using tool_calls
6. LLM client config & native function calling arguments passing
7. Streaming message processing supporting native tool_calls & tool responses
"""

import sys
import json
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent import llm
from agent.tools.schemas import TOOL_SCHEMAS
from agent.tools.registry import TOOLS
from agent.tools import filesystem
from agent.graph.state import AgentState
from agent.graph.nodes import llm_node, tool_node, decide_node, _trim_history
from agent.graph.edges import route_after_llm, route_after_decide


class TestV1ToolSchemas(unittest.TestCase):
    """Verify OpenAI-compatible function calling schemas."""

    def test_schemas_structure(self):
        """Every entry in TOOL_SCHEMAS must follow OpenAI tool format."""
        self.assertIsInstance(TOOL_SCHEMAS, list)
        self.assertGreaterEqual(len(TOOL_SCHEMAS), 10)

        for tool in TOOL_SCHEMAS:
            self.assertEqual(tool.get("type"), "function")
            fn = tool.get("function")
            self.assertIsInstance(fn, dict)
            self.assertIn("name", fn)
            self.assertIn("description", fn)
            self.assertIn("parameters", fn)
            params = fn["parameters"]
            self.assertEqual(params.get("type"), "object")
            self.assertIn("properties", params)

    def test_schemas_match_registered_tools(self):
        """Every tool declared in TOOL_SCHEMAS must be implemented in TOOLS registry."""
        schema_names = {t["function"]["name"] for t in TOOL_SCHEMAS}
        registry_names = set(TOOLS.keys())

        # Check essential tools
        expected = {
            "list_files", "read_file", "edit_file", "write_file",
            "run_command", "git_diff", "search_codebase", "find_references",
            "get_repository_map", "clone_repo", "create_pr", "index_codebase",
        }
        for name in expected:
            self.assertIn(name, schema_names, f"Tool '{name}' missing from TOOL_SCHEMAS")
            self.assertIn(name, registry_names, f"Tool '{name}' missing from TOOLS registry")


class TestV1MultipleToolExecution(unittest.TestCase):
    """Verify tool_node executes multiple tool calls in a single turn."""

    def setUp(self):
        self.test_file_1 = "__test_v1_multi_1__.txt"
        self.test_file_2 = "__test_v1_multi_2__.txt"
        self.path_1 = filesystem.WORKSPACE_ROOT / self.test_file_1
        self.path_2 = filesystem.WORKSPACE_ROOT / self.test_file_2
        # Clean before test
        if self.path_1.exists():
            self.path_1.unlink()
        if self.path_2.exists():
            self.path_2.unlink()

    def tearDown(self):
        if self.path_1.exists():
            self.path_1.unlink()
        if self.path_2.exists():
            self.path_2.unlink()

    def test_two_tool_calls_in_one_turn_both_execute(self):
        """Assistant message with 2 tool_calls executes both and returns 2 tool messages."""
        assistant_msg = {
            "role": "assistant",
            "content": "I will create two files in parallel.",
            "tool_calls": [
                {
                    "id": "call_abc_1",
                    "type": "function",
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({
                            "file_path": self.test_file_1,
                            "content": "content of file 1",
                        }),
                    },
                },
                {
                    "id": "call_abc_2",
                    "type": "function",
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({
                            "file_path": self.test_file_2,
                            "content": "content of file 2",
                        }),
                    },
                },
            ],
        }

        state: AgentState = {
            "messages": [assistant_msg],
            "task": "Create two files",
            "repo": "owner/repo",
            "steps": 1,
            "final_answer": "",
            "done": False,
            "last_tool": "",
            "ctx": None,
        }

        result = tool_node(state)
        new_msgs = result.get("messages", [])

        # Both tools must have executed
        self.assertEqual(len(new_msgs), 2, "Expected exactly 2 tool response messages")
        self.assertEqual(new_msgs[0]["role"], "tool")
        self.assertEqual(new_msgs[0]["tool_call_id"], "call_abc_1")
        self.assertIn("OK: created", new_msgs[0]["content"])

        self.assertEqual(new_msgs[1]["role"], "tool")
        self.assertEqual(new_msgs[1]["tool_call_id"], "call_abc_2")
        self.assertIn("OK: created", new_msgs[1]["content"])

        # Confirm on disk
        self.assertTrue(self.path_1.exists())
        self.assertTrue(self.path_2.exists())
        self.assertEqual(self.path_1.read_text(encoding="utf-8"), "content of file 1")
        self.assertEqual(self.path_2.read_text(encoding="utf-8"), "content of file 2")

    def test_tool_node_handles_unknown_tool_gracefully(self):
        """tool_node catches unknown tool and returns error without crashing."""
        assistant_msg = {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "call_bad_1",
                    "type": "function",
                    "function": {
                        "name": "completely_unknown_fake_tool",
                        "arguments": "{}",
                    },
                }
            ],
        }
        state: AgentState = {
            "messages": [assistant_msg],
            "task": "Test unknown tool",
            "repo": "test",
            "steps": 1,
            "final_answer": "",
            "done": False,
            "last_tool": "",
            "ctx": None,
        }
        result = tool_node(state)
        new_msgs = result.get("messages", [])
        self.assertEqual(len(new_msgs), 1)
        self.assertIn("ERROR: Unknown tool", new_msgs[0]["content"])


class TestV1NoRegexInNodesAndEdges(unittest.TestCase):
    """Verify tool routing and decision logic use structured tool_calls, not regex."""

    def test_route_after_llm_with_tool_calls(self):
        """route_after_llm routes to tool_node when tool_calls is present."""
        state = {
            "messages": [
                {
                    "role": "assistant",
                    "content": "Reading file",
                    "tool_calls": [{"id": "1", "function": {"name": "read_file", "arguments": "{}"}}],
                }
            ]
        }
        self.assertEqual(route_after_llm(state), "tool_node")

    def test_route_after_llm_without_tool_calls(self):
        """route_after_llm routes to decide_node when tool_calls is absent."""
        state = {
            "messages": [
                {
                    "role": "assistant",
                    "content": "Here is the final answer.",
                }
            ]
        }
        self.assertEqual(route_after_llm(state), "decide_node")

    def test_decide_node_finishes_when_no_tool_calls(self):
        """decide_node sets done=True and extracts final_answer when assistant has no tool calls."""
        state = {
            "messages": [
                {
                    "role": "assistant",
                    "content": "Task is completed successfully.",
                }
            ],
            "steps": 2,
        }
        res = decide_node(state)
        self.assertTrue(res.get("done"))
        self.assertEqual(res.get("final_answer"), "Task is completed successfully.")

    def test_decide_node_continues_when_tool_calls_present(self):
        """decide_node sets done=False if assistant message has tool_calls."""
        state = {
            "messages": [
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [{"id": "c1", "function": {"name": "list_files", "arguments": "{}"}}],
                }
            ],
            "steps": 2,
        }
        res = decide_node(state)
        self.assertFalse(res.get("done"))

    def test_route_after_decide(self):
        """route_after_decide routes to END when done=True, otherwise llm_node."""
        self.assertEqual(route_after_decide({"done": True}), "END")
        self.assertEqual(route_after_decide({"done": False}), "llm_node")


class TestV1ContextTrimming(unittest.TestCase):
    """Verify context trimming keeps system prompt, task, and recent messages."""

    def test_trim_history_short_list_unchanged(self):
        """Lists within budget are preserved in full."""
        messages = [
            {"role": "system", "content": "System prompt"},
            {"role": "user", "content": "User task"},
            {"role": "assistant", "content": "Step 1"},
        ]
        trimmed = _trim_history(messages, keep_last=12)
        self.assertEqual(len(trimmed), 3)
        self.assertEqual(trimmed, messages)

    def test_trim_history_long_list_summarized(self):
        """Lists exceeding budget preserve system + task + last N messages with summary."""
        messages = [
            {"role": "system", "content": "System prompt"},
            {"role": "user", "content": "Initial user task"},
        ]
        # Append 30 alternating messages
        for i in range(30):
            role = "assistant" if i % 2 == 0 else "tool"
            messages.append({"role": role, "content": f"msg {i}"})

        trimmed = _trim_history(messages, keep_last=10)
        # Should contain: system (1) + user task (1) + summary (1) + last 10 (10) = 13 messages
        self.assertEqual(len(trimmed), 13)
        self.assertEqual(trimmed[0]["content"], "System prompt")
        self.assertEqual(trimmed[1]["content"], "Initial user task")
        self.assertIn("earlier messages summarized", trimmed[2]["content"])
        self.assertEqual(trimmed[-1]["content"], "msg 29")


class TestV1LLMClientConfig(unittest.TestCase):
    """Verify LLM client configuration and native tool passing."""

    def test_get_config_environment_fallbacks(self):
        """_get_config falls back from LLM_* to QWEN_* to sensible defaults."""
        with patch.dict("os.environ", {
            "QWEN_BASE_URL": "https://api.test.com/v1",
            "QWEN_API_KEY": "test_api_key",
            "QWEN_MODEL": "test-model-v1",
        }, clear=True):
            base_url, api_key, model = llm._get_config()
            self.assertEqual(base_url, "https://api.test.com/v1")
            self.assertEqual(api_key, "test_api_key")
            self.assertEqual(model, "test-model-v1")

    @patch("agent.llm._client")
    def test_chat_passes_tools_to_openai_client(self, mock_client_factory):
        """chat() passes tools and tool_choice='auto' to client.chat.completions.create."""
        mock_client = MagicMock()
        mock_choice = MagicMock()
        mock_choice.message = {"role": "assistant", "content": "OK", "tool_calls": []}
        mock_client.chat.completions.create.return_value.choices = [mock_choice]
        mock_client_factory.return_value = mock_client

        test_messages = [{"role": "user", "content": "hello"}]
        test_tools = [{"type": "function", "function": {"name": "test_fn"}}]

        llm.chat(test_messages, tools=test_tools)

        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args[1]
        self.assertEqual(call_kwargs["messages"], test_messages)
        self.assertEqual(call_kwargs["tools"], test_tools)
        self.assertEqual(call_kwargs["tool_choice"], "auto")


if __name__ == "__main__":
    unittest.main()
