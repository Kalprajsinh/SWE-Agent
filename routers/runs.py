import json
import uuid
from typing import Optional
from fastapi import APIRouter, Request, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from db.session import get_db, AsyncSessionLocal
from db.models import Run, RunEvent, User
from core.events import get_historical_events, emit_event
from infrastructure.redis import (
    subscribe_run_events,
    set_run_cancelled,
    is_run_cancelled,
    check_user_rate_limit,
)
from worker import start_background_run

router = APIRouter(prefix="/runs", tags=["runs"])


class CreateRunRequest(BaseModel):
    repo: str = ""
    task: str


class ContinueRunRequest(BaseModel):
    task: str


@router.post("")
async def create_run(
    req: CreateRunRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    if not req.task.strip():
        raise HTTPException(status_code=400, detail="Task description is required.")

    session_data = getattr(request.state, "session", {})
    user_info = session_data.get("user")
    user_id = None

    if user_info and user_info.get("login"):
        stmt = select(User).where(User.github_login == user_info["login"])
        res = await db.execute(stmt)
        u = res.scalar_one_or_none()
        if not u:
            u = User(
                github_login=user_info["login"],
                avatar_url=user_info.get("avatar_url", ""),
            )
            db.add(u)
            await db.flush()
        user_id = u.id

    user_key = user_id if user_id is not None else (request.client.host if request.client else "anon")
    allowed, reason = await check_user_rate_limit(user_key)
    if not allowed:
        raise HTTPException(status_code=429, detail=reason)

    run_id = uuid.uuid4()
    new_run = Run(
        id=run_id,
        user_id=user_id,
        repo=req.repo.strip(),
        task=req.task.strip(),
        status="queued",
    )
    db.add(new_run)
    await db.commit()
    await db.refresh(new_run)

    start_background_run(str(run_id))

    return {
        "run_id": str(run_id),
        "status": "queued",
        "repo": new_run.repo,
        "task": new_run.task,
        "created_at": new_run.created_at.isoformat(),
    }


@router.get("")
async def list_runs(
    request: Request,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
):
    session_data = getattr(request.state, "session", {})
    user_info = session_data.get("user")

    stmt = select(Run).order_by(desc(Run.created_at)).limit(limit)

    if user_info and user_info.get("login"):
        user_stmt = select(User.id).where(User.github_login == user_info["login"])
        user_res = await db.execute(user_stmt)
        uid = user_res.scalar_one_or_none()
        if uid:
            stmt = stmt.where(Run.user_id == uid)

    res = await db.execute(stmt)
    runs = res.scalars().all()
    return [r.to_dict() for r in runs]


@router.get("/{run_id}")
async def get_run_details(
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    try:
        run_uuid = uuid.UUID(run_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid run_id format")

    stmt = select(Run).where(Run.id == run_uuid)
    res = await db.execute(stmt)
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    return run.to_dict()


@router.get("/{run_id}/events")
async def stream_run_events(run_id: str):
    try:
        uuid.UUID(run_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid run_id format")

    async def sse_event_generator():
        historical = await get_historical_events(run_id)
        seen_seqs = set()
        finished = False

        for ev in historical:
            seq = ev.get("seq")
            if seq is not None:
                seen_seqs.add(seq)
            ev_type = ev.get("type")
            yield f"data: {json.dumps(ev)}\n\n"

            if ev_type in ("done", "cancelled", "error"):
                finished = True
                break

        if finished:
            return

        ping_count = 0
        try:
            async for live_ev in subscribe_run_events(run_id):
                ev_type = live_ev.get("type")
                if ev_type == "ping":
                    yield ": ping\n\n"
                    ping_count += 1
                    if ping_count % 10 == 0:
                        hist = await get_historical_events(run_id)
                        for h_ev in hist:
                            h_seq = h_ev.get("seq")
                            if h_seq is not None and h_seq not in seen_seqs:
                                seen_seqs.add(h_seq)
                                yield f"data: {json.dumps(h_ev)}\n\n"
                                if h_ev.get("type") in ("done", "cancelled", "error"):
                                    return
                    continue

                seq = live_ev.get("seq")
                if seq is not None and seq in seen_seqs:
                    continue

                if seq is not None:
                    seen_seqs.add(seq)
                yield f"data: {json.dumps(live_ev)}\n\n"

                if ev_type in ("done", "cancelled", "error"):
                    break
        except asyncio.CancelledError:
            pass

    return StreamingResponse(
        sse_event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/{run_id}/cancel")
async def cancel_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
):
    try:
        run_uuid = uuid.UUID(run_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid run_id format")

    stmt = select(Run).where(Run.id == run_uuid)
    res = await db.execute(stmt)
    run = res.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    await set_run_cancelled(run_id)
    run.status = "cancelled"
    await db.commit()

    await emit_event(run_id, "cancelled", {"status": "cancelled", "message": "Run stopped by user"})

    return {"status": "cancelled", "run_id": run_id}


@router.post("/{run_id}/continue")
async def continue_run(
    run_id: str,
    req: ContinueRunRequest,
    db: AsyncSession = Depends(get_db),
):
    try:
        parent_uuid = uuid.UUID(run_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid run_id format")

    stmt = select(Run).where(Run.id == parent_uuid)
    res = await db.execute(stmt)
    parent = res.scalar_one_or_none()
    if not parent:
        raise HTTPException(status_code=404, detail="Parent run not found")

    child_id = uuid.uuid4()
    child_run = Run(
        id=child_id,
        user_id=parent.user_id,
        repo=parent.repo,
        task=req.task.strip(),
        parent_run_id=parent.id,
        status="queued",
    )
    db.add(child_run)
    await db.commit()
    await db.refresh(child_run)

    start_background_run(str(child_id))

    return {
        "run_id": str(child_id),
        "parent_run_id": str(parent.id),
        "status": "queued",
        "task": child_run.task,
        "repo": child_run.repo,
    }
