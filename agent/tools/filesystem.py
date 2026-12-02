from pathlib import Path

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"
WORKSPACE_ROOT.mkdir(exist_ok=True)

IGNORED = {
    ".git", "node_modules", "__pycache__", ".chroma_db", "dist", "build",
    ".venv", ".env", "runs", "swe_agent.db", ".pytest_cache"
}


def _safe(path: str) -> Path:
    root = WORKSPACE_ROOT.resolve()
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError(f"Path escape blocked: {path!r}")

    if not resolved.exists() and path:
        clean_path = path.lstrip("/\\")
        for folder in root.iterdir():
            if folder.is_dir() and folder.name not in IGNORED:
                candidate = (folder / clean_path).resolve()
                if candidate.exists() and candidate.is_relative_to(root):
                    return candidate

    return resolved


def list_files(directory: str = "") -> str:
    base = _safe(directory) if directory else WORKSPACE_ROOT
    if not base.exists():
        return f"ERROR: directory does not exist: {directory!r}"
    lines = []
    for p in sorted(base.rglob("*")):
        if any(part in IGNORED or part.startswith(".") for part in p.parts):
            continue
        rel = p.relative_to(WORKSPACE_ROOT)
        lines.append(("📁 " if p.is_dir() else "📄 ") + str(rel))
    return "\n".join(lines) if lines else "(empty directory)"


def read_file(file_path: str, start_line: int = 1, end_line: int = 400) -> str:
    try:
        p = _safe(file_path)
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


def edit_file(file_path: str, old_str: str, new_str: str) -> str:
    try:
        p = _safe(file_path)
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


def write_file(file_path: str, content: str) -> str:
    try:
        p = _safe(file_path)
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
