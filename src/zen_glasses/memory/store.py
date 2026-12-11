"""Local memory. The store owns a SQLite connection shared by its callers."""

import logging
import os
import sqlite3
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta, tzinfo
from pathlib import Path
from threading import Condition, Lock
from unicodedata import category, normalize

import numpy as np

from zen_glasses.memory.database import MemoryStartError, lock_data_dir, open_database, write_transaction
from zen_glasses.memory.snapshots import Closeups, Snapshots
from zen_glasses.perception.fingerprints import FACE_EXAMPLES, read_face_fingerprint
from zen_glasses.reminders.records import Delivery, ReminderRecord, ReminderStatus, RequestStatus

logger = logging.getLogger(__name__)
MAX_VIEWS = 50
MIN_SIGHTING_GAP = timedelta(seconds=10)
RETENTION = timedelta(days=7)
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
Box = tuple[float, float, float, float]
NewExample = tuple[bytes, dict[str, tuple[str, bytes]]]  # JPEG, then model key -> (name, fingerprint)


class NameTaken(ValueError):
    """This name already belongs to an entity."""


class ItemFull(ValueError):
    """The new views would put an item over its limit."""

    @classmethod
    def for_item(cls, name: str) -> "ItemFull":
        return cls(
            f"{name} already has {MAX_VIEWS} views, the most it can keep. "
            "Forget it and teach it again to start fresh."
        )


@dataclass(frozen=True)
class Entity:
    id: int
    name: str
    type: str
    kind: str | None
    detector_prompt: str | None
    lookalike_group: str | None


@dataclass(frozen=True)
class ForgetPreview:
    name: str | None
    type: str | None
    counts: dict[str, int]


@dataclass(frozen=True)
class ForgetResult:
    type: str | None
    counts: dict[str, int]
    paths: tuple[str, ...]
    reminder_ids: tuple[int, ...]
    session_ids: tuple[int, ...]


@dataclass(frozen=True)
class _ForgetSelection:
    entity: Entity | None
    counts: dict[str, int]
    paths: tuple[str, ...]
    reminder_ids: tuple[int, ...]
    pictureless_ids: tuple[int, ...]


@dataclass(frozen=True)
class SeenItem:
    entity_id: int
    confidence: float
    box: Box


@dataclass(frozen=True)
class NewVideoSighting:
    item: SeenItem
    frame: np.ndarray
    video_time: float
    others: tuple[SeenItem, ...] = ()


@dataclass(frozen=True)
class VideoRecord:
    id: str
    status: str  # "queued" until the search ends; live progress is kept only in memory
    session_id: int | None


@dataclass(frozen=True)
class NewSession:
    device: str
    mode: str
    started_at: datetime


@dataclass(frozen=True)
class CaptureSession(NewSession):
    id: int
    ended_at: datetime | None


@dataclass(frozen=True)
class Sighting:
    id: int
    entity_id: int
    session_id: int
    seen_at: datetime
    confidence: float
    box: Box
    snapshot_path: str
    model: str
    video_offset: float | None
    other_entity_ids: tuple[int, ...]


@dataclass(frozen=True)
class LastSeen:
    entity: Entity
    sighting: Sighting | None
    answer: str


@dataclass(frozen=True)
class PersonSeen:
    entity_id: int
    name: str
    first_seen: datetime
    last_seen: datetime


def _named(entity: Entity) -> str:
    """Say "the charger", but "Sara's bottle", "my keys" and "Omar" without "the"."""
    first = entity.name.split()[0].casefold()
    if entity.type == "person" or first in {"the", "my", "our"} or first.endswith(("'s", "’s")):
        return entity.name
    return f"the {entity.name}"


def utc_text(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Use a time with a time zone.")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _centre_distance(first: Box, second: Box) -> float:
    x1, y1, x2, y2 = first
    ox1, oy1, ox2, oy2 = second
    # Compare squared distances between doubled box centres; that gives the same order.
    return (x1 + x2 - ox1 - ox2) ** 2 + (y1 + y2 - oy1 - oy2) ** 2


def _name_key(name: str) -> str:
    return normalize("NFKC", normalize("NFKC", name).casefold())


def clean_name(name: str) -> str:
    if any(category(letter) in {"Cc", "Cs"} for letter in name):
        raise ValueError("An entity name cannot contain control characters or invalid Unicode.")
    name = name.strip()
    if not 1 <= len(name) <= 60:
        raise ValueError("An entity name must be 1–60 characters.")
    return name


def clean_reminder_text(text: str) -> str:
    if any(category(letter) in {"Cc", "Cs"} for letter in text):
        raise ValueError("Reminder text cannot contain control characters or invalid Unicode.")
    text = text.strip()
    if not 1 <= len(text) <= 280:
        raise ValueError("Reminder text must be 1–280 characters.")
    return text


def _reminder(row: sqlite3.Row) -> ReminderRecord:
    return ReminderRecord(
        row["id"],
        row["entity_id"],
        row["text"],
        row["status"],
        bool(row["repeat"]),
        row["created_at"],
        row["delivered_at"],
        row["revision"],
    )


class MemoryStore:
    def __init__(
        self,
        data_dir: Path,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        local_tz: tzinfo | None = None,
    ):
        data_dir = Path(data_dir).absolute()
        self._data_dir = data_dir
        self.clock = clock
        self._local_tz = local_tz
        self._lock = Lock()
        self._idle = Condition(self._lock)
        self._writes = 0
        self._closing = False
        self._snapshots = Snapshots(data_dir)
        self._closeups = Closeups(data_dir)
        self._folder_lock = lock_data_dir(data_dir)
        try:
            self._db = open_database(data_dir)
            try:
                self._clean_up()
            except BaseException:
                self._db.close()
                raise
        except BaseException as exc:
            os.close(self._folder_lock)
            if isinstance(exc, sqlite3.Error):
                raise MemoryStartError(f"Memory clean-up failed ({type(exc).__name__}).") from None
            raise

    def _clean_up(self) -> None:
        cutoff = utc_text(self.clock() - RETENTION)
        with write_transaction(self._db):
            self._db.execute("DELETE FROM sighting WHERE seen_at < ?", (cutoff,))
            # A session says when the glasses were used, so it goes with its last sighting.
            self._db.execute("DELETE FROM capture_session WHERE id NOT IN (SELECT session_id FROM sighting)")
            # A video's results stay together: its job goes only after its last sighting.
            self._db.execute("DELETE FROM video_job WHERE created_at < ? AND session_id IS NULL", (cutoff,))
            self._db.execute("UPDATE video_job SET status = 'failed' WHERE status = 'queued'")
        self._clean_up_files()

    def _clean_up_files(self, paths: tuple[str, ...] = ()) -> dict[str, int]:
        """Sweep unused files after saving. The memory worker serializes this with picture writes."""
        with self._lock:
            snapshots = {
                path
                for (path,) in self._db.execute("SELECT snapshot_path FROM sighting")
                if not path.startswith("removed/")
            }
            closeups = {path for (path,) in self._db.execute("SELECT DISTINCT closeup_path FROM example")}
            folders = {str(id_) for (id_,) in self._db.execute("SELECT id FROM entity")}
        for path in closeups:
            parts = path.split("/")
            if len(parts) == 3 and parts[0] == self._closeups.directory:
                folders.add(parts[1])

        def file_state(path):
            root = path.partition("/")[0]
            if root == self._snapshots.directory:
                return self._snapshots.file_state(path)
            if root == self._closeups.directory:
                return self._closeups.file_state(path)
            return "left"

        before = {path: file_state(path) for path in paths if not path.startswith("removed/")}
        self._snapshots.remove_unreferenced(snapshots)
        self._closeups.remove_unreferenced(closeups, kept_folders=folders)

        counts = {"deleted": 0, "missing": 0, "left": 0}
        for path, state in before.items():
            if state == "missing":
                counts["missing"] += 1
            elif state == "file" and file_state(path) == "missing":
                counts["deleted"] += 1
            else:
                counts["left"] += 1
        return counts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @property
    def data_dir(self) -> Path:
        return self._data_dir

    @property
    def is_open(self) -> bool:
        return self._folder_lock is not None

    def close(self) -> None:
        with self._idle:
            self._closing = True
            self._idle.wait_for(lambda: self._writes == 0)
            if self.is_open:
                try:
                    self._db.close()
                finally:
                    os.close(self._folder_lock)
                    self._folder_lock = None

    def get_setting(self, key: str) -> str | None:
        with self._lock:
            row = self._db.execute("SELECT value FROM app_setting WHERE key = ?", (key,)).fetchone()
        return row["value"] if row is not None else None

    def set_setting(self, key: str, value: str) -> None:
        with self._lock, write_transaction(self._db):
            self._db.execute(
                "INSERT INTO app_setting (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE "
                "SET value = excluded.value",
                (key, value),
            )

    def log_command(self, command: str | None, path: str | None, ok: bool) -> None:
        with self._lock, write_transaction(self._db):
            self._db.execute(
                "INSERT INTO command_log (at, command, path, ok) VALUES (?, ?, ?, ?)",
                (utc_text(self.clock()), command, path, ok),
            )
            self._db.execute(
                "DELETE FROM command_log WHERE id <= (SELECT id FROM command_log ORDER BY id DESC "
                "LIMIT 1 OFFSET 1000)"
            )

    def add_entity(
        self,
        name: str,
        type: str,
        *,
        kind: str | None = None,
        detector_prompt: str | None = None,
        lookalike_group: str | None = None,
    ) -> Entity:
        name = clean_name(name)
        with self._lock, write_transaction(self._db):
            return self._insert_entity(name, type, kind, detector_prompt, lookalike_group)

    def _insert_entity(self, name, type, kind, detector_prompt, lookalike_group) -> Entity:
        entity_id = self._db.execute(
            "SELECT MAX(last_id, COALESCE((SELECT MAX(id) FROM entity), 0)) + 1 FROM entity_counter"
        ).fetchone()[0]
        self._db.execute(
            "INSERT INTO entity (id, name, name_key, type, kind, detector_prompt, lookalike_group) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (entity_id, name, _name_key(name), type, kind, detector_prompt, lookalike_group),
        )
        return Entity(entity_id, name, type, kind, detector_prompt, lookalike_group)

    def get_entity(self, entity_id: int) -> Entity | None:
        with self._lock:
            row = self._db.execute("SELECT * FROM entity WHERE id = ?", (entity_id,)).fetchone()
        return self._entity(row)

    def list_entities(self, entity_type: str | None = None) -> list[Entity]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM entity WHERE ? IS NULL OR type = ? ORDER BY id", (entity_type, entity_type)
            ).fetchall()
        return [self._entity(row) for row in rows]

    def get_entity_by_name(self, name: str) -> Entity | None:
        with self._lock:
            return self._get_by_name(name)

    def _get_by_name(self, name: str) -> Entity | None:
        row = self._db.execute(
            "SELECT * FROM entity WHERE name_key = ?", (_name_key(name.strip()),)
        ).fetchone()
        return self._entity(row)

    @staticmethod
    def _entity(row) -> Entity | None:
        if row is None:
            return None
        return Entity(
            row["id"], row["name"], row["type"], row["kind"], row["detector_prompt"], row["lookalike_group"]
        )

    def _select_forget(self, entity_id: int | None) -> _ForgetSelection | None:
        entity = None
        if entity_id is not None:
            row = self._db.execute("SELECT * FROM entity WHERE id = ?", (entity_id,)).fetchone()
            entity = self._entity(row)
            if entity is None:
                return None

        target = (entity_id, entity_id)
        entity_count = self._db.execute("SELECT COUNT(*) FROM entity").fetchone()[0] if entity is None else 1
        own = self._db.execute(
            "SELECT snapshot_path FROM sighting WHERE ? IS NULL OR entity_id = ? ORDER BY id", target
        ).fetchall()
        examples = self._db.execute(
            "SELECT closeup_path, COUNT(*) FROM example WHERE ? IS NULL OR entity_id = ? "
            "GROUP BY closeup_path ORDER BY closeup_path",
            target,
        ).fetchall()
        face_count = self._db.execute(
            "SELECT COUNT(*) FROM face_example WHERE ? IS NULL OR entity_id = ?", target
        ).fetchone()[0]
        reminders = tuple(
            row[0]
            for row in self._db.execute(
                "SELECT id FROM reminder WHERE ? IS NULL OR entity_id = ? ORDER BY id", target
            )
        )
        others = []
        if entity is not None and entity.type == "person":
            others = self._db.execute(
                "SELECT sighting.id, sighting.snapshot_path FROM sighting "
                "JOIN sighting_other ON sighting.id = sighting_other.sighting_id "
                "WHERE sighting_other.entity_id = ? AND sighting.entity_id != ? "
                "AND sighting.snapshot_path NOT LIKE 'removed/%' ORDER BY sighting.id",
                target,
            ).fetchall()
        candidates = [path for (path,) in own]
        candidates.extend(path for _, path in others)
        candidates.extend(path for path, _ in examples)
        paths = tuple(dict.fromkeys(path for path in candidates if not path.startswith("removed/")))
        counts = {
            "entities": entity_count,
            "fingerprints": sum(count for _, count in examples) + face_count,
            "sightings": len(own),
            "reminders": len(reminders),
            "other_sightings_without_picture": len(others),
        }
        return _ForgetSelection(entity, counts, paths, reminders, tuple(row[0] for row in others))

    def forget_preview(self, entity_id: int | None) -> ForgetPreview | None:
        with self._lock:
            selected = self._select_forget(entity_id)
        if selected is None:
            return None
        entity = selected.entity
        return ForgetPreview(
            entity.name if entity is not None else None,
            entity.type if entity is not None else None,
            {**selected.counts, "files": len(selected.paths)},
        )

    def forget(self, entity_id: int | None) -> ForgetResult | None:
        """Save the database changes and return the paths for the file clean-up."""
        result = None
        with self._lock:
            try:
                with write_transaction(self._db):
                    selected = self._select_forget(entity_id)
                    if selected is None:
                        return None
                    target = (entity_id, entity_id)
                    sessions = tuple(
                        row[0]
                        for row in self._db.execute(
                            "SELECT id FROM capture_session WHERE id NOT IN ("
                            "SELECT session_id FROM sighting WHERE ? IS NOT NULL AND entity_id != ?"
                            ") ORDER BY id",
                            target,
                        )
                    )
                    self._db.executemany(
                        "UPDATE sighting SET snapshot_path = ? WHERE id = ?",
                        [(f"removed/{sighting_id}", sighting_id) for sighting_id in selected.pictureless_ids],
                    )
                    self._db.execute("DELETE FROM entity WHERE ? IS NULL OR id = ?", target)
                    if entity_id is None:
                        self._db.execute("DELETE FROM face_example")
                        self._db.execute("DELETE FROM video_job")
                        self._db.execute("DELETE FROM command_log")
                    self._db.executemany(
                        "DELETE FROM capture_session WHERE id = ?", [(id_,) for id_ in sessions]
                    )
                    result = ForgetResult(
                        selected.entity.type if selected.entity is not None else None,
                        {**selected.counts, "sessions": len(sessions)},
                        selected.paths,
                        selected.reminder_ids,
                        sessions,
                    )
            except BaseException:
                if result is None or self._db.in_transaction:
                    raise
                # A COMMIT error can arrive after the transaction was saved.
                if entity_id is None:
                    remaining = self._db.execute(
                        "SELECT 1 FROM entity UNION ALL SELECT 1 FROM capture_session "
                        "UNION ALL SELECT 1 FROM video_job UNION ALL SELECT 1 FROM face_example "
                        "UNION ALL SELECT 1 FROM command_log LIMIT 1"
                    ).fetchone()
                else:
                    remaining = self._db.execute(
                        "SELECT 1 FROM entity WHERE id = ? "
                        "UNION ALL SELECT 1 FROM face_example WHERE entity_id = ? LIMIT 1",
                        (entity_id, entity_id),
                    ).fetchone()
                if remaining is not None:
                    raise
        return result

    def create_reminder(self, entity_id: int, text: str, repeat: bool = False) -> ReminderRecord | None:
        text = clean_reminder_text(text)
        with self._lock, write_transaction(self._db):
            entity = self._db.execute("SELECT 1 FROM entity WHERE id = ?", (entity_id,)).fetchone()
            if entity is None:
                return None
            row = self._db.execute(
                "INSERT INTO reminder (entity_id, text, status, repeat, created_at) "
                "VALUES (?, ?, 'pending', ?, ?) RETURNING *",
                (entity_id, text, repeat, utc_text(self.clock())),
            ).fetchone()
            return _reminder(row)

    def list_reminders(self, status: ReminderStatus | None = None) -> list[ReminderRecord]:
        with self._lock:
            if status is None:
                rows = self._db.execute("SELECT * FROM reminder ORDER BY id").fetchall()
            else:
                rows = self._db.execute(
                    "SELECT * FROM reminder WHERE status = ? ORDER BY id", (status,)
                ).fetchall()
        return [_reminder(row) for row in rows]

    def patch_reminder(
        self,
        reminder_id: int,
        *,
        text: str | None = None,
        repeat: bool | None = None,
        status: RequestStatus | None = None,
        delivery: Delivery | None = None,
    ) -> ReminderRecord | None:
        if text is not None:
            text = clean_reminder_text(text)
        with self._lock, write_transaction(self._db):
            row = self._db.execute("SELECT * FROM reminder WHERE id = ?", (reminder_id,)).fetchone()
            if row is None:
                return None
            old = _reminder(row)
            next_status, delivered_at = old.status, old.delivered_at
            if (
                delivery is not None
                and delivery.reminder_id == old.id
                and delivery.revision == old.revision
                and old.status == "pending"
            ):
                delivered_at = delivery.delivered_at
                if not old.repeat:
                    next_status = "delivered"
            if status is not None:
                next_status = status
                if status == "pending":
                    delivered_at = None
            elif repeat is True and next_status == "delivered":
                next_status = "pending"
            elif repeat is False and next_status == "pending" and delivered_at is not None:
                next_status = "delivered"
            row = self._db.execute(
                "UPDATE reminder SET text = ?, status = ?, repeat = ?, delivered_at = ?, "
                "revision = revision + 1 WHERE id = ? RETURNING *",
                (
                    old.text if text is None else text,
                    next_status,
                    old.repeat if repeat is None else repeat,
                    delivered_at,
                    reminder_id,
                ),
            ).fetchone()
            return _reminder(row)

    def delete_reminder(self, reminder_id: int) -> bool:
        with self._lock, write_transaction(self._db):
            return self._db.execute("DELETE FROM reminder WHERE id = ?", (reminder_id,)).rowcount == 1

    def save_delivery(self, reminder_id: int, revision: int, delivered_at: str) -> bool:
        with self._lock, write_transaction(self._db):
            result = self._db.execute(
                "UPDATE reminder SET delivered_at = ?, "
                "status = CASE WHEN repeat THEN 'pending' ELSE 'delivered' END "
                "WHERE id = ? AND revision = ? AND status = 'pending'",
                (delivered_at, reminder_id, revision),
            )
            return result.rowcount == 1

    def save_examples(
        self,
        name: str,
        kind: str,
        existing_id: int | None,
        examples: list[NewExample],
        *,
        bind_entity: Callable[[int], None] = lambda _: None,
        may_commit: Callable[[], bool] = lambda: True,
    ) -> Entity:
        name = clean_name(name)
        if not examples or any(not models or "" in models for _, models in examples):
            raise ValueError("Examples need a fingerprint from a verified model.")

        paths: list[str] = []
        created_folder = commit_started = False
        with self._lock:
            try:
                with write_transaction(self._db):
                    entity = self._get_by_name(name)
                    if existing_id is None:
                        if entity is not None:
                            raise NameTaken("That name is already in use.")
                        entity = self._insert_entity(name, "item", kind, None, None)
                    elif (
                        entity is None
                        or entity.id != existing_id
                        or entity.type != "item"
                        or entity.kind != kind
                    ):
                        raise NameTaken("That item changed while teaching.")
                    if existing_id is not None and self._view_count(existing_id) + len(examples) > MAX_VIEWS:
                        raise ItemFull.for_item(entity.name)
                    bind_entity(entity.id)
                    created_folder = self._closeups.create_folder(entity.id)
                    for jpeg, models in examples:
                        path = self._closeups.write(entity.id, jpeg)
                        paths.append(path)
                        self._db.executemany(
                            "INSERT INTO example VALUES (?, ?, ?, ?, ?)",
                            [(entity.id, path, name, key, blob) for key, (name, blob) in models.items()],
                        )
                    if not may_commit():
                        raise ValueError("Teaching was cancelled.")
                    commit_started = True
            except BaseException:
                # COMMIT can report an error after reaching disk. Keep the files unless no row names them.
                # If the database cannot say, the clean-up at the next start decides.
                if self._db.in_transaction:
                    raise
                if commit_started:
                    # All the rows are saved together or not at all, so one row answers for all of them.
                    saved = self._db.execute(
                        "SELECT 1 FROM example WHERE entity_id = ? AND closeup_path = ?",
                        (entity.id, paths[0]),
                    ).fetchone()
                    if saved is not None:
                        return entity
                for path in paths:
                    try:
                        self._closeups.delete(path)
                    except OSError:
                        logger.error("Could not remove an unused close-up.")
                if created_folder:
                    with suppress(OSError):
                        self._closeups.remove_empty_folder(entity.id)
                raise
        return entity

    def view_count(self, entity_id: int) -> int:
        with self._lock:
            return self._view_count(entity_id)

    def _view_count(self, entity_id: int) -> int:
        return self._db.execute(
            "SELECT COUNT(DISTINCT closeup_path) FROM example WHERE entity_id = ?", (entity_id,)
        ).fetchone()[0]

    def example_rows(self, entity_id: int) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(
                "SELECT * FROM example WHERE entity_id = ? ORDER BY closeup_path, model_key", (entity_id,)
            ).fetchall()

    def items_with_examples(self) -> list[Entity]:
        with self._lock:
            rows = self._db.execute(
                "SELECT * FROM entity WHERE type = 'item' "
                "AND id IN (SELECT entity_id FROM example) ORDER BY id"
            )
            return [self._entity(row) for row in rows]

    def save_person(
        self,
        name: str,
        existing_id: int | None,
        model_key: str,
        fingerprints: list[bytes],
        *,
        bind_entity: Callable[[int], None] = lambda _: None,
        may_commit: Callable[[], bool] = lambda: True,
    ) -> Entity:
        name = clean_name(name)
        if not isinstance(model_key, str) or not model_key or len(fingerprints) != FACE_EXAMPLES:
            raise ValueError(f"Teaching a person needs {FACE_EXAMPLES} fingerprints from a verified model.")
        fingerprints = tuple(fingerprints)
        for blob in fingerprints:
            read_face_fingerprint(blob)

        rows = []
        committing = False
        with self._lock:
            if self._closing:
                raise sqlite3.ProgrammingError("The memory store is closing or closed.")
            try:
                with write_transaction(self._db):
                    person = self._get_by_name(name)
                    if existing_id is None:
                        if person is not None:
                            raise NameTaken("That name is already in use.")
                        person = self._insert_entity(name, "person", None, None, None)
                    elif person is None or person.id != existing_id or person.type != "person":
                        raise NameTaken("That person changed while teaching.")
                    bind_entity(person.id)
                    stamp = utc_text(self.clock())
                    for blob in fingerprints:
                        values = (person.id, model_key, blob, stamp)
                        cursor = self._db.execute(
                            "INSERT INTO face_example (entity_id, model_key, fingerprint, created_at) "
                            "VALUES (?, ?, ?, ?)",
                            values,
                        )
                        rows.append((cursor.lastrowid, *values))
                    if not may_commit():
                        raise ValueError("Teaching was cancelled.")
                    committing = True
            except BaseException:
                if not committing or self._db.in_transaction:
                    raise
                # The store lock and the data folder lock prevent other writes before this check.
                for expected in rows:
                    saved = self._db.execute(
                        "SELECT id, entity_id, model_key, fingerprint, created_at "
                        "FROM face_example WHERE id = ?",
                        (expected[0],),
                    ).fetchone()
                    if saved is None or tuple(saved) != expected:
                        raise
        return person

    def people_with_fingerprints(
        self, model_key: str
    ) -> tuple[list[tuple[Entity, list[np.ndarray]]], int, int]:
        """Return people with valid vectors, the unreadable count, and the other-model count."""
        people = {}
        unreadable = other_model = 0
        with self._lock:
            rows = self._db.execute(
                "SELECT entity.*, face_example.model_key, face_example.fingerprint "
                "FROM entity JOIN face_example ON entity.id = face_example.entity_id "
                "WHERE entity.type = 'person' ORDER BY entity.id, face_example.created_at, face_example.id"
            )
            for row in rows:
                key = row["model_key"]
                if key != model_key:
                    if isinstance(key, str) and key:
                        other_model += 1
                    else:
                        unreadable += 1
                    continue
                try:
                    vector = read_face_fingerprint(row["fingerprint"])
                except ValueError:
                    unreadable += 1
                    continue
                person = self._entity(row)
                people.setdefault(person, []).append(vector)
        return list(people.items()), unreadable, other_model

    def read_closeup(self, entity_id: int, relative: str) -> bytes | None:
        if not isinstance(relative, str):
            return None
        root, folder, name = relative.split("/") if relative.count("/") == 2 else ("", "", "")
        if root != self._closeups.directory or folder != str(entity_id):
            return None
        return self._closeups.read(folder, name)

    def save_rebuilt_examples(
        self,
        entity_id: int,
        model_name: str,
        model_key: str,
        fingerprints: dict[str, bytes],
        old_models: set[tuple[str, str]],
    ) -> None:
        if not model_key or not fingerprints:
            raise ValueError("Examples need fingerprints from a verified model.")
        with self._lock, write_transaction(self._db):
            self._db.executemany(
                """
                INSERT INTO example VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (entity_id, closeup_path, model_key)
                DO UPDATE SET model_name = excluded.model_name, fingerprint = excluded.fingerprint
                """,
                [(entity_id, path, model_name, model_key, blob) for path, blob in fingerprints.items()],
            )
            self._db.executemany(
                "DELETE FROM example WHERE entity_id = ? AND model_name = ? AND model_key = ?",
                [(entity_id, name, key) for name, key in old_models],
            )

    def _can_save(self, entity_id: int, seen_at: datetime) -> bool:
        entity = self._db.execute("SELECT 1 FROM entity WHERE id = ?", (entity_id,)).fetchone()
        if entity is None:
            return False
        row = self._db.execute(
            "SELECT seen_at FROM sighting WHERE entity_id = ? AND video_offset IS NULL "
            "ORDER BY id DESC LIMIT 1",
            (entity_id,),
        ).fetchone()
        return row is None or abs(seen_at - datetime.fromisoformat(row["seen_at"])) >= MIN_SIGHTING_GAP

    def save_sighting(
        self,
        item: SeenItem,
        *,
        frame: np.ndarray,
        seen_at: datetime,
        session: int | NewSession,
        model: str,
        others: tuple[SeenItem, ...] = (),
    ) -> Sighting | None:
        stamp = utc_text(seen_at)
        seen_at = datetime.fromisoformat(stamp)
        with self._idle:
            if self._closing or not self._can_save(item.entity_id, seen_at):
                return None
            self._writes += 1
        try:
            path = self._snapshots.write(frame, seen_at)
            sighting = None
            try:
                sighting = self._insert_sighting(item, stamp, path, session, model, others)
                return sighting
            finally:
                if sighting is None:
                    self._delete_snapshot(path)
        finally:
            with self._idle:
                self._writes -= 1
                self._idle.notify_all()

    def _insert_sighting(self, item, stamp, path, session, model, others) -> Sighting | None:
        with self._lock, write_transaction(self._db):
            # Another caller can have saved a row while this caller was writing the JPEG.
            if not self._can_save(item.entity_id, datetime.fromisoformat(stamp)):
                return None
            if isinstance(session, NewSession):
                session = self._db.execute(
                    "INSERT INTO capture_session (device, mode, started_at) VALUES (?, ?, ?)",
                    (session.device[:100], session.mode, utc_text(session.started_at)),
                ).lastrowid
            return self._add_sighting(item, stamp, path, session, model, others)

    def _add_sighting(self, item, stamp, path, session, model, others, video_offset=None) -> Sighting:
        """Add one sighting and its nearby entities. The caller holds the lock and the transaction."""
        sighting_id = self._db.execute(
            """
            INSERT INTO sighting (entity_id, session_id, seen_at, confidence, x1, y1, x2, y2,
                                  snapshot_path, model, video_offset)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (item.entity_id, session, stamp, item.confidence, *item.box, path, model, video_offset),
        ).lastrowid
        other_ids = []
        for other in sorted(others, key=lambda other: _centre_distance(item.box, other.box)):
            if other.entity_id == item.entity_id or other.entity_id in other_ids:
                continue
            exists = self._db.execute("SELECT id FROM entity WHERE id = ?", (other.entity_id,)).fetchone()
            if exists is not None:
                self._db.execute(
                    "INSERT INTO sighting_other (sighting_id, entity_id, position) VALUES (?, ?, ?)",
                    (sighting_id, other.entity_id, len(other_ids)),
                )
                other_ids.append(other.entity_id)
        return Sighting(
            sighting_id,
            item.entity_id,
            session,
            datetime.fromisoformat(stamp),
            item.confidence,
            item.box,
            path,
            model,
            video_offset,
            tuple(other_ids),
        )

    def create_video_job(self, job_id: str, file_name: str) -> None:
        with self._lock, write_transaction(self._db):
            self._db.execute(
                "INSERT INTO video_job (id, file_name, status, created_at) VALUES (?, ?, 'queued', ?)",
                (job_id, file_name, utc_text(self.clock())),
            )

    def finish_video_job(self, job_id: str) -> None:
        """Mark an unfinished search as failed. Saving results marks it as done."""
        with self._lock, write_transaction(self._db):
            self._db.execute(
                "UPDATE video_job SET status = 'failed' WHERE id = ? AND status = 'queued'", (job_id,)
            )

    def _video_job(self, job_id: str) -> VideoRecord | None:
        row = self._db.execute(
            "SELECT id, status, session_id FROM video_job WHERE id = ?", (job_id,)
        ).fetchone()
        return VideoRecord(*row) if row is not None else None

    def get_video_job(self, job_id: str) -> VideoRecord | None:
        with self._lock:
            return self._video_job(job_id)

    def save_video_results(
        self, job_id: str, seen_at: datetime, model: str, results: list[NewVideoSighting]
    ) -> None:
        """Save all the results and mark the search as done, or save nothing."""
        stamp = utc_text(seen_at)
        with self._idle:
            if self._closing:
                raise ValueError("The memory database is closing.")
            self._check_unfinished(job_id)
            known = {id_ for (id_,) in self._db.execute("SELECT id FROM entity WHERE type = 'item'")}
            self._writes += 1
        paths: list[str] = []
        saved = False
        try:
            # Write the pictures before the transaction, so live saves do not wait for them.
            pictures = []
            for result in results:
                if result.item.entity_id in known:
                    paths.append(self._snapshots.write(result.frame, seen_at))
                    pictures.append((result, paths[-1]))
            unused = self._insert_video_results(job_id, stamp, model, pictures)
            saved = True
            for path in unused:
                self._delete_snapshot(path)
        finally:
            if not saved and not self._video_results_may_be_saved(job_id):
                for path in paths:
                    self._delete_snapshot(path)
            with self._idle:
                self._writes -= 1
                self._idle.notify_all()

    def _check_unfinished(self, job_id: str) -> None:
        job = self._video_job(job_id)
        if job is None or job.status != "queued":
            raise ValueError("There is no unfinished video search with that ID.")

    def _insert_video_results(self, job_id, stamp, model, pictures) -> list[str]:
        """Return the pictures of items that were forgotten while the pictures were written."""
        unused = []
        committing = False
        with self._lock:
            try:
                with write_transaction(self._db):
                    self._check_unfinished(job_id)
                    session = None
                    for result, path in pictures:
                        item = result.item
                        if not self._db.execute(
                            "SELECT 1 FROM entity WHERE id = ? AND type = 'item'", (item.entity_id,)
                        ).fetchone():
                            unused.append(path)
                            continue
                        if session is None:
                            session = self._db.execute(
                                "INSERT INTO capture_session (device, mode, started_at, ended_at) "
                                "VALUES ('', 'video', ?, ?)",
                                (stamp, stamp),
                            ).lastrowid
                        self._add_sighting(
                            item, stamp, path, session, model, result.others, result.video_time
                        )
                    self._db.execute(
                        "UPDATE video_job SET status = 'done', session_id = ? WHERE id = ?", (session, job_id)
                    )
                    committing = True
            except BaseException:
                # COMMIT can report an error after the results were saved.
                if not committing or self._db.in_transaction:
                    raise
                job = self._video_job(job_id)
                if job is None or job.status != "done":
                    raise
        return unused

    def _video_results_may_be_saved(self, job_id: str) -> bool:
        """After an error, keep the pictures if a row may name them. The next start decides."""
        with self._lock:
            try:
                job = self._video_job(job_id)
                return self._db.in_transaction or (job is not None and job.status == "done")
            except sqlite3.Error:
                return True

    def video_last_seen(self, job_id: str, entity_id: int) -> LastSeen | None:
        """Answer only from this video. There is no answer before its search is done."""
        with self._lock:
            job = self._video_job(job_id)
            entity = self._entity(
                self._db.execute("SELECT * FROM entity WHERE id = ?", (entity_id,)).fetchone()
            )
            if job is None or job.status != "done" or entity is None:
                return None
            row = self._db.execute(
                "SELECT * FROM sighting WHERE session_id = ? AND entity_id = ?", (job.session_id, entity_id)
            ).fetchone()
            sighting = self._sighting(row) if row is not None else None
        if sighting is None:
            return LastSeen(entity, None, f"I have no clear sighting of {_named(entity)} in this video.")
        minutes, seconds = divmod(int(sighting.video_offset), 60)
        reply = f"Last clearly seen at {minutes}:{seconds:02} in this video"
        return LastSeen(entity, sighting, reply + self._near(sighting) + ".")

    def _delete_snapshot(self, path: str) -> None:
        try:
            self._snapshots.delete(path)
        except OSError as exc:
            # Startup will try again if an unreferenced file could not be removed.
            logger.error("Snapshot removal failed: %s", type(exc).__name__)

    def _sighting(self, row) -> Sighting:
        others = self._db.execute(
            "SELECT entity_id FROM sighting_other WHERE sighting_id = ? ORDER BY position", (row["id"],)
        )
        return Sighting(
            row["id"],
            row["entity_id"],
            row["session_id"],
            datetime.fromisoformat(row["seen_at"]),
            row["confidence"],
            (row["x1"], row["y1"], row["x2"], row["y2"]),
            row["snapshot_path"],
            row["model"],
            row["video_offset"],
            tuple(other[0] for other in others),
        )

    def last_sighting(self, entity_id: int) -> Sighting | None:
        """Return the last live sighting. Only video sightings have a video offset."""
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM sighting WHERE entity_id = ? AND video_offset IS NULL "
                "ORDER BY seen_at DESC, id DESC LIMIT 1",
                (entity_id,),
            ).fetchone()
            return self._sighting(row) if row is not None else None

    def last_seen(self, entity_id: int) -> LastSeen | None:
        entity = self.get_entity(entity_id)
        if entity is None:
            return None
        sighting = self.last_sighting(entity_id)
        if sighting is None:
            return LastSeen(entity, None, f"I haven't seen {_named(entity)} in the last 7 days.")

        # With no injected zone, astimezone() uses the laptop's offset for each date.
        seen = sighting.seen_at.astimezone(self._local_tz)
        today = self.clock().astimezone(self._local_tz).date()
        day = "" if seen.date() == today else f" on {seen.day} {MONTHS[seen.month - 1]}"
        return LastSeen(entity, sighting, f"Last seen{day} at {seen:%H:%M}{self._near(sighting)}.")

    def start_of_today(self) -> datetime:
        zone = self._local_tz
        today = self.clock().astimezone(zone).date()
        midnight = datetime.combine(today, time.min, tzinfo=zone)

        def to_utc(value: datetime) -> datetime:
            if zone is None:
                # A naive timestamp uses the system's rules and preserves both sides of a gap.
                return datetime.fromtimestamp(value.timestamp(), UTC)
            return value.astimezone(UTC)

        start = to_utc(midnight)
        if start.astimezone(zone).time() == time.min:
            return start

        # If a clock change skips midnight, find the first instant on today's side of the gap.
        before = to_utc(midnight.replace(fold=1))
        while start - before > timedelta(microseconds=1):
            middle = before + (start - before) // 2
            if middle.astimezone(zone).date() < today:
                before = middle
            else:
                start = middle
        return start

    def people_seen_since(self, since: datetime) -> list[PersonSeen]:
        start = utc_text(since)
        with self._lock:
            rows = self._db.execute(
                """
                SELECT entity.id, entity.name, MIN(sighting.seen_at), MAX(sighting.seen_at) AS last_seen
                FROM sighting JOIN entity ON entity.id = sighting.entity_id
                WHERE entity.type = 'person' AND sighting.video_offset IS NULL AND sighting.seen_at >= ?
                GROUP BY entity.id
                ORDER BY last_seen DESC, entity.id
                """,
                (start,),
            ).fetchall()
        return [
            PersonSeen(entity_id, name, datetime.fromisoformat(first), datetime.fromisoformat(last))
            for entity_id, name, first, last in rows
        ]

    def _near(self, sighting: Sighting) -> str:
        nearby = [self.get_entity(other_id) for other_id in sighting.other_entity_ids[:2]]
        names = [_named(other) for other in nearby if other is not None]
        return " near " + " and ".join(names) if names else ""

    def list_sessions(self) -> list[CaptureSession]:
        with self._lock:
            return [
                CaptureSession(
                    row["device"],
                    row["mode"],
                    datetime.fromisoformat(row["started_at"]),
                    row["id"],
                    datetime.fromisoformat(row["ended_at"]) if row["ended_at"] else None,
                )
                for row in self._db.execute("SELECT * FROM capture_session ORDER BY id")
            ]

    def list_sightings(
        self,
        *,
        entity_id: int | None = None,
        entity_type: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int = 100,
    ) -> list[Sighting]:
        if not 1 <= limit <= 500:
            raise ValueError("Use a limit from 1 to 500.")
        filters = (
            ("sighting.entity_id = ?", entity_id),
            ("entity.type = ?", entity_type),
            ("sighting.seen_at >= ?", utc_text(since) if since is not None else None),
            ("sighting.seen_at <= ?", utc_text(until) if until is not None else None),
        )
        conditions = [condition for condition, value in filters if value is not None]
        parameters = [value for _, value in filters if value is not None]
        where = "WHERE " + " AND ".join(conditions) if conditions else ""
        # Only the fixed clauses above become SQL. All input stays in parameters.
        query = f"""
            SELECT sighting.* FROM sighting JOIN entity ON entity.id = sighting.entity_id
            {where}
            ORDER BY sighting.seen_at DESC, sighting.id DESC LIMIT ?
        """  # noqa: S608
        with self._lock:
            rows = self._db.execute(query, (*parameters, limit)).fetchall()
            return [self._sighting(row) for row in rows]

    def has_snapshot(self, path: str) -> bool:
        return self._snapshots.file_state(path) == "file"

    def read_snapshot(self, day: str, file: str) -> bytes | None:
        if not self._snapshots.valid_date(day) or not self._snapshots.valid_file(file):
            return None
        with self._lock:
            sighting = self._db.execute(
                "SELECT id FROM sighting WHERE snapshot_path = ?", (f"snapshots/{day}/{file}",)
            ).fetchone()
        return self._snapshots.read(day, file) if sighting is not None else None

    def end_session(self, session_id: int, ended_at: datetime) -> None:
        with self._lock, write_transaction(self._db):
            self._db.execute(
                "UPDATE capture_session SET ended_at = ? WHERE id = ?", (utc_text(ended_at), session_id)
            )
