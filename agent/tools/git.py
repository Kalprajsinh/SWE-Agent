import os
import base64
import subprocess
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"
WORKSPACE_ROOT.mkdir(exist_ok=True)

GITHUB_PAT = os.getenv("GITHUB_PAT", "")


def _git_run(args: list[str], cwd: str) -> tuple[int, str]:
    r = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )
    return r.returncode, (r.stdout + r.stderr).strip()


def _git(args: list[str], cwd: str) -> str:
    _, out = _git_run(args, cwd)
    return out


def _auth_header_flag(pat: str) -> str:
    b64 = base64.b64encode(f"x-access-token:{pat}".encode()).decode()
    return f"http.extraheader=Authorization: Basic {b64}"


def clone_repo(owner: str, repo: str, ctx=None) -> str:
    from infrastructure.redis import add_run_event

    pat = (getattr(ctx, "github_pat", "") if ctx else "") or os.getenv("GITHUB_PAT", GITHUB_PAT)
    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)

    target = WORKSPACE_ROOT / f"{owner}_{repo}"
    git_dir = target / ".git"
    session_id = (getattr(ctx, "run_id", "") if ctx else "") or os.getenv("CURRENT_SESSION_ID", "default_session")

    if git_dir.exists():
        pull_args = ["-c", _auth_header_flag(pat), "pull"] if pat else ["pull"]
        code, result = _git_run(pull_args, cwd=str(target))
        if code != 0:
            return f"Repo already cloned at {target.name}/. Pull warning:\n{result}"
        add_run_event(session_id, "repository_cloned", {"status": "pulled"})
        return f"Repo already cloned at {target.name}/. Pulled latest:\n{result}"

    if target.exists():
        try:
            if not any(target.iterdir()):
                target.rmdir()
        except Exception:
            pass

    repo_url = f"https://github.com/{owner}/{repo}.git"
    clone_args = (
        ["-c", _auth_header_flag(pat), "clone", repo_url, str(target)]
        if pat
        else ["clone", repo_url, str(target)]
    )
    code, result = _git_run(clone_args, cwd=str(WORKSPACE_ROOT))
    if code != 0 or not git_dir.exists():
        try:
            if target.exists() and not any(target.iterdir()):
                target.rmdir()
        except Exception:
            pass
        hint = "" if pat else " (If this is a private repo, configure GITHUB_PAT or log in with a GitHub PAT.)"
        return f"ERROR: Failed to clone {owner}/{repo}: {result}{hint}"

    add_run_event(session_id, "repository_cloned", {"status": "cloned"})
    return f"Cloned {owner}/{repo} into {target.name}/:\n{result}"


def git_diff(repo_dir: str = "", ctx=None) -> str:
    root = WORKSPACE_ROOT.resolve()
    if repo_dir:
        cwd = str((root / repo_dir).resolve())
    elif ctx and getattr(ctx, "repo_dir", None) and (ctx.repo_dir / ".git").exists():
        cwd = str(ctx.repo_dir.resolve())
    else:
        repos = [
            p for p in root.iterdir()
            if p.is_dir() and p.name not in {".git", "node_modules", "runs", ".chroma_db", "__pycache__"} and (p / ".git").exists()
        ]
        cwd = str(repos[0].resolve()) if len(repos) == 1 else str(root)

    result = _git(["diff", "--no-color"], cwd=cwd)
    return result if result else "(no uncommitted changes)"
