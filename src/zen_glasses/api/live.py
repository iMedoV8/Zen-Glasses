"""WebSocket routes for the headset and audience."""

import asyncio
import logging
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime
from statistics import median
from threading import Event
from time import monotonic

import numpy as np
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from zen_glasses.api.fake import fake_detections
from zen_glasses.api.live_forget import LiveForget
from zen_glasses.api.live_memory import LiveMemory, LiveSession
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.api.messages import (
    HEADSET_MESSAGE,
    DetectionItem,
    Detections,
    Enrolment,
    Frame,
    FramePreview,
    Hello,
    LiveError,
    Metrics,
    ObjectModel,
    Reminder,
    Trigger,
)
from zen_glasses.api.pictures import PictureError, decode_frame, frame_bytes
from zen_glasses.assistant.service import Assistant
from zen_glasses.config import BrainSettings
from zen_glasses.enrolment.items import ItemEnrolments, Status
from zen_glasses.perception.pipeline import ModelNotReady, PerceptionPipeline
from zen_glasses.perception.teaching import CaptureUpdate
from zen_glasses.reminders.records import ReminderRecord
from zen_glasses.video.jobs import VideoJobs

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

    def submit(
        self,
        message: Frame,
        max_bytes: int,
        arrived_at: float,
        reset_tracks: bool,
        connection: Event | None,
        video: VideoJobs | None,
    ) -> asyncio.Future:
        token = video.begin_live_picture(arrived_at) if video is not None else None

        def run():
            try:
                return self.process(message, max_bytes, arrived_at, reset_tracks, connection)
            finally:
                if video is not None:
                    video.end_live_picture(token)

        try:
            return asyncio.get_running_loop().run_in_executor(None, run)
        except BaseException:
            if video is not None:
                video.end_live_picture(token)
            raise

    def process(
        self,
        message: Frame,
        max_bytes: int,
        arrived_at: float,
        reset_tracks: bool,
        connection: Event | None,
    ) -> tuple[Detections, ObjectModel, float, np.ndarray, CaptureUpdate | None, list[tuple[int, float]]]:
        if reset_tracks and self.pipeline is not None:
            if connection is None:
                self.pipeline.reset_tracks()
            else:
                self.pipeline.reset_tracks(connection)
        frame = decode_frame(message.jpeg_b64, max_bytes)
        if self.pipeline is None:
            raise ModelNotReady
        result = self.pipeline.process(frame, arrived_at=arrived_at)
        finished_at = monotonic()
        items = [
            DetectionItem(
                track_id=item.track_id,
                entity_id=item.entity_id,
                label=item.label,
                type="item",
                kind=item.kind[:60],  # Lowercasing can make an accepted kind longer.
                confidence=item.confidence,
                state="everyday"
                if item.everyday
                else "confirmed"
                if item.entity_id is not None
                else "unsure",
                box=list(item.box),
            )
            for item in result.items
        ]
        confirmed = [
            (item.entity_id, item.confirmed_since)
            for item in result.items
            if not item.everyday and item.entity_id is not None and item.confirmed_since is not None
        ]
        for person in result.people:
            entity_id, since = person.entity_id, person.confirmed_since
            named = entity_id is not None and since is not None
            if named:
                confirmed.append((entity_id, since))
            items.append(
                DetectionItem(
                    track_id=person.track_id,
                    entity_id=entity_id if named else None,
                    label=person.label if named else None,
                    type="person",
                    confidence=person.confidence if named else 0,
                    state="confirmed" if named else "unknown",
                    box=list(person.box),
                )
            )
        detections = Detections(
            frame_id=message.frame_id,
            latency_ms=round((finished_at - arrived_at) * 1000),
            items=items,
        )
        model = ObjectModel(name=result.model_name, trained_by=result.trained_by)
        return detections, model, finished_at, frame, result.teaching, confirmed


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
    settings: BrainSettings,
    pipeline: PerceptionPipeline | None,
    memory: LiveMemory | None = None,
    teaching: ItemEnrolments | None = None,
    reminders: LiveReminders | None = None,
    forget: LiveForget | None = None,
    assistant: Assistant | None = None,
) -> APIRouter:
    headsets = 0
    audience: dict[WebSocket, _Audience] = {}
    worker = _FrameWorker(pipeline)
    headset_status: asyncio.Queue[dict] | None = None

    @asynccontextmanager
    async def lifespan(app):
        app.state.headset_count = 0
        try:
            yield
        finally:
            if worker.busy():
                await asyncio.gather(worker.job, return_exceptions=True)

    router = APIRouter(lifespan=lifespan)

    def notify(status: Status) -> None:
        # The service runs this on the event loop, including after the memory worker finishes.
        payload = Enrolment(
            id=status.id,
            status=status.status,
            message=status.message,
            collected=status.collected,
            wanted=status.wanted,
            hint=status.hint,
        ).model_dump(exclude_none=True)
        if headset_status is not None:
            headset_status.put_nowait(payload)
        for page in audience.values():
            page.status(payload)

    if teaching is not None:
        teaching.notify = notify

    def push(payload: dict) -> None:
        if payload["type"] == "cloud" and headset_status is not None:
            headset_status.put_nowait(payload)
        for page in audience.values():
            page.assistant_message(payload)

    if assistant is not None:
        assistant.push = push

    def remove_audience_copy(reminder_id: int) -> None:
        for page in audience.values():
            page.remove_reminder(reminder_id)

    if reminders is not None:
        reminders.notify_change = remove_audience_copy

    def clear_audience_pictures() -> None:
        for page in audience.values():
            page.clear_pictures()

    if forget is not None:
        forget.clear_audience = clear_audience_pictures

    @router.websocket("/ws/audience")
    async def audience_socket(websocket: WebSocket) -> None:
        if len(audience) >= settings.max_audience:
            raise HTTPException(429, "The audience connections are full.")
        page = audience[websocket] = _Audience(forget)  # Reserve a place before accepting.
        try:
            await websocket.accept()
            sender = asyncio.create_task(page.send(websocket))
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
        nonlocal headsets, headset_status
        if headsets >= settings.max_headsets:
            raise HTTPException(429, "A headset is already connected.")
        headsets += 1
        connection = None
        try:
            await websocket.accept()
            websocket.app.state.headset_count = headsets
            if teaching is not None or assistant is not None:
                headset_status = asyncio.Queue()
            if teaching is not None:
                connection = teaching.connected()
            await _receive_frames(
                websocket,
                audience,
                settings,
                worker,
                memory,
                teaching,
                connection,
                headset_status,
                reminders,
                forget,
            )
        except WebSocketDisconnect:
            pass
        finally:
            headset_status = None
            headsets -= 1
            websocket.app.state.headset_count = headsets

    return router


class _Audience:
    """Send the latest status and picture, then the oldest queued reminder per turn."""

    def __init__(self, forget: LiveForget | None = None):
        self._forget = forget
        self._changed = asyncio.Event()
        self._batch: tuple[dict, ...] = ()
        self._status: dict | None = None
        self._reminders: deque[dict] = deque(maxlen=20)
        self._assistant_messages: deque[dict] = deque(maxlen=20)

    def picture(self, batch: tuple[dict, ...]) -> None:
        self._batch = batch
        self._changed.set()

    def clear_pictures(self) -> None:
        self._batch = ()

    def status(self, status: dict) -> None:
        self._status = status
        self._changed.set()

    def reminder(self, payload: dict) -> None:
        self._reminders.append(payload)
        self._changed.set()

    def assistant_message(self, payload: dict) -> None:
        self._assistant_messages.append(payload)
        self._changed.set()

    def remove_reminder(self, reminder_id: int) -> None:
        self._reminders = deque(
            (payload for payload in self._reminders if payload.get("reminder_id") != reminder_id),
            maxlen=self._reminders.maxlen,
        )

    async def send(self, websocket: WebSocket) -> None:
        try:
            while True:
                await self._changed.wait()
                self._changed.clear()
                status, self._status = self._status, None
                batch, self._batch = self._batch, ()
                version = self._forget.version if self._forget is not None else 0
                if status is not None:
                    await websocket.send_json(status)
                for message in batch:
                    if self._forget is not None and self._forget.is_old(version):
                        break
                    await websocket.send_json(message)
                if self._reminders:
                    await websocket.send_json(self._reminders.popleft())
                if self._assistant_messages:
                    await websocket.send_json(self._assistant_messages.popleft())
                if self._reminders or self._assistant_messages:
                    self._changed.set()
        except WebSocketDisconnect:
            pass


def _publish(audience, message: Frame, detections: dict, metrics: Metrics | None = None) -> None:
    preview = FramePreview(frame_id=message.frame_id, jpeg_b64=message.jpeg_b64).model_dump()
    batch = (detections, preview)
    if metrics is not None:
        batch += (metrics.model_dump(),)
    for page in audience.values():
        page.picture(batch)


async def _receive_frames(
    websocket: WebSocket,
    audience: dict[WebSocket, _Audience],
    settings: BrainSettings,
    worker: _FrameWorker,
    memory: LiveMemory | None,
    teaching: ItemEnrolments | None,
    connection: Event | None,
    statuses: asyncio.Queue[dict] | None,
    reminders: LiveReminders | None,
    forget: LiveForget | None,
) -> None:
    accepted_at: deque[float] = deque(maxlen=settings.max_frames_per_second)
    measurements = _Measurements()
    send_lock = asyncio.Lock()
    connected = True
    first_picture = True
    session = LiveSession(memory.store.clock()) if memory is not None else None

    async def send_json(message: dict) -> bool:
        if not connected:
            return False
        try:
            await websocket.send_json(message)
        except (WebSocketDisconnect, RuntimeError):
            return False
        return connected

    async def send(message: dict) -> bool:
        async with send_lock:
            return await send_json(message)

    def is_old(version: int) -> bool:
        return forget is not None and forget.is_old(version)

    async def send_picture(frame_id: int, version: int, payload: dict) -> bool | None:
        """Return None when the result can no longer cause live or saved side effects."""
        async with send_lock:
            if is_old(version):
                empty = Detections(frame_id=frame_id, latency_ms=payload.get("latency_ms", 0), items=[])
                await send_json(empty.model_dump())
                return None
            sent = await send_json(payload)
        return sent if connected and not is_old(version) else None

    async def send_statuses() -> None:
        while await send(await statuses.get()):
            pass

    async def send_reminders(due: list[ReminderRecord], detections: Detections, version: int) -> None:
        names = {
            item.entity_id: item.label
            for item in detections.items
            if item.state == "confirmed" and item.label is not None
        }
        for reminder in due:
            name = names.get(reminder.entity_id)
            if name is None:
                continue
            payload = Reminder(
                reminder_id=reminder.id,
                text=reminder.text,
                trigger=Trigger(id=reminder.entity_id, name=name),
                speak=True,
            ).model_dump()
            async with send_lock:
                if not connected or is_old(version):
                    return
                if not reminders.engine.begin(reminder):
                    continue
                sent = False
                try:
                    sent = await send_json(payload)
                    if sent and not is_old(version) and reminders.engine.is_current(reminder):
                        for page in audience.values():
                            page.reminder(payload)
                finally:
                    reminders.finish(reminder, sent)
                if not sent:
                    return

    async def process(
        message: Frame,
        arrived_at: float,
        result: asyncio.Future,
        seen_at: datetime | None,
        device: str,
        version: int,
    ) -> None:
        try:
            detections, model, finished_at, picture, update, confirmed = await asyncio.shield(result)
        except PictureError as exc:
            await send_picture(
                message.frame_id, version, LiveError(code=exc.code, message=str(exc)).model_dump()
            )
            return
        except Exception as exc:
            # A pipeline error could contain input details. Log only its kind and send a general message.
            if not isinstance(exc, ModelNotReady):
                logger.error("Recognition failed: %s", type(exc).__name__)
            current = await send_picture(
                message.frame_id,
                version,
                LiveError(code="MODEL_NOT_READY", message="Object recognition is not ready.").model_dump(),
            )
            if teaching is not None and current is not None:
                teaching.recognition_failed(connection)
            return

        if not connected:
            return
        if teaching is not None:
            teaching.picture(update)
        payload = detections.model_dump()
        sent = await send_picture(message.frame_id, version, payload)
        if sent is None:
            return
        due = reminders.engine.picture(arrived_at, confirmed) if reminders is not None else []
        if sent:
            metrics = measurements.record(model, detections.latency_ms, arrived_at, finished_at)
            _publish(audience, message, payload, metrics)
            if memory is not None and session is not None and seen_at is not None:
                memory.save_after_send(session, device, picture, detections, model.name, seen_at)
        if reminders is not None and connected:
            reminders.retry_deliveries()
            if sent and due:
                await send_reminders(due, detections, version)

    status_sender = asyncio.create_task(send_statuses()) if statuses is not None else None
    try:
        while True:
            incoming = await websocket.receive()
            if incoming["type"] == "websocket.disconnect":
                return
            arrived_at = monotonic()
            version = forget.version if forget is not None else 0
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
                await send_picture(
                    message.frame_id,
                    version,
                    LiveError(code="VALIDATION_ERROR", message="Frames are arriving too fast.").model_dump(),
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
                await send_picture(message.frame_id, version, error.model_dump())
                continue

            accepted_at.append(arrived_at)
            device = session.device if session is not None else ""
            video = getattr(websocket.app.state, "video_jobs", None)
            result = worker.submit(
                message, settings.max_frame_bytes, arrived_at, first_picture, connection, video
            )
            worker.job = asyncio.create_task(process(message, arrived_at, result, seen_at, device, version))
            first_picture = False
    finally:
        # The worker thread cannot be cancelled. Its result will be dropped by send().
        connected = False
        if teaching is not None and connection is not None:
            teaching.disconnected(connection)
        if status_sender is not None:
            status_sender.cancel()
            await asyncio.gather(status_sender, return_exceptions=True)
        if memory is not None and session is not None and session.scheduled:
            memory.disconnect(session, memory.store.clock())
