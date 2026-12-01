"""Save live sightings on a separate worker with no backlog of pictures."""

import logging
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from typing import TypeVar

import numpy as np

from zen_glasses.api.messages import Detections
from zen_glasses.memory.store import MemoryStore, NewSession, SeenItem

logger = logging.getLogger(__name__)
Result = TypeVar("Result")
PERSON_SIGHTING_MODEL = "sface"


@dataclass
class LiveSession:
    started_at: datetime
    device: str = ""
    scheduled: bool = False
    id: int | None = None  # Read and written only by the memory worker.


class LiveMemory:
    def __init__(self, store: MemoryStore):
        self.store = store
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sightings")
        self._lock = Lock()
        # The executor runs in order. Its last submitted job represents all work still waiting.
        self._job: Future | None = None
        self._closing = False
        self._session: LiveSession | None = None  # Owned by the memory worker.

    def save_after_send(
        self,
        session: LiveSession,
        device: str,
        picture: np.ndarray,
        detections: Detections,
        model: str,
        seen_at: datetime,
    ) -> None:
        sightings = tuple(
            (
                SeenItem(item.entity_id, item.confidence, tuple(item.box)),
                PERSON_SIGHTING_MODEL if item.type == "person" else model,
            )
            for item in detections.items
            if item.state == "confirmed" and item.entity_id is not None
        )
        if not sightings:
            return
        with self._lock:
            if self._closing or (self._job is not None and not self._job.done()):
                return
            session.scheduled = True
            self._job = self._executor.submit(self._save, session, device, picture, sightings, seen_at)

    def _save(self, session, device, picture, sightings, seen_at) -> None:
        # Forget uses this list to find every saved picture that showed the person.
        others = tuple(item for item, _ in sightings)
        for item, model in sightings:
            try:
                sighting = self.store.save_sighting(
                    item,
                    frame=picture,
                    seen_at=seen_at,
                    session=session.id
                    if session.id is not None
                    else NewSession(device, "headset", session.started_at),
                    model=model,
                    others=others,
                )
                if sighting is not None:
                    session.id = sighting.session_id
                    self._session = session
            except Exception as exc:
                logger.error("Memory save failed: %s", type(exc).__name__)

    def disconnect(self, session: LiveSession, ended_at: datetime) -> None:
        with self._lock:
            if session.scheduled and not self._closing:
                # Session ends can wait behind a save. The next sighting is never queued.
                self._job = self._executor.submit(self._end_session, session, ended_at)

    def save_enrolment(self, write: Callable[[], int]) -> Future[int]:
        return self.submit(write)

    def clear_deleted_session(self, session_ids: tuple[int, ...]) -> None:
        if self._session is not None and self._session.id in session_ids:
            self._session.id = None

    def submit(self, write: Callable[[], Result]) -> Future[Result]:
        with self._lock:
            if self._closing:
                raise RuntimeError("Memory is closing.")
            job = self._executor.submit(write)
            self._job = job
            return job

    def _end_session(self, session: LiveSession, ended_at: datetime) -> None:
        if self._session is session:
            self._session = None
        if session.id is not None:
            try:
                self.store.end_session(session.id, ended_at)
            except Exception as exc:
                logger.error("Memory session end failed: %s", type(exc).__name__)

    def close(self) -> None:
        with self._lock:
            self._closing = True
        self._executor.shutdown(wait=True)
        self.store.close()
