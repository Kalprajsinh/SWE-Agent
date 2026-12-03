from pathlib import Path

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"
WORKSPACE_ROOT.mkdir(exist_ok=True)

IGNORED = {
    ".git", "node_modules", "__pycache__", ".chroma_db", "dist", "build",
    ".venv", ".env", "runs", "swe_agent.db", ".pytest_cache"
}


def _safe(path: str, ctx=None, for_write: bool = False) -> Path:
    root = WORKSPACE_ROOT.resolve()
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"Path escape blocked: {path!r}")

    clean_path = path.lstrip("/\\")
    ctx_repo = getattr(ctx, "repo_dir", None) if ctx else None
    if ctx_repo:
        ctx_repo_resolved = ctx_repo.resolve()
        if ctx_repo_resolved.is_relative_to(root) and ctx_repo_resolved != root:
            candidate = (ctx_repo_resolved / clean_path).resolve()
            if candidate.is_relative_to(root):
                if for_write and not resolved.exists() and not clean_path.startswith(ctx_repo.name + "/"):
                    return candidate
                if candidate.exists():
                    return candidate

    if not resolved.exists() and path:
        for folder in root.iterdir():
            if folder.is_dir() and folder.name not in IGNORED:
                candidate = (folder / clean_path).resolve()
                if candidate.exists() and candidate.is_relative_to(root):
                    return candidate

    return resolved


def list_files(directory: str = "", ctx=None) -> str:
    ctx_repo = getattr(ctx, "repo_dir", None) if ctx else None
    if not directory and ctx_repo and ctx_repo != WORKSPACE_ROOT:
        if not (ctx_repo / ".git").exists() and (not ctx_repo.exists() or not any(ctx_repo.iterdir())):
            return (
                f"(repository '{ctx_repo.name}' is not cloned yet — "
                f"call clone_repo first before listing or reading files)"
            )
        base = ctx_repo.resolve()
    else:
        base = _safe(directory, ctx=ctx) if directory else WORKSPACE_ROOT

    if not base.exists():
        return f"ERROR: directory does not exist: {directory!r}. Call clone_repo first if the repo is not cloned."
    lines = []
    for p in sorted(base.rglob("*")):
        if any(part in IGNORED or part.startswith(".") for part in p.parts):
            continue
        rel = p.relative_to(WORKSPACE_ROOT)
        lines.append(("📁 " if p.is_dir() else "📄 ") + str(rel))
    return "\n".join(lines) if lines else "(empty directory — call clone_repo if repository has not been cloned yet)"


def read_file(file_path: str, start_line: int = 1, end_line: int = 400, ctx=None) -> str:
    try:
        p = _safe(file_path, ctx=ctx)
    except ValueError as e:
        return f"ERROR: {e}"
    if not p.exists():
        return f"ERROR: file not found: {file_path!r}"
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception as e:
        return f"ERROR reading file: {e}"

    total = len(lines)
    s = max(1, start_line)
    e = min(total, end_line)
    body = "\n".join(f"{i:>5}| {lines[i - 1]}" for i in range(s, e + 1))
    note = f"\n[lines {s}–{e} of {total} total]"
    if e < total:
        note += f" — {total - e} more lines. Call again with start_line={e + 1}."
    return body + note


def edit_file(file_path: str, old_str: str, new_str: str, ctx=None) -> str:
    try:
        p = _safe(file_path, ctx=ctx)
    except ValueError as e:
        return f"ERROR: {e}"
    if not p.exists():
        return f"ERROR: file not found: {file_path!r}. Use write_file to create new files."
    try:
        text = p.read_text(encoding="utf-8")
    except Exception as e:
        return f"ERROR reading file: {e}"

    n = text.count(old_str)
    if n == 0:
        return (
            "ERROR: old_str not found in file. "
            "Re-read the file with read_file to get the exact text — whitespace and indentation must match exactly."
        )
    if n > 1:
        return (
            f"ERROR: old_str matches {n} locations. "
            "Include more surrounding context (additional lines above/below) to make it unique."
        )
    try:
        p.write_text(text.replace(old_str, new_str, 1), encoding="utf-8")
    except Exception as e:
        return f"ERROR writing file: {e}"
    return f"OK: edited {file_path!r}"


def write_file(file_path: str, content: str, ctx=None) -> str:
    try:
        p = _safe(file_path, ctx=ctx, for_write=True)
    except ValueError as e:
        return f"ERROR: {e}"
    if p.exists():
        return (
            f"ERROR: file already exists: {file_path!r}. "
            "Use edit_file to modify it, or choose a different path."
        )
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
    except Exception as e:
        return f"ERROR writing file: {e}"
    return f"OK: created {file_path!r} ({len(content)} chars)"
