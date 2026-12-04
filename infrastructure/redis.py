import os
import json
import time
import asyncio
import logging
from typing import AsyncGenerator, Optional, Dict, Set
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

_redis_client = None
_async_redis_client = None
_fallback: dict = {}
_connection_checked = False
_async_connection_checked = False

_in_memory_subscribers: Dict[str, Set[asyncio.Queue]] = {}


def _is_in_docker() -> bool:
    return os.path.exists("/.dockerenv") or os.environ.get("RUNNING_IN_DOCKER") == "true"


def _resolve_redis_url(url: str) -> str:
    if _is_in_docker() and ("localhost:6379" in url or "127.0.0.1:6379" in url):
        return url.replace("localhost:6379", "host.docker.internal:6379").replace("127.0.0.1:6379", "host.docker.internal:6379")
    return url


def _get_client():
    global _redis_client, _connection_checked
    if _connection_checked:
        return _redis_client

    raw_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    redis_url = _resolve_redis_url(raw_url)
    try:
        import redis as _redis
        client = _redis.Redis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        client.ping()
        _redis_client = client
        logger.info(f"[Redis] Connected to {redis_url}")
    except Exception as exc:
        logger.warning(f"[Redis] Cannot connect ({exc}). Using in-memory fallback.")
        _redis_client = None

    _connection_checked = True
    return _redis_client


async def _get_async_client():
    global _async_redis_client, _async_connection_checked
    if _async_connection_checked:
        return _async_redis_client

    raw_url = os.getenv("REDIS_URL", "redis://localhost:6379")
    redis_url = _resolve_redis_url(raw_url)
    try:
        import redis.asyncio as aioredis
        client = aioredis.from_url(
            redis_url,
            decode_responses=True,
            socket_connect_timeout=5,
            health_check_interval=30,
        )
        await client.ping()
        _async_redis_client = client
        logger.info(f"[Redis Async] Connected to {redis_url}")
    except Exception as exc:
        logger.warning(f"[Redis Async] Cannot connect ({exc}). Using in-memory fallback.")
        _async_redis_client = None

    _async_connection_checked = True
    return _async_redis_client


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
        pipe.expire(key, 86400 * 7)
        pipe.execute()
    else:
        _fb_delete(key)
        _fb_rpush(key, *serialised)


def create_user_session(user_login: str, session_id: str, title: str):
    if not user_login or not session_id:
        return

    meta_key = f"chat:{session_id}:meta"
    meta = {"session_id": session_id, "title": title, "created_at": time.time()}
    client = _get_client()

    if client:
        client.set(meta_key, json.dumps(meta), ex=86400 * 7)
        client.zadd(f"user:{user_login}:sessions", {session_id: time.time()})
        client.expire(f"user:{user_login}:sessions", 86400 * 7)
    else:
        _fb_set(meta_key, json.dumps(meta))
        _fb_zadd(f"user:{user_login}:sessions", {session_id: time.time()})


def get_user_sessions(user_login: str) -> list:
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


async def publish_run_event(run_id: str, event_data: dict):
    channel = f"run:{run_id}"
    message = json.dumps(event_data)

    client = await _get_async_client()
    if client:
        try:
            await client.publish(channel, message)
            return
        except Exception as e:
            logger.warning(f"[Redis Pub/Sub] Publish failed: {e}. Falling back to memory.")

    queues = _in_memory_subscribers.get(run_id, set())
    for q in list(queues):
        try:
            q.put_nowait(event_data)
        except Exception:
            pass


async def subscribe_run_events(run_id: str) -> AsyncGenerator[dict, None]:
    channel = f"run:{run_id}"
    client = await _get_async_client()

    if client:
        pubsub = client.pubsub()
        await pubsub.subscribe(channel)
        try:
            while True:
                try:
                    raw = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.debug(f"[Redis Pub/Sub] Read notice: {e}")
                    await asyncio.sleep(0.5)
                    continue

                if raw and raw.get("type") == "message":
                    try:
                        data = json.loads(raw["data"])
                        yield data
                        if data.get("type") in ("done", "error", "cancelled"):
                            break
                    except Exception:
                        continue
                else:
                    yield {"type": "ping", "run_id": run_id}
                    await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            pass
        finally:
            try:
                await pubsub.unsubscribe(channel)
                await pubsub.close()
            except Exception:
                pass
    else:
        q = asyncio.Queue()
        _in_memory_subscribers.setdefault(run_id, set()).add(q)
        try:
            while True:
                try:
                    data = await asyncio.wait_for(q.get(), timeout=1.0)
                    yield data
                    if data.get("type") in ("done", "error", "cancelled"):
                        break
                except asyncio.TimeoutError:
                    yield {"type": "ping", "run_id": run_id}
                except asyncio.CancelledError:
                    break
        except asyncio.CancelledError:
            pass
        finally:
            subs = _in_memory_subscribers.get(run_id)
            if subs and q in subs:
                subs.remove(q)
                if not subs:
                    _in_memory_subscribers.pop(run_id, None)


async def set_run_cancelled(run_id: str):
    key = f"cancel:{run_id}"
    client = await _get_async_client()
    if client:
        try:
            await client.set(key, "1", ex=86400)
            return
        except Exception:
            pass
    _fallback[key] = "1"


async def clear_run_cancelled(run_id: str):
    key = f"cancel:{run_id}"
    client = await _get_async_client()
    if client:
        try:
            await client.delete(key)
        except Exception:
            pass
    _fallback.pop(key, None)


async def is_run_cancelled(run_id: str) -> bool:
    key = f"cancel:{run_id}"
    client = await _get_async_client()
    if client:
        try:
            val = await client.get(key)
            return val == "1"
        except Exception:
            pass
    return _fallback.get(key) == "1"


_background_tasks: Dict[str, asyncio.Task] = {}


def register_background_task(run_id: str, task: asyncio.Task):
    _background_tasks[run_id] = task


def get_background_task(run_id: str) -> Optional[asyncio.Task]:
    return _background_tasks.get(run_id)


_in_memory_rate_limits: Dict[str, int] = {}
_in_memory_active_runs: Dict[str, int] = {}


async def check_user_rate_limit(
    user_identifier: str | int,
    max_daily: int = 10,
    max_concurrent: int = 2,
) -> tuple[bool, str]:
    from datetime import datetime, timezone
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    daily_key = f"rl:{user_identifier}:{today}"
    active_key = f"rl:{user_identifier}:active"

    client = await _get_async_client()
    if client:
        try:
            active_count = int(await client.get(active_key) or 0)
            if active_count >= max_concurrent:
                return (
                    False,
                    f"Rate limit exceeded: maximum {max_concurrent} concurrent runs allowed. Please wait for an active run to complete.",
                )

            daily_count = int(await client.get(daily_key) or 0)
            if daily_count >= max_daily:
                return (
                    False,
                    f"Daily quota exceeded: maximum {max_daily} runs per day reached.",
                )

            pipe = client.pipeline()
            pipe.incr(daily_key)
            pipe.expire(daily_key, 86400 * 2)
            pipe.incr(active_key)
            pipe.expire(active_key, 3600 * 4)
            await pipe.execute()
            return True, ""
        except Exception as e:
            logger.warning(f"[RateLimit] Redis check failed: {e}. Falling back to memory.")

    active_count = _in_memory_active_runs.get(str(user_identifier), 0)
    if active_count >= max_concurrent:
        return (
            False,
            f"Rate limit exceeded: maximum {max_concurrent} concurrent runs allowed. Please wait for an active run to complete.",
        )

    daily_count = _in_memory_rate_limits.get(daily_key, 0)
    if daily_count >= max_daily:
        return False, f"Daily quota exceeded: maximum {max_daily} runs per day reached."

    _in_memory_rate_limits[daily_key] = daily_count + 1
    _in_memory_active_runs[str(user_identifier)] = active_count + 1
    return True, ""


async def release_user_rate_limit(user_identifier: str | int):
    active_key = f"rl:{user_identifier}:active"
    client = await _get_async_client()
    if client:
        try:
            val = int(await client.get(active_key) or 0)
            if val > 0:
                await client.decr(active_key)
            return
        except Exception as e:
            logger.warning(f"[RateLimit] Failed to decr active count: {e}")

    curr = _in_memory_active_runs.get(str(user_identifier), 0)
    if curr > 0:
        _in_memory_active_runs[str(user_identifier)] = curr - 1
