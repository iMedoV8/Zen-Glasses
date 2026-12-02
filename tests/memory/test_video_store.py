import sqlite3
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from zen_glasses.memory import store as store_module
from zen_glasses.memory.database import MIGRATIONS, open_database
from zen_glasses.memory.store import MemoryStore, NewSession, NewVideoSighting, SeenItem

NOW = datetime(2026, 12, 1, 9, tzinfo=UTC)
FRAME = np.zeros((12, 10, 3), dtype=np.uint8)
BOX = (0, 0, 1, 1)


def found(entity, video_time=12.5, *others):
    return NewVideoSighting(
        SeenItem(entity.id, 0.9, BOX), FRAME, video_time, tuple(SeenItem(o.id, 0.8, BOX) for o in others)
    )


def files(folder):
    return sorted(path.name for path in folder.glob("snapshots/*/*"))


@pytest.fixture
def store(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: NOW) as memory:
        yield memory


def test_reliable_demo_twice_video_upgrade_keeps_version_four_rows(tmp_path):
    with sqlite3.connect(tmp_path / "zen.db") as db:
        for statements in MIGRATIONS[:4]:
            for statement in statements:
                db.execute(statement)
        db.execute("INSERT INTO entity (id, name, name_key, type) VALUES (7, 'Charger', 'charger', 'item')")
        db.execute("PRAGMA user_version = 4")
    db.close()

    db = open_database(tmp_path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 7
        assert db.execute("SELECT name FROM entity WHERE id = 7").fetchone()[0] == "Charger"
        assert db.execute("SELECT last_id FROM entity_counter").fetchone()[0] == 7
        assert db.execute("SELECT * FROM video_job").fetchall() == []
    finally:
        db.close()


def test_reliable_demo_twice_failed_video_upgrade_changes_nothing(tmp_path, monkeypatch):
    with sqlite3.connect(tmp_path / "zen.db") as db:
        for statements in MIGRATIONS[:4]:
            for statement in statements:
                db.execute(statement)
        db.execute("PRAGMA user_version = 4")
    db.close()
    monkeypatch.setattr(
        "zen_glasses.memory.database.MIGRATIONS", (*MIGRATIONS[:4], (*MIGRATIONS[4], "BROKEN SQL"))
    )
    with pytest.raises(store_module.MemoryStartError):
        open_database(tmp_path)
    with sqlite3.connect(tmp_path / "zen.db") as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
        assert db.execute("SELECT name FROM sqlite_schema WHERE name = 'video_job'").fetchone() is None
    db.close()


@pytest.mark.parametrize("stage", ["picture", "row"])
def test_reliable_demo_twice_video_results_are_all_or_none(store, tmp_path, monkeypatch, stage):
    charger, cable = store.add_entity("Charger", "item"), store.add_entity("Cable", "item")
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")

    calls = []
    target, name = (store._snapshots, "write") if stage == "picture" else (store, "_add_sighting")
    original = getattr(target, name)

    def fail_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("second one failed")
        return original(*args, **kwargs)

    monkeypatch.setattr(target, name, fail_second)
    with pytest.raises(OSError, match="second one failed"):
        store.save_video_results("a" * 32, NOW, "zen-ft", [found(charger), found(cable)])
    assert store.list_sightings() == [] and store.list_sessions() == [] and files(tmp_path) == []
    job = store.get_video_job("a" * 32)
    assert (job.status, job.session_id) == ("queued", None)


@pytest.mark.parametrize("saved", [True, False])
def test_reliable_demo_twice_video_commit_error_keeps_only_saved_pictures(
    store, tmp_path, monkeypatch, saved
):
    charger = store.add_entity("Charger", "item")
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")
    database = store._db

    class CommitError:
        def __getattr__(self, name):
            return getattr(database, name)

        def execute(self, sql, *args):
            if sql != "COMMIT":
                return database.execute(sql, *args)
            database.execute("COMMIT" if saved else "ROLLBACK")
            raise sqlite3.OperationalError("commit")

    monkeypatch.setattr(store, "_db", CommitError())
    if saved:
        store.save_video_results("a" * 32, NOW, "zen-ft", [found(charger)])
    else:
        with pytest.raises(sqlite3.OperationalError):
            store.save_video_results("a" * 32, NOW, "zen-ft", [found(charger)])
    monkeypatch.setattr(store, "_db", database)
    assert len(store.list_sightings()) == len(files(tmp_path)) == int(saved)
    assert store.get_video_job("a" * 32).status == ("done" if saved else "queued")


def test_video_last_seen_answers_after_restart(tmp_path):
    first, second = "a" * 32, "b" * 32
    with MemoryStore(tmp_path, clock=lambda: NOW) as store:
        charger, cable = store.add_entity("Charger", "item"), store.add_entity("Sara's cable", "item")
        for job, seconds in ((first, 12.5), (second, 75)):
            store.create_video_job(job, job + ".mp4")
            assert store.video_last_seen(job, charger.id) is None  # not done yet
            store.save_video_results(job, NOW, "zen-ft", [found(charger, seconds, cable)])

    with MemoryStore(tmp_path, clock=lambda: NOW + timedelta(days=1)) as store:
        seen = store.video_last_seen(first, charger.id)
        assert seen.answer == "Last clearly seen at 0:12 in this video near Sara's cable."
        assert seen.sighting.video_offset == 12.5 and seen.sighting.seen_at == NOW
        assert store.read_snapshot(*seen.sighting.snapshot_path.split("/")[1:]) is not None
        assert store.video_last_seen(second, charger.id).sighting.video_offset == 75
        missing = store.video_last_seen(first, cable.id)
        assert missing.sighting is None
        assert missing.answer == "I have no clear sighting of Sara's cable in this video."
        assert store.video_last_seen(first, 999) is None
        assert store.video_last_seen("c" * 32, charger.id) is None
        assert [session.mode for session in store.list_sessions()] == ["video", "video"]


def test_video_last_seen_empty_result_still_answers(store):
    charger = store.add_entity("Charger", "item")
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")
    store.save_video_results("a" * 32, NOW, "zen-ft", [])
    assert store.list_sessions() == []
    answer = store.video_last_seen("a" * 32, charger.id).answer
    assert answer == "I have no clear sighting of the Charger in this video."


def test_forget_delete_all_video_save_skips_an_item_that_is_gone(store, tmp_path):
    charger, cable = store.add_entity("Charger", "item"), store.add_entity("Cable", "item")
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")
    store.forget(cable.id)
    store.save_video_results("a" * 32, NOW, "zen-ft", [found(cable), found(charger, 3, cable)])
    (sighting,) = store.list_sightings()
    assert sighting.entity_id == charger.id and sighting.other_entity_ids == ()
    assert len(files(tmp_path)) == 1


@pytest.mark.parametrize("status", ["done", "failed"])
def test_reliable_demo_twice_finished_video_cannot_be_saved_again(store, tmp_path, status):
    charger = store.add_entity("Charger", "item")
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")
    store.finish_video_job("a" * 32) if status == "failed" else store.save_video_results(
        "a" * 32, NOW, "zen-ft", []
    )
    for job in ("a" * 32, "c" * 32):
        with pytest.raises(ValueError, match="unfinished video"):
            store.save_video_results(job, NOW, "zen-ft", [found(charger)])
    store.finish_video_job("a" * 32)  # a late failure does not undo a saved search
    assert store.get_video_job("a" * 32).status == status
    assert store.list_sightings() == [] and files(tmp_path) == []


def test_reliable_demo_twice_unfinished_video_fails_at_start(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: NOW) as store:
        for job in ("a", "b", "c"):
            store.create_video_job(job * 32, job * 32 + ".mp4")
        store.save_video_results("b" * 32, NOW, "zen-ft", [])
    with MemoryStore(tmp_path, clock=lambda: NOW) as store:
        statuses = [store.get_video_job(job * 32).status for job in ("a", "b", "c")]
        assert statuses == ["failed", "done", "failed"]


def test_privacy_no_video_stored_cleans_up_video_data(tmp_path):
    job, empty = "a" * 32, "b" * 32
    finished = NOW + timedelta(minutes=50)  # an upload can end long after its job was created
    with MemoryStore(tmp_path, clock=lambda: NOW) as store:
        charger = store.add_entity("Charger", "item")
        for name in (job, empty):
            store.create_video_job(name, name + ".mp4")
        store.save_video_results(job, finished, "zen-ft", [found(charger)])
        store.save_video_results(empty, finished, "zen-ft", [])

    with MemoryStore(tmp_path, clock=lambda: NOW + timedelta(days=7, minutes=10)) as store:
        assert store.get_video_job(empty) is None
        assert store.video_last_seen(job, charger.id).sighting is not None  # kept with its result

    with MemoryStore(tmp_path, clock=lambda: finished + timedelta(days=7, seconds=1)) as store:
        assert store.get_video_job(job) is None
        assert store.list_sightings() == [] and store.list_sessions() == [] and files(tmp_path) == []


def test_privacy_no_video_stored_session_cleanup_keeps_the_finished_job(store):
    charger = store.add_entity("Charger", "item")
    store.save_sighting(
        SeenItem(charger.id, 0.9, BOX),
        frame=FRAME,
        seen_at=NOW,
        session=NewSession("phone", "headset", NOW),
        model="zen-ft",
    )
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")
    cable = store.add_entity("Cable", "item")
    store.save_video_results("a" * 32, NOW, "zen-ft", [found(cable)])
    store.forget(cable.id)
    job = store.get_video_job("a" * 32)
    assert (job.status, job.session_id) == ("done", None)
    assert [session.mode for session in store.list_sessions()] == ["headset"]


def see_live(store, entity, when):
    return store.save_sighting(
        SeenItem(entity.id, 0.9, BOX),
        frame=FRAME,
        seen_at=when,
        session=NewSession("phone", "headset", when),
        model="zen-ft",
    )


def test_where_last_seen_ignores_video(store):
    charger = store.add_entity("Charger", "item")
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")
    store.save_video_results("a" * 32, NOW, "zen-ft", [found(charger)])
    assert store.last_sighting(charger.id) is None
    assert store.last_seen(charger.id).answer == "I haven't seen the Charger in the last 7 days."

    # A live sighting 1 second after the upload is saved, and stays "last seen" after a later video.
    live = see_live(store, charger, NOW + timedelta(seconds=1))
    assert live is not None
    store.create_video_job("c" * 32, "d" * 32 + ".mp4")
    store.save_video_results("c" * 32, NOW + timedelta(hours=1), "zen-ft", [found(charger)])
    assert store.last_sighting(charger.id) == live


def test_where_log_sightings_marks_video(store):
    charger = store.add_entity("Charger", "item")
    live = see_live(store, charger, NOW)
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")
    # The live 10-second rule does not stop a video result, and the live rule still works after it.
    store.save_video_results("a" * 32, NOW + timedelta(seconds=1), "zen-ft", [found(charger, 0)])
    assert see_live(store, charger, NOW + timedelta(seconds=9)) is None

    video, first = store.list_sightings()
    assert first == live and first.video_offset is None
    assert video.video_offset == 0  # the very first picture of a video still counts as video
    assert store.last_sighting(charger.id) == live
    modes = {session.id: session.mode for session in store.list_sessions()}
    assert (modes[video.session_id], modes[first.session_id]) == ("video", "headset")


def test_forget_by_name_everything_deletes_video_jobs(store, tmp_path):
    charger = store.add_entity("Charger", "item")
    done, unfinished = "a" * 32, "c" * 32
    for job in (done, unfinished):
        store.create_video_job(job, job + ".mp4")
    store.save_video_results(done, NOW, "zen-ft", [found(charger)])

    result = store.forget(None)
    store._clean_up_files(result.paths)
    assert store.get_video_job(done) is None and store.get_video_job(unfinished) is None
    assert store._db.execute("SELECT COUNT(*) FROM video_job").fetchone()[0] == 0
    assert store.list_sightings() == [] and store.list_sessions() == [] and files(tmp_path) == []
    # A search that was still running cannot bring anything back.
    with pytest.raises(ValueError, match="unfinished video"):
        store.save_video_results(unfinished, NOW, "zen-ft", [found(charger)])
    assert files(tmp_path) == []


def test_forget_by_name_everything_keeps_video_jobs_if_the_save_fails(store, monkeypatch):
    store.create_video_job("a" * 32, "b" * 32 + ".mp4")  # the only row: no item and no session
    database = store._db

    class CommitError:
        def __getattr__(self, name):
            return getattr(database, name)

        def execute(self, sql, *args):
            if sql != "COMMIT":
                return database.execute(sql, *args)
            database.execute("ROLLBACK")
            raise sqlite3.OperationalError("commit")

    monkeypatch.setattr(store, "_db", CommitError())
    with pytest.raises(sqlite3.OperationalError, match="commit"):
        store.forget(None)
    monkeypatch.setattr(store, "_db", database)
    assert store.get_video_job("a" * 32).status == "queued"


@pytest.mark.parametrize("mixed", [False, True])
def test_video_last_seen_skips_person_results_even_when_live_sightings_can_save(store, tmp_path, mixed):
    person = store.add_entity("Made-up person", "person")
    item = store.add_entity("Made-up item", "item")
    live = store.save_sighting(
        found(person).item,
        frame=FRAME,
        seen_at=NOW,
        session=NewSession("phone", "headset", NOW),
        model="sface",
    )
    assert live is not None
    earlier = set(files(tmp_path))
    job = "f" * 32
    store.create_video_job(job, job + ".mp4")
    candidates = [found(person), found(item)] if mixed else [found(person)]
    store.save_video_results(job, NOW, "objects", candidates)
    assert store.list_sightings(entity_id=person.id) == [live]
    assert store.video_last_seen(job, person.id).sighting is None
    assert len(set(files(tmp_path)) - earlier) == int(mixed)
    assert set(files(tmp_path)) >= earlier
    assert [session.mode for session in store.list_sessions()] == ["headset"] + ["video"] * mixed
    answer = store.video_last_seen(job, item.id)
    assert (answer.sighting is not None) == mixed
    if mixed:
        assert answer.sighting.entity_id == item.id and answer.sighting.video_offset == 12.5
