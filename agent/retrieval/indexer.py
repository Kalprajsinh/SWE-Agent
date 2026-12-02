import os
import subprocess
import hashlib
from typing import List, Optional
from agent.retrieval.parser import chunk_file, find_all_indexable_files, CodeChunk
from agent.retrieval.embeddings import get_embeddings_batch
from agent.retrieval.vector_store import (
    get_last_indexed_sha,
    set_last_indexed_sha,
    delete_chunks_for_paths,
    delete_all_chunks,
    get_chunk_count,
    insert_chunks,
)


def get_head_sha(repo_dir: str) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass

    hasher = hashlib.sha256()
    for root, dirs, files in os.walk(repo_dir):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(root, f)
            try:
                mtime = os.path.getmtime(p)
                hasher.update(f"{f}:{mtime}".encode())
            except Exception:
                pass
    return hasher.hexdigest()[:40] or "initial_sha"


def get_changed_files_between_commits(repo_dir: str, base_sha: str, head_sha: str) -> List[str]:
    try:
        res = subprocess.run(
            ["git", "diff", "--name-only", base_sha, head_sha],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            timeout=30,
        )
        if res.returncode == 0:
            lines = [l.strip().replace("\\", "/") for l in res.stdout.splitlines() if l.strip()]
            return lines
    except Exception:
        pass
    return []


def index_repository(repo_name: str, repo_dir: str, force: bool = False) -> str:
    if not os.path.exists(repo_dir):
        return f"Repository directory not found: {repo_dir}"

    head_sha = get_head_sha(repo_dir)
    last_sha = get_last_indexed_sha(repo_name)

    if last_sha == head_sha and not force:
        count = get_chunk_count(repo_name)
        return (
            f"Repository '{repo_name}' is already up-to-date at commit {head_sha[:7]} "
            f"({count} chunks). Pass force=True to re-index."
        )

    if last_sha and not force and last_sha != head_sha:
        changed_files = get_changed_files_between_commits(repo_dir, last_sha, head_sha)
        if changed_files:
            deleted_count = delete_chunks_for_paths(repo_name, changed_files)

            rechunked: List[CodeChunk] = []
            for rel in changed_files:
                full_path = os.path.join(repo_dir, rel)
                if os.path.isfile(full_path):
                    rechunked.extend(chunk_file(full_path, rel))

            if rechunked:
                embeddings = get_embeddings_batch([c.content for c in rechunked])
                insert_chunks(repo_name, head_sha, rechunked, embeddings)

            set_last_indexed_sha(repo_name, head_sha)
            total = get_chunk_count(repo_name)
            return (
                f"Incrementally updated index for '{repo_name}': "
                f"re-indexed {len(changed_files)} changed files ({len(rechunked)} chunks added/updated, "
                f"{deleted_count} stale chunks pruned). Total chunks: {total} at commit {head_sha[:7]}."
            )

    delete_all_chunks(repo_name)
    all_files = find_all_indexable_files(repo_dir)

    if not all_files:
        return f"No indexable files found in '{repo_name}'."

    all_chunks: List[CodeChunk] = []
    for rel in all_files:
        full_p = os.path.join(repo_dir, rel)
        all_chunks.extend(chunk_file(full_p, rel))

    if not all_chunks:
        return f"No chunks extracted from '{repo_name}'."

    embeddings = get_embeddings_batch([c.content for c in all_chunks])
    insert_chunks(repo_name, head_sha, all_chunks, embeddings)
    set_last_indexed_sha(repo_name, head_sha)

    action = "Re-indexed" if force else "Successfully indexed"
    return f"{action} {len(all_chunks)} chunks across {len(all_files)} files for repository '{repo_name}' at commit {head_sha[:7]}."
