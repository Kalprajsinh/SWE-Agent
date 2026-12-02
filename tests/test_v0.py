"""
tests/test_v0.py - Comprehensive verification suite for all v0 Hotfixes.

Tests all acceptance criteria and fixes implemented in v0:
1. Path traversal blocking (safe_path, filesystem._safe, shell._safe_cwd)
2. Safe editing tools (edit_file exact match, non-existent error, ambiguity error)
3. Safe writing (write_file fails on existing file, prevents silent overwrites)
4. Reading with line numbers & range pagination (read_file)
5. Shell safety & UTF-8 encoding (run_command)
6. Git PAT safety (http.extraheader instead of URL embedding)
7. Code search & Indexing force flag
8. General SWE system prompt & truncation helper
9. Tool registry & AgentState ctx integration
"""

import os
import sys
import unittest
from pathlib import Path

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Module imports to test
from agent.core.context import RunContext, create_run_context
from agent.graph.state import AgentState
from agent.tools import filesystem, shell, git, github, code_search, registry
from agent import runner


class TestV0FilesystemSafety(unittest.TestCase):
    """Verify filesystem path safety and safe editing tools."""

    def setUp(self):
        self.test_filename = "__test_v0_fixture__.txt"
        self.test_filepath = filesystem.WORKSPACE_ROOT / self.test_filename
        # Ensure clean state
        if self.test_filepath.exists():
            self.test_filepath.unlink()

    def tearDown(self):
        if self.test_filepath.exists():
            self.test_filepath.unlink()

    def test_path_traversal_blocked_in_safe_resolver(self):
        """Path traversal outside WORKSPACE_ROOT must raise ValueError."""
        with self.assertRaises(ValueError) as ctx:
            filesystem._safe("../../etc/passwd")
        self.assertIn("Path escape blocked", str(ctx.exception))

    def test_read_file_path_traversal_returns_error(self):
        """read_file with traversal path returns error message, does not crash."""
        res = filesystem.read_file("../../outside.txt")
        self.assertTrue(res.startswith("ERROR:"), f"Unexpected result: {res}")
        self.assertIn("Path escape blocked", res)

    def test_write_file_new_and_prevents_overwrite(self):
        """write_file creates new file, but rejects overwriting an existing file."""
        # 1. Create file
        res = filesystem.write_file(self.test_filename, "initial content")
        self.assertTrue(res.startswith("OK:"), f"Expected OK, got: {res}")
        self.assertTrue(self.test_filepath.exists())
        self.assertEqual(self.test_filepath.read_text(encoding="utf-8"), "initial content")

        # 2. Prevent silent overwrite
        overwrite_res = filesystem.write_file(self.test_filename, "malicious overwrite")
        self.assertTrue(overwrite_res.startswith("ERROR:"), f"Expected ERROR, got: {overwrite_res}")
        self.assertIn("already exists", overwrite_res)
        # Content remains untouched
        self.assertEqual(self.test_filepath.read_text(encoding="utf-8"), "initial content")

    def test_edit_file_exact_single_match(self):
        """edit_file replaces target when old_str matches exactly once."""
        filesystem.write_file(self.test_filename, "header\nTARGET_LINE\nfooter")
        res = filesystem.edit_file(self.test_filename, "TARGET_LINE", "REPLACED_LINE")
        self.assertTrue(res.startswith("OK:"), f"Expected OK, got: {res}")
        new_content = self.test_filepath.read_text(encoding="utf-8")
        self.assertEqual(new_content, "header\nREPLACED_LINE\nfooter")

    def test_edit_file_non_existent_file(self):
        """edit_file on non-existent file returns a clear error."""
        res = filesystem.edit_file("non_existent_file_xyz.txt", "a", "b")
        self.assertTrue(res.startswith("ERROR:"), f"Expected ERROR, got: {res}")
        self.assertIn("file not found", res)

    def test_edit_file_old_str_not_found(self):
        """edit_file returns error and does not modify file if old_str is missing."""
        content = "Line 1\nLine 2\nLine 3"
        filesystem.write_file(self.test_filename, content)
        res = filesystem.edit_file(self.test_filename, "NonExistentStr", "Replacement")
        self.assertTrue(res.startswith("ERROR:"), f"Expected ERROR, got: {res}")
        self.assertIn("old_str not found", res)
        self.assertEqual(self.test_filepath.read_text(encoding="utf-8"), content)

    def test_edit_file_ambiguous_matches_blocked(self):
        """edit_file returns error if old_str matches more than once."""
        content = "item\nitem\nitem"
        filesystem.write_file(self.test_filename, content)
        res = filesystem.edit_file(self.test_filename, "item", "replacement")
        self.assertTrue(res.startswith("ERROR:"), f"Expected ERROR, got: {res}")
        self.assertIn("matches 3 locations", res)
        # Content remains untouched
        self.assertEqual(self.test_filepath.read_text(encoding="utf-8"), content)

    def test_read_file_line_numbers_and_ranges(self):
        """read_file formats with line numbers and supports start/end pagination."""
        lines = [f"Content line {i}" for i in range(1, 11)]
        filesystem.write_file(self.test_filename, "\n".join(lines))

        # Read lines 2 through 4
        res = filesystem.read_file(self.test_filename, start_line=2, end_line=4)
        self.assertIn("2| Content line 2", res)
        self.assertIn("3| Content line 3", res)
        self.assertIn("4| Content line 4", res)
        self.assertNotIn("1| Content line 1", res)
        self.assertIn("[lines 2–4 of 10 total]", res)
        self.assertIn("6 more lines. Call again with start_line=5", res)

    def test_list_files_ignores_sensitive_dirs(self):
        """list_files should not display files in ignored directories like .git or node_modules."""
        res = filesystem.list_files()
        self.assertNotIn("node_modules", res)
        self.assertNotIn(".chroma_db", res)


class TestV0ContextAndState(unittest.TestCase):
    """Verify RunContext safe_path and AgentState schema."""

    def test_run_context_safe_path_valid(self):
        """safe_path correctly resolves paths inside workspace_root."""
        rc = create_run_context(github_pat="pat_test_123", run_id="run_001")
        resolved = rc.safe_path("repo/src/index.js")
        self.assertTrue(resolved.is_relative_to(rc.workspace_root.resolve()))

    def test_run_context_safe_path_blocks_escape(self):
        """safe_path blocks ../ traversal and sibling dir attacks."""
        rc = create_run_context(github_pat="pat_test_123", run_id="run_001")
        with self.assertRaises(ValueError) as cm:
            rc.safe_path("../../outside")
        self.assertIn("Path escape blocked", str(cm.exception))

    def test_agent_state_supports_ctx(self):
        """AgentState typed dict accepts ctx field."""
        rc = create_run_context(github_pat="dummy")
        state: AgentState = {
            "messages": [],
            "task": "Test Task",
            "repo": "owner/repo",
            "steps": 0,
            "final_answer": "",
            "done": False,
            "last_tool": "",
            "ctx": rc,
        }
        self.assertEqual(state["task"], "Test Task")
        self.assertIs(state["ctx"], rc)


class TestV0ShellSafety(unittest.TestCase):
    """Verify shell execution safety, UTF-8 output and cwd containment."""

    def test_shell_safe_cwd_blocks_traversal(self):
        """run_command blocks repo_dir pointing outside workspace root."""
        res = shell.run_command("echo test", repo_dir="../../escaped_dir")
        self.assertTrue(res.startswith("ERROR:"), f"Expected ERROR, got: {res}")
        self.assertIn("Path escape blocked", res)

    def test_shell_run_command_execution(self):
        """run_command executes and decodes UTF-8 without raising errors."""
        res = shell.run_command("python -c \"print('Hello from shell test')\"")
        self.assertIn("Hello from shell test", res)


class TestV0GitAndGithubSafety(unittest.TestCase):
    """Verify git PAT protection and github commit injection fixes."""

    def test_git_auth_header_flag_hides_pat_from_url(self):
        """_auth_header_flag generates http.extraheader with base64 token."""
        pat = "ghp_secret_token_12345"
        flag = git._auth_header_flag(pat)
        self.assertTrue(flag.startswith("http.extraheader=Authorization: Basic "))
        # Token must NOT appear as plaintext in the argument string
        self.assertNotIn(pat, flag)

    def test_github_slugify_branch_name(self):
        """Branch names are sanitized to prevent shell/git metacharacters."""
        dirty = "feature/fix issue #42 & test; rm -rf /"
        clean = github._slugify(dirty)
        self.assertNotIn(" ", clean)
        self.assertNotIn(";", clean)
        self.assertNotIn("&", clean)
        self.assertNotIn("#", clean)
        self.assertTrue(len(clean) <= 40)

    def test_git_diff_callable(self):
        """git_diff executes and returns diff string or clean message."""
        res = git.git_diff()
        self.assertIsInstance(res, str)


class TestV0CodeSearchAndIndexer(unittest.TestCase):
    """Verify find_references ignored dirs and indexer force flag."""

    def setUp(self):
        self.test_repo_name = "__test_search_repo__"
        self.repo_dir = filesystem.WORKSPACE_ROOT / self.test_repo_name
        self.src_dir = self.repo_dir / "src"
        self.node_modules_dir = self.repo_dir / "node_modules" / "some_pkg"

        # Create dirs
        self.src_dir.mkdir(parents=True, exist_ok=True)
        self.node_modules_dir.mkdir(parents=True, exist_ok=True)

        # File in src containing target symbol
        (self.src_dir / "service.py").write_text("def findMeSymbol():\n    pass\n", encoding="utf-8")
        # File in node_modules containing target symbol (must be skipped)
        (self.node_modules_dir / "index.js").write_text("// findMeSymbol in dependency\n", encoding="utf-8")

    def tearDown(self):
        import shutil
        if self.repo_dir.exists():
            shutil.rmtree(self.repo_dir, ignore_errors=True)

    def test_find_references_filters_node_modules(self):
        """find_references finds symbol in src/ and excludes node_modules in search."""
        res = code_search.find_references(self.test_repo_name, "findMeSymbol")
        self.assertIn("src/service.py", res.replace("\\", "/"))
        self.assertNotIn("node_modules", res)

    def test_find_references_non_existent_repo(self):
        """find_references returns error when repo does not exist."""
        res = code_search.find_references("completely_non_existent_repo_xyz", "some_symbol")
        self.assertEqual(res, "Repository directory not found.")

    def test_index_repository_signature_has_force_parameter(self):
        """index_codebase and index_repository must accept force parameter."""
        import inspect
        sig = inspect.signature(code_search.index_codebase)
        self.assertIn("force", sig.parameters)
        self.assertEqual(sig.parameters["force"].default, False)


class TestV0SystemPromptAndTruncation(unittest.TestCase):
    """Verify SWE workflow system prompt and truncation helper."""

    def test_system_prompt_swe_workflow(self):
        """System prompt must reflect general autonomous SWE workflow, not just coverage."""
        prompt = runner._build_system_prompt("owner/myrepo")
        self.assertIn("PLAN", prompt)
        self.assertIn("ACT", prompt)
        self.assertIn("VERIFY", prompt)
        self.assertIn("REVIEW", prompt)
        self.assertIn("REPORT", prompt)
        self.assertIn("edit_file", prompt)
        self.assertIn("write_file", prompt)
        self.assertIn("git_diff", prompt)

    def test_truncate_helper_preserves_head_tail(self):
        """_truncate caps long text and inserts omission note."""
        short_text = "A" * 100
        self.assertEqual(runner._truncate(short_text, head=200, tail=200), short_text)

        long_text = "HEAD_" + ("X" * 10000) + "_TAIL"
        truncated = runner._truncate(long_text, head=10, tail=10)
        self.assertTrue(truncated.startswith("HEAD_XXXXX"))
        self.assertTrue(truncated.endswith("XXXXX_TAIL"))
        self.assertIn("chars omitted", truncated)


class TestV0Registry(unittest.TestCase):
    """Verify all new tools are properly registered."""

    def test_tools_registered(self):
        """Required v0 tools must be registered in TOOLS dictionary."""
        tools = registry.TOOLS
        self.assertIn("edit_file", tools)
        self.assertIn("write_file", tools)
        self.assertIn("read_file", tools)
        self.assertIn("run_command", tools)
        self.assertIn("git_diff", tools)
        self.assertIn("clone_repo", tools)
        self.assertIn("create_pr", tools)
        self.assertIn("index_codebase", tools)

        # Check index_codebase parameters document force
        self.assertIn("force", tools["index_codebase"]["parameters"])


if __name__ == "__main__":
    unittest.main()
