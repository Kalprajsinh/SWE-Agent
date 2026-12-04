import os
from fastapi import APIRouter, Request, HTTPException, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from agent.github_auth import list_repos, list_repo_issues
from db.session import get_db
from db.models import User
from core.crypto import decrypt

router = APIRouter(prefix="/repos", tags=["repos"])


async def _resolve_user_token(request: Request, db: AsyncSession) -> str:
    session = getattr(request.state, "session", {})
    user_info = session.get("user")
    if not user_info:
        raise HTTPException(status_code=401, detail="Not authenticated")

    token = ""
    user_id = session.get("user_id")
    if user_id:
        res = await db.execute(select(User).where(User.id == user_id))
        u = res.scalar_one_or_none()
        if u and u.encrypted_token:
            token = decrypt(u.encrypted_token)

    if not token and user_info.get("login"):
        res = await db.execute(select(User).where(User.github_login == user_info["login"]))
        u = res.scalar_one_or_none()
        if u and u.encrypted_token:
            token = decrypt(u.encrypted_token)

    if not token:
        token = os.getenv("GITHUB_PAT", "")

    if not token:
        raise HTTPException(status_code=401, detail="No GitHub credentials configured for user")

    return token


@router.get("")
async def get_repos(request: Request, db: AsyncSession = Depends(get_db)):
    token = await _resolve_user_token(request, db)
    try:
        repos = list_repos(token)
        return [
            {
                "id": r["id"],
                "name": r["name"],
                "full_name": r["full_name"],
                "description": r.get("description") or "",
                "language": r.get("language") or "Unknown",
                "stars": r.get("stargazers_count", 0),
                "private": r.get("private", False),
                "updated_at": r.get("updated_at", ""),
                "html_url": r.get("html_url", ""),
            }
            for r in repos
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch repos: {e}")


@router.get("/{owner}/{repo}/issues")
async def get_repo_issues(
    owner: str,
    repo: str,
    request: Request,
    state: str = "open",
    db: AsyncSession = Depends(get_db),
):
    token = await _resolve_user_token(request, db)
    try:
        issues = list_repo_issues(token, owner, repo, state=state)
        return [
            {
                "number": it["number"],
                "title": it.get("title") or "",
                "state": it.get("state") or "open",
                "body": it.get("body") or "",
                "labels": [lb.get("name", "") for lb in (it.get("labels") or []) if lb.get("name")],
                "author": (it.get("user") or {}).get("login", "unknown"),
                "comments": it.get("comments", 0),
                "html_url": it.get("html_url", ""),
                "updated_at": it.get("updated_at", ""),
            }
            for it in issues
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch issues: {e}")
