"""WebSocket routes for the headset and audience."""

import asyncio
import logging
from collections import deque
from datetime import datetime
from statistics import median
from time import monotonic

import numpy as np
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from zen_glasses.api.fake import fake_detections
from zen_glasses.api.live_memory import LiveMemory, LiveSession
from zen_glasses.api.messages import (
    HEADSET_MESSAGE,
    DetectionItem,
    Detections,
    Frame,
    FramePreview,
    Hello,
    LiveError,
    Metrics,
    ObjectModel,
)
from zen_glasses.api.pictures import PictureError, decode_frame, frame_bytes
from zen_glasses.config import BrainSettings
from zen_glasses.perception.pipeline import ModelNotReady, PerceptionPipeline

logger = logging.getLogger(__name__)

# Pictures sent exactly 4 times a second arrive a little early or late. Do not drop them for that.
JITTER_SECONDS = 0.05


class _FrameWorker:
    """Keep an in-flight job even when its headset has disconnected."""

    def __init__(self, pipeline: PerceptionPipeline | None):
        self.pipeline = pipeline
        self.job: asyncio.Task | None = None

    def busy(self) -> bool:
        return self.job is not None and not self.job.done()

    def process(
        self, message: Frame, max_bytes: int, arrived_at: float, reset_tracks: bool
    ) -> tuple[Detections, ObjectModel, float, np.ndarray]:
        if reset_tracks and self.pipeline is not None:
            self.pipeline.reset_tracks()
        frame = decode_frame(message.jpeg_b64, max_bytes)
        if self.pipeline is None:
            raise ModelNotReady
        result = self.pipeline.process(frame)
        finished_at = monotonic()
        detections = Detections(
            frame_id=message.frame_id,
            latency_ms=round((finished_at - arrived_at) * 1000),
            items=[
                DetectionItem(
                    track_id=item.track_id,
                    entity_id=item.entity_id,
                    label=item.label,
                    type="item",
                    confidence=item.confidence,
                    state="confirmed" if item.entity_id is not None else "unsure",
                    box=list(item.box),
                )
                for item in result.items
            ],
        )
        model = ObjectModel(name=result.model_name, trained_by=result.trained_by)
        return detections, model, finished_at, frame


class _Measurements:
    def __init__(self):
        self.model = None
        self.started_at = 0.0
        self.latencies = []

    def record(
        self, model: ObjectModel, latency_ms: int, arrived_at: float, finished_at: float
    ) -> Metrics | None:
        if model != self.model:
            self.model = model
            self.started_at = arrived_at
            self.latencies.clear()
        self.latencies.append(latency_ms)
        elapsed = finished_at - self.started_at
        if elapsed < 1:
            return None
        metrics = Metrics(
            fps=len(self.latencies) / elapsed,
            latency_ms_p50=round(median(self.latencies)),
            object_model=model,
        )
        self.started_at = finished_at
        self.latencies.clear()
        return metrics


def create_live_router(
    settings: BrainSettings, pipeline: PerceptionPipeline | None, memory: LiveMemory | None = None
) -> APIRouter:
    router = APIRouter()
    headsets = 0
    audience: dict[WebSocket, asyncio.Queue] = {}
    worker = _FrameWorker(pipeline)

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
            await _receive_frames(websocket, audience, settings, worker, memory)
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


def _publish(audience, message: Frame, detections: dict, metrics: Metrics | None = None) -> None:
    preview = FramePreview(frame_id=message.frame_id, jpeg_b64=message.jpeg_b64).model_dump()
    batch = (detections, preview)
    if metrics is not None:
        batch += (metrics.model_dump(),)
    for latest in audience.values():
        if latest.full():
            latest.get_nowait()  # This page is behind: skip to the newest picture.
        latest.put_nowait(batch)


async def _receive_frames(
    websocket: WebSocket,
    audience: dict[WebSocket, asyncio.Queue],
    settings: BrainSettings,
    worker: _FrameWorker,
    memory: LiveMemory | None,
) -> None:
    accepted_at: deque[float] = deque(maxlen=settings.max_frames_per_second)
    measurements = _Measurements()
    send_lock = asyncio.Lock()
    connected = True
    first_picture = True
    session = LiveSession(memory.store.clock()) if memory is not None else None

    async def send(message: dict) -> bool:
        async with send_lock:
            if not connected:
                return False
            try:
                await websocket.send_json(message)
            except (WebSocketDisconnect, RuntimeError):
                return False
            return True

    async def process(
        message: Frame, arrived_at: float, reset_tracks: bool, seen_at: datetime | None, device: str
    ) -> None:
        try:
            detections, model, finished_at, picture = await asyncio.to_thread(
                worker.process, message, settings.max_frame_bytes, arrived_at, reset_tracks
            )
        except PictureError as exc:
            await send(LiveError(code=exc.code, message=str(exc)).model_dump())
            return
        except Exception as exc:
            # A pipeline error could contain input details. Log only its kind and send a general message.
            if not isinstance(exc, ModelNotReady):
                logger.error("Recognition failed: %s", type(exc).__name__)
            await send(
                LiveError(code="MODEL_NOT_READY", message="Object recognition is not ready.").model_dump()
            )
            return

        payload = detections.model_dump()
        if await send(payload) and connected:
            metrics = measurements.record(model, detections.latency_ms, arrived_at, finished_at)
            _publish(audience, message, payload, metrics)
            if memory is not None and session is not None and seen_at is not None:
                memory.save_after_send(session, device, picture, detections, model.name, seen_at)

    try:
        while True:
            incoming = await websocket.receive()
            if incoming["type"] == "websocket.disconnect":
                return
            arrived_at = monotonic()
            seen_at = memory.store.clock() if memory is not None else None
            try:
                message = HEADSET_MESSAGE.validate_json(incoming.get("text") or "")
            except ValidationError:
                error = LiveError(code="VALIDATION_ERROR", message="Send a valid hello, frame or tap.")
                await send(error.model_dump())
                continue

            if isinstance(message, Hello) and session is not None:
                session.device = message.device[:100]
            if not isinstance(message, Frame):
                continue
            if len(accepted_at) == accepted_at.maxlen and arrived_at - accepted_at[0] < 1 - JITTER_SECONDS:
                await send(
                    LiveError(code="VALIDATION_ERROR", message="Frames are arriving too fast.").model_dump()
                )
                continue
            if settings.detections == "fake":
                try:
                    frame_bytes(message.jpeg_b64, settings.max_frame_bytes)
                except PictureError as exc:
                    await send(LiveError(code=exc.code, message=str(exc)).model_dump())
                    continue
                accepted_at.append(arrived_at)
                detections = fake_detections(message.frame_id).model_dump()
                if await send(detections):
                    _publish(audience, message, detections)
                continue
            if worker.busy():
                error = LiveError(
                    code="VALIDATION_ERROR", message="The brain is busy. Send the next picture."
                )
                await send(error.model_dump())
                continue

            accepted_at.append(arrived_at)
            device = session.device if session is not None else ""
            worker.job = asyncio.create_task(process(message, arrived_at, first_picture, seen_at, device))
            first_picture = False
    finally:
        # The worker thread cannot be cancelled. Its result will be dropped by send().
        connected = False
        if memory is not None and session is not None and session.scheduled:
            memory.disconnect(session, memory.store.clock())
