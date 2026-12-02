import os
from agent.retrieval.repository_map import get_repository_map_formatted
from agent.retrieval.symbols import get_symbol_text
from agent.tools.filesystem import WORKSPACE_ROOT

IGNORED_DIRS = {".git", "node_modules", "__pycache__", ".chroma_db", "dist", "build", ".venv"}


def _get_repo_dir(repo: str) -> str:
    safe_repo = repo.replace("/", "_")
    return os.path.join(WORKSPACE_ROOT, safe_repo)


def get_repository_map(repo: str) -> str:
    repo_dir = _get_repo_dir(repo)
    if not os.path.exists(repo_dir):
        return f"Repository directory not found: {repo_dir}. Did you run clone_repo first?"
    return get_repository_map_formatted(repo_dir)


def get_symbol(repo: str, file_path: str, symbol: str) -> str:
    repo_dir = _get_repo_dir(repo)
    safe_repo = repo.replace("/", "_")
    if file_path.startswith(f"{safe_repo}/"):
        file_path = file_path[len(safe_repo) + 1:]
    return get_symbol_text(repo_dir, file_path, symbol)


def find_references(repo: str, symbol_name: str) -> str:
    repo_dir = _get_repo_dir(repo)
    if not os.path.exists(repo_dir):
        return "Repository directory not found."

    results = []
    for root, dirs, files in os.walk(repo_dir):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]

        for file in files:
            if not file.endswith((".py", ".js", ".ts", ".jsx", ".tsx", ".md")):
                continue
            filepath = os.path.join(root, file)
            rel_path = os.path.relpath(filepath, repo_dir).replace("\\", "/")
            try:
                with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f, 1):
                        if symbol_name in line:
                            results.append(f"{rel_path}:{i}: {line.rstrip()}")
            except Exception:
                pass

    if not results:
        return f"No references found for '{symbol_name}'."
    if len(results) > 50:
        return "\n".join(results[:50]) + f"\n... (and {len(results) - 50} more occurrences)"
    return "\n".join(results)


from agent.retrieval.indexer import index_repository
from agent.retrieval.retriever import search_repository


def index_codebase(repo: str, force: bool = False) -> str:
    repo_dir = _get_repo_dir(repo)
    if not os.path.exists(repo_dir):
        return "Repository directory not found."
    return index_repository(repo, repo_dir, force=force)


def search_codebase(repo: str, query: str) -> str:
    repo_dir = _get_repo_dir(repo)
    if not os.path.exists(repo_dir):
        return "Repository directory not found."
    return search_repository(repo, query)
