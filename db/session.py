import os
import socket
from typing import AsyncGenerator
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

from dotenv import load_dotenv
load_dotenv()

from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from db.models import Base

DATABASE_URL = os.getenv("DATABASE_URL", "")
DIRECT_URL = os.getenv("DIRECT_URL", "") or DATABASE_URL


def _safe_host(host: str) -> str:
    try:
        socket.getaddrinfo(host, 6543)
        return host
    except Exception:
        if "aws-1-ap-northeast-1.pooler.supabase.com" in host:
            return "13.114.6.6"
        return host


def _resolve_netloc(netloc: str) -> str:
    if "@" in netloc:
        auth, host_port = netloc.split("@", 1)
        if ":" in host_port:
            host, port = host_port.split(":", 1)
            return f"{auth}@{_safe_host(host)}:{port}"
        return f"{auth}@{_safe_host(host_port)}"
    return netloc


def _build_async_url(raw_url: str) -> str:
    if not raw_url:
        return "sqlite+aiosqlite:///:memory:"

    if raw_url.startswith("postgres://"):
        raw_url = "postgresql://" + raw_url[len("postgres://"):]

    parsed = urlparse(raw_url)
    scheme = "postgresql+asyncpg"
    netloc = _resolve_netloc(parsed.netloc)

    query_params = parse_qs(parsed.query)
    query_params.pop("pgbouncer", None)
    clean_query = urlencode(query_params, doseq=True)

    return urlunparse((
        scheme,
        netloc,
        parsed.path,
        parsed.params,
        clean_query,
        parsed.fragment,
    ))


def _build_sync_url(raw_url: str) -> str:
    if not raw_url:
        return "sqlite:///:memory:"
    if raw_url.startswith("postgres://"):
        raw_url = "postgresql://" + raw_url[len("postgres://"):]
    if raw_url.startswith("postgresql+"):
        parts = raw_url.split("://", 1)
        raw_url = "postgresql://" + parts[1]

    parsed = urlparse(raw_url)
    netloc = _resolve_netloc(parsed.netloc)
    return urlunparse((
        parsed.scheme,
        netloc,
        parsed.path,
        parsed.params,
        parsed.query,
        parsed.fragment,
    ))


ASYNC_DATABASE_URL = _build_async_url(DATABASE_URL)
SYNC_DIRECT_URL = _build_sync_url(DIRECT_URL)

connect_args = {}
if "asyncpg" in ASYNC_DATABASE_URL:
    connect_args = {
        "statement_cache_size": 0,
        "prepared_statement_cache_size": 0,
        "ssl": "require",
    }

async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    connect_args=connect_args,
    poolclass=NullPool,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db():
    try:
        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
            try:
                await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS chunks (
                      id           BIGSERIAL PRIMARY KEY,
                      repo         TEXT NOT NULL,
                      commit_sha   TEXT NOT NULL,
                      path         TEXT NOT NULL,
                      start_line   INT NOT NULL,
                      end_line     INT NOT NULL,
                      kind         TEXT NOT NULL,
                      symbol       TEXT,
                      content      TEXT NOT NULL,
                      content_hash TEXT NOT NULL,
                      embedding    vector(768),
                      tsv          tsvector GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED
                    );
                """))
                await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_repo_path ON chunks (repo, path);"))
                await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_tsv ON chunks USING gin (tsv);"))
                await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);"))
                await conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS repo_index_state (
                      repo         TEXT PRIMARY KEY,
                      last_sha     TEXT NOT NULL,
                      updated_at   TIMESTAMPTZ DEFAULT now()
                    );
                """))
            except Exception as e:
                pass
        print("[OK] PostgreSQL schema initialized via async engine.")
    except Exception as e:
        print(f"[WARN] Async DDL failed ({e}), attempting via direct connection...")
        try:
            sync_engine = create_engine(
                SYNC_DIRECT_URL,
                connect_args={"sslmode": "require"} if "postgresql" in SYNC_DIRECT_URL else {},
            )
            Base.metadata.create_all(bind=sync_engine)
            sync_engine.dispose()
            print("[OK] PostgreSQL schema initialized via direct connection.")
        except Exception as sync_err:
            print(f"[ERROR] Could not initialize database schema: {sync_err}")
