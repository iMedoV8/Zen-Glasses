"""Speak Zen replies from the Mac laptop speaker when voice_output is 'laptop'."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from typing import Any, Literal
from unicodedata import category

logger = logging.getLogger(__name__)

MAX_SPEECH_CHARS = 500
DEFAULT_BINARY = "/usr/bin/say"
DEFAULT_RATE = 195
SpeakerState = Literal["speaking", "quiet"]
ProcessRunner = Callable[[list[str]], Awaitable[Any]]


def sanitize_speech(text: str) -> str:
    """Remove control characters and macOS say directives before speaking."""
    cleaned = "".join(
        " " if char in ("\r", "\n", "\t") else "" if category(char) in ("Cc", "Cs") else char for char in text
    )
    while "[[" in cleaned:
        cleaned = cleaned.replace("[[", "[ [")
    return " ".join(cleaned.split())[:MAX_SPEECH_CHARS]


async def _default_runner(command: list[str]) -> asyncio.subprocess.Process:
    return await asyncio.create_subprocess_exec(  # noqa: S603 - Fixed macOS say executable with '--' separator.
        *command,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )


class LaptopSpeaker:
    """Run one macOS `say` utterance at a time, cancelling cleanly on overlap or barge-in."""

    def __init__(
        self,
        *,
        binary: str = DEFAULT_BINARY,
        rate: int = DEFAULT_RATE,
        on_state: Callable[[SpeakerState], None] | None = None,
        runner: ProcessRunner | None = None,
    ):
        self._binary = binary
        self._rate = rate
        self._on_state = on_state
        self._runner = runner
        self._generation = 0
        self._speaking = False
        self._closed = False
        self._active_task: asyncio.Task[None] | None = None
        self._current_proc: Any = None
        self._tasks: set[asyncio.Task[None]] = set()

    def set_on_state(self, callback: Callable[[SpeakerState], None] | None) -> None:
        self._on_state = callback

    def _available(self) -> bool:
        return self._runner is not None or Path(self._binary).is_file()

    def _emit_state(self, state: SpeakerState) -> None:
        if self._on_state is not None:
            self._on_state(state)

    def _cancel_active(self) -> None:
        proc = self._current_proc
        if proc is not None and proc.returncode is None:
            with suppress(ProcessLookupError):
                proc.terminate()
        task = self._active_task
        self._active_task = None
        if task is not None and not task.done():
            task.cancel()

    def speak(self, text: str, *, on_done: Callable[[], None] | None = None) -> None:
        if self._closed or not self._available():
            return
        clean = sanitize_speech(text)
        if not clean:
            return
        self._generation += 1
        generation = self._generation
        self._cancel_active()
        if not self._speaking:
            self._speaking = True
            self._emit_state("speaking")
        task = asyncio.create_task(self._run(generation, clean, on_done))
        self._active_task = task
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def stop(self) -> None:
        self._generation += 1
        self._cancel_active()
        if self._speaking:
            self._speaking = False
            self._emit_state("quiet")

    async def close(self) -> None:
        self._closed = True
        still_running = (
            self._active_task is not None
            and not self._active_task.done()
            and (self._current_proc is None or self._current_proc.returncode is None)
        )
        if still_running:
            self.stop()
        if self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    async def _run(self, generation: int, clean: str, on_done: Callable[[], None] | None) -> None:
        command = [self._binary, "-r", str(self._rate), "--", clean]
        spawn = self._runner or _default_runner
        proc = None
        completed = False
        try:
            proc = await spawn(command)
            if generation != self._generation:
                return
            self._current_proc = proc
            returncode = await proc.wait()
            completed = returncode == 0 and generation == self._generation
        except asyncio.CancelledError:
            raise
        except OSError:
            logger.warning("Laptop speaker could not start %s.", self._binary)
        finally:
            if proc is not None and proc.returncode is None:
                with suppress(ProcessLookupError):
                    proc.terminate()
                try:
                    await asyncio.wait_for(proc.wait(), timeout=0.5)
                except TimeoutError:
                    with suppress(ProcessLookupError):
                        proc.kill()
                    with suppress(Exception):
                        await proc.wait()
            if self._current_proc is proc:
                self._current_proc = None
            if generation == self._generation and self._speaking:
                self._speaking = False
                self._emit_state("quiet")
        if completed and on_done is not None:
            on_done()
