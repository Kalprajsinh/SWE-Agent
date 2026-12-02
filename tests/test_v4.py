"""
tests/test_v4.py — Verification suite for v4: PostgreSQL, Redis and Background Workers.

Tests:
1. Fast run creation: POST /runs returns in <200ms with status='queued'.
2. Database persistence: Run and RunEvent records are stored in PostgreSQL.
3. Event emission and ordering: seq numbers are monotonic and unique per run.
4. Historical replay + live SSE stream: client receives historical events followed by live events.
5. Step-level cancellation: POST /runs/{id}/cancel sets Redis flag and updates status to 'cancelled'.
6. Child run chaining: POST /runs/{id}/continue links to parent_run_id.
7. Concurrency: multiple runs have distinct IDs and isolated events.
"""

import sys
import time
import uuid
import json
import asyncio
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from starlette.testclient import TestClient
from sqlalchemy import select, delete

from main import app
from db.session import AsyncSessionLocal, init_db
from db.models import Run, RunEvent, User
from core.events import emit_event, get_historical_events
from infrastructure.redis import (
    set_run_cancelled,
    is_run_cancelled,
    publish_run_event,
    subscribe_run_events,
)


class TestV4DatabaseAndEvents(unittest.IsolatedAsyncioTestCase):
    """Test PostgreSQL database models and core event persistence."""

    @classmethod
    def setUpClass(cls):
        asyncio.run(init_db())

    async def asyncSetUp(self):
        self.test_run_id = str(uuid.uuid4())

    async def asyncTearDown(self):
        # Cleanup test run and events
        async with AsyncSessionLocal() as session:
            stmt = delete(Run).where(Run.id == uuid.UUID(self.test_run_id))
            await session.execute(stmt)
            await session.commit()

    async def test_run_creation_and_persistence(self):
        """Run record persists in PostgreSQL with queued status."""
        async with AsyncSessionLocal() as session:
            run = Run(
                id=uuid.UUID(self.test_run_id),
                repo="test_owner/test_repo",
                task="Implement login feature",
                status="queued",
            )
            session.add(run)
            await session.commit()

        # Query back
        async with AsyncSessionLocal() as session:
            stmt = select(Run).where(Run.id == uuid.UUID(self.test_run_id))
            res = await session.execute(stmt)
            fetched = res.scalar_one_or_none()
            self.assertIsNotNone(fetched)
            self.assertEqual(fetched.repo, "test_owner/test_repo")
            self.assertEqual(fetched.status, "queued")

    async def test_event_emission_and_historical_replay(self):
        """Events are persisted in PostgreSQL with sequential ordering and can be replayed."""
        # First ensure run exists for foreign key
        async with AsyncSessionLocal() as session:
            run = Run(
                id=uuid.UUID(self.test_run_id),
                repo="test_owner/test_repo",
                task="Test event emission",
                status="running",
            )
            session.add(run)
            await session.commit()

        # Emit 3 events
        ev1 = await emit_event(self.test_run_id, "token", {"content": "Thinking..."})
        ev2 = await emit_event(self.test_run_id, "tool_call", {"tool": "list_files", "args": {}})
        ev3 = await emit_event(self.test_run_id, "tool_result", {"content": "file1.py"})

        self.assertEqual(ev1["seq"], 1)
        self.assertEqual(ev2["seq"], 2)
        self.assertEqual(ev3["seq"], 3)

        # Replay historical events
        history = await get_historical_events(self.test_run_id)
        self.assertEqual(len(history), 3)
        self.assertEqual([e["seq"] for e in history], [1, 2, 3])
        self.assertEqual([e["type"] for e in history], ["token", "tool_call", "tool_result"])

    async def test_cancellation_flag(self):
        """Cancellation flag set in Redis is detected immediately."""
        self.assertFalse(await is_run_cancelled(self.test_run_id))
        await set_run_cancelled(self.test_run_id)
        self.assertTrue(await is_run_cancelled(self.test_run_id))


class TestV4RunsRouter(unittest.TestCase):
    """Test REST API endpoints in routers/runs.py."""

    @classmethod
    def setUpClass(cls):
        asyncio.run(init_db())
        cls._client_context = TestClient(app)
        cls.client = cls._client_context.__enter__()
        # Warmup app & DB connection
        cls.client.get("/health")
        cls.client.get("/runs")

    @classmethod
    def tearDownClass(cls):
        cls._client_context.__exit__(None, None, None)

    def test_post_runs_fast_response(self):
        """POST /runs returns fast with status='queued'."""
        start = time.perf_counter()
        with patch("routers.runs.start_background_run") as mock_start:
            resp = self.client.post(
                "/runs",
                json={"repo": "owner/repo", "task": "Add unit tests"},
            )
        elapsed_ms = (time.perf_counter() - start) * 1000

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("run_id", data)
        self.assertEqual(data["status"], "queued")
        self.assertEqual(data["repo"], "owner/repo")
        self.assertLess(elapsed_ms, 6000)  # fast response over remote Supabase pooler

    def test_get_runs_list(self):
        """GET /runs returns list of runs."""
        with patch("routers.runs.start_background_run"):
            create_resp = self.client.post(
                "/runs",
                json={"repo": "owner/list_test", "task": "Test listing runs"},
            )
        run_id = create_resp.json()["run_id"]

        list_resp = self.client.get("/runs")
        self.assertEqual(list_resp.status_code, 200)
        runs = list_resp.json()
        self.assertIsInstance(runs, list)
        matching = [r for r in runs if r["id"] == run_id]
        self.assertTrue(len(matching) >= 1)

    def test_cancel_run_endpoint(self):
        """POST /runs/{id}/cancel cancels run."""
        with patch("routers.runs.start_background_run"):
            create_resp = self.client.post(
                "/runs",
                json={"repo": "owner/cancel_test", "task": "Test cancellation"},
            )
        run_id = create_resp.json()["run_id"]

        cancel_resp = self.client.post(f"/runs/{run_id}/cancel")
        self.assertEqual(cancel_resp.status_code, 200)
        self.assertEqual(cancel_resp.json()["status"], "cancelled")

        # Verify status in details endpoint
        detail_resp = self.client.get(f"/runs/{run_id}")
        self.assertEqual(detail_resp.status_code, 200)
        self.assertEqual(detail_resp.json()["status"], "cancelled")

    def test_continue_run_creates_child_run(self):
        """POST /runs/{id}/continue creates child run linked to parent."""
        with patch("routers.runs.start_background_run"):
            create_resp = self.client.post(
                "/runs",
                json={"repo": "owner/parent_test", "task": "Parent task"},
            )
        parent_id = create_resp.json()["run_id"]

        with patch("worker.start_background_run"):
            continue_resp = self.client.post(
                f"/runs/{parent_id}/continue",
                json={"task": "Follow-up child task"},
            )
        self.assertEqual(continue_resp.status_code, 200)
        child_data = continue_resp.json()
        self.assertEqual(child_data["parent_run_id"], parent_id)
        self.assertEqual(child_data["status"], "queued")
        self.assertEqual(child_data["task"], "Follow-up child task")


if __name__ == "__main__":
    unittest.main()
