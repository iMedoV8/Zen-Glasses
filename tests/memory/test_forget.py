import sqlite3
from datetime import UTC, datetime, timedelta
from io import BytesIO

import numpy as np
import pytest
from PIL import Image

from zen_glasses.memory.store import MemoryStore, NewSession, SeenItem, utc_text

NOW = datetime(2026, 12, 1, tzinfo=UTC)
FRAME = np.zeros((12, 10, 3), dtype=np.uint8)
BOX = (0, 0, 1, 1)


@pytest.fixture
def store(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: NOW) as memory:
        yield memory


def _closeup():
    output = BytesIO()
    Image.new("RGB", (256, 256)).save(output, "JPEG")
    return output.getvalue()


def _teach(store, name):
    return store.save_examples(
        name, "bottle", None, [(_closeup(), {"first": ("model", b"one"), "second": ("model", b"two")})]
    )


def _see(store, entity, *others, when=NOW, session=None):
    return store.save_sighting(
        SeenItem(entity.id, 0.9, BOX),
        frame=FRAME,
        seen_at=when,
        session=NewSession("phone", "headset", when) if session is None else session,
        model="test",
        others=tuple(SeenItem(other.id, 0.9, BOX) for other in others),
    )


def _see_person(store, person):
    path = store._snapshots.write(FRAME, NOW)
    session = store._db.execute(
        "INSERT INTO capture_session (device, mode, started_at) VALUES ('phone', 'headset', ?)",
        (utc_text(NOW),),
    ).lastrowid
    store._db.execute(
        "INSERT INTO sighting (entity_id, session_id, seen_at, confidence, x1, y1, x2, y2, "
        "snapshot_path, model) VALUES (?, ?, ?, 0.9, 0, 0, 1, 1, ?, 'test')",
        (person.id, session, utc_text(NOW), path),
    )
    return store.last_sighting(person.id)


def _preview_counts(entities=0, fingerprints=0, sightings=0, reminders=0, *, files=0, other=0):
    return {
        "entities": entities,
        "fingerprints": fingerprints,
        "sightings": sightings,
        "reminders": reminders,
        "files": files,
        "other_sightings_without_picture": other,
    }


def _actual_counts(entities=0, fingerprints=0, sightings=0, reminders=0, *, sessions=0, other=0):
    counts = _preview_counts(entities, fingerprints, sightings, reminders, other=other)
    del counts["files"]
    return {**counts, "sessions": sessions}


def test_forget_delete_all_item_only_collects_its_pictures(store, tmp_path):
    item = _teach(store, "Blue bottle")
    other = _teach(store, "Green bottle")
    own = _see(store, item)
    own_closeup = store.example_rows(item.id)[0]["closeup_path"]
    nearby = _see(store, other, item, session=own.session_id)
    keep_closeup = store.example_rows(other.id)[0]["closeup_path"]
    reminder = store.create_reminder(item.id, "Pack it")
    keep_reminder = store.create_reminder(other.id, "Fill it")

    preview = store.forget_preview(item.id)
    assert (preview.name, preview.type) == ("Blue bottle", "item")
    assert preview.counts == _preview_counts(1, 2, 1, 1, files=2)
    assert store.last_sighting(item.id) == own

    result = store.forget(item.id)
    assert result.counts == _actual_counts(1, 2, 1, 1)
    assert set(result.paths) == {own.snapshot_path, own_closeup}
    assert result.reminder_ids == (reminder.id,)
    assert result.session_ids == ()
    assert store.get_entity(item.id) is None
    assert store.example_rows(item.id) == []
    assert store.last_sighting(item.id) is None
    assert store.list_reminders() == [keep_reminder]
    assert [session.id for session in store.list_sessions()] == [own.session_id]
    kept = store.last_sighting(other.id)
    assert kept.snapshot_path == nearby.snapshot_path and kept.other_entity_ids == ()
    assert all((tmp_path / path).is_file() for path in (*result.paths, kept.snapshot_path, keep_closeup))
    assert store.forget_preview(item.id) is None
    assert store.forget(item.id) is None


def test_forget_delete_all_person_marks_nearby_pictures_only_once(store, tmp_path):
    first = _teach(store, "Red bottle")
    second = _teach(store, "Gold bottle")
    person = store.add_entity("Person A", "person")
    another = store.add_entity("Person B", "person")
    own = _see_person(store, person)
    person_closeup = f"examples/{person.id}/" + "a" * 32 + ".jpg"
    store._db.execute(
        "INSERT INTO example VALUES (?, ?, 'face', 'key', x'0102')", (person.id, person_closeup)
    )
    store._db.execute(
        "INSERT INTO reminder (entity_id, text, status, repeat, created_at)"
        " VALUES (?, 'Say hi', 'pending', 0, ?)",
        (person.id, utc_text(NOW)),
    )
    near_first = _see(store, first, person, another)
    near_second = _see(store, second, person)
    unlisted = _see(store, first, when=NOW + timedelta(seconds=10), session=near_first.session_id)
    fingerprints = [store.example_rows(item.id) for item in (first, second)]
    expected_paths = {own.snapshot_path, near_first.snapshot_path, near_second.snapshot_path, person_closeup}

    preview = store.forget_preview(person.id)
    assert (preview.name, preview.type) == ("Person A", "person")
    assert preview.counts == _preview_counts(1, 1, 1, 1, files=4, other=2)
    result = store.forget(person.id)
    assert result.counts == _actual_counts(1, 1, 1, 1, sessions=1, other=2)
    assert set(result.paths) == expected_paths
    assert result.session_ids == (own.session_id,)
    assert store.get_entity(person.id) is None
    assert store.example_rows(person.id) == []
    assert store.list_reminders() == []
    assert [store.example_rows(item.id) for item in (first, second)] == fingerprints
    remaining = {row.id: row for row in store.list_sightings()}
    assert remaining[unlisted.id] == unlisted
    assert remaining[near_first.id].other_entity_ids == (another.id,)
    for near in (near_first, near_second):
        assert remaining[near.id].snapshot_path == f"removed/{near.id}"
        _, day, file = near.snapshot_path.split("/")
        assert (tmp_path / near.snapshot_path).is_file()
        assert store.read_snapshot(day, file) is None

    assert store.forget_preview(another.id).counts == _preview_counts(1)
    assert store.forget(another.id).paths == ()
    assert store.forget(first.id).paths == (unlisted.snapshot_path, fingerprints[0][0]["closeup_path"])
    assert store.forget(None).counts == _actual_counts(1, 2, 1, sessions=1)


def test_forget_delete_all_everything_preserves_only_the_entity_counter(store):
    item = _teach(store, "Silver bottle")
    person = store.add_entity("Person", "person")
    sighting = _see(store, item, person)
    reminder = store.create_reminder(item.id, "Bring it")
    counter = store._db.execute("SELECT last_id FROM entity_counter").fetchone()[0]
    preview = store.forget_preview(None)
    assert (preview.name, preview.type) == (None, None)
    assert preview.counts == _preview_counts(2, 2, 1, 1, files=2)

    result = store.forget(None)
    assert result.counts == _actual_counts(2, 2, 1, 1, sessions=1)
    assert result.reminder_ids == (reminder.id,)
    assert result.session_ids == (sighting.session_id,)
    for table in ("entity", "example", "sighting", "sighting_other", "capture_session", "reminder"):
        assert store._db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0  # noqa: S608
    assert store._db.execute("SELECT last_id FROM entity_counter").fetchone()[0] == counter
    assert store.forget(None).counts == _actual_counts()
    assert _teach(store, "New bottle").id > counter


class _FailCommit:
    def __init__(self, connection, saved):
        self.connection = connection
        self.saved = saved

    def __getattr__(self, name):
        return getattr(self.connection, name)

    def execute(self, sql, parameters=()):
        if sql == "COMMIT":
            if self.saved:
                self.connection.execute(sql)
            raise sqlite3.OperationalError("simulated COMMIT error")
        return self.connection.execute(sql, parameters)


@pytest.mark.parametrize("everything", [False, True], ids=["item", "everything"])
@pytest.mark.parametrize("saved", [False, True], ids=["before_save", "after_save"])
def test_forget_delete_all_checks_commit_errors(store, tmp_path, monkeypatch, saved, everything):
    item = _teach(store, "Bottle")
    sighting = _see(store, item)
    closeup = store.example_rows(item.id)[0]["closeup_path"]
    with monkeypatch.context() as patch:
        patch.setattr(store, "_db", _FailCommit(store._db, saved))
        target = None if everything else item.id
        if saved:
            assert store.forget(target).counts == _actual_counts(1, 2, 1, sessions=1)
        else:
            with pytest.raises(sqlite3.OperationalError, match="simulated COMMIT error"):
                store.forget(target)
    assert (store.get_entity(item.id) is None) == saved
    assert (store.last_sighting(item.id) is None) == saved
    assert (not store.list_sessions()) == saved
    assert all((tmp_path / path).is_file() for path in (sighting.snapshot_path, closeup))


def test_forget_delete_all_rolls_back_if_session_delete_fails(store, tmp_path):
    person = store.add_entity("Person", "person")
    own = _see_person(store, person)
    item = _teach(store, "Bottle")
    near = _see(store, item, person)
    store._db.execute(
        "CREATE TRIGGER block_sessions BEFORE DELETE ON capture_session "
        "BEGIN SELECT RAISE(ABORT, 'failed session delete'); END"
    )

    with pytest.raises(sqlite3.IntegrityError, match="failed session delete"):
        store.forget(person.id)
    assert store.get_entity(person.id) == person
    assert store.last_sighting(person.id) == own
    assert store.last_sighting(item.id) == near
    assert len(store.list_sessions()) == 2
    assert all((tmp_path / sighting.snapshot_path).is_file() for sighting in (own, near))


def test_forget_delete_all_files_counts_blocked_missing_links_and_folders(
    tmp_path, store, monkeypatch, caplog
):
    from zen_glasses.memory import snapshots

    item = _teach(store, "Bottle")
    paths = [
        tmp_path / _see(store, item, when=NOW + timedelta(seconds=10 * i)).snapshot_path for i in range(5)
    ]
    deleted, missing, blocked, link, folder = paths
    closeup = tmp_path / store.example_rows(item.id)[0]["closeup_path"]
    missing.unlink()
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(b"outside")
    link.unlink()
    link.symlink_to(outside)
    folder.unlink()
    folder.mkdir()
    unlink = snapshots.os.unlink

    def refuse_file(path, *args, **kwargs):
        if path == blocked:
            raise PermissionError("private filename")
        return unlink(path, *args, **kwargs)

    result = store.forget(item.id)
    with monkeypatch.context() as patch:
        patch.setattr(snapshots.os, "unlink", refuse_file)
        assert store._clean_up_files((*result.paths, "removed/17")) == {"deleted": 2, "missing": 1, "left": 3}
    assert not deleted.exists() and not closeup.exists()
    assert not closeup.parent.exists()
    assert blocked.is_file() and link.is_symlink() and folder.is_dir()
    assert outside.read_bytes() == b"outside"
    assert "PermissionError" in caplog.text
    assert "private filename" not in caplog.text


@pytest.mark.parametrize("file_phase", ["blocked", "interrupted"])
def test_forget_delete_all_retries_files_at_start_and_refuses_old_snapshot_url(
    tmp_path, monkeypatch, file_phase
):
    from fastapi import HTTPException, Request

    from zen_glasses.api.memory import snapshot
    from zen_glasses.memory import snapshots

    with MemoryStore(tmp_path, clock=lambda: NOW) as store:
        item = _teach(store, "Bottle")
        person = store.add_entity("Person", "person")
        old = _see(store, item, person)
        _, day, name = old.snapshot_path.split("/")
        path = tmp_path / old.snapshot_path
        request = Request({"type": "http", "raw_path": f"/api/{old.snapshot_path}".encode()})
        assert snapshot(day, name, request, store).body == path.read_bytes()

        result = store.forget(person.id)
        assert store.get_entity(person.id) is None
        if file_phase == "blocked":
            unlink = snapshots.os.unlink

            def refuse_file(entry, *args, **kwargs):
                if entry == path:
                    raise PermissionError
                return unlink(entry, *args, **kwargs)

            with monkeypatch.context() as patch:
                patch.setattr(snapshots.os, "unlink", refuse_file)
                assert store._clean_up_files(result.paths) == {"deleted": 0, "missing": 0, "left": 1}
        else:
            removed = _teach(store, "Keys")
            removed_folder = (tmp_path / store.example_rows(removed.id)[0]["closeup_path"]).parent
            store.forget(removed.id)
            assert removed_folder.is_dir()
        assert path.is_file()
        with pytest.raises(HTTPException) as error:
            snapshot(day, name, request, store)
        assert error.value.status_code == 404

    with MemoryStore(tmp_path, clock=lambda: NOW) as store:
        assert not path.exists()
        assert store.get_entity(person.id) is None
        assert store.last_sighting(item.id).snapshot_path == f"removed/{old.id}"
        if file_phase == "interrupted":
            assert not removed_folder.exists()


def test_forget_delete_all_file_sweep_leaves_unrelated_rows_and_protected_folders(
    tmp_path, store, monkeypatch
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from zen_glasses.memory import snapshots

    item = _teach(store, "Bottle")
    kept = store.add_entity("Bag", "item")
    old = _see(store, kept, when=NOW - timedelta(days=8))
    doomed = _see(store, item)
    root = tmp_path / "examples"
    empty, nonempty, linked, current, referenced = (root / str(i) for i in (99, 98, 97, kept.id, 96))
    for folder in (empty, nonempty, current, referenced):
        folder.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    outside_file = outside / ("b" * 32 + ".jpg")
    outside_file.write_bytes(b"keep")
    linked.symlink_to(outside, target_is_directory=True)
    (nonempty / "notes.txt").write_text("keep")
    temporary = empty / ("a" * 32 + ".jpg.tmp")
    temporary.write_bytes(b"unfinished")
    path_under_link = root / "97" / ("b" * 32 + ".jpg")
    referenced_path = "examples/96/" + "c" * 32 + ".jpg"
    store._db.execute("INSERT INTO example VALUES (?, ?, 'model', 'key', x'00')", (kept.id, referenced_path))
    path = tmp_path / doomed.snapshot_path
    deleting, resume = Event(), Event()
    unlink = snapshots.os.unlink

    def pause_delete(entry, *args, **kwargs):
        if entry == path:
            deleting.set()
            assert resume.wait(5)
        return unlink(entry, *args, **kwargs)

    result = store.forget(item.id)
    monkeypatch.setattr(snapshots.os, "unlink", pause_delete)
    with ThreadPoolExecutor(max_workers=2) as workers:
        cleanup = workers.submit(
            store._clean_up_files, (*result.paths, str(path_under_link.relative_to(tmp_path)))
        )
        try:
            assert deleting.wait(3)
            assert workers.submit(store.last_sighting, kept.id).result(3) == old
        finally:
            resume.set()
        assert cleanup.result(3) == {"deleted": 2, "missing": 0, "left": 1}
    assert (tmp_path / old.snapshot_path).is_file()
    assert not empty.exists() and not temporary.exists()
    assert nonempty.is_dir() and linked.is_symlink() and current.is_dir() and referenced.is_dir()
    assert outside_file.read_bytes() == b"keep"


def test_forget_delete_all_counts_and_erases_both_people_and_item_fingerprints(store, tmp_path):
    from zen_glasses.perception.fingerprints import FACE_EXAMPLES, fingerprint_bytes

    item = _teach(store, "Copper bottle")
    for name, vector in zip(("Fern", "Lake"), np.eye(128, dtype=np.float32)[:2], strict=True):
        person = store.save_person(name, None, "test-face-key", [fingerprint_bytes(vector)] * FACE_EXAMPLES)
        assert _see(store, person, item) is not None
    face_count = store._db.execute("SELECT COUNT(*) FROM face_example").fetchone()[0]
    assert face_count == 20
    expected = face_count + len(store.example_rows(item.id))
    assert expected == 22
    assert store.forget_preview(None).counts == _preview_counts(3, expected, 2, files=3)
    result = store.forget(None)
    assert result.counts == _actual_counts(3, expected, 2, sessions=2)
    assert store._db.execute("SELECT * FROM face_example").fetchall() == []
    assert store._db.execute("SELECT * FROM entity").fetchall() == []
    assert store.list_sightings() == []
    assert store._clean_up_files(result.paths) == {"deleted": 3, "missing": 0, "left": 0}

    store.close()
    with MemoryStore(tmp_path, clock=lambda: NOW) as reopened:
        assert reopened._db.execute("SELECT * FROM face_example").fetchall() == []
        assert reopened.people_with_fingerprints("test-face-key") == ([], 0, 0)
