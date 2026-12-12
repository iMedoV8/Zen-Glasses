"""Supervise the voice process and deliver accepted commands to the brain."""

from __future__ import annotations

import asyncio
import multiprocessing
from collections import deque
from collections.abc import Awaitable, Callable
from contextlib import suppress
from queue import Empty, Full
from time import monotonic

from zen_glasses.api.messages import Assistant, Voice, VoiceState
from zen_glasses.assistant import rules
from zen_glasses.assistant.service import Reply
from zen_glasses.assistant.voice_worker import (
    VoiceFactory,
    VoiceInput,
    load_voice_models,
    model_paths_ready,
    run_worker,
)
from zen_glasses.config import BrainSettings

AUDIO_FRAMES = 50
EVENTS = 32
HEARTBEAT_TIMEOUT = 5
STARTUP_TIMEOUT = 120
POLL_SECONDS = 0.01
MAX_PENDING_COMMANDS = 8


class VoiceLink:
    def __init__(
        self,
        settings: BrainSettings,
        handle: Callable[[str, object], Awaitable[Reply]] | None,
        *,
        factory: VoiceFactory | None = None,
        context=None,
        clock: Callable[[], float] = monotonic,
    ):
        self.settings = settings
        self.handle = handle
        self.factory = factory
        self.context = context if context is not None else multiprocessing.get_context("spawn")
        self.clock = clock
        self.push: Callable[[dict], None] = lambda _: None
        self.on_barge_in: Callable[[], None] = lambda: None
        self.speak_reply: Callable[[Reply], bool] | None = None
        self.state: VoiceState = "unavailable"
        self.session: int | None = None
        self.stream_started = False
        self.generation = 0
        self.pending: deque[VoiceInput] = deque()
        self.dropped_frames = 0
        self.process = self.incoming = self.events = None
        self._monitor: asyncio.Task | None = None
        self._commands: set[asyncio.Task] = set()
        self._closing = False
        self._ready = False
        self._retry_at: float | None = None
        self._backoff = 1
        self._last_heartbeat = 0.0
        self._started_at = 0.0
        self._activity = 0
        self._open_turn: tuple[int, float] | None = None
        self._last_turn = 0
        self._session_count = 0
        self._sequence = 0
        self._pending_frames = 0
        self._talk_at: float | None = None
        self._phone_speaking = False
        self._laptop_speaking = False
        self._speaking = False

    def _state(self, state: VoiceState) -> None:
        self.state = state
        self._activity += 1
        if self.stream_started:
            self.announce()

    def announce(self) -> None:
        self.push(Voice(state=self.state).model_dump())

    async def start(self) -> None:
        if self.handle is None or self.settings.voice_stack == "clips":
            return
        if self.factory is None and not await asyncio.to_thread(model_paths_ready, self.settings):
            return
        self._closing = False
        self._spawn()
        self._monitor = asyncio.create_task(self._supervise())

    def _spawn(self) -> None:
        self.generation += 1
        # The main process keeps the recent frames. Only one is handed off at a time,
        # so the multiprocessing queue's feeder cannot race with dropping the oldest.
        self.incoming = self.context.Queue(maxsize=1)
        self.events = self.context.Queue(maxsize=EVENTS)
        self.process = self.context.Process(
            target=run_worker,
            args=(
                self.generation,
                self.incoming,
                self.events,
                self.factory or load_voice_models,
                self.settings,
            ),
            daemon=True,
        )
        self._last_turn = 0
        self._started_at = self._last_heartbeat = self.clock()
        self._retry_at = None
        try:
            self.process.start()
        except (OSError, RuntimeError):
            self.process = None
            self._close_queues()
            self._retry_at = self.clock() + self._backoff
            self._backoff = min(self._backoff * 2, 30)
        if self.state != "restarting":
            self._state("restarting")

    async def _supervise(self) -> None:
        while not self._closing:
            await self.poll()
            await asyncio.sleep(POLL_SECONDS)

    async def poll(self) -> None:
        now = self.clock()
        if self.process is None:
            if self._retry_at is not None and now >= self._retry_at and not self._closing:
                self._spawn()
            return
        alive = self.process.is_alive()
        for _ in range(EVENTS):
            try:
                event = self.events.get_nowait()
            except Empty:
                break
            if event["generation"] != self.generation:
                continue
            kind = event["kind"]
            if kind == "unavailable":
                self._clear_pending()
                self._state("unavailable")
                await self._retire()
                return
            if not alive:
                continue
            if kind in {"ready", "heartbeat"}:
                self._last_heartbeat = now
                if kind == "ready":
                    self._ready = True
                    self._state("idle")
                elif self._ready:
                    # A generation that survives warm-up and a heartbeat is healthy.
                    self._backoff = 1
            elif kind == "error":
                alive = False
            elif self._ready and self.session is not None and event["session"] == self.session:
                self._on_session_event(event, now)

        startup_expired = not self._ready and now - self._started_at >= STARTUP_TIMEOUT
        if not alive or startup_expired or now - self._last_heartbeat >= HEARTBEAT_TIMEOUT:
            self._ready = False
            self._open_turn = None
            self._talk_at = None
            self._clear_pending()
            self._state("restarting")
            await self._retire()
            self._retry_at = now + self._backoff
            self._backoff = min(self._backoff * 2, 30)
            return
        if self._open_turn is not None and now >= self._open_turn[1]:
            self._open_turn = None
            if self.state == "thinking":
                self._state("idle")
        if self._ready and self.pending:
            while self.pending and self.pending[0].audio is not None and self.pending[0].at < now - 1:
                self._discard_packet()
            if self.pending:
                try:
                    self.incoming.put_nowait(self.pending[0])
                except Full:
                    return
                self._pending_frames -= self.pending.popleft().audio is not None

    async def close(self) -> None:
        self._closing = True
        self._retry_at = None
        self.session = None
        self.stream_started = False
        if self._monitor is not None:
            await self._monitor
            self._monitor = None
        await self._retire(graceful=True)
        self._clear_pending()
        if self._commands:
            await asyncio.gather(*self._commands)
        self.state = "unavailable"

    def _close_queues(self) -> None:
        for channel in (self.incoming, self.events):
            if channel is not None and hasattr(channel, "close"):
                channel.cancel_join_thread()
                channel.close()
        self.incoming = self.events = None

    async def _retire(self, *, graceful: bool = False) -> None:
        process, self.process = self.process, None
        self._ready = False
        if process is not None:
            if graceful and process.is_alive():
                with suppress(Full):
                    self.incoming.put_nowait(None)
                await asyncio.to_thread(process.join, 0.3)
            if process.is_alive():
                with suppress(ProcessLookupError):
                    process.kill()
            await asyncio.to_thread(process.join, 0.5)
            if not process.is_alive():
                process.close()
        self._close_queues()

    def open_stream(self) -> int | None:
        if self.session is not None:
            return None
        self._session_count += 1
        self.session = self._session_count
        self._sequence = 0
        self._talk_at = None
        self._phone_speaking = False
        self._speaking = self._laptop_speaking
        self._open_turn = None
        return self.session

    def confirm_stream(self) -> None:
        self.stream_started = True
        self.announce()

    def close_stream(self, session: int) -> None:
        if self.session != session:
            return
        self.session = None
        self.stream_started = False
        self._phone_speaking = False
        self._speaking = self._laptop_speaking
        self._open_turn = None
        self._clear_pending()
        if self._ready:
            # Reset speech and wake state even if another headset never connects.
            self.pending.append(VoiceInput(0, self.clock()))
            self._state("idle")

    def _clear_pending(self) -> None:
        self.pending.clear()
        self._pending_frames = 0

    def _discard_packet(self) -> None:
        if self.pending.popleft().audio is not None:
            self._pending_frames -= 1
            self.dropped_frames += 1

    def frame(self, audio: bytes) -> None:
        if self.session is None:
            return
        self._sequence += 1
        while self._pending_frames >= AUDIO_FRAMES:
            self._discard_packet()
        self._pending_frames += 1
        self.pending.append(
            VoiceInput(self.session, self.clock(), self._speaking, self._talk_at, audio, self._sequence)
        )

    def _push_control(self, now: float) -> None:
        if self.session is None:
            return
        if self.pending and self.pending[-1].audio is None:
            self.pending.pop()
        self.pending.append(VoiceInput(self.session, now, self._speaking, self._talk_at))

    def set_laptop_speaking(self, speaking: bool) -> None:
        self._laptop_speaking = speaking
        self._speaking = self._phone_speaking or self._laptop_speaking
        self._push_control(self.clock())

    def open_follow_up(self) -> None:
        if self.session is None:
            return
        now = self.clock()
        self._talk_at = now
        self._push_control(now)

    def control(self, kind: str) -> None:
        if self.session is None:
            return
        now = self.clock()
        if kind == "talk":
            self.on_barge_in()
            self._talk_at = now
        else:
            self._phone_speaking = kind == "speaking"
            self._speaking = self._phone_speaking or self._laptop_speaking
        self._push_control(now)

    def _on_session_event(self, event: dict, now: float) -> None:
        kind = event["kind"]
        if kind in {"idle", "listening"}:
            if kind == "listening":
                self.on_barge_in()
            self._state(kind)
            return
        turn, expires = event["turn"], event["expires_at"]
        if now >= expires:
            return
        if kind == "thinking" and turn > self._last_turn:
            self._last_turn = turn
            self._open_turn = (turn, expires)
            self._state("thinking")
        elif kind == "command" and self._open_turn == (turn, expires):
            self._open_turn = None
            self._dispatch(event)

    def _dispatch(self, event: dict) -> None:
        text = event["text"]
        if len(self._commands) >= MAX_PENDING_COMMANDS:
            if len(self._commands) > MAX_PENDING_COMMANDS or not rules.cancels_teaching(text, bare=True):
                self._state("idle")
                return
        task = asyncio.create_task(self._reply(event, self._activity))
        self._commands.add(task)
        task.add_done_callback(self._commands.discard)

    async def _reply(self, event: dict, activity: int) -> None:
        generation, session = event["generation"], event["session"]
        if (
            self.handle is None
            or not self._ready
            or (generation, session) != (self.generation, self.session)
            or self.clock() >= event["expires_at"]
        ):
            return

        try:
            reply = await self.handle(event["text"], event["proposal"])
            if self._ready and (generation, session) == (self.generation, self.session):
                handled_by_laptop = bool(
                    self.speak_reply is not None and reply.speak and self.speak_reply(reply)
                )
                self.push(
                    Assistant(
                        reply=reply.reply,
                        heard=event["text"],
                        speak=False if handled_by_laptop else reply.speak,
                        confirm=True if (reply.confirm and not handled_by_laptop) else None,
                        source=reply.source,
                        trained_by=reply.trained_by,
                    ).model_dump(exclude_none=True)
                )
        except Exception:
            if self._ready and (generation, session) == (self.generation, self.session):
                fallback = Reply("The brain could not answer this request.")
                handled_by_laptop = bool(self.speak_reply is not None and self.speak_reply(fallback))
                self.push(
                    Assistant(
                        reply=fallback.reply,
                        heard=event["text"],
                        speak=not handled_by_laptop,
                    ).model_dump(exclude_none=True)
                )
        finally:
            if "timings" in event:
                times = event["timings"]
                marks = (times["wake"], times["end"], times["text"], times["proposal"], self.clock())
                wake_to_end, end_to_text, text_to_proposal, proposal_to_reply = (
                    round(max(0, finish - start) * 1_000)
                    for start, finish in zip(marks, marks[1:], strict=False)
                )
                print(
                    f"voice ms wake_to_end={wake_to_end} end_to_text={end_to_text} "
                    f"text_to_proposal={text_to_proposal} proposal_to_reply={proposal_to_reply}",
                    flush=True,
                )
            if self._ready and self._activity == activity:
                self._state("idle")
