"""WebSocket routes for the headset and audience."""

import asyncio
import json
import logging
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from datetime import datetime
from secrets import token_hex
from statistics import median
from threading import Event
from time import monotonic, time_ns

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
    Diag,
    Enrolment,
    Frame,
    FramePreview,
    Heartbeat,
    Hello,
    LiveError,
    Metrics,
    ObjectModel,
    Reminder,
    RtcSignal,
    Trigger,
)
from zen_glasses.api.pictures import PictureError, decode_frame, frame_bytes
from zen_glasses.assistant.service import Assistant
from zen_glasses.assistant.speaker import LaptopSpeaker
from zen_glasses.assistant.voice_link import VoiceLink
from zen_glasses.config import BrainSettings
from zen_glasses.enrolment.items import ItemEnrolments, Status
from zen_glasses.perception.pipeline import ModelNotReady, PerceptionPipeline
from zen_glasses.perception.teaching import CaptureUpdate
from zen_glasses.reminders.records import ReminderRecord
from zen_glasses.video.jobs import VideoJobs

logger = logging.getLogger(__name__)

# Pictures sent at the configured rate arrive a little early or late. Do not drop them for that.
JITTER_SECONDS = 0.05
HEARTBEAT_SECONDS = 1
AUDIENCE_HEARTBEAT_SECONDS = 2.0
WRITE_TIMEOUT = 5
BUSY_RETRY_MS = 125
WRITER_QUEUE_SIZE = 8
DIAG_PER_SECOND = 20
DIAG_REPORT_SECONDS = 5
RTC_PER_SECOND = 60
PREVIEW_MAX_PER_SECOND = 25
MAX_RTC_QUEUE = 64
AUDIENCE_RTC_ACTIONS = frozenset({"request", "answer", "candidate", "connected", "fallback", "close"})
HEADSET_RTC_ACTIONS = frozenset({"offer", "candidate", "close"})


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
        remember: Callable[[bytes], None] | None = None,
    ) -> asyncio.Future:
        loop = asyncio.get_running_loop()
        token = video.begin_live_picture(arrived_at) if video is not None else None

        def remember_on_loop(jpeg: bytes) -> None:
            if remember is not None:
                loop.call_soon_threadsafe(remember, jpeg)

        def run():
            try:
                callback = remember_on_loop if remember is not None else None
                return self.process(message, max_bytes, arrived_at, reset_tracks, connection, callback)
            finally:
                if video is not None:
                    video.end_live_picture(token)

        try:
            return loop.run_in_executor(None, run)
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
        remember: Callable[[bytes], None] | None = None,
    ) -> tuple[Detections, ObjectModel, float, np.ndarray, CaptureUpdate | None, list[tuple[int, float]]]:
        if reset_tracks and self.pipeline is not None:
            if connection is None:
                self.pipeline.reset_tracks()
            else:
                self.pipeline.reset_tracks(connection)
        frame = decode_frame(message.jpeg_b64, max_bytes, remember)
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
    voice: VoiceLink | None = None,
    *,
    voice_output: Callable[[], str] = lambda: "phone",
    speaker: LaptopSpeaker | None = None,
) -> APIRouter:
    headsets = 0
    audience: dict[WebSocket, _Audience] = {}
    worker = _FrameWorker(pipeline)
    headset_writer: _HeadsetWriter | None = None
    headset_writers: set[asyncio.Task] = set()

    @asynccontextmanager
    async def lifespan(app):
        app.state.headset_count = 0
        try:
            yield
        finally:
            if worker.busy():
                await asyncio.gather(worker.job, return_exceptions=True)
            if headset_writers:
                await asyncio.gather(*headset_writers, return_exceptions=True)

    router = APIRouter(lifespan=lifespan)

    def status_payload(status: Status, *, speak: bool | None = None) -> dict:
        return Enrolment(
            id=status.id,
            status=status.status,
            message=status.message,
            hint=status.hint,
            version=status.version,
            collected=status.collected,
            wanted=status.wanted,
            entity_id=status.entity_id,
            speak=speak,
        ).model_dump(exclude_none=True)

    def notify(status: Status) -> None:
        laptop_final = status.status in {"learned", "failed"} and voice_output() == "laptop"
        payload = status_payload(status, speak=False if laptop_final else None)
        if headset_writer is not None:
            headset_writer.status(payload)
        for page in audience.values():
            page.status(payload)
        if laptop_final and speaker is not None and status.message:
            speaker.speak(status.message)

    if teaching is not None:
        teaching.notify = notify

    def push(payload: dict) -> None:
        if payload["type"] == "cloud" and headset_writer is not None:
            headset_writer.cloud({"type": "cloud", "state": payload["state"]})
        for page in audience.values():
            page.assistant_message(payload)

    if assistant is not None:
        assistant.push = push

    def push_voice(payload: dict) -> None:
        if headset_writer is not None:
            headset_writer.voice(payload)

    if voice is not None:
        voice.push = push_voice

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
        viewer_id = token_hex(4)
        page = audience[websocket] = _Audience(
            forget, viewer_id=viewer_id
        )  # Reserve a place before accepting.
        try:
            await websocket.accept()

            async def receive() -> None:
                rtc_accepted_at: deque[float] = deque(maxlen=RTC_PER_SECOND)
                while True:
                    packet = await websocket.receive()
                    if packet["type"] == "websocket.disconnect":
                        return
                    text = packet.get("text")
                    if not text:
                        continue
                    try:
                        signal = RtcSignal.model_validate_json(text)
                    except ValidationError:
                        continue
                    if signal.action not in AUDIENCE_RTC_ACTIONS:
                        continue
                    now = monotonic()
                    if len(rtc_accepted_at) == RTC_PER_SECOND and now - rtc_accepted_at[0] < 1:
                        continue
                    rtc_accepted_at.append(now)
                    if signal.action == "request":
                        page.wants_rtc = True
                        page.rtc_connected = False
                        page.wants_binary_preview = False
                    elif signal.action == "connected":
                        page.rtc_connected = True
                        page.wants_binary_preview = False
                        continue
                    elif signal.action == "fallback":
                        page.wants_rtc = False
                        page.rtc_connected = False
                        page.wants_binary_preview = True
                    elif signal.action == "close":
                        page.wants_rtc = False
                        page.rtc_connected = False
                        page.wants_binary_preview = False
                    if headset_writer is not None:
                        forwarded = signal.model_copy(update={"viewer_id": viewer_id}).model_dump(
                            exclude_none=True
                        )
                        headset_writer.rtc(forwarded)

            sender = asyncio.create_task(_write_until_closed(websocket, page.send))
            receiver = asyncio.create_task(receive())
            try:
                done, _ = await asyncio.wait((sender, receiver), return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    if not task.cancelled():
                        task.result()
            finally:
                sender.cancel()
                receiver.cancel()
                await asyncio.gather(sender, receiver, return_exceptions=True)
        except (asyncio.CancelledError, WebSocketDisconnect):
            pass
        finally:
            audience.pop(websocket, None)
            if headset_writer is not None and (
                page.wants_rtc or page.rtc_connected or page.wants_binary_preview
            ):
                headset_writer.rtc(
                    RtcSignal(action="close", viewer_id=viewer_id).model_dump(exclude_none=True)
                )

    @router.websocket("/ws/glasses")
    async def headset_socket(websocket: WebSocket) -> None:
        nonlocal headsets, headset_writer
        if headsets >= settings.max_headsets:
            raise HTTPException(429, "A headset is already connected.")
        headsets += 1
        opened_at = None
        close_code = 1006  # No close code reached the app.
        try:
            await websocket.accept()
            websocket.app.state.headset_count = headsets
            opened_at = monotonic()
            print("headset socket: open", flush=True)
            connection = teaching.connected() if teaching is not None else None
            snapshot = teaching.snapshot() if teaching is not None else None
            writer = headset_writer = _HeadsetWriter()
            if snapshot is not None:
                laptop_final = snapshot.status in {"learned", "failed"} and voice_output() == "laptop"
                writer.status(status_payload(snapshot, speak=False if laptop_final else None))
            if voice is not None and voice.stream_started:
                voice.announce()
            sender = asyncio.create_task(_write_until_closed(websocket, writer.run))
            headset_writers.add(sender)
            sender.add_done_callback(headset_writers.discard)
            receiver = asyncio.create_task(
                _receive_frames(
                    websocket,
                    audience,
                    settings,
                    worker,
                    memory,
                    teaching,
                    connection,
                    writer,
                    reminders,
                    forget,
                    assistant,
                )
            )
            try:
                done, _ = await asyncio.wait((sender, receiver), return_when=asyncio.FIRST_COMPLETED)
                if sender in done and not sender.cancelled():
                    close_code = sender.result() or close_code
                if receiver in done and not receiver.cancelled():
                    close_code = receiver.result()
            finally:
                writer.stop()
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)
        except WebSocketDisconnect as exc:
            close_code = exc.code
        finally:
            headset_writer = None
            headsets -= 1
            websocket.app.state.headset_count = headsets
            close_signal = RtcSignal(action="close").model_dump(exclude_none=True)
            for page in audience.values():
                if page.wants_rtc or page.rtc_connected or page.wants_binary_preview:
                    page.rtc_connected = False
                    page.rtc(close_signal)
            if opened_at is not None:
                lifetime = monotonic() - opened_at
                print(f"headset socket: closed code={close_code} after={lifetime:.2f}s", flush=True)

    return router


async def _write_until_closed(websocket: WebSocket, run) -> int | None:
    try:
        await run(websocket)
    except TimeoutError:
        with suppress(TimeoutError, WebSocketDisconnect, RuntimeError):
            async with asyncio.timeout(WRITE_TIMEOUT):
                await websocket.close(code=1011)
                return 1011
    return None


async def _write(websocket: WebSocket, message: dict) -> bool:
    try:
        async with asyncio.timeout(WRITE_TIMEOUT):
            await websocket.send_json(message)
    except (WebSocketDisconnect, RuntimeError):
        return False
    return True


async def _write_bytes(websocket: WebSocket, data: bytes) -> bool:
    try:
        async with asyncio.timeout(WRITE_TIMEOUT):
            await websocket.send_bytes(data)
    except (WebSocketDisconnect, RuntimeError):
        return False
    return True


@dataclass(frozen=True)
class _PendingWrite:
    payload: Callable[[], dict | None]
    sent: asyncio.Future[bool]
    finished: Callable[[bool], None] | None


class _HeadsetWriter:
    """One socket writer with bounded replies, cloud states and enrolment updates."""

    def __init__(self):
        self._queue: asyncio.Queue[_PendingWrite] = asyncio.Queue(maxsize=WRITER_QUEUE_SIZE)
        self._changed = asyncio.Event()
        self._statuses: deque[dict] = deque(maxlen=WRITER_QUEUE_SIZE)
        self._cloud: deque[dict] = deque(maxlen=20)
        self._voice: deque[dict] = deque(maxlen=WRITER_QUEUE_SIZE)
        self._rtc: deque[dict] = deque(maxlen=MAX_RTC_QUEUE)
        self._current: _PendingWrite | None = None
        self._stopped = False

    def status(self, payload: dict) -> None:
        previous = self._statuses[-1] if self._statuses else None
        if (
            previous is not None
            and previous["id"] == payload["id"]
            and previous["status"] == payload["status"] == "collecting"
        ):
            self._statuses[-1] = payload
        else:
            self._statuses.append(payload)
        self._changed.set()

    def cloud(self, payload: dict) -> None:
        self._cloud.append(payload)
        self._changed.set()

    def voice(self, payload: dict) -> None:
        self._voice.append(payload)
        self._changed.set()

    def rtc(self, payload: dict) -> None:
        self._rtc.append(payload)
        self._changed.set()

    async def send(
        self, payload: Callable[[], dict | None], finished: Callable[[bool], None] | None = None
    ) -> bool:
        if self._stopped:
            return False
        sent = asyncio.get_running_loop().create_future()
        # Each producer waits for its own reply before adding another.
        self._queue.put_nowait(_PendingWrite(payload, sent, finished))
        self._changed.set()
        return await sent

    def stop(self) -> None:
        self._stopped = True
        if self._current is not None and not self._current.sent.done():
            self._current.sent.set_result(False)
        while not self._queue.empty():
            pending = self._queue.get_nowait()
            if not pending.sent.done():
                pending.sent.set_result(False)
        self._changed.set()

    async def run(self, websocket: WebSocket) -> None:
        loop = asyncio.get_running_loop()
        next_heartbeat = loop.time() + HEARTBEAT_SECONDS
        try:
            while not self._stopped:
                if loop.time() >= next_heartbeat:
                    if not await _write(websocket, Heartbeat(t=time_ns() // 1_000_000).model_dump()):
                        return
                    next_heartbeat = loop.time() + HEARTBEAT_SECONDS
                elif self._statuses and (self._statuses[0]["status"] != "saving" or self._queue.empty()):
                    await _write(websocket, self._statuses.popleft())
                elif not self._queue.empty():
                    pending = self._current = self._queue.get_nowait()
                    if not pending.sent.done():
                        payload = pending.payload()
                        sent = payload is not None and await _write(websocket, payload)
                        if not pending.sent.done():
                            pending.sent.set_result(sent)
                            if pending.finished is not None:
                                pending.finished(sent)
                    self._current = None
                elif self._rtc:
                    await _write(websocket, self._rtc.popleft())
                elif self._voice:
                    await _write(websocket, self._voice.popleft())
                elif self._cloud:
                    await _write(websocket, self._cloud.popleft())
                else:
                    self._changed.clear()
                    with suppress(TimeoutError):
                        async with asyncio.timeout_at(next_heartbeat):
                            await self._changed.wait()
        finally:
            self.stop()


class _Audience:
    """Send signals, status, binary or JSON previews, reminders, and keepalive heartbeats."""

    def __init__(self, forget: LiveForget | None = None, *, viewer_id: str = ""):
        self._forget = forget
        self.viewer_id = viewer_id
        self.wants_rtc = False
        self.rtc_connected = False
        self.wants_binary_preview = False
        self._changed = asyncio.Event()
        self._batch: tuple[dict, ...] = ()
        self._binary_preview: bytes | None = None
        self._status: dict | None = None
        self._signals: deque[dict] = deque(maxlen=MAX_RTC_QUEUE)
        self._reminders: deque[dict] = deque(maxlen=20)
        self._assistant_messages: deque[dict] = deque(maxlen=20)

    def picture(self, batch: tuple[dict, ...]) -> None:
        self._batch = batch
        self._changed.set()

    def binary_preview(self, data: bytes) -> None:
        self._binary_preview = data
        self._changed.set()

    def clear_pictures(self) -> None:
        self._batch = ()
        self._binary_preview = None

    def status(self, status: dict) -> None:
        self._status = status
        self._changed.set()

    def rtc(self, payload: dict) -> None:
        self._signals.append(payload)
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

    def _has_pending(self) -> bool:
        return bool(
            self._signals
            or self._status is not None
            or self._binary_preview is not None
            or self._batch
            or self._reminders
            or self._assistant_messages
        )

    async def send(self, websocket: WebSocket) -> None:
        loop = asyncio.get_running_loop()
        next_heartbeat = loop.time() + AUDIENCE_HEARTBEAT_SECONDS
        try:
            while True:
                if not self._has_pending():
                    if loop.time() >= next_heartbeat:
                        if not await _write(websocket, Heartbeat(t=time_ns() // 1_000_000).model_dump()):
                            return
                        next_heartbeat = loop.time() + AUDIENCE_HEARTBEAT_SECONDS
                        continue
                    self._changed.clear()
                    with suppress(TimeoutError):
                        async with asyncio.timeout_at(next_heartbeat):
                            await self._changed.wait()
                    continue

                wrote = False
                if self._signals:
                    if not await _write(websocket, self._signals.popleft()):
                        return
                    wrote = True
                status, self._status = self._status, None
                batch, self._batch = self._batch, ()
                binary, self._binary_preview = self._binary_preview, None
                version = self._forget.version if self._forget is not None else 0
                if status is not None:
                    if not await _write(websocket, status):
                        return
                    wrote = True
                if binary is not None and (self._forget is None or not self._forget.is_old(version)):
                    if not await _write_bytes(websocket, binary):
                        return
                    wrote = True
                for message in batch:
                    if self._forget is not None and self._forget.is_old(version):
                        break
                    if not await _write(websocket, message):
                        return
                    wrote = True
                if self._reminders:
                    if not await _write(websocket, self._reminders.popleft()):
                        return
                    wrote = True
                if self._assistant_messages:
                    if not await _write(websocket, self._assistant_messages.popleft()):
                        return
                    wrote = True
                if wrote:
                    next_heartbeat = loop.time() + AUDIENCE_HEARTBEAT_SECONDS
        except WebSocketDisconnect:
            pass


def _publish(audience, message: Frame, detections: dict, metrics: Metrics | None = None) -> None:
    preview: dict | None = None
    metrics_payload = metrics.model_dump() if metrics is not None else None
    for page in audience.values():
        if page.rtc_connected or page.wants_binary_preview:
            batch = (detections, metrics_payload) if metrics_payload is not None else (detections,)
        else:
            if preview is None:
                preview = FramePreview(frame_id=message.frame_id, jpeg_b64=message.jpeg_b64).model_dump()
            batch = (
                (detections, preview, metrics_payload)
                if metrics_payload is not None
                else (detections, preview)
            )
        page.picture(batch)


def _frame_error(frame_id: int, code, message: str, *, retry_ms: int | None = None) -> dict:
    return LiveError(code=code, message=message, frame_id=frame_id, retry_ms=retry_ms).model_dump(
        exclude_none=True
    )


def _invalid_message(text: str | None) -> dict | None:
    try:
        incoming = json.loads(text or "")
    except (ValueError, RecursionError):
        incoming = None
    if isinstance(incoming, dict) and incoming.get("type") in {"diag", "rtc"}:
        return None
    error = LiveError(code="VALIDATION_ERROR", message="Send a valid hello, frame or tap.").model_dump(
        exclude_none=True
    )
    if isinstance(incoming, dict) and incoming.get("type") == "frame":
        identifier = incoming.get("frame_id")
        error["frame_id"] = identifier if type(identifier) is int else None
    return error


async def _receive_frames(
    websocket: WebSocket,
    audience: dict[WebSocket, _Audience],
    settings: BrainSettings,
    worker: _FrameWorker,
    memory: LiveMemory | None,
    teaching: ItemEnrolments | None,
    connection: Event | None,
    writer: _HeadsetWriter,
    reminders: LiveReminders | None,
    forget: LiveForget | None,
    assistant: Assistant | None,
) -> int:
    accepted_at: deque[float] = deque(maxlen=settings.max_frames_per_second)
    diag_accepted_at: deque[float] = deque(maxlen=DIAG_PER_SECOND)
    rtc_accepted_at: deque[float] = deque(maxlen=RTC_PER_SECOND)
    preview_accepted_at: deque[float] = deque(maxlen=PREVIEW_MAX_PER_SECOND)
    diag_dropped = 0
    diag_reported_at = float("-inf")
    token = websocket.query_params.get("token")
    measurements = _Measurements()
    connected = True
    first_picture = True
    session = LiveSession(memory.store.clock()) if memory is not None else None

    def remember_picture(jpeg: bytes) -> None:
        if connected and assistant is not None:
            assistant.latest_jpeg = jpeg

    async def send(message: dict) -> bool:
        return connected and await writer.send(lambda: message)

    def is_old(version: int) -> bool:
        return forget is not None and forget.is_old(version)

    async def send_picture(
        frame_id: int,
        version: int,
        payload: dict,
        finished: Callable[[bool], None] | None = None,
    ) -> bool | None:
        """Return None when the result can no longer cause live or saved side effects."""

        def current_payload() -> dict | None:
            if not connected:
                return None
            if is_old(version):
                empty = Detections(frame_id=frame_id, latency_ms=payload.get("latency_ms", 0), items=[])
                return empty.model_dump()
            return payload

        def after_write(sent: bool) -> None:
            if finished is not None and connected and not is_old(version):
                finished(sent)

        sent = connected and await writer.send(current_payload, after_write)
        return sent if connected and not is_old(version) else None

    async def send_reminder(reminder: ReminderRecord, name: str, version: int) -> bool:
        laptop = getattr(websocket.app.state, "voice_output", "phone") == "laptop"
        active_speaker = getattr(websocket.app.state, "speaker", None)
        payload = Reminder(
            reminder_id=reminder.id,
            text=reminder.text,
            trigger=Trigger(id=reminder.entity_id, name=name),
            speak=not laptop,
        ).model_dump()
        began = False
        finished = False

        def current_payload() -> dict | None:
            nonlocal began
            if connected and not is_old(version):
                began = reminders.engine.begin(reminder)
            return payload if began else None

        def after_write(sent: bool) -> None:
            nonlocal finished
            if began and not finished:
                finished = True
                if sent and not is_old(version) and reminders.engine.is_current(reminder):
                    for page in audience.values():
                        page.reminder(payload)
                    if laptop and active_speaker is not None:
                        active_speaker.speak(reminder.text)
                reminders.finish(reminder, sent)

        try:
            sent = await writer.send(current_payload, after_write)
        finally:
            after_write(False)
        return connected and not is_old(version) and (sent or not began)

    async def send_reminders(due: list[ReminderRecord], detections: Detections, version: int) -> None:
        names = {
            item.entity_id: item.label
            for item in detections.items
            if item.state == "confirmed" and item.label is not None
        }
        for reminder in due:
            name = names.get(reminder.entity_id)
            if name is not None and reminders.engine.is_current(reminder):
                if not await send_reminder(reminder, name, version):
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
            await send_picture(message.frame_id, version, _frame_error(message.frame_id, exc.code, str(exc)))
            return
        except Exception as exc:
            # A pipeline error could contain input details. Log only its kind and send a general message.
            if not isinstance(exc, ModelNotReady):
                logger.error("Recognition failed: %s", type(exc).__name__)
            current = await send_picture(
                message.frame_id,
                version,
                _frame_error(message.frame_id, "MODEL_NOT_READY", "Object recognition is not ready."),
            )
            if teaching is not None and current is not None:
                teaching.recognition_failed(connection)
            return

        if not connected:
            return
        if teaching is not None:
            teaching.picture(update)
            if (
                update is not None
                and update.previous_kind is not None
                and not update.capture.cancelled.is_set()
            ):
                await asyncio.to_thread(teaching.pipeline.refresh_prompts)
        payload = detections.model_dump()
        due = []

        def after_write(sent: bool) -> None:
            nonlocal due
            if reminders is not None:
                due = reminders.engine.picture(arrived_at, confirmed)
            if sent:
                metrics = measurements.record(model, detections.latency_ms, arrived_at, finished_at)
                _publish(audience, message, payload, metrics)
                if memory is not None and session is not None and seen_at is not None:
                    memory.save_after_send(session, device, picture, detections, model.name, seen_at)
            if reminders is not None:
                reminders.retry_deliveries()

        sent = await send_picture(message.frame_id, version, payload, after_write)
        if sent and due:
            await send_reminders(due, detections, version)

    try:
        while True:
            incoming = await websocket.receive()
            if incoming["type"] == "websocket.disconnect":
                return incoming["code"]
            arrived_at = monotonic()
            binary = incoming.get("bytes")
            if binary is not None:
                if (
                    0 < len(binary) <= settings.max_frame_bytes
                    and binary.startswith(b"\xff\xd8\xff")
                    and not (
                        len(preview_accepted_at) == PREVIEW_MAX_PER_SECOND
                        and arrived_at - preview_accepted_at[0] < 1
                    )
                ):
                    preview_accepted_at.append(arrived_at)
                    for page in audience.values():
                        if page.wants_binary_preview:
                            page.binary_preview(binary)
                continue
            try:
                message = HEADSET_MESSAGE.validate_json(incoming.get("text") or "")
            except ValidationError:
                error = _invalid_message(incoming.get("text"))
                if error is not None:
                    await send(error)
                continue

            if isinstance(message, RtcSignal):
                if (
                    message.action in HEADSET_RTC_ACTIONS
                    and message.viewer_id
                    and not (len(rtc_accepted_at) == RTC_PER_SECOND and arrived_at - rtc_accepted_at[0] < 1)
                ):
                    rtc_accepted_at.append(arrived_at)
                    forwarded = message.model_copy(update={"viewer_id": None}).model_dump(exclude_none=True)
                    for page in audience.values():
                        if page.viewer_id == message.viewer_id:
                            page.rtc(forwarded)
                            break
                continue

            if isinstance(message, Diag):
                if len(diag_accepted_at) == DIAG_PER_SECOND and arrived_at - diag_accepted_at[0] < 1:
                    diag_dropped += 1
                    if arrived_at - diag_reported_at >= DIAG_REPORT_SECONDS:
                        print(f"page diag: dropped {diag_dropped}", flush=True)
                        diag_reported_at = arrived_at
                        diag_dropped = 0
                    continue
                diag_accepted_at.append(arrived_at)
                detail = message.detail.replace(token, "[redacted]") if token else message.detail
                print(
                    f"page diag: page={message.page} t={message.t} event={message.event} detail={detail}",
                    flush=True,
                )
                continue

            if isinstance(message, Hello):
                if session is not None:
                    session.device = message.device[:100]
                for page in audience.values():
                    if page.wants_rtc:
                        writer.rtc(
                            RtcSignal(action="request", viewer_id=page.viewer_id).model_dump(
                                exclude_none=True
                            )
                        )
                    elif page.wants_binary_preview:
                        writer.rtc(
                            RtcSignal(action="fallback", viewer_id=page.viewer_id).model_dump(
                                exclude_none=True
                            )
                        )
            if not isinstance(message, Frame):
                continue
            version = forget.version if forget is not None else 0
            seen_at = memory.store.clock() if memory is not None else None
            if len(accepted_at) == accepted_at.maxlen and arrived_at - accepted_at[0] < 1 - JITTER_SECONDS:
                await send_picture(
                    message.frame_id,
                    version,
                    _frame_error(message.frame_id, "VALIDATION_ERROR", "Frames are arriving too fast."),
                )
                continue
            if settings.detections == "fake":
                try:
                    frame_bytes(message.jpeg_b64, settings.max_frame_bytes)
                except PictureError as exc:
                    await send(_frame_error(message.frame_id, exc.code, str(exc)))
                    continue
                accepted_at.append(arrived_at)
                detections = fake_detections(message.frame_id).model_dump()
                if await send(detections):
                    _publish(audience, message, detections)
                continue
            if worker.busy():
                # A previous send may have just woken the frame task for its final step.
                await asyncio.sleep(0)
            if worker.busy():
                error = _frame_error(
                    message.frame_id,
                    "BUSY",
                    "The brain is busy. Send the next picture.",
                    retry_ms=BUSY_RETRY_MS,
                )
                await send_picture(message.frame_id, version, error)
                continue

            accepted_at.append(arrived_at)
            device = session.device if session is not None else ""
            video = getattr(websocket.app.state, "video_jobs", None)
            result = worker.submit(
                message,
                settings.max_frame_bytes,
                arrived_at,
                first_picture,
                connection,
                video,
                remember_picture if assistant is not None else None,
            )
            worker.job = asyncio.create_task(process(message, arrived_at, result, seen_at, device, version))
            first_picture = False
    finally:
        # The worker thread cannot be cancelled. Its result will be dropped by send().
        connected = False
        if assistant is not None:
            assistant.latest_jpeg = None
        if teaching is not None and connection is not None:
            teaching.disconnected(connection)
        if memory is not None and session is not None and session.scheduled:
            memory.disconnect(session, memory.store.clock())
