import os
from pathlib import Path
from agent.tools.shell import _run_shell

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"
WORKSPACE_ROOT.mkdir(exist_ok=True)

GITHUB_PAT = os.getenv("GITHUB_PAT", "")


def clone_repo(owner: str, repo: str) -> str:
    from infrastructure.redis import add_run_event
    
    pat = os.getenv("GITHUB_PAT", GITHUB_PAT)
    if not pat:
        return "Error: GITHUB_PAT is not set."

    target = WORKSPACE_ROOT / f"{owner}_{repo}"
    repo_url = f"https://oauth2:{pat}@github.com/{owner}/{repo}.git"
    
    session_id = os.getenv("CURRENT_SESSION_ID", "default_session")

    if target.exists():
        result = _run_shell("git pull", cwd=str(target))
        add_run_event(session_id, "repository_cloned", {"status": "pulled"})
        return f"Repo already cloned. Pulled latest:\n{result}"
    else:
        result = _run_shell(f'git clone "{repo_url}" "{target}"')
        add_run_event(session_id, "repository_cloned", {"status": "cloned"})
        return f"Cloned {owner}/{repo} into {target}:\n{result}"
