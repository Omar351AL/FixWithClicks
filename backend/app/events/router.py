"""WebSocket stream of live session events.

Protocol (JSON text frames):

1. Client connects to ``/api/v1/ws/sessions/{session_id}``.
2. Client sends ``{"type": "auth", "token": "<access token>", "after": <last sequence>}``
   within 10 s. Tokens are not accepted in the URL so they do not end up in proxy logs.
3. Server replies ``{"type": "ready"}``, replays persisted events after ``after``, then
   pushes ``{"type": "event", "event": {...}}`` as they are committed.
4. Server sends ``{"type": "ping"}`` every 25 s of inactivity.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import uuid

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.api.services import AppServices
from app.authentication.dependencies import authenticate_token
from app.core.errors import AppError
from app.sessions.models import SessionEvent
from app.sessions.service import get_session_for
from app.sessions.timeline import serialize_event

router = APIRouter()

_AUTH_TIMEOUT = 10.0
_PING_INTERVAL = 25.0


@router.websocket("/ws/sessions/{session_id}")
async def session_events(websocket: WebSocket, session_id: uuid.UUID) -> None:
    services: AppServices = websocket.app.state.services
    await websocket.accept()
    try:
        raw = await asyncio.wait_for(websocket.receive_text(), timeout=_AUTH_TIMEOUT)
        message = json.loads(raw)
        if message.get("type") != "auth" or not isinstance(message.get("token"), str):
            raise ValueError("expected auth message")
        after = int(message.get("after") or 0)
        async with services.session_factory() as db:
            user = await authenticate_token(db, services, message["token"])
            await get_session_for(db, session_id, user)
            backlog = list(
                await db.scalars(
                    select(SessionEvent)
                    .where(SessionEvent.session_id == session_id, SessionEvent.sequence > after)
                    .order_by(SessionEvent.sequence)
                )
            )
    except (TimeoutError, ValueError, json.JSONDecodeError, AppError, WebSocketDisconnect):
        with contextlib.suppress(Exception):
            await websocket.close(code=4401, reason="authentication failed")
        return

    async with services.bus.subscribe(session_id) as queue:
        try:
            await websocket.send_json({"type": "ready"})
            last = after
            for event in backlog:
                await websocket.send_json({"type": "event", "event": serialize_event(event)})
                last = event.sequence
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=_PING_INTERVAL)
                except TimeoutError:
                    await websocket.send_json({"type": "ping"})
                    continue
                seq = item.get("event", {}).get("sequence", 0)
                if seq and seq <= last:
                    continue
                last = seq or last
                await websocket.send_json(item)
        except (WebSocketDisconnect, RuntimeError):
            return
