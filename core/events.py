import time
import uuid
import logging
from typing import Optional, List, Dict, Any
from sqlalchemy import select, func
from sqlalchemy.dialects.postgresql import insert

from db.session import AsyncSessionLocal
from db.models import RunEvent, Run
from infrastructure.redis import publish_run_event

logger = logging.getLogger(__name__)

_seq_counters: Dict[str, int] = {}


async def _get_next_seq(run_id: str, session) -> int:
    if run_id in _seq_counters:
        _seq_counters[run_id] += 1
        return _seq_counters[run_id]

    try:
        stmt = select(func.coalesce(func.max(RunEvent.seq), 0)).where(
            RunEvent.run_id == uuid.UUID(run_id) if isinstance(run_id, str) else run_id
        )
        res = await session.execute(stmt)
        max_seq = res.scalar() or 0
        next_seq = max_seq + 1
        _seq_counters[run_id] = next_seq
        return next_seq
    except Exception:
        _seq_counters[run_id] = _seq_counters.get(run_id, 0) + 1
        return _seq_counters[run_id]


async def emit_event(
    run_id: str,
    event_type: str,
    payload: Any,
    seq: Optional[int] = None,
) -> Dict[str, Any]:
    event_payload = payload if isinstance(payload, dict) else {"data": payload}

    try:
        async with AsyncSessionLocal() as session:
            run_uuid = uuid.UUID(run_id) if isinstance(run_id, str) else run_id

            run_obj = await session.get(Run, run_uuid)
            if not run_obj:
                run_obj = Run(
                    id=run_uuid,
                    repo="",
                    task="ad-hoc",
                    status="running",
                )
                session.add(run_obj)
                await session.flush()

            effective_seq = seq if seq is not None else await _get_next_seq(run_id, session)

            ev = RunEvent(
                run_id=run_uuid,
                seq=effective_seq,
                type=event_type,
                payload=event_payload,
            )
            session.add(ev)
            await session.commit()
    except Exception as e:
        logger.warning(f"[Events] Failed to persist event to PostgreSQL: {e}")
        effective_seq = seq if seq is not None else _seq_counters.get(run_id, 1)

    event_data = {
        "run_id": str(run_id),
        "seq": effective_seq,
        "type": event_type,
        "payload": event_payload,
        "created_at": time.time(),
    }
    await publish_run_event(str(run_id), event_data)
    return event_data


async def get_historical_events(run_id: str) -> List[Dict[str, Any]]:
    try:
        async with AsyncSessionLocal() as session:
            stmt = (
                select(RunEvent)
                .where(RunEvent.run_id == (uuid.UUID(run_id) if isinstance(run_id, str) else run_id))
                .order_by(RunEvent.seq.asc())
            )
            res = await session.execute(stmt)
            events = res.scalars().all()
            return [e.to_dict() for e in events]
    except Exception as e:
        logger.warning(f"[Events] Error retrieving historical events: {e}")
        return []
