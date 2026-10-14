import json
import uuid
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import StreamingResponse

from agent import runner

router = APIRouter(prefix="/chat", tags=["chat"])


# ─── SSE generator ─────────────────────────────────────────────────────────────

async def _sse_generator(user_message: str, repo: str, session_id: str, is_new: bool):
    if is_new:
        # Tell the frontend the session id that was created
        yield f"data: {json.dumps({'type': 'session_created', 'data': session_id})}\n\n"

    async for event in runner.graph_stream_run(user_message, repo=repo, session_id=session_id):
        yield f"data: {json.dumps(event)}\n\n"

    yield "data: [DONE]\n\n"


# ─── POST /chat ────────────────────────────────────────────────────────────────

@router.post("")
async def chat(request: Request):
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

    from infrastructure.redis import create_user_session

    is_new = False
    if not incoming_sid:
        # New conversation — create a session ID and register it
        session_id = str(uuid.uuid4())
        title = (user_message[:47] + "…") if len(user_message) > 50 else user_message
        create_user_session(user["login"], session_id, title)
        is_new = True
    else:
        session_id = incoming_sid

    return StreamingResponse(
        _sse_generator(user_message, repo, session_id, is_new),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ─── GET /chat/sessions ────────────────────────────────────────────────────────

@router.get("/sessions")
async def list_sessions(request: Request):
    session = request.state.session
    user = session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    from infrastructure.redis import get_user_sessions
    sessions = get_user_sessions(user["login"])
    return {"sessions": sessions}


# ─── GET /chat/sessions/{session_id} ──────────────────────────────────────────

@router.get("/sessions/{session_id}")
async def get_session_history(session_id: str, request: Request):
    session = request.state.session
    if not session.get("user"):
        raise HTTPException(status_code=401, detail="Not authenticated")

    from infrastructure.redis import get_chat_history
    history = get_chat_history(session_id)
    # Filter out system messages before sending to the client
    visible = [m for m in history if m.get("role") in ("user", "assistant")]
    return {"session_id": session_id, "history": visible}


# ─── DELETE /chat/sessions/{session_id} ───────────────────────────────────────

@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, request: Request):
    session = request.state.session
    user = session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    from infrastructure.redis import delete_user_session
    delete_user_session(user["login"], session_id)
    return {"ok": True}
