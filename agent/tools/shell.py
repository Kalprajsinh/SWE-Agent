import subprocess
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"


def _safe_cwd(repo_dir: str) -> str:
    root = WORKSPACE_ROOT.resolve()
    if repo_dir:
        resolved = (root / repo_dir).resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(f"Path escape blocked for repo_dir: {repo_dir!r}")
        return str(resolved)
    return str(root)


def run_command(cmd: str, repo_dir: str = "", timeout: int = 300, ctx=None) -> str:
    if ctx and getattr(ctx, "sandbox", None):
        try:
            ctx_repo_dir = getattr(ctx, "repo_dir", None)
            if repo_dir and ctx_repo_dir and ctx_repo_dir.name == repo_dir.strip("/\\"):
                exec_cmd = cmd
            elif repo_dir:
                exec_cmd = f"cd {repo_dir} && {cmd}"
            else:
                exec_cmd = cmd
            code, out = ctx.sandbox.exec(exec_cmd, timeout=timeout)
            if code != 0:
                return f"[exit {code}]\n{out}".strip()
            return out.strip() or "(no output)"
        except Exception as e:
            return f"ERROR running in sandbox: {e}"

    try:
        if not repo_dir and ctx and getattr(ctx, "repo_dir", None) and ctx.repo_dir.exists():
            cwd = str(ctx.repo_dir.resolve())
        else:
            cwd = _safe_cwd(repo_dir)
    except ValueError as e:
        return f"ERROR: {e}"

    if not Path(cwd).exists():
        return f"ERROR: directory does not exist: {repo_dir or cwd!r}. Call clone_repo first."

    try:
        result = subprocess.run(
            cmd,
            shell=True,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        output = result.stdout or ""
        if result.stderr:
            output += f"\n[stderr]\n{result.stderr}"
        if result.returncode != 0:
            output = f"[exit {result.returncode}]\n" + output
        return output.strip() or "(no output)"
    except subprocess.TimeoutExpired:
        return f"ERROR: command timed out after {timeout}s"
    except Exception as e:
        return f"ERROR running command: {e}"
