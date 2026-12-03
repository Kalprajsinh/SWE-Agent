import os
import base64
import json
import re
import subprocess
import urllib.request
import urllib.error
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"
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


def _slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9-]", "-", text).strip("-")[:40].lower()


def _default_branch(owner: str, repo: str, pat: str) -> str:
    try:
        req = urllib.request.Request(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers={"Authorization": f"token {pat}",
                     "Accept": "application/vnd.github.v3+json"},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())["default_branch"]
    except Exception:
        return "main"


def create_pr(
    owner: str,
    repo: str,
    branch_name: str,
    commit_message: str,
    pr_title: str,
    pr_body: str = "",
    ctx=None,
) -> str:
    pat = (getattr(ctx, "github_pat", "") if ctx else "") or os.getenv("GITHUB_PAT", GITHUB_PAT)
    if not pat:
        return "ERROR: GITHUB_PAT is not set."

    repo_dir = str(WORKSPACE_ROOT / f"{owner}_{repo}")
    if not os.path.exists(repo_dir):
        return "ERROR: Repo not found in workspace. Run clone_repo first."

    _git(["config", "user.email", "agent@swe-agent.local"], cwd=repo_dir)
    _git(["config", "user.name", "SWE Agent"], cwd=repo_dir)

    safe_branch = _slugify(branch_name) or "agent-patch"

    existing = _git(["branch", "--list", safe_branch], cwd=repo_dir)
    if existing.strip():
        _git(["checkout", safe_branch], cwd=repo_dir)
    else:
        _git(["checkout", "-b", safe_branch], cwd=repo_dir)

    _git(
        ["add", "-A", "--",
         ".", ":!node_modules", ":!.chroma_db", ":!dist", ":!build", ":!*.log"],
        cwd=repo_dir,
    )

    commit_result = _git(["commit", "-m", commit_message], cwd=repo_dir)
    if "nothing to commit" in commit_result:
        return "Nothing to commit — no changes detected."

    push_result = _git(
        ["-c", _auth_header_flag(pat), "push", "-u", "origin", safe_branch],
        cwd=repo_dir,
    )
    if ("error" in push_result.lower() or "denied" in push_result.lower()) \
            and "already exists" not in push_result.lower():
        return f"Push failed:\n{push_result}"

    base_branch = _default_branch(owner, repo, pat)

    api_url = f"https://api.github.com/repos/{owner}/{repo}/pulls"
    payload = json.dumps({
        "title": pr_title,
        "body": pr_body or f"Automated PR by SWE-Agent\n\n{commit_message}",
        "head": safe_branch,
        "base": base_branch,
    }).encode("utf-8")

    try:
        req = urllib.request.Request(api_url, data=payload, method="POST")
        req.add_header("Authorization", f"token {pat}")
        req.add_header("Accept", "application/vnd.github.v3+json")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            pr_url = data.get("html_url", "unknown")
            return f"✅ Pull Request created successfully!\n🔗 {pr_url}"
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8")
        return f"GitHub API error ({e.code}): {err}"
    except Exception as e:
        return f"ERROR creating PR: {e}"
