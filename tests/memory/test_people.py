import sqlite3
import subprocess
import sys
import textwrap
from datetime import UTC, datetime, timedelta, timezone

import numpy as np
import pytest

from zen_glasses.memory.store import MemoryStore, NameTaken

NOW = datetime(2026, 12, 2, 11, tzinfo=timezone(timedelta(hours=2)))
KEY = "face-model"
BLOB = np.ones(128, dtype="<f4").tobytes()
OTHER_BLOB = np.full(128, 2, dtype="<f4").tobytes()


def fingerprints():
    return [BLOB] * 10


def files(folder):
    return {
        path.relative_to(folder): None if path.is_dir() else path.read_bytes()
        for path in folder.rglob("*")
        if path.name != "zen.db"
    }


def state(folder):
    return (folder / "zen.db").read_bytes(), files(folder)


@pytest.fixture
def store(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: NOW) as memory:
        yield memory


def test_faces_learn_on_naming_memory_import_stays_light(tmp_path):
    program = textwrap.dedent("""
        import sys

        import zen_glasses.memory.store

        model_modules = {
            "torch",
            "cv2",
            "zen_glasses.models.embedder",
            "zen_glasses.perception.matcher",
            "zen_glasses.perception.faces",
        }
        loaded = sorted(model_modules.intersection(sys.modules))
        assert not loaded, f"Memory import loaded model modules: {loaded}"
        """)
    result = subprocess.run(
        [sys.executable, "-c", program], cwd=tmp_path, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr


def test_faces_learn_on_naming_saves_and_appends_fingerprints(tmp_path):
    now = NOW
    calls = []

    def clock():
        calls.append(now)
        return now

    with MemoryStore(tmp_path, clock=clock) as store:
        deleted = store.add_entity("Old", "person")
        store.forget(deleted.id)
        original = files(tmp_path)

        def bind(entity_id):
            assert store._db.in_transaction
            assert store._db.execute("SELECT id FROM entity").fetchone()[0] == entity_id
            assert store._db.execute("SELECT COUNT(*) FROM face_example").fetchone()[0] == 0

        def may_commit():
            assert store._db.in_transaction
            assert store._db.execute("SELECT COUNT(*) FROM face_example").fetchone()[0] == 10
            return True

        calls.clear()
        person = store.save_person(
            "  Made-up name  ", None, KEY, fingerprints(), bind_entity=bind, may_commit=may_commit
        )
        assert person.id > deleted.id
        assert (person.name, person.type, person.kind) == ("Made-up name", "person", None)
        assert calls == [NOW]
        now += timedelta(days=1)
        assert store.save_person("MADE-UP NAME", person.id, KEY, [OTHER_BLOB] * 10) == person
        assert calls == [NOW, now]
        rows = store._db.execute(
            "SELECT id, entity_id, model_key, fingerprint, created_at FROM face_example ORDER BY id"
        ).fetchall()
        assert all(row["id"] > 0 for row in rows)
        first = (person.id, KEY, BLOB, "2026-12-02T09:00:00.000000Z")
        second = (person.id, KEY, OTHER_BLOB, "2026-12-03T09:00:00.000000Z")
        assert [row[1:] for row in rows] == [first] * 10 + [second] * 10
        assert files(tmp_path) == original

    with MemoryStore(tmp_path, clock=lambda: NOW.astimezone(UTC)) as restarted:
        people, unreadable, other_model = restarted.people_with_fingerprints(KEY)
        assert (unreadable, other_model) == (0, 0)
        [(loaded, vectors)] = people
        assert loaded == person
        assert len(vectors) == 20
        np.testing.assert_array_equal(vectors, np.array([[1] * 128] * 10 + [[2] * 128] * 10))


@pytest.mark.parametrize("case", ["used", "item-name", "missing", "renamed", "wrong-type"])
def test_faces_learn_on_naming_refuses_a_name_or_id_race(store, tmp_path, caplog, case):
    item = store.add_entity("Made-up item", "item")
    person = store.add_entity("Made-up name", "person")
    name, existing = {
        "used": ("MADE-UP NAME", None),
        "item-name": ("made-up item", None),
        "missing": ("Made-up name", person.id + 1),
        "renamed": ("Former name", person.id),
        "wrong-type": (item.name, item.id),
    }[case]
    original = state(tmp_path)
    with pytest.raises(NameTaken) as caught:
        store.save_person(name, existing, KEY, fingerprints())
    assert name not in str(caught.value) and not caplog.text
    assert state(tmp_path) == original


@pytest.mark.parametrize(
    ("name", "key", "count", "blob"),
    [
        ("", KEY, 10, BLOB),
        ("a\x00b", KEY, 10, BLOB),
        ("x" * 61, KEY, 10, BLOB),
        ("Made-up name", "", 10, BLOB),
        ("Made-up name", b"key", 10, BLOB),
        ("Made-up name", KEY, 9, BLOB),
        ("Made-up name", KEY, 11, BLOB),
        ("Made-up name", KEY, 10, BLOB[:-1]),
        ("Made-up name", KEY, 10, BLOB + b"\0"),
        ("Made-up name", KEY, 10, "x" * 512),
        ("Made-up name", KEY, 10, bytearray(BLOB)),
        ("Made-up name", KEY, 10, bytes(512)),
        ("Made-up name", KEY, 10, np.full(128, np.nan, dtype="<f4").tobytes()),
        ("Made-up name", KEY, 10, np.full(128, np.inf, dtype="<f4").tobytes()),
    ],
    ids=[
        "empty-name",
        "control",
        "long-name",
        "empty-key",
        "key-type",
        "9",
        "11",
        "short",
        "long",
        "text",
        "bytearray",
        "zero",
        "nan",
        "infinity",
    ],
)
def test_faces_learn_on_naming_rejects_invalid_input(store, tmp_path, name, key, count, blob):
    original = state(tmp_path)
    with pytest.raises(ValueError):
        store.save_person(name, None, key, [BLOB] * (count - 1) + [blob])
    assert state(tmp_path) == original


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("step", ["cancel", "bind", "row"])
def test_faces_learn_on_naming_refused_save_is_atomic(store, tmp_path, existing, step, caplog):
    entity_id = store.save_person("Made-up name", None, KEY, fingerprints()).id if existing else None
    if step == "row":
        store._db.execute("""
            CREATE TEMP TRIGGER refuse_middle_face BEFORE INSERT ON face_example
            WHEN NEW.fingerprint = CAST(zeroblob(508) || x'0000803F' AS BLOB)
            BEGIN SELECT RAISE(ABORT, 'injected row error'); END
        """)

    def bind(_):
        if step == "bind":
            raise ValueError("injected bind error")

    batch = fingerprints()
    batch[5] = bytes(508) + b"\x00\x00\x80\x3f"
    original = state(tmp_path)
    error = sqlite3.IntegrityError if step == "row" else ValueError
    with pytest.raises(error, match={"row": "row error", "bind": "bind error", "cancel": "cancelled"}[step]):
        store.save_person(
            "Made-up name", entity_id, KEY, batch, bind_entity=bind, may_commit=lambda: step != "cancel"
        )
    assert state(tmp_path) == original
    assert not caplog.text


class CommitError:
    def __init__(self, database, saved):
        self.database = database
        self.saved = saved

    def __getattr__(self, name):
        return getattr(self.database, name)

    def execute(self, sql, *args):
        if sql != "COMMIT":
            return self.database.execute(sql, *args)
        if self.saved:
            self.database.execute("COMMIT")
        raise sqlite3.OperationalError("injected COMMIT error")


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("saved", [False, True])
def test_faces_learn_on_naming_commit_error_checks_this_batch(tmp_path, store, monkeypatch, existing, saved):
    entity_id = store.save_person("Made-up name", None, KEY, fingerprints()).id if existing else None
    select = "SELECT id, entity_id, model_key, fingerprint, created_at FROM face_example ORDER BY id"
    old_rows = store._db.execute(select).fetchall()
    original = state(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(store, "_db", CommitError(store._db, saved))
        if saved:
            person = store.save_person("Made-up name", entity_id, KEY, fingerprints())
            assert store.get_entity(person.id) == person
            rows = store._db.execute(select).fetchall()
            assert rows[:-10] == old_rows
            assert [row[1:] for row in rows[-10:]] == [
                (person.id, KEY, BLOB, "2026-12-02T09:00:00.000000Z")
            ] * 10
            assert files(tmp_path) == original[1]
        else:
            with pytest.raises(sqlite3.OperationalError, match="injected COMMIT error"):
                store.save_person("Made-up name", entity_id, KEY, fingerprints())
            assert store._db.execute(select).fetchall() == old_rows
            assert state(tmp_path) == original


def test_faces_learn_on_naming_closed_or_closing_store_refuses_save(store, tmp_path):
    original = state(tmp_path)
    with store._idle:
        store._closing = True
    with pytest.raises(sqlite3.ProgrammingError, match="closed|closing"):
        store.save_person("Made-up name", None, KEY, fingerprints())
    assert state(tmp_path) == original
    store.close()
    with pytest.raises(sqlite3.ProgrammingError, match="closed|closing"):
        store.save_person("Made-up name", None, KEY, fingerprints())
    assert state(tmp_path) == original


def test_faces_name_if_sure_skips_bad_rows_and_counts_other_models(store, caplog):
    first = store.add_entity("First", "person")
    invalid = store.add_entity("Corrupt fingerprints", "person")
    item = store.add_entity("Made-up item", "item")
    second = store.save_person("Second", None, KEY, fingerprints())
    store._db.execute("PRAGMA ignore_check_constraints = ON")
    insert = (
        "INSERT INTO face_example (entity_id, model_key, fingerprint, created_at) VALUES (?, ?, ?, 'now')"
    )
    store._db.executemany(
        insert,
        [
            (first.id, KEY, OTHER_BLOB),
            (first.id, "stale", BLOB),
            (first.id, KEY, BLOB[:-1]),
            (first.id, KEY, "x" * 512),
            (first.id, KEY, 7),
            (invalid.id, KEY, bytes(512)),
            (invalid.id, KEY, np.full(128, np.nan, dtype="<f4").tobytes()),
            (invalid.id, KEY, np.full(128, np.inf, dtype="<f4").tobytes()),
            (item.id, KEY, BLOB),
        ],
    )
    store._db.execute("PRAGMA ignore_check_constraints = OFF")

    people, unreadable, other_model = store.people_with_fingerprints(KEY)
    assert [person for person, _ in people] == [first, second]
    assert (unreadable, other_model) == (6, 1)
    np.testing.assert_array_equal(people[0][1], np.full((1, 128), 2, dtype="<f4"))
    np.testing.assert_array_equal(people[1][1], np.ones((10, 128), dtype="<f4"))
    assert not caplog.text


def test_forget_delete_all_counts_both_kinds_of_fingerprints(store, tmp_path):
    first = store.save_person("First", None, KEY, fingerprints())
    store.save_person("Second", None, KEY, fingerprints())
    item = store.add_entity("Made-up item", "item")
    store._db.execute(
        "INSERT INTO example VALUES (?, 'examples/3/closeup.jpg', 'model', 'item-key', ?)", (item.id, b"item")
    )
    original = files(tmp_path)
    assert store.forget_preview(first.id).counts["fingerprints"] == 10
    assert store.forget_preview(None).counts["fingerprints"] == 21
    assert store.forget(first.id).counts["fingerprints"] == 10
    assert store.forget_preview(first.id) is None
    assert store.forget_preview(None).counts["fingerprints"] == 11
    assert store.forget(None).counts["fingerprints"] == 11
    assert store._db.execute("SELECT * FROM face_example").fetchall() == []
    assert files(tmp_path) == original


@pytest.mark.parametrize("all_people", [False, True])
def test_forget_delete_all_commit_check_detects_leftover_faces(store, monkeypatch, all_people):
    person = store.save_person("Made-up name", None, KEY, fingerprints())
    db = store._db
    db.execute("PRAGMA foreign_keys = OFF")

    class LeaveFaces(CommitError):
        def execute(self, sql, *args):
            if sql.startswith("DELETE FROM face_example"):
                return db.execute("SELECT 1")
            return super().execute(sql, *args)

    monkeypatch.setattr(store, "_db", LeaveFaces(db, True))
    with pytest.raises(sqlite3.OperationalError, match="injected COMMIT error"):
        store.forget(None if all_people else person.id)
    assert store.get_entity(person.id) is None
    assert db.execute("SELECT COUNT(*) FROM face_example").fetchone()[0] == 10


def test_faces_name_if_sure_people_share_the_live_ten_second_sighting_rule(store, tmp_path):
    from zen_glasses.memory.store import NewSession, SeenItem

    frame = np.zeros((12, 10, 3), dtype=np.uint8)
    person = store.add_entity("Made-up person", "person")
    item = store.add_entity("Made-up item", "item")

    def save(entity, when, session):
        return store.save_sighting(
            SeenItem(entity.id, 0.9, (0, 0, 1, 1)),
            frame=frame,
            seen_at=when,
            session=session,
            model="sface" if entity.type == "person" else "objects",
        )

    for entity in (person, item):
        original = save(entity, NOW, NewSession("phone", "headset", NOW))
        assert original is not None and original.video_offset is None
        before = state(tmp_path)
        assert save(entity, NOW + timedelta(seconds=9.9), original.session_id) is None
        assert state(tmp_path) == before
        later = save(entity, NOW + timedelta(seconds=10), original.session_id)
        assert later == store.last_sighting(entity.id)
        assert later.model == original.model and later.seen_at == NOW + timedelta(seconds=10)
    assert len(store.list_sightings()) == 4
    assert len(list(tmp_path.glob("snapshots/*/*.jpg"))) == 4


def test_faces_who_today_queries_only_live_people_once_and_keeps_removed_picture(tmp_path):
    from zen_glasses.memory.store import NewSession, SeenItem

    midnight = datetime(2026, 12, 2, tzinfo=UTC)
    earlier = midnight - timedelta(microseconds=1)
    later = midnight + timedelta(minutes=1)
    newest = midnight + timedelta(minutes=2)

    with MemoryStore(tmp_path, clock=lambda: NOW) as store:
        first = store.add_entity("Fern", "person")
        second = store.add_entity("Lake", "person")
        third = store.add_entity("Vale", "person")
        video = store.add_entity("Pond", "person")
        unobserved = store.add_entity("Grove", "person")
        item = store.add_entity("Torch", "item")

        def save(entity, when, others=()):
            return store.save_sighting(
                SeenItem(entity.id, 0.8, (0, 0, 1, 1)),
                frame=np.zeros((8, 8, 3), dtype=np.uint8),
                seen_at=when,
                session=NewSession("phone", "headset", earlier),
                model="test",
                others=others,
            )

        save(unobserved, earlier)
        save(item, newest)
        video_row = save(video, newest)
        store._db.execute("UPDATE sighting SET video_offset = 0 WHERE id = ?", (video_row.id,))
        save(first, midnight)
        save(first, newest)
        save(second, newest)
        kept = save(third, later, others=(SeenItem(first.id, 0.8, (0, 0, 1, 1)),))

        queries = []
        store._db.set_trace_callback(queries.append)
        try:
            since = midnight.astimezone(timezone(timedelta(hours=5)))
            rows = store.people_seen_since(since)
        finally:
            store._db.set_trace_callback(None)
        assert len(queries) == 1
        assert [(row.entity_id, row.name, row.first_seen, row.last_seen) for row in rows] == [
            (first.id, "Fern", midnight, newest),
            (second.id, "Lake", newest, newest),
            (third.id, "Vale", later, later),
        ]
        assert all(row.first_seen.tzinfo is UTC and row.last_seen.tzinfo is UTC for row in rows)
        assert store.people_seen_since(newest + timedelta(microseconds=1)) == []
        with pytest.raises(ValueError, match="time zone"):
            store.people_seen_since(midnight.replace(tzinfo=None))
        store.forget(first.id)
        assert store.last_sighting(third.id).snapshot_path == f"removed/{kept.id}"
        assert store.people_seen_since(midnight) == rows[1:]

    with MemoryStore(tmp_path, clock=lambda: NOW) as reopened:
        assert reopened.people_seen_since(midnight) == rows[1:]


@pytest.mark.parametrize(
    ("zone", "now", "expected"),
    [
        ("Asia/Tokyo", "2026-12-01T16:15:00+00:00", "2026-12-01T15:00:00+00:00"),
        ("America/Los_Angeles", "2026-12-02T01:15:00+00:00", "2026-12-01T08:00:00+00:00"),
        ("America/New_York", "2026-03-09T03:59:59+00:00", "2026-03-08T05:00:00+00:00"),
        ("America/New_York", "2026-03-09T04:00:00+00:00", "2026-03-09T04:00:00+00:00"),
        ("America/New_York", "2026-11-02T04:59:59+00:00", "2026-11-01T04:00:00+00:00"),
        ("America/New_York", "2026-11-02T05:00:00+00:00", "2026-11-02T05:00:00+00:00"),
        ("America/Sao_Paulo", "2018-11-04T14:00:00+00:00", "2018-11-04T03:00:00+00:00"),
    ],
)
def test_faces_who_today_starts_at_local_midnight(tmp_path, zone, now, expected):
    from zoneinfo import ZoneInfo

    with MemoryStore(tmp_path, clock=lambda: datetime.fromisoformat(now), local_tz=ZoneInfo(zone)) as store:
        start = store.start_of_today()
        assert start.tzinfo is UTC and start == datetime.fromisoformat(expected)


def test_faces_who_today_uses_system_time_zone_rules_for_that_date(tmp_path):
    program = textwrap.dedent("""
        import os
        import time
        from datetime import datetime
        from pathlib import Path

        from zen_glasses.memory.store import MemoryStore

        for zone, now, expected in (
            ("America/New_York", "2026-03-08T15:00:00+00:00", "2026-03-08T05:00:00+00:00"),
            ("America/New_York", "2026-11-01T15:00:00+00:00", "2026-11-01T04:00:00+00:00"),
            ("America/Sao_Paulo", "2018-11-04T14:00:00+00:00", "2018-11-04T03:00:00+00:00"),
        ):
            os.environ["TZ"] = zone
            time.tzset()
            with MemoryStore(Path.cwd(), clock=lambda: datetime.fromisoformat(now)) as store:
                assert store.start_of_today().isoformat() == expected
        """)
    result = subprocess.run(
        [sys.executable, "-c", program], cwd=tmp_path, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr
