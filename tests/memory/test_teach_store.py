import sqlite3
from contextlib import contextmanager
from uuid import uuid4

import pytest
from test_closeups import closeup_bytes

from zen_glasses.memory.store import MemoryStore


def examples(count=10):
    return [(closeup_bytes(), {"key": ("model", b"\x00\x00\x80\x3f")}) for _ in range(count)]


def test_teach_no_retraining_saves_and_appends_without_changing_entity(tmp_path):
    from zen_glasses.memory.store import NameTaken

    with MemoryStore(tmp_path) as store:
        entity = store.save_examples("My bottle", "bottle", None, examples())
        assert store.save_examples("MY BOTTLE", "bottle", entity.id, examples()) == entity
        with pytest.raises(NameTaken):
            store.save_examples("my bottle", "bottle", None, examples())
        assert len(store.example_rows(entity.id)) == 20
        assert len(list((tmp_path / "examples").glob("*/*.jpg"))) == 20
        assert store.get_entity(entity.id).kind == "bottle"


@pytest.mark.parametrize("step", ["file", "entity", "row", "commit", "after_commit", "cancel"])
def test_reliable_demo_twice_teaching_rolls_back_or_keeps_committed_files(tmp_path, monkeypatch, step):
    from zen_glasses.memory import store as memory

    with MemoryStore(tmp_path) as store:
        expected = (OSError, sqlite3.Error, ValueError)
        if step == "file":
            write = store._closeups.write
            paths = []

            def fail_file(*args):
                if paths:
                    raise OSError("private path")
                path = write(*args)
                paths.append(path)
                return path

            monkeypatch.setattr(store._closeups, "write", fail_file)
        elif step in {"entity", "row"}:
            table = "entity" if step == "entity" else "example"
            store._db.execute(
                f"CREATE TEMP TRIGGER injected BEFORE INSERT ON {table} BEGIN SELECT RAISE(ABORT, 'bad'); END"
            )
        elif step in {"commit", "after_commit"}:
            original = memory.write_transaction

            @contextmanager
            def failed_commit(db):
                with original(db):
                    yield
                    if step == "commit":
                        raise sqlite3.OperationalError("before commit")
                if step == "after_commit":
                    raise sqlite3.OperationalError("after commit")

            monkeypatch.setattr(memory, "write_transaction", failed_commit)

        if step == "after_commit":
            entity = store.save_examples("Bottle", "bottle", None, examples())
            assert len(store.example_rows(entity.id)) == 10
            assert len(list((tmp_path / "examples").glob("*/*.jpg"))) == 10
        else:
            with pytest.raises(expected):
                store.save_examples("Bottle", "bottle", None, examples(), may_commit=lambda: step != "cancel")
            assert store.get_entity_by_name("Bottle") is None
            assert store._db.execute("SELECT COUNT(*) FROM example").fetchone()[0] == 0
            assert not (tmp_path / "examples" / "1").exists()


def test_privacy_no_video_stored_closeup_cleanup_keeps_old_rows_and_existing_folder(tmp_path, monkeypatch):
    with MemoryStore(tmp_path) as store:
        entity = store.save_examples("Bottle", "bottle", None, examples())
        kept = set((tmp_path / "examples" / str(entity.id)).glob("*.jpg"))
        unrelated = tmp_path / "examples" / "2"
        unrelated.mkdir()
        loose = unrelated / f"{uuid4().hex}.jpg"
        loose.write_bytes(closeup_bytes())

        with pytest.raises(ValueError):
            store.save_examples("Cup", "cup", None, examples(), may_commit=lambda: False)
        assert unrelated.is_dir() and loose.exists()

    with MemoryStore(tmp_path) as store:
        assert set((tmp_path / "examples" / str(entity.id)).glob("*.jpg")) == kept
        assert len(store.example_rows(entity.id)) == 10
        assert not loose.exists()


def test_mine_model_switch_store_refuses_an_empty_model_key(tmp_path):
    with MemoryStore(tmp_path) as store:
        with pytest.raises(ValueError):
            store.save_examples("Bottle", "bottle", None, [(closeup_bytes(), {"": ("model", b"vector")})])
        assert store.get_entity_by_name("Bottle") is None


@pytest.mark.parametrize("committed", [False, True])
def test_reliable_demo_twice_unknown_commit_leaves_files_for_startup(tmp_path, monkeypatch, committed):
    from zen_glasses.memory import store as memory

    with MemoryStore(tmp_path) as store:
        original = memory.write_transaction

        @contextmanager
        def unavailable_after_commit_attempt(db):
            try:
                with original(db):
                    yield
                    if not committed:
                        raise sqlite3.OperationalError("rollback")
            finally:
                db.set_authorizer(
                    lambda action, *_: (
                        sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ else sqlite3.SQLITE_OK
                    )
                )
            raise sqlite3.OperationalError("database unavailable")

        with monkeypatch.context() as patch:
            patch.setattr(memory, "write_transaction", unavailable_after_commit_attempt)
            with pytest.raises(sqlite3.Error):
                store.save_examples("Bottle", "bottle", None, examples())
        assert len(list(tmp_path.glob("examples/*/*.jpg"))) == 10

    with MemoryStore(tmp_path) as restarted:
        assert (restarted.get_entity_by_name("Bottle") is not None) == committed
        assert len(list(tmp_path.glob("examples/*/*.jpg"))) == (10 if committed else 0)
