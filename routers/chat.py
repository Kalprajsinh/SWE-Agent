import json
import uuid
from fastapi import APIRouter, Request, HTTPException, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agent import runner
from core.crypto import decrypt
from db.models import User
from db.session import get_db

router = APIRouter(prefix="/chat", tags=["chat"])


async def _sse_generator(
    user_message: str,
    repo: str,
    session_id: str,
    is_new: bool,
    github_pat: str = "",
):
    if is_new:
        yield f"data: {json.dumps({'type': 'session_created', 'data': session_id})}\n\n"

    async for event in runner.graph_stream_run(
        user_message,
        repo=repo,
        session_id=session_id,
        github_pat=github_pat,
    ):
        yield f"data: {json.dumps(event)}\n\n"

    yield "data: [DONE]\n\n"


@router.post("")
async def chat(request: Request, db: AsyncSession = Depends(get_db)):
    session = request.state.session
    user = session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    body = await request.json()
    user_message = body.get("message", "").strip()
    if not user_message:
        raise HTTPException(status_code=400, detail="message is required")

    repo = body.get("repo", "")
    incoming_sid = body.get("session_id", "").strip()

    user_pat = ""
    user_login = user.get("login", "")
    if user_login:
        res = await db.execute(select(User).where(User.github_login == user_login))
        db_user = res.scalar_one_or_none()
        if db_user and db_user.encrypted_token:
            user_pat = decrypt(db_user.encrypted_token)

    from infrastructure.redis import create_user_session

    is_new = False
    if not incoming_sid:
        session_id = str(uuid.uuid4())
        title = (user_message[:47] + "…") if len(user_message) > 50 else user_message
        create_user_session(user["login"], session_id, title)
        is_new = True
    else:
        session_id = incoming_sid

    return StreamingResponse(
        _sse_generator(user_message, repo, session_id, is_new, github_pat=user_pat),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/sessions")
async def list_sessions(request: Request):
    session = request.state.session
    user = session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    from infrastructure.redis import get_user_sessions
    sessions = get_user_sessions(user["login"])
    return {"sessions": sessions}


@router.get("/sessions/{session_id}")
async def get_session_history(session_id: str, request: Request):
    session = request.state.session
    if not session.get("user"):
        raise HTTPException(status_code=401, detail="Not authenticated")

    from infrastructure.redis import get_chat_history
    history = get_chat_history(session_id)
    visible = [m for m in history if m.get("role") in ("user", "assistant")]
    return {"session_id": session_id, "history": visible}


@router.post("/sessions/{session_id}/stop")
async def stop_session(session_id: str, request: Request):
    session = request.state.session
    if not session.get("user"):
        raise HTTPException(status_code=401, detail="Not authenticated")

    from infrastructure.redis import set_run_cancelled
    await set_run_cancelled(session_id)
    return {"ok": True, "session_id": session_id, "status": "stopping"}


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, request: Request):
    session = request.state.session
    user = session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    from infrastructure.redis import delete_user_session
    delete_user_session(user["login"], session_id)
    return {"ok": True}
