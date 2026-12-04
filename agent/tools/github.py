import os
import base64
import json
import re
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from typing import Optional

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


def _resolve_pat(ctx=None) -> str:
    return (getattr(ctx, "github_pat", "") if ctx else "") or os.getenv("GITHUB_PAT", GITHUB_PAT)


def _github_get_json(url: str, pat: str = ""):
    req = urllib.request.Request(url)
    if pat:
        req.add_header("Authorization", f"token {pat}")
    req.add_header("Accept", "application/vnd.github.v3+json")
    req.add_header("User-Agent", "AI-SWE-Agent")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def list_issues(
    owner: str,
    repo: str,
    state: str = "open",
    limit: int = 20,
    ctx=None,
) -> str:
    pat = _resolve_pat(ctx)
    clean_state = state if state in ("open", "closed", "all") else "open"
    per_page = max(1, min(int(limit or 20), 50))
    url = f"https://api.github.com/repos/{owner}/{repo}/issues?state={clean_state}&per_page={per_page}"
    try:
        items = _github_get_json(url, pat)
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        return f"GitHub API error ({e.code}): {err}"
    except Exception as e:
        return f"ERROR fetching issues: {e}"

    issues = [it for it in items if "pull_request" not in it]
    if not issues:
        return f"No {clean_state} issues found in {owner}/{repo}."

    lines = [f"Found {len(issues)} {clean_state} issue(s) in {owner}/{repo}:"]
    for it in issues:
        num = it.get("number")
        title = it.get("title", "").strip()
        st = it.get("state", "")
        author = (it.get("user") or {}).get("login", "unknown")
        labels = [lb.get("name", "") for lb in (it.get("labels") or []) if lb.get("name")]
        label_str = f" [{', '.join(labels)}]" if labels else ""
        body_preview = (it.get("body") or "").strip().replace("\r\n", " ").replace("\n", " ")
        if len(body_preview) > 140:
            body_preview = body_preview[:137] + "..."
        lines.append(f"- #{num} ({st}) {title}{label_str} — by @{author}")
        if body_preview:
            lines.append(f"  {body_preview}")
    return "\n".join(lines)


def get_issue(
    owner: str,
    repo: str,
    issue_number: int,
    ctx=None,
) -> str:
    pat = _resolve_pat(ctx)
    base_url = f"https://api.github.com/repos/{owner}/{repo}/issues/{int(issue_number)}"
    try:
        issue = _github_get_json(base_url, pat)
    except urllib.error.HTTPError as e:
        err = e.read().decode("utf-8", errors="replace")
        return f"GitHub API error ({e.code}): {err}"
    except Exception as e:
        return f"ERROR fetching issue #{issue_number}: {e}"

    if "pull_request" in issue:
        return f"Note: #{issue_number} in {owner}/{repo} is a Pull Request, not an Issue."

    comments_text = ""
    if issue.get("comments", 0) > 0:
        try:
            comments = _github_get_json(f"{base_url}/comments?per_page=30", pat)
            if comments:
                c_lines = ["\n## Comments"]
                for c in comments:
                    c_user = (c.get("user") or {}).get("login", "unknown")
                    c_body = (c.get("body") or "").strip()
                    c_lines.append(f"@{c_user}:\n{c_body}\n")
                comments_text = "\n".join(c_lines)
        except Exception:
            pass

    labels = [lb.get("name", "") for lb in (issue.get("labels") or []) if lb.get("name")]
    author = (issue.get("user") or {}).get("login", "unknown")
    body = (issue.get("body") or "(no description)").strip()
    return (
        f"Issue #{issue.get('number')}: {issue.get('title', '')}\n"
        f"State: {issue.get('state', '')} | Author: @{author} | Labels: {', '.join(labels) or 'none'}\n"
        f"URL: {issue.get('html_url', '')}\n\n"
        f"## Description\n{body}"
        f"{comments_text}"
    )


def create_pr(
    owner: str,
    repo: str,
    branch_name: str,
    commit_message: str,
    pr_title: str,
    pr_body: str = "",
    issue_number: Optional[int] = None,
    ctx=None,
) -> str:
    pat = _resolve_pat(ctx)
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

    final_body = pr_body or f"Automated PR by SWE-Agent\n\n{commit_message}"
    if issue_number is not None and f"#{issue_number}" not in final_body:
        final_body = f"{final_body}\n\nCloses #{int(issue_number)}"

    api_url = f"https://api.github.com/repos/{owner}/{repo}/pulls"
    payload = json.dumps({
        "title": pr_title,
        "body": final_body,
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
