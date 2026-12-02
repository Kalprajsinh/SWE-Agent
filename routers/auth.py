import os
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Request, Response, HTTPException, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from agent.github_auth import (
    oauth_enabled, get_oauth_url, exchange_code, get_user, validate_pat
)
from db.session import get_db
from db.models import User, Session
from core.crypto import encrypt

router = APIRouter(prefix="/auth", tags=["auth"])


async def _persist_user_and_session(
    db: AsyncSession,
    user_data: dict,
    token: str,
    is_oauth: bool,
) -> tuple[User, Session, str]:
    login = user_data["login"]
    stmt = select(User).where(User.github_login == login)
    res = await db.execute(stmt)
    u = res.scalar_one_or_none()

    if not u:
        u = User(
            github_id=user_data.get("id"),
            github_login=login,
            avatar_url=user_data.get("avatar_url", ""),
            encrypted_token=encrypt(token),
        )
        db.add(u)
    else:
        if user_data.get("id"):
            u.github_id = user_data.get("id")
        u.avatar_url = user_data.get("avatar_url", "")
        u.encrypted_token = encrypt(token)

    await db.flush()

    session_id = secrets.token_hex(32)
    expires = datetime.now(timezone.utc) + timedelta(days=7)
    db_session = Session(
        id=session_id,
        user_id=u.id,
        expires_at=expires,
    )
    db.add(db_session)
    await db.commit()
    await db.refresh(u)
    await db.refresh(db_session)

    return u, db_session, session_id


@router.get("/status")
async def auth_status(request: Request, db: AsyncSession = Depends(get_db)):
    session = getattr(request.state, "session", {})
    user_info = session.get("user")
    sess_id = session.get("session_id")

    if sess_id and user_info:
        stmt = select(Session).where(Session.id == sess_id, Session.expires_at > func.now())
        res = await db.execute(stmt)
        active_sess = res.scalar_one_or_none()
        if active_sess:
            return {
                "authenticated": True,
                "user": user_info,
                "oauth": session.get("oauth", False),
                "session_id": sess_id,
            }
    elif user_info:
        return {
            "authenticated": True,
            "user": user_info,
            "oauth": session.get("oauth", False),
        }

    return {"authenticated": False}


@router.get("/login")
async def login(request: Request):
    if oauth_enabled():
        state = secrets.token_urlsafe(16)
        request.state.session["oauth_state"] = state
        url = get_oauth_url(state)
        return RedirectResponse(url)
    return JSONResponse({"mode": "pat", "message": "OAuth not configured. Use /auth/pat-login."})


@router.get("/callback")
async def oauth_callback(
    request: Request,
    code: str = "",
    state: str = "",
    error: str = "",
    db: AsyncSession = Depends(get_db),
):
    if error:
        default_fe = "https://swe-agent-three.vercel.app" if os.getenv("RENDER", "").lower() == "true" else ""
        frontend_url = os.getenv("FRONTEND_URL", default_fe).rstrip("/")
        return RedirectResponse(f"{frontend_url}/?error={error}")

    expected_state = request.state.session.get("oauth_state", "")
    if state != expected_state:
        raise HTTPException(status_code=400, detail="Invalid OAuth state")

    token = exchange_code(code)
    if not token:
        raise HTTPException(status_code=400, detail="Failed to exchange OAuth code")

    user = get_user(token)
    db_user, db_session, session_id = await _persist_user_and_session(db, user, token, is_oauth=True)

    request.state.session.clear()
    request.state.session["session_id"] = session_id
    request.state.session["user_id"] = db_user.id
    request.state.session["user"] = {
        "id": db_user.id,
        "login": db_user.github_login,
        "name": user.get("name") or db_user.github_login,
        "avatar_url": db_user.avatar_url or "",
    }
    request.state.session["oauth"] = True

    default_fe = "https://swe-agent-three.vercel.app" if os.getenv("RENDER", "").lower() == "true" else ""
    frontend_url = os.getenv("FRONTEND_URL", default_fe).rstrip("/")
    return RedirectResponse(f"{frontend_url}/?auth=success")


@router.post("/pat-login")
async def pat_login(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    body = await request.json()
    pat = body.get("pat", "").strip()
    if not pat:
        raise HTTPException(status_code=400, detail="PAT is required")

    user = validate_pat(pat)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid PAT or GitHub API error")

    db_user, db_session, session_id = await _persist_user_and_session(db, user, pat, is_oauth=False)

    request.state.session.clear()
    request.state.session["session_id"] = session_id
    request.state.session["user_id"] = db_user.id
    request.state.session["user"] = {
        "id": db_user.id,
        "login": db_user.github_login,
        "name": user.get("name") or db_user.github_login,
        "avatar_url": db_user.avatar_url or "",
    }
    request.state.session["oauth"] = False

    return {
        "ok": True,
        "user": request.state.session["user"],
        "session_id": session_id,
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    sess_id = request.state.session.get("session_id")
    if sess_id:
        await db.execute(delete(Session).where(Session.id == sess_id))
        await db.commit()

    request.state.session.clear()
    return {"ok": True}
