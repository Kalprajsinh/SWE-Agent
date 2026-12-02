"""
tests/test_v5.py — Test suite for v5 (pgvector, commit-aware incremental indexing, hybrid search with RRF).

Acceptance criteria verified:
- Push a new commit, start another run: only changed files re-indexed.
- Searching an exact identifier works via keyword search.
- Config files and tests appear in search results.
"""

import os
import shutil
import tempfile
import subprocess
import unittest
from agent.retrieval.parser import find_all_indexable_files, chunk_file
from agent.retrieval.vector_store import (
    get_last_indexed_sha,
    get_chunk_count,
    delete_all_chunks,
)
from agent.retrieval.indexer import index_repository, get_head_sha
from agent.retrieval.retriever import search_repository, hybrid_search


def _git_run(args, cwd):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


class TestV5BetterRAG(unittest.TestCase):
    def setUp(self):
        self.test_repo_name = f"test_repo_v5_{os.getpid()}"
        self.tmp_dir = tempfile.mkdtemp(prefix="swe_v5_test_")

        # Initialize real git repository
        _git_run(["init"], cwd=self.tmp_dir)
        _git_run(["config", "user.name", "Test User"], cwd=self.tmp_dir)
        _git_run(["config", "user.email", "test@example.com"], cwd=self.tmp_dir)

        # 1. Add python code file
        self.auth_file = os.path.join(self.tmp_dir, "auth.py")
        with open(self.auth_file, "w", encoding="utf-8") as f:
            f.write(
                "class TokenAuthenticator:\n"
                "    def __init__(self, secret: str):\n"
                "        self.secret = secret\n\n"
                "    def verify_token(self, token: str) -> bool:\n"
                "        return token.startswith('secret_')\n\n"
                "def authenticate_jwt_user(username: str, token: str) -> bool:\n"
                "    auth = TokenAuthenticator('super_secret_key')\n"
                "    return auth.verify_token(token)\n"
            )

        # 2. Add config file (requirements.txt & package.json)
        self.req_file = os.path.join(self.tmp_dir, "requirements.txt")
        with open(self.req_file, "w", encoding="utf-8") as f:
            f.write(
                "fastapi==0.115.0\n"
                "uvicorn[standard]==0.32.0\n"
                "sqlalchemy==2.0.36\n"
                "pgvector==0.3.6\n"
            )

        # 3. Add test file
        tests_dir = os.path.join(self.tmp_dir, "tests")
        os.makedirs(tests_dir, exist_ok=True)
        self.test_file = os.path.join(tests_dir, "test_auth.py")
        with open(self.test_file, "w", encoding="utf-8") as f:
            f.write(
                "import unittest\n"
                "from auth import authenticate_jwt_user\n\n"
                "class TestAuthCase(unittest.TestCase):\n"
                "    def test_authenticate_success(self):\n"
                "        self.assertTrue(authenticate_jwt_user('alice', 'secret_123'))\n"
            )

        # Commit initial state
        _git_run(["add", "."], cwd=self.tmp_dir)
        _git_run(["commit", "-m", "Initial commit with auth, configs, and tests"], cwd=self.tmp_dir)

        # Clean any old chunks for this repo name
        delete_all_chunks(self.test_repo_name)

    def tearDown(self):
        delete_all_chunks(self.test_repo_name)
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    def test_1_parser_discovers_code_configs_and_tests(self):
        """Verify find_all_indexable_files finds code, configs, and tests."""
        files = find_all_indexable_files(self.tmp_dir)
        self.assertIn("auth.py", files)
        self.assertIn("requirements.txt", files)
        self.assertIn("tests/test_auth.py", files)

        # Verify chunking creates test and config kinds
        req_chunks = chunk_file(self.req_file, "requirements.txt")
        self.assertTrue(len(req_chunks) > 0)
        self.assertEqual(req_chunks[0].kind, "config")

        test_chunks = chunk_file(self.test_file, "tests/test_auth.py")
        self.assertTrue(len(test_chunks) > 0)
        self.assertEqual(test_chunks[0].kind, "test")

    def test_2_full_indexing_and_persistence(self):
        """Verify initial full indexing stores chunks and records commit SHA."""
        msg = index_repository(self.test_repo_name, self.tmp_dir)
        self.assertIn("Successfully indexed", msg)

        # Check chunk count
        count = get_chunk_count(self.test_repo_name)
        self.assertGreaterEqual(count, 3)

        # Check commit sha saved
        head_sha = get_head_sha(self.tmp_dir)
        saved_sha = get_last_indexed_sha(self.test_repo_name)
        self.assertEqual(saved_sha, head_sha)

    def test_3_unchanged_repo_skips_reindexing(self):
        """Verify calling index on unchanged repo is a no-op."""
        index_repository(self.test_repo_name, self.tmp_dir)
        msg = index_repository(self.test_repo_name, self.tmp_dir)
        self.assertIn("already up-to-date", msg)

    def test_4_incremental_indexing_only_changed_files(self):
        """Verify modifying one file re-indexes only that file."""
        # 1. Initial index
        index_repository(self.test_repo_name, self.tmp_dir)
        initial_sha = get_head_sha(self.tmp_dir)

        # 2. Modify auth.py and commit
        with open(self.auth_file, "a", encoding="utf-8") as f:
            f.write("\ndef newly_added_helper():\n    return 'new_result'\n")

        _git_run(["add", "auth.py"], cwd=self.tmp_dir)
        _git_run(["commit", "-m", "Add newly_added_helper to auth.py"], cwd=self.tmp_dir)
        new_sha = get_head_sha(self.tmp_dir)
        self.assertNotEqual(initial_sha, new_sha)

        # 3. Incremental index
        msg = index_repository(self.test_repo_name, self.tmp_dir)
        self.assertIn("Incrementally updated", msg)
        self.assertIn("re-indexed 1 changed files", msg)

        # 4. Verify commit SHA updated
        self.assertEqual(get_last_indexed_sha(self.test_repo_name), new_sha)

        # 5. Verify the new symbol is found via search
        search_res = search_repository(self.test_repo_name, "newly_added_helper")
        self.assertIn("newly_added_helper", search_res)

    def test_5_exact_identifier_keyword_search(self):
        """Searching an exact identifier works via keyword search and surfaces spans."""
        index_repository(self.test_repo_name, self.tmp_dir)

        # Search for exact identifier
        results = hybrid_search(self.test_repo_name, "authenticate_jwt_user", top_k=3)
        self.assertGreater(len(results), 0)
        top_match = results[0]
        self.assertIn("auth.py", top_match["path"])
        self.assertIn("authenticate_jwt_user", top_match["content"])
        self.assertIn(":", top_match["span"])

    def test_6_config_files_and_tests_appear_in_search_results(self):
        """Config files and tests appear in search results."""
        index_repository(self.test_repo_name, self.tmp_dir)

        # Search for configuration package
        config_res = hybrid_search(self.test_repo_name, "sqlalchemy", top_k=3)
        self.assertGreater(len(config_res), 0)
        found_config = any("requirements.txt" in r["path"] for r in config_res)
        self.assertTrue(found_config, "requirements.txt was not found when searching for sqlalchemy")

        # Search for test case
        test_res = hybrid_search(self.test_repo_name, "test_authenticate_success", top_k=3)
        self.assertGreater(len(test_res), 0)
        found_test = any("tests/test_auth.py" in r["path"] for r in test_res)
        self.assertTrue(found_test, "test_auth.py was not found when searching for test_authenticate_success")


if __name__ == "__main__":
    unittest.main()
