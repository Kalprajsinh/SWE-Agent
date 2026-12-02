import asyncio
import concurrent.futures
from typing import List, Dict, Any, Optional
from sqlalchemy import text
from db.session import AsyncSessionLocal
from agent.retrieval.parser import CodeChunk


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()
    return asyncio.run(coro)


async def async_get_last_indexed_sha(repo: str) -> Optional[str]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("SELECT last_sha FROM repo_index_state WHERE repo = :repo;"),
            {"repo": repo},
        )
        row = result.fetchone()
        return row[0] if row else None


def get_last_indexed_sha(repo: str) -> Optional[str]:
    return _run_async(async_get_last_indexed_sha(repo))


async def async_set_last_indexed_sha(repo: str, commit_sha: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("""
                INSERT INTO repo_index_state (repo, last_sha, updated_at)
                VALUES (:repo, :sha, now())
                ON CONFLICT (repo) DO UPDATE SET last_sha = EXCLUDED.last_sha, updated_at = now();
            """),
            {"repo": repo, "sha": commit_sha},
        )
        await session.commit()


def set_last_indexed_sha(repo: str, commit_sha: str) -> None:
    _run_async(async_set_last_indexed_sha(repo, commit_sha))


async def async_delete_chunks_for_paths(repo: str, paths: List[str]) -> int:
    if not paths:
        return 0
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("DELETE FROM chunks WHERE repo = :repo AND path = ANY(:paths);"),
            {"repo": repo, "paths": paths},
        )
        await session.commit()
        return result.rowcount or 0


def delete_chunks_for_paths(repo: str, paths: List[str]) -> int:
    return _run_async(async_delete_chunks_for_paths(repo, paths))


async def async_delete_all_chunks(repo: str) -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("DELETE FROM chunks WHERE repo = :repo;"),
            {"repo": repo},
        )
        await session.execute(
            text("DELETE FROM repo_index_state WHERE repo = :repo;"),
            {"repo": repo},
        )
        await session.commit()
        return result.rowcount or 0


def delete_all_chunks(repo: str) -> int:
    return _run_async(async_delete_all_chunks(repo))


async def async_get_chunk_count(repo: str) -> int:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("SELECT count(*) FROM chunks WHERE repo = :repo;"),
            {"repo": repo},
        )
        return int(result.scalar() or 0)


def get_chunk_count(repo: str) -> int:
    return _run_async(async_get_chunk_count(repo))


async def async_insert_chunks(
    repo: str,
    commit_sha: str,
    chunks: List[CodeChunk],
    embeddings: List[List[float]],
) -> int:
    if not chunks:
        return 0

    batch_size = 50
    inserted = 0

    async with AsyncSessionLocal() as session:
        for i in range(0, len(chunks), batch_size):
            chunk_batch = chunks[i : i + batch_size]
            emb_batch = embeddings[i : i + batch_size]

            for chunk, emb in zip(chunk_batch, emb_batch):
                emb_str = f"[{','.join(str(round(x, 6)) for x in emb)}]"
                await session.execute(
                    text("""
                        INSERT INTO chunks (
                            repo, commit_sha, path, start_line, end_line,
                            kind, symbol, content, content_hash, embedding
                        ) VALUES (
                            :repo, :commit_sha, :path, :start_line, :end_line,
                            :kind, :symbol, :content, :content_hash, CAST(:embedding AS vector)
                        );
                    """),
                    {
                        "repo": repo,
                        "commit_sha": commit_sha,
                        "path": chunk.path,
                        "start_line": chunk.start_line,
                        "end_line": chunk.end_line,
                        "kind": chunk.kind,
                        "symbol": chunk.symbol or "",
                        "content": chunk.content,
                        "content_hash": chunk.content_hash,
                        "embedding": emb_str,
                    },
                )
                inserted += 1

        await session.commit()

    return inserted


def insert_chunks(
    repo: str,
    commit_sha: str,
    chunks: List[CodeChunk],
    embeddings: List[List[float]],
) -> int:
    return _run_async(async_insert_chunks(repo, commit_sha, chunks, embeddings))


async def async_search_vectors(
    repo: str,
    query_vec: List[float],
    limit: int = 15,
) -> List[Dict[str, Any]]:
    emb_str = f"[{','.join(str(round(x, 6)) for x in query_vec)}]"
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("""
                SELECT id, path, start_line, end_line, kind, symbol, content,
                       (embedding <=> CAST(:query_vec AS vector)) AS distance
                FROM chunks
                WHERE repo = :repo AND embedding IS NOT NULL
                ORDER BY embedding <=> CAST(:query_vec AS vector) ASC
                LIMIT :limit;
            """),
            {"repo": repo, "query_vec": emb_str, "limit": limit},
        )
        rows = result.fetchall()
        return [
            {
                "id": r[0],
                "path": r[1],
                "start_line": r[2],
                "end_line": r[3],
                "kind": r[4],
                "symbol": r[5],
                "content": r[6],
                "score": 1.0 - float(r[7]),
            }
            for r in rows
        ]


def search_vectors(repo: str, query_vec: List[float], limit: int = 15) -> List[Dict[str, Any]]:
    return _run_async(async_search_vectors(repo, query_vec, limit))


async def async_search_keywords(
    repo: str,
    query: str,
    limit: int = 15,
) -> List[Dict[str, Any]]:
    clean_q = query.strip()
    if not clean_q:
        return []

    substr_pattern = f"%{clean_q}%"
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            text("""
                SELECT id, path, start_line, end_line, kind, symbol, content,
                       ts_rank_cd(tsv, plainto_tsquery('simple', :query)) AS rank
                FROM chunks
                WHERE repo = :repo AND (
                    tsv @@ plainto_tsquery('simple', :query)
                    OR content ILIKE :substr
                    OR symbol ILIKE :substr
                    OR path ILIKE :substr
                )
                ORDER BY rank DESC, id ASC
                LIMIT :limit;
            """),
            {"repo": repo, "query": clean_q, "substr": substr_pattern, "limit": limit},
        )
        rows = result.fetchall()
        return [
            {
                "id": r[0],
                "path": r[1],
                "start_line": r[2],
                "end_line": r[3],
                "kind": r[4],
                "symbol": r[5],
                "content": r[6],
                "score": float(r[7]) if r[7] is not None else 0.5,
            }
            for r in rows
        ]


def search_keywords(repo: str, query: str, limit: int = 15) -> List[Dict[str, Any]]:
    return _run_async(async_search_keywords(repo, query, limit))
