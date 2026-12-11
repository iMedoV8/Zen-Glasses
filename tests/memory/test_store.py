import sqlite3
from io import BytesIO

import pytest
from PIL import Image


@pytest.fixture
def store(tmp_path):
    from zen_glasses.memory.store import MemoryStore

    with MemoryStore(tmp_path) as memory:
        yield memory


def _teaching_examples(count, color):
    picture = BytesIO()
    Image.new("RGB", (256, 256), color).save(picture, format="JPEG")
    models = {"trained": ("trained", b"vector"), "comparison": ("pretrained", b"other vector")}
    return [(picture.getvalue(), models)] * count


def test_teach_no_retraining_counts_distinct_views(store):
    item = store.save_examples("Bottle", "bottle", None, _teaching_examples(2, "red"))

    assert len(store.example_rows(item.id)) == 4
    assert store.view_count(item.id) == 2
    assert store.view_count(item.id + 1) == 0


def test_teach_start_item_full_at_save(store, tmp_path):
    from zen_glasses.memory import store as memory_store

    item = store.save_examples("Bottle", "bottle", None, _teaching_examples(40, "red"))
    store.save_examples("Bottle", "bottle", item.id, _teaching_examples(5, "green"))
    old_rows = store.example_rows(item.id)
    old_paths = set(tmp_path.glob("examples/*/*.jpg"))
    assert len(old_paths) == 45

    with pytest.raises(ValueError) as error:
        store.save_examples("Bottle", "bottle", item.id, _teaching_examples(10, "blue"))

    assert type(error.value) is memory_store.ItemFull
    assert str(error.value) == (
        "Bottle already has 50 views, the most it can keep. Forget it and teach it again to start fresh."
    )
    assert store.example_rows(item.id) == old_rows
    assert set(tmp_path.glob("examples/*/*.jpg")) == old_paths


def test_teach_no_retraining_adds_views_keeps_old(store, tmp_path):
    item = store.save_examples("Bottle", "bottle", None, _teaching_examples(10, "red"))
    old_rows = {tuple(row) for row in store.example_rows(item.id)}
    old_files = {path: path.read_bytes() for path in tmp_path.glob("examples/*/*.jpg")}
    assert len(old_rows) == 20
    assert len(old_files) == 10

    assert store.save_examples("Bottle", "bottle", item.id, _teaching_examples(10, "blue")) == item

    assert store.view_count(item.id) == 20
    assert old_rows <= {tuple(row) for row in store.example_rows(item.id)}
    assert {path: path.read_bytes() for path in old_files} == old_files


@pytest.mark.parametrize("name", ["", "  ", "x" * 61, "a\x00b", " a\n", "a\x85b"])
def test_where_log_sightings_rejects_invalid_entity_names(store, name):
    with pytest.raises(ValueError):
        store.add_entity(name, "item")
    assert store.get_entity(1) is None


@pytest.mark.parametrize(
    ("name", "duplicate"), [("Émile", "émile"), ("Café", "CAFE\u0301"), ("Straße", "ＳＴＲＡＳＳＥ")]
)
def test_where_log_sightings_entity_names_are_unique_in_unicode(store, name, duplicate):
    entity = store.add_entity(f"  {name}  ", "item")
    assert entity.name == name
    assert store.get_entity_by_name(duplicate) == entity
    with pytest.raises(sqlite3.IntegrityError):
        store.add_entity(duplicate, "person")


def test_where_log_sightings_keeps_entity_details_as_plain_text(store):
    name = "'; DROP TABLE entity; -- <script>"
    entity = store.add_entity(
        name, "item", kind="bottle", detector_prompt="water bottle", lookalike_group="bottles"
    )
    assert store.get_entity(entity.id) == entity
    assert entity.name == name
    assert (entity.type, entity.kind, entity.detector_prompt, entity.lookalike_group) == (
        "item",
        "bottle",
        "water bottle",
        "bottles",
    )
    assert store.add_entity("日" * 60, "person").name == "日" * 60
    with pytest.raises(sqlite3.IntegrityError):
        store.add_entity("invalid type", "animal")


def test_where_log_sightings_serializes_rows_with_nearest_known_entities_first(store):
    from datetime import UTC, datetime

    import numpy as np

    from zen_glasses.memory.store import NewSession, SeenItem

    seen_at = datetime(2026, 11, 29, tzinfo=UTC)
    item = store.add_entity("charger", "item")
    far = store.add_entity("bottle", "item")
    near = store.add_entity("laptop", "item")
    frame = np.zeros((12, 10, 3), dtype=np.uint8)
    found = SeenItem(item.id, 0.95, (0, 0, 0.2, 0.2))
    others = (
        SeenItem(far.id, 0.91, (0.7, 0.7, 1, 1)),
        SeenItem(999, 0.99, (0.1, 0.1, 0.2, 0.2)),
        SeenItem(near.id, 0.92, (0.1, 0.2, 0.3, 0.4)),
    )
    sighting = store.save_sighting(
        found,
        frame=frame,
        seen_at=seen_at,
        session=NewSession("phone", "headset", seen_at),
        model="zen-ft",
        others=others,
    )
    assert sighting == store.last_sighting(item.id)
    assert (sighting.entity_id, sighting.seen_at, sighting.confidence, sighting.box, sighting.model) == (
        item.id,
        seen_at,
        found.confidence,
        found.box,
        "zen-ft",
    )
    assert sighting.other_entity_ids == (near.id, far.id)
    assert store.list_sessions()[0].device == "phone"


@pytest.fixture
def save_one(tmp_path):
    from datetime import UTC, datetime

    import numpy as np

    from zen_glasses.memory.store import NewSession, SeenItem

    start = datetime(2026, 11, 29, tzinfo=UTC)
    frame = np.zeros((12, 10, 3), dtype=np.uint8)

    def save(store, entity_id, *, seen_at=start, confidence=0.9, box=(0, 0, 1, 1)):
        return store.save_sighting(
            SeenItem(entity_id, confidence, box),
            frame=frame,
            seen_at=seen_at,
            session=NewSession("phone", "headset", start),
            model="zen-ft",
        )

    return save


@pytest.mark.parametrize("failure", ["file", "row", "box"])
def test_reliable_demo_twice_failed_sighting_leaves_no_file_or_session(
    store, tmp_path, save_one, monkeypatch, failure
):
    from PIL import Image

    item = store.add_entity("charger", "item")

    def fail_save(_picture, output, *args, **kwargs):
        output.write(b"partial")
        raise OSError("write failed")

    if failure == "file":
        monkeypatch.setattr(Image.Image, "save", fail_save)
    with pytest.raises(OSError if failure == "file" else sqlite3.IntegrityError):
        save_one(
            store,
            item.id,
            confidence=1.001 if failure == "row" else 0.9,
            box=(-1, 0, 1, 1) if failure == "box" else (0, 0, 1, 1),
        )
    assert not store.list_sessions()
    assert store.last_sighting(item.id) is None
    assert not [path for path in (tmp_path / "snapshots").rglob("*") if path.is_file()]


def test_where_log_sightings_throttles_by_last_insert_even_after_a_clock_reset(tmp_path, save_one):
    from datetime import UTC, datetime, timedelta

    from zen_glasses.memory.store import MemoryStore

    first = datetime(2026, 11, 29, 8, tzinfo=UTC)
    with MemoryStore(tmp_path, clock=lambda: first) as store:
        item = store.add_entity("charger", "item")
        assert save_one(store, item.id, seen_at=first)
        assert save_one(store, item.id, seen_at=first + timedelta(seconds=9, microseconds=999999)) is None
    with MemoryStore(tmp_path, clock=lambda: first) as store:
        assert save_one(store, item.id, seen_at=first + timedelta(seconds=8)) is None
        assert save_one(store, item.id, seen_at=first + timedelta(seconds=10))
        reset = first - timedelta(hours=1)
        assert save_one(store, item.id, seen_at=reset)
        assert save_one(store, item.id, seen_at=reset + timedelta(seconds=1)) is None
        assert save_one(store, item.id, seen_at=reset + timedelta(seconds=10))
        assert store.last_sighting(item.id).seen_at == first + timedelta(seconds=10)
    assert len(list((tmp_path / "snapshots").rglob("*.jpg"))) == 4


def test_where_log_sightings_does_not_write_a_file_for_missing_or_throttled_item(
    store, tmp_path, save_one, monkeypatch
):
    from zen_glasses.memory.snapshots import Snapshots

    item = store.add_entity("charger", "item")
    assert save_one(store, item.id)

    def unexpected_write(*args):
        pytest.fail("Tried writing a snapshot for a sighting that should be skipped")

    monkeypatch.setattr(Snapshots, "write", unexpected_write)
    assert save_one(store, item.id) is None
    assert save_one(store, 999) is None
    assert len(list((tmp_path / "snapshots").rglob("*.jpg"))) == 1


def test_where_log_sightings_two_threads_save_only_one_row_and_file(store, tmp_path, save_one, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from zen_glasses.memory.snapshots import Snapshots

    item = store.add_entity("charger", "item")
    first_written, second_written, release = Event(), Event(), Event()
    original = Snapshots.write

    def write(snapshots, frame, seen_at):
        path = original(snapshots, frame, seen_at)
        if not first_written.is_set():
            first_written.set()
            assert release.wait(5)
        else:
            second_written.set()
        return path

    monkeypatch.setattr(Snapshots, "write", write)
    with ThreadPoolExecutor(max_workers=2) as workers:
        first = workers.submit(save_one, store, item.id)
        try:
            assert first_written.wait(3)
            second = workers.submit(save_one, store, item.id)
            assert second_written.wait(3)
            assert second.result(3) is not None
        finally:
            release.set()
        assert first.result(3) is None
    assert len(store.list_sessions()) == 1
    assert len(list((tmp_path / "snapshots").rglob("*.jpg"))) == 1


def test_privacy_no_video_stored_startup_expires_sightings_only_after_seven_days(tmp_path, save_one):
    from datetime import UTC, datetime, timedelta

    from zen_glasses.memory.store import MemoryStore

    now = datetime(2026, 12, 7, 8, tzinfo=UTC)
    cutoff = now - timedelta(days=7)
    with MemoryStore(tmp_path, clock=lambda: now) as store:
        old, boundary, new = [store.add_entity(name, "item") for name in ("old", "boundary", "new")]
        expired = save_one(store, old.id, seen_at=cutoff - timedelta(microseconds=1))
        kept = [
            save_one(store, boundary.id, seen_at=cutoff),
            save_one(store, new.id, seen_at=cutoff + timedelta(microseconds=1)),
        ]
        assert (tmp_path / expired.snapshot_path).is_file()  # Cleanup only runs at start.
    with MemoryStore(tmp_path, clock=lambda: now) as store:
        assert store.last_sighting(old.id) is None
        assert [store.last_sighting(entity.id) for entity in (boundary, new)] == kept
        assert sorted((tmp_path / "snapshots").rglob("*.jpg")) == sorted(
            tmp_path / sighting.snapshot_path for sighting in kept
        )


def test_privacy_no_video_stored_startup_deletes_sessions_without_sightings(tmp_path, save_one):
    from datetime import UTC, datetime, timedelta

    from zen_glasses.memory.store import MemoryStore

    now = datetime(2026, 12, 7, 8, tzinfo=UTC)
    with MemoryStore(tmp_path, clock=lambda: now) as store:
        old, new = store.add_entity("old", "item"), store.add_entity("new", "item")
        save_one(store, old.id, seen_at=now - timedelta(days=8))
        kept = save_one(store, new.id, seen_at=now)
        assert len(store.list_sessions()) == 2
    # A session says when the glasses were used and on which device, so it goes with its last sighting.
    with MemoryStore(tmp_path, clock=lambda: now) as store:
        assert [session.id for session in store.list_sessions()] == [kept.session_id]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("charger", "the charger"),
        ("Sara's bottle", "Sara's bottle"),
        ("Sara’s bottle", "Sara’s bottle"),
        ("my keys", "my keys"),
        ("The red mug", "The red mug"),
    ],
)
def test_where_last_seen_names_read_naturally(store, name, expected):
    entity = store.add_entity(name, "item")
    assert store.last_seen(entity.id).answer == f"I haven't seen {expected} in the last 7 days."


def test_privacy_no_video_stored_startup_retries_a_failed_delete(tmp_path, save_one, monkeypatch, caplog):
    from datetime import UTC, datetime
    from pathlib import Path

    from zen_glasses.memory import snapshots
    from zen_glasses.memory.store import MemoryStore

    now = datetime(2026, 12, 7, tzinfo=UTC)
    with MemoryStore(tmp_path, clock=lambda: now) as store:
        entity = store.add_entity("old", "item")
        expired = save_one(store, entity.id)
    path = tmp_path / expired.snapshot_path
    original = snapshots.os.unlink

    def refuse_expired(entry, *args, **kwargs):
        if Path(entry).name == path.name:
            raise PermissionError("private file name")
        return original(entry, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(snapshots.os, "unlink", refuse_expired)
        with MemoryStore(tmp_path, clock=lambda: now) as store:
            assert store.last_sighting(entity.id) is None
        assert path.is_file()
    assert "PermissionError" in caplog.text
    assert "private file name" not in caplog.text
    with MemoryStore(tmp_path, clock=lambda: now):
        assert not path.exists()


def test_privacy_no_video_stored_startup_removes_only_generated_unreferenced_files(tmp_path):
    from zen_glasses.memory.store import MemoryStore

    root = tmp_path / "snapshots"
    day = root / "2026-11-29"
    day.mkdir(parents=True)
    generated = "a" * 32 + ".jpg"
    orphan, partial = day / generated, day / (generated + ".tmp")
    unrelated = day / "manual.jpg"
    bad_date = root / "2026-02-30"
    bad_date.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    for path in (orphan, partial, unrelated, bad_date / generated, outside / generated):
        path.write_bytes(b"synthetic")
    link = day / ("b" * 32 + ".jpg")
    link.symlink_to(outside / generated)
    (root / "2026-11-27").symlink_to(outside, target_is_directory=True)

    with MemoryStore(tmp_path):
        assert not orphan.exists()
        assert not partial.exists()
        assert unrelated.is_file()
        assert (bad_date / generated).is_file()
        assert link.is_symlink()
        assert (root / "2026-11-27").is_symlink()
        assert (outside / generated).is_file()


def test_privacy_no_video_stored_a_second_store_cannot_clean_a_save_in_progress(
    tmp_path, save_one, monkeypatch
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from zen_glasses.memory.database import MemoryStartError
    from zen_glasses.memory.snapshots import Snapshots
    from zen_glasses.memory.store import MemoryStore

    written, release = Event(), Event()
    original = Snapshots.write

    def write(snapshots, frame, seen_at):
        path = original(snapshots, frame, seen_at)
        written.set()
        assert release.wait(5)
        return path

    monkeypatch.setattr(Snapshots, "write", write)
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as worker:
        entity = store.add_entity("charger", "item")
        save = worker.submit(save_one, store, entity.id)
        try:
            assert written.wait(3)
            with pytest.raises(MemoryStartError, match="already in use"):
                MemoryStore(tmp_path)
            assert len(list((tmp_path / "snapshots").rglob("*.jpg"))) == 1
        finally:
            release.set()
        assert save.result(3) == store.last_sighting(entity.id)


def test_reliable_demo_twice_a_crash_releases_memory_lock(tmp_path):
    import subprocess
    import sys

    from zen_glasses.memory.store import MemoryStore

    program = """
import os, sys
from pathlib import Path
from zen_glasses.memory.store import MemoryStore
store = MemoryStore(Path(sys.argv[1]))
os._exit(0)
"""
    subprocess.run([sys.executable, "-c", program, str(tmp_path)], check=True, timeout=10)
    assert (tmp_path / ".memory.lock").is_file()
    with MemoryStore(tmp_path):
        assert (tmp_path / "zen.db").is_file()


@pytest.mark.parametrize(
    ("seen_value", "now_value", "expected"),
    [
        ("2026-11-30T01:12:00Z", "2026-11-30T04:59:00Z", "Last seen at 20:12."),
        ("2026-11-30T01:12:00Z", "2026-11-30T05:00:00Z", "Last seen on 29 November at 20:12."),
        ("2026-07-26T12:12:00Z", "2026-11-30T05:00:00Z", "Last seen on 26 July at 08:12."),
    ],
)
def test_where_last_seen_uses_local_midnight_and_the_sighting_date_offset(
    tmp_path, save_one, seen_value, now_value, expected
):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from zen_glasses.memory.store import MemoryStore

    now = datetime.fromisoformat(now_value)
    with MemoryStore(tmp_path, clock=lambda: now, local_tz=ZoneInfo("America/New_York")) as store:
        item = store.add_entity("charger", "item")
        sighting = save_one(store, item.id, seen_at=datetime.fromisoformat(seen_value))
        found = store.last_seen(item.id)
        assert found.sighting == sighting
        assert found.answer == expected
        assert "is there" not in found.answer


def test_where_last_seen_uses_up_to_two_nearest_names_and_handles_no_sighting(tmp_path):
    from datetime import UTC, datetime

    import numpy as np

    from zen_glasses.memory.store import MemoryStore, NewSession, SeenItem

    now = datetime(2026, 11, 29, 8, 12, tzinfo=UTC)
    with MemoryStore(tmp_path, clock=lambda: now, local_tz=UTC) as store:
        item, far, near, nearest = [
            store.add_entity(name, "item") for name in ("charger", "bottle", "laptop", "bag")
        ]
        empty = store.last_seen(item.id)
        assert empty.sighting is None
        assert empty.answer == "I haven't seen the charger in the last 7 days."
        assert store.last_seen(999) is None

        store.save_sighting(
            SeenItem(item.id, 0.91, (0, 0, 0.2, 0.2)),
            frame=np.zeros((12, 10, 3), dtype=np.uint8),
            seen_at=now,
            session=NewSession("", "headset", now),
            model="zen-ft",
            others=(
                SeenItem(far.id, 0.9, (0.8, 0.8, 1, 1)),
                SeenItem(near.id, 0.9, (0.3, 0.3, 0.4, 0.4)),
                SeenItem(nearest.id, 0.9, (0.1, 0.1, 0.3, 0.3)),
            ),
        )
        assert store.last_seen(item.id).answer == "Last seen at 08:12 near the bag and the laptop."


def test_reliable_demo_twice_missing_database_column_is_detected_before_expiring_rows(tmp_path, save_one):
    from contextlib import closing
    from datetime import UTC, datetime

    from zen_glasses.memory.database import MemoryStartError
    from zen_glasses.memory.store import MemoryStore

    now = datetime(2026, 12, 7, tzinfo=UTC)
    with MemoryStore(tmp_path, clock=lambda: now) as store:
        item = store.add_entity("charger", "item")
        old = save_one(store, item.id)
    db_path = tmp_path / "zen.db"
    with closing(sqlite3.connect(db_path, isolation_level=None)) as connection:
        connection.execute("ALTER TABLE sighting RENAME COLUMN snapshot_path TO damaged_column")
    original = db_path.read_bytes()
    with pytest.raises(MemoryStartError, match="damaged"):
        MemoryStore(tmp_path, clock=lambda: now)
    assert db_path.read_bytes() == original
    assert (tmp_path / old.snapshot_path).is_file()


def test_reliable_demo_twice_store_close_keeps_the_folder_locked_until_a_save_finishes(
    tmp_path, save_one, monkeypatch
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from zen_glasses.memory.database import MemoryStartError
    from zen_glasses.memory.snapshots import Snapshots
    from zen_glasses.memory.store import MemoryStore

    written, release, closing, closed = Event(), Event(), Event(), Event()
    write = Snapshots.write

    def hold_uncommitted_picture(*args):
        path = write(*args)
        written.set()
        assert release.wait(5)
        return path

    def close_store(store):
        closing.set()
        store.close()
        closed.set()

    monkeypatch.setattr(Snapshots, "write", hold_uncommitted_picture)
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=2) as workers:
        item = store.add_entity("charger", "item")
        save = workers.submit(save_one, store, item.id)
        try:
            assert written.wait(3)
            close = workers.submit(close_store, store)
            assert closing.wait(3)
            assert not closed.wait(0.1), "Closing released the data folder during a save"
            with pytest.raises(MemoryStartError, match="already in use"):
                MemoryStore(tmp_path)
        finally:
            release.set()
        assert close.result(3) is None
        sighting = save.result(3)
    assert (tmp_path / sighting.snapshot_path).is_file()
