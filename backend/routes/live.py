import asyncio
from contextlib import suppress

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from config import WS_LIVE_INTERVAL_SECONDS
from errors import DataUnavailable
from services.airport import radar

router = APIRouter()
LIVE_PATH = "/ws/live"


async def wait_for_disconnect(websocket: WebSocket) -> None:
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass


@router.websocket(LIVE_PATH)
async def live(websocket: WebSocket) -> None:
    await websocket.accept()
    disconnect = asyncio.create_task(wait_for_disconnect(websocket))
    previous = None
    try:
        while not disconnect.done():
            snapshot = await run_in_threadpool(radar)
            if disconnect.done():
                break
            if snapshot != previous:
                await websocket.send_json(snapshot.model_dump(mode="json"))
                previous = snapshot
            await asyncio.wait({disconnect}, timeout=WS_LIVE_INTERVAL_SECONDS)
    except WebSocketDisconnect:
        pass
    except (DataUnavailable, ValidationError):
        if not disconnect.done():
            with suppress(WebSocketDisconnect):
                await websocket.close(code=1013)
    finally:
        disconnect.cancel()
        with suppress(asyncio.CancelledError):
            await disconnect
