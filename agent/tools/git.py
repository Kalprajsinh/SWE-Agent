import os
import base64
import subprocess
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"
WORKSPACE_ROOT.mkdir(exist_ok=True)

GITHUB_PAT = os.getenv("GITHUB_PAT", "")


def _git(args: list[str], cwd: str) -> str:
    r = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    return (r.stdout + r.stderr).strip()


def _auth_header_flag(pat: str) -> str:
    b64 = base64.b64encode(f"x-access-token:{pat}".encode()).decode()
    return f"http.extraheader=Authorization: Basic {b64}"


def clone_repo(owner: str, repo: str) -> str:
    from infrastructure.redis import add_run_event

    pat = os.getenv("GITHUB_PAT", GITHUB_PAT)
    if not pat:
        return "ERROR: GITHUB_PAT is not set in .env"

    target = WORKSPACE_ROOT / f"{owner}_{repo}"
    session_id = os.getenv("CURRENT_SESSION_ID", "default_session")

    if target.exists():
        result = _git(["pull"], cwd=str(target))
        add_run_event(session_id, "repository_cloned", {"status": "pulled"})
        return f"Repo already cloned. Pulled latest:\n{result}"

    result = _git(
        ["-c", _auth_header_flag(pat),
         "clone", f"https://github.com/{owner}/{repo}.git", str(target)],
        cwd=str(WORKSPACE_ROOT),
    )
    add_run_event(session_id, "repository_cloned", {"status": "cloned"})
    return f"Cloned {owner}/{repo} into {target}:\n{result}"


def git_diff(repo_dir: str = "", ctx=None) -> str:
    root = WORKSPACE_ROOT.resolve()
    if repo_dir:
        cwd = str((root / repo_dir).resolve())
    elif ctx and getattr(ctx, "repo_dir", None) and ctx.repo_dir.exists():
        cwd = str(ctx.repo_dir.resolve())
    else:
        repos = [p for p in root.iterdir() if p.is_dir() and p.name not in {".git", "node_modules", "runs", ".chroma_db", "__pycache__"}]
        cwd = str(repos[0].resolve()) if len(repos) == 1 else str(root)

    result = _git(["diff", "--no-color"], cwd=cwd)
    return result if result else "(no uncommitted changes)"
