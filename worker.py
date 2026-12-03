import os
import json
import uuid
import asyncio
import logging
from datetime import datetime, timezone
from contextlib import nullcontext
from typing import Optional

from sqlalchemy import select, update
from db.session import AsyncSessionLocal
from db.models import Run, RunEvent, User
from core.events import emit_event
from infrastructure.redis import (
    is_run_cancelled,
    register_background_task,
    release_user_rate_limit,
)
from core.crypto import decrypt
from agent.runner import _build_system_prompt
from agent.core.context import create_run_context
from agent.sandbox import Sandbox, is_docker_available
from agent.graph.graph import agent_graph

logger = logging.getLogger(__name__)


async def run_agent_job(ctx_or_run_id, run_id_arg: Optional[str] = None):
    run_id = str(run_id_arg) if run_id_arg is not None else str(ctx_or_run_id)
    logger.info(f"[Worker] Starting execution for run_id={run_id}")

    async with AsyncSessionLocal() as session:
        stmt = select(Run).where(Run.id == uuid.UUID(run_id))
        res = await session.execute(stmt)
        run = res.scalar_one_or_none()
        if not run:
            logger.error(f"[Worker] Run not found in database: {run_id}")
            return

        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        await session.commit()

        repo = run.repo
        task_prompt = run.task
        user_id_val = run.user_id

        user_pat = ""
        if user_id_val:
            user_stmt = select(User).where(User.id == user_id_val)
            user_res = await session.execute(user_stmt)
            run_user = user_res.scalar_one_or_none()
            if run_user and run_user.encrypted_token:
                user_pat = decrypt(run_user.encrypted_token)

        if not user_pat:
            user_pat = os.getenv("GITHUB_PAT", "")

    await emit_event(run_id, "status", {"status": "running", "repo": repo, "task": task_prompt})

    if await is_run_cancelled(run_id):
        await _mark_cancelled(run_id)
        return

    run_ctx = create_run_context(github_pat=user_pat, run_id=run_id, repo=repo)

    if repo and "/" in repo:
        owner, repo_name = repo.split("/", 1)
        from agent.tools.git import clone_repo
        if not (run_ctx.repo_dir / ".git").exists():
            logger.info(f"[Worker] Pre-cloning repository {repo} into {run_ctx.repo_dir}")
            clone_res = clone_repo(owner, repo_name, ctx=run_ctx)
            logger.info(f"[Worker] Pre-clone result: {clone_res[:200]}")

    is_cloned = bool(repo and (run_ctx.repo_dir / ".git").exists())

    use_docker = is_docker_available() and os.getenv("DISABLE_DOCKER_SANDBOX", "false").lower() != "true"
    sandbox_ctx = Sandbox(run_id, str(run_ctx.repo_dir)) if use_docker else nullcontext()

    history = [
        {"role": "system", "content": _build_system_prompt(repo, is_cloned=is_cloned)},
        {"role": "user", "content": task_prompt},
    ]

    total_steps = 0
    extracted_pr_url = None

    try:
        with sandbox_ctx as sb:
            if use_docker:
                run_ctx.sandbox = sb

            initial_state = {
                "messages": history,
                "task": task_prompt,
                "repo": repo,
                "steps": 0,
                "final_answer": "",
                "done": False,
                "last_tool": "",
                "ctx": run_ctx,
            }

            async for event in agent_graph.astream(
                initial_state,
                stream_mode="updates",
                config={"recursion_limit": 100},
            ):
                if await is_run_cancelled(run_id):
                    await _mark_cancelled(run_id)
                    return

                for node_name, update_data in event.items():
                    msgs = update_data.get("messages", [])
                    for msg in msgs:
                        role = msg.get("role", "")
                        content = msg.get("content", "") or ""

                        if role == "assistant":
                            if content:
                                await emit_event(run_id, "token", {"content": content})

                            for tc in msg.get("tool_calls") or []:
                                fn = tc.get("function", {})
                                raw_args = fn.get("arguments", "{}")
                                try:
                                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                                except Exception:
                                    args = {}
                                await emit_event(run_id, "tool_call", {
                                    "tool": fn.get("name", ""),
                                    "args": args,
                                })

                        elif role == "tool":
                            if "github.com/" in content and "pull" in content:
                                import re
                                match = re.search(r"https://github\.com/[^\s]+/pull/\d+", content)
                                if match:
                                    extracted_pr_url = match.group(0)

                            await emit_event(run_id, "tool_result", {"content": content})

                    total_steps += 1

                    if update_data.get("done"):
                        final_ans = update_data.get("final_answer", "")
                        await _mark_completed(run_id, total_steps, extracted_pr_url, final_ans)
                        return

        await _mark_completed(run_id, total_steps, extracted_pr_url, "")

    except Exception as e:
        logger.exception(f"[Worker] Run failed with exception: {e}")
        await _mark_failed(run_id, str(e), total_steps)


async def _release_limit_for_run(run_id: str):
    try:
        async with AsyncSessionLocal() as session:
            r = await session.get(Run, uuid.UUID(run_id))
            if r and r.user_id:
                await release_user_rate_limit(r.user_id)
            else:
                await release_user_rate_limit("anon")
    except Exception:
        pass


async def _mark_completed(run_id: str, steps: int, pr_url: Optional[str], final_answer: str):
    async with AsyncSessionLocal() as session:
        stmt = (
            update(Run)
            .where(Run.id == uuid.UUID(run_id))
            .values(
                status="completed",
                finished_at=datetime.now(timezone.utc),
                steps=steps,
                pr_url=pr_url,
            )
        )
        await session.execute(stmt)
        await session.commit()

    await emit_event(run_id, "done", {
        "status": "completed",
        "steps": steps,
        "pr_url": pr_url,
        "final_answer": final_answer,
    })
    await _release_limit_for_run(run_id)
    logger.info(f"[Worker] Run {run_id} completed successfully.")


async def _mark_cancelled(run_id: str):
    async with AsyncSessionLocal() as session:
        stmt = (
            update(Run)
            .where(Run.id == uuid.UUID(run_id))
            .values(
                status="cancelled",
                finished_at=datetime.now(timezone.utc),
            )
        )
        await session.execute(stmt)
        await session.commit()

    await emit_event(run_id, "cancelled", {"status": "cancelled", "message": "Run stopped by user"})
    await _release_limit_for_run(run_id)
    logger.info(f"[Worker] Run {run_id} was cancelled.")


async def _mark_failed(run_id: str, error: str, steps: int):
    async with AsyncSessionLocal() as session:
        stmt = (
            update(Run)
            .where(Run.id == uuid.UUID(run_id))
            .values(
                status="failed",
                finished_at=datetime.now(timezone.utc),
                error=error,
                steps=steps,
            )
        )
        await session.execute(stmt)
        await session.commit()

    await emit_event(run_id, "error", {"status": "failed", "error": error})
    await _release_limit_for_run(run_id)


def start_background_run(run_id: str) -> asyncio.Task:
    task = asyncio.create_task(run_agent_job(run_id))
    register_background_task(run_id, task)
    return task


class WorkerSettings:
    functions = [run_agent_job]
    max_jobs = 4
    job_timeout = 1800
    redis_settings = None
