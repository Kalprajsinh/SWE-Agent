import os
import json
import time
import logging
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# ─── Client bootstrap ─────────────────────────────────────────────────────────
# We try to connect to Redis.  If it is not reachable (e.g. running locally
# without a Redis container) every function falls back to an in-process dict so
# the application still works during development.

_redis_client = None
_fallback: dict = {}   # used only when Redis is unavailable
_connection_checked = False


def _get_client():
    global _redis_client, _connection_checked
    if _connection_checked:
        return _redis_client   # already resolved (may be None for fallback mode)

    redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    try:
        import redis as _redis
        client = _redis.Redis.from_url(redis_url, decode_responses=True,
                                       socket_connect_timeout=2,
                                       socket_timeout=2)
        client.ping()
        _redis_client = client
        logger.info(f"[Redis] Connected to {redis_url}")
    except Exception as exc:
        logger.warning(f"[Redis] Cannot connect ({exc}). Using in-memory fallback.")
        _redis_client = None

    _connection_checked = True
    return _redis_client


# ─── Low-level helpers (Redis or fallback) ────────────────────────────────────

def _fb_lrange(key: str, start: int, end: int) -> list:
    items = _fallback.get(key, [])
    return items[start: None if end == -1 else end + 1]


def _fb_rpush(key: str, *values):
    _fallback.setdefault(key, []).extend(values)


def _fb_delete(key: str):
    _fallback.pop(key, None)


def _fb_set(key: str, value: str):
    _fallback[key] = value


def _fb_get(key: str):
    return _fallback.get(key)


def _fb_zadd(key: str, mapping: dict):
    zset = _fallback.setdefault(key, {})
    zset.update(mapping)


def _fb_zrevrange(key: str, start: int, end: int) -> list:
    zset = _fallback.get(key, {})
    sorted_items = sorted(zset.items(), key=lambda x: x[1], reverse=True)
    sliced = sorted_items[start: None if end == -1 else end + 1]
    return [item[0] for item in sliced]


def _fb_zrem(key: str, *members):
    zset = _fallback.get(key, {})
    for m in members:
        zset.pop(m, None)


# ─── Chat History ──────────────────────────────────────────────────────────────

def get_chat_history(session_id: str) -> list:
    if not session_id:
        return []

    key = f"chat:{session_id}:messages"
    client = _get_client()

    raw = client.lrange(key, 0, -1) if client else _fb_lrange(key, 0, -1)
    messages = []
    for item in raw:
        try:
            messages.append(json.loads(item))
        except json.JSONDecodeError:
            continue
    return messages


def save_chat_history(session_id: str, messages: list):
    if not session_id or not messages:
        return

    key = f"chat:{session_id}:messages"
    client = _get_client()

    serialised = [json.dumps(m) for m in messages]
    if client:
        pipe = client.pipeline()
        pipe.delete(key)
        for s in serialised:
            pipe.rpush(key, s)
        pipe.expire(key, 86400 * 7)   # 7 days
        pipe.execute()
    else:
        _fb_delete(key)
        _fb_rpush(key, *serialised)


# ─── User Sessions (list of all chats per user) ────────────────────────────────

def create_user_session(user_login: str, session_id: str, title: str):
    """Register a new chat session under a user's account."""
    if not user_login or not session_id:
        return

    # Store session metadata
    meta_key = f"chat:{session_id}:meta"
    meta = {"session_id": session_id, "title": title, "created_at": time.time()}
    client = _get_client()

    if client:
        client.set(meta_key, json.dumps(meta), ex=86400 * 7)
        # Sorted set keyed by timestamp so we can retrieve newest first
        client.zadd(f"user:{user_login}:sessions", {session_id: time.time()})
        client.expire(f"user:{user_login}:sessions", 86400 * 7)
    else:
        _fb_set(meta_key, json.dumps(meta))
        _fb_zadd(f"user:{user_login}:sessions", {session_id: time.time()})


def get_user_sessions(user_login: str) -> list:
    """Return all chat sessions for a user, newest first."""
    if not user_login:
        return []

    sessions_key = f"user:{user_login}:sessions"
    client = _get_client()

    session_ids = (
        client.zrevrange(sessions_key, 0, -1)
        if client
        else _fb_zrevrange(sessions_key, 0, -1)
    )

    sessions = []
    for sid in session_ids:
        meta_key = f"chat:{sid}:meta"
        raw = client.get(meta_key) if client else _fb_get(meta_key)
        if raw:
            try:
                sessions.append(json.loads(raw))
            except json.JSONDecodeError:
                continue
    return sessions


def delete_user_session(user_login: str, session_id: str):
    """Delete a chat session and its history."""
    client = _get_client()

    history_key = f"chat:{session_id}:messages"
    meta_key = f"chat:{session_id}:meta"
    sessions_key = f"user:{user_login}:sessions"

    if client:
        client.delete(history_key)
        client.delete(meta_key)
        client.zrem(sessions_key, session_id)
    else:
        _fb_delete(history_key)
        _fb_delete(meta_key)
        _fb_zrem(sessions_key, session_id)


# ─── Run Status & Events ───────────────────────────────────────────────────────

def set_run_status(run_id: str, status: str):
    key = f"run:{run_id}:status"
    client = _get_client()
    if client:
        client.set(key, status, ex=86400)
    else:
        _fb_set(key, status)


def get_run_status(run_id: str) -> str:
    key = f"run:{run_id}:status"
    client = _get_client()
    return (client.get(key) if client else _fb_get(key)) or "UNKNOWN"


def add_run_event(run_id: str, event_name: str, details: dict = None):
    key = f"run:{run_id}:events"
    event = json.dumps({"event": event_name, "details": details or {}})
    client = _get_client()
    if client:
        client.rpush(key, event)
        client.expire(key, 86400)
    else:
        _fb_rpush(key, event)


def get_run_events(run_id: str) -> list:
    key = f"run:{run_id}:events"
    client = _get_client()
    raw = client.lrange(key, 0, -1) if client else _fb_lrange(key, 0, -1)
    events = []
    for item in raw:
        try:
            events.append(json.loads(item))
        except json.JSONDecodeError:
            continue
    return events
