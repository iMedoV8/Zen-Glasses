"""Teach items and people without HTTP or SQL."""

import asyncio
import logging
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import asdict, dataclass, field, replace
from threading import Event, Lock
from time import monotonic
from typing import ClassVar
from unicodedata import category
from uuid import uuid4

import numpy as np

from zen_glasses.memory.store import MemoryStore, NameTaken, NewExample, clean_name
from zen_glasses.perception.faces import FACE_MODEL_FAILURE, FACE_TIMEOUT, FaceCapture, FaceCaptureUpdate
from zen_glasses.perception.fingerprints import FACE_EXAMPLES, read_face_fingerprint, read_fingerprint
from zen_glasses.perception.pipeline import ModelNotReady, PerceptionPipeline
from zen_glasses.perception.teaching import MODEL_FAILURE, Capture, CaptureUpdate, TeachingHint

logger = logging.getLogger(__name__)
WANTED = 10
HISTORY = 20
DISCONNECTED = "The headset disconnected. Try again."
SAVE_FAILED = "I could not save the item. Try again."
CLOSED = "Teaching stopped when the brain closed."
FORGOTTEN = "Teaching stopped. Try again."
PERSON_KIND_ERROR = "A person does not have a kind."
CANCELLED = "Teaching cancelled."
_HINT_MESSAGES: dict[TeachingHint, str] = {
    "too_small": "Hold it closer.",
    "blurry": "Hold it still.",
    "same_view": "Turn it a little.",
    "lost": "Put it back on the dot.",
    "two_items": "Put just that item back on the dot.",
}


class TeachingBusy(ValueError):
    """Only one item or person can be taught at once."""


class MissingItem(ValueError):
    """There is no matching entity to add examples to."""


@dataclass(frozen=True)
class Status:
    id: str
    status: str = "collecting"
    message: str = "Keep the item in view and turn it slowly."
    collected: int = 0
    wanted: int = WANTED
    entity_id: int | None = None
    hint: ClassVar[TeachingHint | None] = None


@dataclass(frozen=True)
class _HintStatus(Status):
    """The live status carries a hint without adding a field to the REST status."""

    hint: TeachingHint | None = None


@dataclass
class _Starting:
    capture: Capture
    type: str
    existing_id: int | None = None
    forgotten_ids: set[int] = field(default_factory=set)
    stop_message: str = DISCONNECTED
    done: asyncio.Event = field(default_factory=asyncio.Event)


@dataclass
class _Teaching:
    capture: Capture
    type: str
    name: str
    existing_id: int | None
    status: Status
    examples: list[NewExample] = field(default_factory=list)
    fingerprints: list[bytes] = field(default_factory=list)
    bound_id: int | None = None
    hint: TeachingHint | None = None
    guidance: str = Status.message


def _kind_from_name(name: str) -> str:
    end = len(name)
    while end and not name[end - 1].isalnum() and not category(name[end - 1]).startswith("M"):
        end -= 1
    if end:
        word = name[:end].split()[-1]
        for index, letter in enumerate(word):
            if letter.isalnum():
                return word[index:].casefold()
    raise ValueError("Enter a kind or include a word in the item name.")


class ItemEnrolments:
    """The event loop owns the statuses. The picture and memory workers return results to it."""

    def __init__(
        self,
        pipeline: PerceptionPipeline,
        store: MemoryStore,
        submit: Callable[[Callable[[], int]], Future[int]],
        *,
        clock: Callable[[], float] = monotonic,
    ):
        self.pipeline = pipeline
        self.store = store
        self.submit = submit
        self.clock = clock
        self.notify: Callable[[Status], None] = lambda _: None
        self._connection: Event | None = None
        self._starting: _Starting | None = None
        self._early: list[CaptureUpdate] = []
        self._active: _Teaching | None = None
        self._results: dict[str, Status] = {}
        self._timer: asyncio.TimerHandle | None = None
        self._saves: set[asyncio.Task] = set()
        self._cleanups: set[asyncio.Task] = set()
        self._closing = False
        self.resetting = False
        self.word_guard: Lock | None = None

    def teaching_busy(self) -> bool:
        """Called by video while it holds the word guard."""
        return self._starting is not None or self._active is not None or bool(self._cleanups)

    def connected(self) -> Event:
        self._connection = Event()
        return self._connection

    def disconnected(self, connection: Event) -> None:
        connection.set()
        if self._connection is connection:
            self._connection = None
            if self._starting is not None:
                self._starting.capture.cancelled.set()
            teaching = self._active
            if teaching is not None:
                teaching.capture.cancelled.set()
                if teaching.status.status == "collecting":
                    self._finish(teaching, DISCONNECTED)

    def forget(self, entity_id: int | None) -> None:
        starting = self._starting
        if starting is not None:
            if entity_id is None or starting.existing_id == entity_id:
                starting.stop_message = FORGOTTEN
                starting.capture.cancelled.set()
            elif starting.existing_id is None:
                # The name lookup can already have read this entity without returning to the loop.
                starting.forgotten_ids.add(entity_id)
        teaching = self._active
        if teaching is not None and (
            entity_id is None or entity_id in (teaching.existing_id, teaching.bound_id)
        ):
            self._finish(teaching, FORGOTTEN, remember=False)
        if entity_id is None:
            self._results.clear()
        else:
            self._results = {
                key: status for key, status in self._results.items() if status.entity_id != entity_id
            }

    def start_allowed(self) -> bool:
        return (
            not self._closing
            and not self.resetting
            and self.store.is_open
            and self.pipeline.detector is not None
            and bool(self.pipeline.models)
            and all(model.model_key for model in self.pipeline.models.values())
        )

    async def start(
        self,
        name: str,
        type: str,
        *,
        kind: str | None = None,
        track_id: int | None = None,
        add_to_existing: bool = False,
    ) -> Status:
        if type not in ("item", "person"):
            raise ValueError("Choose an item or a person to teach.")
        if type == "person" and kind is not None:
            raise ValueError(PERSON_KIND_ERROR)
        if not self.start_allowed() or (
            type == "person"
            and (self.pipeline.faces is None or self.pipeline.active_slot not in self.pipeline.models)
        ):
            raise ModelNotReady
        self._expire()
        busy = self._active or self._starting
        if busy is not None:
            raise TeachingBusy(f"One {busy.type} is already being taught.")
        name = clean_name(name)
        if kind is not None:
            try:
                kind = clean_name(kind).casefold()
            except ValueError:
                raise ValueError("An item kind must be 1–60 characters with no control characters.") from None
        capture = (
            FaceCapture(self.clock)
            if type == "person"
            else Capture(self.clock, allow_kind_switch=not add_to_existing)
        )
        starting = _Starting(capture, type)
        guard = self.word_guard
        if guard is not None and not guard.acquire(blocking=False):
            raise TeachingBusy("Video is setting its search words. Try again.")
        self._starting = starting
        try:
            name = await self._register(starting, self._connection, name, kind, track_id, add_to_existing)
            if capture.cancelled.is_set():
                raise ValueError(starting.stop_message)
            status = Status(f"en_{uuid4().hex}")
            if type == "person":
                status = replace(status, message="Keep the face in view.", wanted=FACE_EXAMPLES)
            self._active = _Teaching(capture, type, name, starting.existing_id, status)
            self._schedule_timeout(capture.seconds_left())
            self.notify(status)
            for update in self._early:
                self.picture(update)
            return status
        except BaseException as exc:
            capture.cancelled.set()
            self._clear_capture(capture, refresh=starting.stop_message != FORGOTTEN)
            if isinstance(exc, ValueError) and starting.stop_message in (FORGOTTEN, CANCELLED):
                raise ValueError(starting.stop_message) from None
            raise
        finally:
            self._starting = None
            self._early.clear()
            if guard is not None:
                guard.release()
            starting.done.set()

    async def _register(self, starting, connection, name, kind, track_id, add_to_existing) -> str:
        existing = await asyncio.to_thread(self.store.get_entity_by_name, name)
        starting.existing_id = existing.id if existing is not None else None
        if starting.existing_id in starting.forgotten_ids:
            starting.stop_message = FORGOTTEN
        if starting.stop_message == FORGOTTEN or starting.capture.cancelled.is_set():
            raise ValueError(starting.stop_message)
        if existing is not None:
            if not add_to_existing or existing.type != starting.type:
                raise NameTaken("That name is already in use.")
            name = existing.name
        elif add_to_existing:
            raise MissingItem(f"No {starting.type} has that name.")
        if starting.type == "person":
            await asyncio.to_thread(self.pipeline.start_face_capture, starting.capture, connection, track_id)
            return name
        if existing is not None:
            if not existing.kind:
                raise ValueError("That item has no detector kind.")
            if kind is not None and kind != existing.kind.casefold():
                raise ValueError("Use the existing item's kind when adding examples.")
            kind = existing.kind
        if kind is None and track_id is None:
            kind = _kind_from_name(name)
        await asyncio.to_thread(self.pipeline.start_capture, starting.capture, connection, kind, track_id)
        return name

    def cancel(self, enrolment_id: str | None = None) -> bool:
        self._expire()
        teaching = self._active
        if teaching is not None:
            if teaching.type != "item" or enrolment_id not in (None, teaching.status.id):
                return False
            if teaching.capture.cancel_item():
                self._finish(teaching, CANCELLED)
                return True
        elif enrolment_id is None and self._starting is not None and self._starting.type == "item":
            starting = self._starting
            if not starting.capture.cancelled.is_set():
                starting.stop_message = CANCELLED
                starting.capture.cancel_item()
                print(f"teaching ended: cancelled {starting.capture.counts()}", flush=True)
                return True
        return False

    def get(self, enrolment_id: str) -> Status | None:
        self._expire()
        if self._active is not None and self._active.status.id == enrolment_id:
            return self._active.status
        return self._results.get(enrolment_id)

    def _schedule_timeout(self, left: float | None) -> None:
        if self._timer is not None:
            self._timer.cancel()
        delay = 0.25 if left is None else max(0, left)
        self._timer = asyncio.get_running_loop().call_later(delay, self._check_timeout)

    def _check_timeout(self) -> None:
        self._timer = None
        self._expire()
        teaching = self._active
        if teaching is not None and teaching.status.status == "collecting":
            self._schedule_timeout(teaching.capture.seconds_left())

    def _expire(self) -> None:
        teaching = self._active
        if teaching is not None and teaching.status.status == "collecting":
            left = teaching.capture.seconds_left()
            if left is not None and left <= 0:
                message = FACE_TIMEOUT if teaching.type == "person" else teaching.capture.timeout_message()
                self._finish(teaching, message)

    def picture(self, update: CaptureUpdate | None) -> None:
        if update is None:
            return
        face_update = isinstance(update, FaceCaptureUpdate)
        if face_update != isinstance(update.capture, FaceCapture):
            return
        if face_update:
            if update.capture.stopped():
                return
            self._expire()
        teaching = self._active
        if teaching is None and self._starting is not None and update.capture is self._starting.capture:
            self._early.append(update)
        if (
            teaching is None
            or teaching.capture is not update.capture
            or teaching.status.status != "collecting"
        ):
            return
        if update.error is not None:
            self._finish(teaching, update.error)
            return
        if not face_update and (update.hint != teaching.hint or update.previous_kind is not None):
            if update.previous_kind is not None:
                teaching.guidance = (
                    f"I can't see a {update.previous_kind}, so I'm learning the {update.capture.kind} "
                    f"on the dot as {teaching.name}."
                )
            teaching.hint = update.hint
            message = _HINT_MESSAGES[update.hint] if update.hint is not None else teaching.guidance
            teaching.status = replace(teaching.status, message=message)
            if update.example is None:  # A kept picture sends one message below, with its new count.
                self.notify(_HintStatus(**asdict(teaching.status), hint=update.hint))
        if face_update:
            if not isinstance(update.fingerprint, bytes):
                return
            teaching.fingerprints.append(update.fingerprint)
            collected = len(teaching.fingerprints)
        elif update.example is not None:
            teaching.examples.append(update.example)
            collected = len(teaching.examples)
            self._schedule_timeout(teaching.capture.seconds_left())
        else:
            return
        teaching.status = replace(teaching.status, collected=collected)
        if collected == teaching.status.wanted:
            teaching.capture.complete.set()
            if self._timer is not None:
                self._timer.cancel()
            teaching.status = replace(
                teaching.status, status="saving", message=f"Saving the {teaching.type}."
            )
            # The worker owns the batch now. Forget can clear the capture without changing its input.
            fingerprints, teaching.fingerprints = teaching.fingerprints, []
            self.notify(teaching.status)
            save = asyncio.create_task(self._save(teaching, fingerprints))
            self._saves.add(save)
            save.add_done_callback(self._saves.discard)
        elif teaching.type == "item":
            # One message per item picture, so the 7/10 count moves (408).
            self.notify(_HintStatus(**asdict(teaching.status), hint=teaching.hint))

    def recognition_failed(self, connection: Event) -> None:
        if self._connection is connection:
            teaching = self._active
            if teaching is not None and teaching.status.status == "collecting":
                self._finish(teaching, FACE_MODEL_FAILURE if teaching.type == "person" else MODEL_FAILURE)
            elif self._starting is not None:
                capture = self._starting.capture
                if isinstance(capture, FaceCapture):
                    self._early.append(FaceCaptureUpdate(capture, error=FACE_MODEL_FAILURE))
                else:
                    self._early.append(CaptureUpdate(capture, error=MODEL_FAILURE))

    async def _save(self, teaching: _Teaching, fingerprints: list[bytes]) -> None:
        if self._active is not teaching:
            return
        try:
            entity_id = await asyncio.wrap_future(self.submit(lambda: self._write(teaching, fingerprints)))
        except NameTaken:
            self._finish(teaching, "That name is already in use.")
        except Exception:
            if teaching.capture.cancelled.is_set():
                message = CLOSED if teaching.type == "person" and self._closing else DISCONNECTED
            else:
                message = (
                    "I could not save the person. Try again." if teaching.type == "person" else SAVE_FAILED
                )
            self._finish(teaching, message)
        else:
            self._finish(teaching, f"The {teaching.type} is learned.", entity_id)

    def _write(self, teaching: _Teaching, fingerprints: list[bytes]) -> int:
        # The pipeline and store locks are never held together. Either may take a capture lock inside it,
        # but a capture lock never takes another lock.
        if teaching.type == "person":
            return self._write_person(teaching, fingerprints)
        models = self.pipeline.models_by_key()
        vectors = {
            key: np.stack(
                [
                    read_fingerprint(fingerprints[key][1], model.gallery.dim)
                    for _, fingerprints in teaching.examples
                ]
            )
            for key, model in models.items()
        }
        prepared = self.pipeline.prepare_item(teaching.name, teaching.capture.kind, vectors)
        if teaching.capture.cancelled.is_set():
            raise ValueError(DISCONNECTED)
        entity = self.store.save_examples(
            teaching.name,
            teaching.capture.kind,
            teaching.existing_id,
            teaching.examples,
            bind_entity=prepared.bind,
            may_commit=teaching.capture.begin_item_commit,
        )
        self.pipeline.publish_item(prepared)
        return entity.id

    def _write_person(self, teaching: _Teaching, fingerprints: list[bytes]) -> int:
        prepared = self.pipeline.prepare_person(
            teaching.name, [read_face_fingerprint(blob) for blob in fingerprints]
        )
        if teaching.capture.cancelled.is_set():
            raise ValueError(DISCONNECTED)

        def bind(entity_id: int) -> None:
            prepared.bind(entity_id)
            teaching.bound_id = entity_id

        entity = self.store.save_person(
            teaching.name,
            teaching.existing_id,
            prepared.model_key,
            fingerprints,
            bind_entity=bind,
            may_commit=lambda: not teaching.capture.cancelled.is_set(),
        )
        # A queued forget runs on this worker after both the commit and the live update.
        self.pipeline.publish_person(prepared)
        return entity.id

    def _finish(
        self, teaching: _Teaching, message: str, entity_id: int | None = None, *, remember: bool = True
    ) -> None:
        if self._active is not teaching:
            return
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        teaching.capture.cancelled.set()
        if teaching.type == "item":
            outcome = (
                "learned" if entity_id is not None else "cancelled" if message == CANCELLED else "failed"
            )
            print(f"teaching ended: {outcome} {teaching.capture.counts()}", flush=True)
        teaching.fingerprints.clear()
        # Forget refreshes the words after its file job.
        self._clear_capture(teaching.capture, refresh=remember)
        self._active = None
        status = replace(
            teaching.status,
            status="learned" if entity_id is not None else "failed",
            message=message,
            entity_id=entity_id,
        )
        if remember:
            self._results[status.id] = status
            if len(self._results) > HISTORY:
                del self._results[next(iter(self._results))]
        self.notify(status)

    def _clear_capture(self, capture: Capture, *, refresh: bool = True) -> None:
        task = asyncio.create_task(asyncio.to_thread(self._clear_prompts, capture, refresh))
        self._cleanups.add(task)
        task.add_done_callback(self._cleanups.discard)

    def _clear_prompts(self, capture: Capture, refresh: bool) -> None:
        try:
            self.pipeline.clear_capture(capture, refresh=refresh)
        except Exception:
            logger.error("Could not reset the detector words.")

    async def close(self) -> None:
        self._closing = True
        starting = self._starting
        if starting is not None:
            starting.capture.cancelled.set()
            await starting.done.wait()
        teaching = self._active
        if teaching is not None:
            if teaching.status.status == "collecting":
                self._finish(teaching, CLOSED)
            elif teaching.type == "person":
                teaching.capture.cancelled.set()
        if self._saves:
            await asyncio.shield(asyncio.gather(*self._saves))
        if self._cleanups:
            await asyncio.gather(*self._cleanups)
