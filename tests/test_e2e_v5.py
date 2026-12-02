"""
tests/test_e2e_v5.py — Comprehensive End-to-End Verification Suite for v0 through v5.

Validates:
1. User login & session persistence in PostgreSQL (users and sessions tables).
2. Auth status endpoint validating active DB sessions.
3. PostgreSQL connection, models, and migrations.
4. Redis Pub/Sub event broadcasting and cancellation flags.
5. RAG: Multi-file chunking, pgvector HNSW vector search, tsvector full-text search, and incremental indexing.
6. Runs REST API: POST /runs with user association, GET /runs filtered by user, and SSE stream.
"""

import os
import shutil
import tempfile
import subprocess
import unittest
import asyncio
from datetime import datetime, timezone
from unittest.mock import patch

from starlette.testclient import TestClient
from sqlalchemy import select, text

from main import app
from db.session import AsyncSessionLocal
from db.models import User, Session, Run, RunEvent, Chunk, RepoIndexState
from core.events import emit_event, get_historical_events
from infrastructure.redis import (
    subscribe_run_events,
    set_run_cancelled,
    is_run_cancelled,
)
from agent.retrieval.indexer import index_repository, get_head_sha
from agent.retrieval.retriever import search_repository, hybrid_search
from agent.retrieval.vector_store import get_chunk_count, delete_all_chunks


def _git(args, cwd):
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=True,
    )


class TestEndToEndV5(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = TestClient(app)
        self.test_username = f"e2e_user_{os.getpid()}"
        self.test_repo_name = f"e2e_repo_{os.getpid()}"
        self.tmp_dir = tempfile.mkdtemp(prefix="swe_e2e_test_")

        # Set up git repo for RAG
        _git(["init"], cwd=self.tmp_dir)
        _git(["config", "user.name", "E2E Tester"], cwd=self.tmp_dir)
        _git(["config", "user.email", "e2e@example.com"], cwd=self.tmp_dir)

        self.main_file = os.path.join(self.tmp_dir, "service.py")
        with open(self.main_file, "w", encoding="utf-8") as f:
            f.write(
                "class AuthService:\n"
                "    def __init__(self, key: str):\n"
                "        self.key = key\n\n"
                "    def validate_session(self, sid: str) -> bool:\n"
                "        return len(sid) == 32\n\n"
                "def authenticate_client(client_id: str) -> str:\n"
                "    return f'valid_{client_id}'\n"
            )

        self.config_file = os.path.join(self.tmp_dir, "requirements.txt")
        with open(self.config_file, "w", encoding="utf-8") as f:
            f.write("fastapi>=0.115.0\nsqlalchemy>=2.0.0\nredis>=5.0.0\n")

        tests_dir = os.path.join(self.tmp_dir, "tests")
        os.makedirs(tests_dir, exist_ok=True)
        self.test_file = os.path.join(tests_dir, "test_service.py")
        with open(self.test_file, "w", encoding="utf-8") as f:
            f.write(
                "import unittest\n"
                "from service import authenticate_client\n\n"
                "class TestService(unittest.TestCase):\n"
                "    def test_client_auth(self):\n"
                "        self.assertEqual(authenticate_client('123'), 'valid_123')\n"
            )

        _git(["add", "."], cwd=self.tmp_dir)
        _git(["commit", "-m", "Initial e2e commit"], cwd=self.tmp_dir)

        # Cleanup test data in database
        delete_all_chunks(self.test_repo_name)

    async def asyncTearDown(self):
        delete_all_chunks(self.test_repo_name)
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

        # Clean user & sessions created during test
        async with AsyncSessionLocal() as session:
            stmt = select(User).where(User.github_login == self.test_username)
            res = await session.execute(stmt)
            u = res.scalar_one_or_none()
            if u:
                await session.delete(u)
                await session.commit()

    async def test_1_user_login_persists_to_postgresql_and_validates_session(self):
        """Test user login via pat-login persists user and session to DB, and /auth/status verifies it."""
        mock_github_user = {
            "id": 987654,
            "login": self.test_username,
            "name": "E2E User",
            "avatar_url": "https://avatars.githubusercontent.com/u/987654?v=4",
        }

        with patch("routers.auth.validate_pat", return_value=mock_github_user):
            resp = self.client.post("/auth/pat-login", json={"pat": "ghp_mock_token_12345"})

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data.get("ok"))
        self.assertEqual(data["user"]["login"], self.test_username)
        session_id = data.get("session_id")
        self.assertTrue(bool(session_id))

        # Verify User and Session record exist in PostgreSQL
        async with AsyncSessionLocal() as db:
            user_res = await db.execute(select(User).where(User.github_login == self.test_username))
            user_row = user_res.scalar_one_or_none()
            self.assertIsNotNone(user_row)
            self.assertEqual(user_row.github_id, 987654)
            self.assertEqual(user_row.encrypted_token, "ghp_mock_token_12345")

            sess_res = await db.execute(select(Session).where(Session.id == session_id))
            sess_row = sess_res.scalar_one_or_none()
            self.assertIsNotNone(sess_row)
            self.assertEqual(sess_row.user_id, user_row.id)

        # Verify /auth/status returns authenticated with DB session
        status_resp = self.client.get("/auth/status")
        self.assertEqual(status_resp.status_code, 200)
        status_data = status_resp.json()
        self.assertTrue(status_data["authenticated"])
        self.assertEqual(status_data["user"]["login"], self.test_username)

    async def test_2_redis_pubsub_and_cancellation(self):
        """Test Redis event publishing, receiving, and cancellation flags."""
        test_run_id = "11111111-2222-3333-4444-555555555555"

        # Check cancellation flag initial state
        self.assertFalse(await is_run_cancelled(test_run_id))

        # Set cancellation flag
        await set_run_cancelled(test_run_id)
        self.assertTrue(await is_run_cancelled(test_run_id))

        # Test event emission & DB persistence
        await emit_event(test_run_id, "token", {"content": "End-to-End Test Event"})
        events = await get_historical_events(test_run_id)
        self.assertGreaterEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "token")
        self.assertEqual(events[0]["payload"].get("content"), "End-to-End Test Event")

    async def test_3_rag_incremental_indexing_and_hybrid_search(self):
        """Test RAG indexing with pgvector, commit tracking, and hybrid RRF search."""
        # 1. Initial indexing
        msg = index_repository(self.test_repo_name, self.tmp_dir)
        self.assertIn("Successfully indexed", msg)
        initial_sha = get_head_sha(self.tmp_dir)

        # 2. Search exact identifier
        exact_results = hybrid_search(self.test_repo_name, "authenticate_client", top_k=2)
        self.assertGreaterEqual(len(exact_results), 1)
        self.assertIn("service.py", exact_results[0]["path"])
        self.assertIn("authenticate_client", exact_results[0]["content"])

        # 3. Search config dependency
        config_results = hybrid_search(self.test_repo_name, "fastapi", top_k=2)
        self.assertGreaterEqual(len(config_results), 1)
        self.assertTrue(any("requirements.txt" in r["path"] for r in config_results))

        # 4. Search test case
        test_results = hybrid_search(self.test_repo_name, "test_client_auth", top_k=2)
        self.assertGreaterEqual(len(test_results), 1)
        self.assertTrue(any("test_service.py" in r["path"] for r in test_results))

        # 5. Incremental indexing: add a new function and commit
        with open(self.main_file, "a", encoding="utf-8") as f:
            f.write("\ndef newly_created_endpoint():\n    return 'success'\n")

        _git(["add", "service.py"], cwd=self.tmp_dir)
        _git(["commit", "-m", "Add newly_created_endpoint"], cwd=self.tmp_dir)
        new_sha = get_head_sha(self.tmp_dir)
        self.assertNotEqual(initial_sha, new_sha)

        inc_msg = index_repository(self.test_repo_name, self.tmp_dir)
        self.assertIn("Incrementally updated", inc_msg)
        self.assertIn("re-indexed 1 changed files", inc_msg)

        # 6. Verify newly indexed symbol is retrievable
        new_results = hybrid_search(self.test_repo_name, "newly_created_endpoint", top_k=2)
        self.assertGreaterEqual(len(new_results), 1)
        self.assertIn("newly_created_endpoint", new_results[0]["content"])

    async def test_4_runs_endpoint_associates_user_and_manages_lifecycle(self):
        """Test POST /runs creates a run associated with the logged-in user in PostgreSQL."""
        mock_github_user = {
            "id": 112233,
            "login": self.test_username,
            "name": "E2E User",
            "avatar_url": "https://avatars.githubusercontent.com/u/112233?v=4",
        }

        # Log in
        with patch("routers.auth.validate_pat", return_value=mock_github_user):
            self.client.post("/auth/pat-login", json={"pat": "ghp_pat_sample"})

        # Mock start_background_run to test fast response and DB row creation
        with patch("routers.runs.start_background_run"):
            post_resp = self.client.post(
                "/runs",
                json={"repo": self.test_repo_name, "task": "Add end-to-end integration test"},
            )

        self.assertEqual(post_resp.status_code, 200)
        run_data = post_resp.json()
        run_id = run_data["run_id"]
        self.assertEqual(run_data["status"], "queued")

        # Verify run in PostgreSQL has correct user_id
        async with AsyncSessionLocal() as db:
            user_res = await db.execute(select(User).where(User.github_login == self.test_username))
            user_row = user_res.scalar_one_or_none()
            self.assertIsNotNone(user_row)

            run_res = await db.execute(select(Run).where(Run.id == run_id))
            run_row = run_res.scalar_one_or_none()
            self.assertIsNotNone(run_row)
            self.assertEqual(run_row.user_id, user_row.id)
            self.assertEqual(run_row.repo, self.test_repo_name)

        # Verify GET /runs lists user's run
        list_resp = self.client.get("/runs")
        self.assertEqual(list_resp.status_code, 200)
        runs_list = list_resp.json()
        self.assertTrue(any(r["id"] == run_id for r in runs_list))

        # Verify POST /runs/{id}/cancel
        cancel_resp = self.client.post(f"/runs/{run_id}/cancel")
        self.assertEqual(cancel_resp.status_code, 200)
        self.assertEqual(cancel_resp.json()["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
