"""WebSocket routes for the headset and audience."""

import asyncio
from base64 import b64decode
from binascii import Error as Base64Error
from collections import deque
from time import monotonic

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from zen_glasses.api.fake import fake_detections
from zen_glasses.api.messages import HEADSET_MESSAGE, Frame, FramePreview, LiveError
from zen_glasses.config import BrainSettings

# Pictures sent exactly 4 times a second arrive a little early or late. Do not drop them for that.
JITTER_SECONDS = 0.05


def _frame_error(jpeg_b64: str, max_bytes: int) -> LiveError | None:
    too_large = LiveError(code="FILE_TOO_LARGE", message="The picture exceeds the frame size limit.")
    # Check the encoded length first to avoid decoding an arbitrarily large string.
    if len(jpeg_b64) > 4 * ((max_bytes + 2) // 3):
        return too_large
    try:
        picture = b64decode(jpeg_b64, validate=True)
    except (Base64Error, ValueError):
        return LiveError(code="UNSUPPORTED_MEDIA", message="Send a JPEG picture encoded as base64.")
    if len(picture) > max_bytes:
        return too_large
    if not picture.startswith(b"\xff\xd8\xff"):
        return LiveError(code="UNSUPPORTED_MEDIA", message="Send a JPEG picture.")
    return None


def create_live_router(settings: BrainSettings) -> APIRouter:
    router = APIRouter()
    headsets = 0
    audience: dict[WebSocket, asyncio.Queue] = {}

    @router.websocket("/ws/audience")
    async def audience_socket(websocket: WebSocket) -> None:
        if len(audience) >= settings.max_audience:
            raise HTTPException(429, "The audience connections are full.")
        latest = audience[websocket] = asyncio.Queue(maxsize=1)  # Reserve a place before accepting.
        try:
            await websocket.accept()
            sender = asyncio.create_task(_send_latest(websocket, latest))
            try:
                while (await websocket.receive())["type"] != "websocket.disconnect":
                    pass
            finally:
                sender.cancel()
                await asyncio.gather(sender, return_exceptions=True)
        finally:
            audience.pop(websocket, None)

    @router.websocket("/ws/glasses")
    async def headset_socket(websocket: WebSocket) -> None:
        nonlocal headsets
        if headsets >= settings.max_headsets:
            raise HTTPException(429, "A headset is already connected.")
        headsets += 1
        try:
            await websocket.accept()
            await _receive_frames(websocket, audience, settings)
        except WebSocketDisconnect:
            pass
        finally:
            headsets -= 1

    return router


async def _send_latest(websocket: WebSocket, latest: asyncio.Queue) -> None:
    """Send to one audience page at its own speed, so a slow page never delays the headset."""
    try:
        while True:
            for message in await latest.get():
                await websocket.send_json(message)
    except WebSocketDisconnect:
        pass


async def _receive_frames(
    websocket: WebSocket, audience: dict[WebSocket, asyncio.Queue], settings: BrainSettings
) -> None:
    accepted_at: deque[float] = deque(maxlen=settings.max_frames_per_second)
    while True:
        incoming = await websocket.receive()
        if incoming["type"] == "websocket.disconnect":
            return
        arrived_at = monotonic()
        try:
            message = HEADSET_MESSAGE.validate_json(incoming.get("text") or "")
        except ValidationError:
            error = LiveError(code="VALIDATION_ERROR", message="Send a valid hello, frame or tap.")
            await websocket.send_json(error.model_dump())
            continue

        # The skeleton accepts hello and tap. Later tasks will act on them.
        if not isinstance(message, Frame):
            continue
        if len(accepted_at) == accepted_at.maxlen and arrived_at - accepted_at[0] < 1 - JITTER_SECONDS:
            error = LiveError(code="VALIDATION_ERROR", message="Frames are arriving too fast.")
        else:
            error = _frame_error(message.jpeg_b64, settings.max_frame_bytes)
        if error is not None:
            await websocket.send_json(error.model_dump())
            continue

        accepted_at.append(arrived_at)
        detections = fake_detections(message.frame_id).model_dump(mode="json")
        await websocket.send_json(detections)
        preview = FramePreview(frame_id=message.frame_id, jpeg_b64=message.jpeg_b64).model_dump()
        for latest in audience.values():
            if latest.full():
                latest.get_nowait()  # This page is behind: skip to the newest picture.
            latest.put_nowait((detections, preview))
