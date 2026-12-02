import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from stat import S_IMODE

import pytest


def test_reliable_demo_twice_memory_database_reopens_with_safety_settings(tmp_path):
    from zen_glasses.memory.database import open_database

    data = tmp_path / "memory"
    for _ in range(2):
        with closing(open_database(data)) as connection:
            assert connection.isolation_level is None
            assert connection.execute("PRAGMA user_version").fetchone()[0] == 7
            assert [row[1] for row in connection.execute("PRAGMA table_info(app_setting)")] == [
                "key",
                "value",
            ]
            assert [row[1] for row in connection.execute("PRAGMA table_info(command_log)")] == [
                "id",
                "at",
                "command",
                "path",
                "ok",
            ]
            assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            assert connection.execute("PRAGMA secure_delete").fetchone()[0] == 1
        if os.name != "nt":
            assert S_IMODE(data.stat().st_mode) == 0o700
            data.chmod(0o755)  # An existing data directory must be made private too.


def test_reliable_demo_twice_failed_migration_rolls_back_schema_and_version(tmp_path, monkeypatch):
    from zen_glasses.memory import database

    with closing(database.open_database(tmp_path)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 7
    path = tmp_path / "zen.db"
    original = path.read_bytes()
    monkeypatch.setattr(
        database, "MIGRATIONS", (*database.MIGRATIONS, ("CREATE TABLE partial (id INT)", "bad SQL"))
    )
    with pytest.raises(database.MemoryStartError, match="migration"):
        database.open_database(tmp_path)
    assert path.read_bytes() == original
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 7
        assert connection.execute("SELECT name FROM sqlite_schema WHERE name = 'partial'").fetchone() is None


@pytest.mark.parametrize("kind", ["newer", "damaged", "missing schema"])
def test_reliable_demo_twice_memory_database_refuses_invalid_files_unchanged(tmp_path, kind):
    from zen_glasses.memory.database import MemoryStartError, open_database

    path = tmp_path / "zen.db"
    if kind == "damaged":
        path.write_bytes(b"damaged database")
    else:
        version = 99 if kind == "newer" else 1
        with closing(sqlite3.connect(path)) as connection:
            connection.execute(f"PRAGMA user_version = {version}")
    original = path.read_bytes()
    with pytest.raises(MemoryStartError, match="newer|damaged"):
        open_database(tmp_path)
    assert path.read_bytes() == original


def test_reliable_demo_twice_memory_database_recovers_a_hot_journal(tmp_path, monkeypatch):
    from zen_glasses.memory import database
    from zen_glasses.memory.database import open_database

    with closing(open_database(tmp_path)) as connection:
        connection.execute("CREATE TABLE recovery_check (value TEXT)")
        connection.execute("INSERT INTO recovery_check VALUES ('committed')")
    path = tmp_path / "zen.db"
    # Force uncommitted pages to disk, then exit without letting SQLite close the journal.
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import os, sqlite3, sys
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute('PRAGMA cache_size = 2')
db.execute('BEGIN IMMEDIATE')
db.execute("UPDATE recovery_check SET value = 'uncommitted'")
db.executemany("INSERT INTO recovery_check VALUES (?)", [('x' * 8000,)] * 100)
os._exit(0)
""",
            str(path),
        ],
        check=True,
        timeout=10,
    )
    assert (tmp_path / "zen.db-journal").is_file()

    # Never check a copy: if the brain crashed again, "forget" could not find that copy.
    checked = []
    check = database._check_database

    def record(connection):
        version = check(connection)
        checked.append(Path(connection.execute("PRAGMA database_list").fetchone()[2]).resolve())
        return version

    monkeypatch.setattr(database, "_check_database", record)
    with closing(open_database(tmp_path)) as connection:
        assert checked == [path.resolve()]
        assert [row[0] for row in connection.execute("SELECT value FROM recovery_check")] == ["committed"]


def test_reliable_demo_twice_failed_first_migration_leaves_a_retryable_folder(tmp_path, monkeypatch):
    from zen_glasses.memory import database

    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", (("CREATE TABLE partial (id INT)", "bad SQL"),))
        with pytest.raises(database.MemoryStartError, match="migration"):
            database.open_database(tmp_path)
    with closing(database.open_database(tmp_path)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 7
        assert connection.execute("SELECT name FROM sqlite_schema WHERE name = 'partial'").fetchone() is None


def _version_one(path):
    from zen_glasses.memory.database import MIGRATIONS

    with closing(sqlite3.connect(path)) as connection:
        for statement in MIGRATIONS[0]:
            connection.execute(statement)
        connection.execute(
            "INSERT INTO entity (id, name, name_key, type) VALUES (1, 'Bottle', 'bottle', 'item')"
        )
        connection.execute("PRAGMA user_version = 1")
        connection.commit()


def test_reliable_demo_twice_examples_migrate_version_one_and_cascade(tmp_path):
    from zen_glasses.memory.database import open_database

    _version_one(tmp_path / "zen.db")
    with closing(open_database(tmp_path)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 7
        assert connection.execute("SELECT name FROM entity WHERE id = 1").fetchone()[0] == "Bottle"
        connection.execute("INSERT INTO example VALUES (1, 'crop.jpg', 'model', 'key', x'0102')")
        connection.execute("DELETE FROM entity WHERE id = 1")
        assert connection.execute("SELECT COUNT(*) FROM example").fetchone()[0] == 0


def test_reliable_demo_twice_examples_failed_upgrade_leaves_v1_unchanged(tmp_path, monkeypatch):
    from zen_glasses.memory import database

    path = tmp_path / "zen.db"
    _version_one(path)
    original = path.read_bytes()
    monkeypatch.setattr(
        database, "MIGRATIONS", (database.MIGRATIONS[0], ("CREATE TABLE example (id INT)", "bad SQL"))
    )
    with pytest.raises(database.MemoryStartError, match="migration"):
        database.open_database(tmp_path)
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "damaged_example", ["DROP TABLE example", "ALTER TABLE example RENAME COLUMN fingerprint TO wrong"]
)
def test_reliable_demo_twice_version_two_requires_example_columns(tmp_path, damaged_example):
    from zen_glasses.memory.database import MemoryStartError, open_database

    path = tmp_path / "zen.db"
    with closing(open_database(tmp_path)) as connection:
        connection.execute(damaged_example)
    original = path.read_bytes()
    with pytest.raises(MemoryStartError, match="damaged schema"):
        open_database(tmp_path)
    assert path.read_bytes() == original


def _version_two(path):
    from zen_glasses.memory.database import MIGRATIONS

    _version_one(path)
    with closing(sqlite3.connect(path)) as connection, connection:
        for statement in MIGRATIONS[1]:
            connection.execute(statement)
        connection.execute("INSERT INTO example VALUES (1, 'crop.jpg', 'model', 'key', x'0102')")
        connection.execute("PRAGMA user_version = 2")


@pytest.mark.parametrize("legacy", [_version_one, _version_two], ids=["v1", "v2"])
def test_remind_on_item_migration_preserves_rows_and_cascades(tmp_path, legacy):
    from zen_glasses.memory.database import open_database

    legacy(tmp_path / "zen.db")
    with closing(open_database(tmp_path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 7
        assert db.execute("SELECT name FROM entity").fetchone()[0] == "Bottle"
        if legacy is _version_two:
            assert db.execute("SELECT fingerprint FROM example").fetchone()[0] == b"\x01\x02"
        insert = (
            "INSERT INTO reminder (entity_id, text, status, repeat, created_at) "
            "VALUES (1, ?, ?, ?, '2026-11-29T08:12:00.000000Z')"
        )
        for values in [("", "pending", 0), ("x" * 281, "pending", 0), ("x", "other", 0), ("x", "pending", 2)]:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(insert, values)
        first = db.execute(insert, ("first", "pending", 0)).lastrowid
        db.execute("DELETE FROM reminder")
        assert db.execute(insert, ("second", "pending", 1)).lastrowid > first
        db.execute("DELETE FROM entity")
        assert db.execute("SELECT COUNT(*) FROM reminder").fetchone()[0] == 0
    with closing(open_database(tmp_path)) as db:
        assert db.execute("SELECT name FROM sqlite_schema WHERE name = 'sqlite_sequence'").fetchone()


@pytest.mark.parametrize("legacy", [_version_one, _version_two], ids=["v1", "v2"])
def test_reliable_demo_twice_failed_reminder_migration_is_atomic(tmp_path, monkeypatch, legacy):
    from zen_glasses.memory import database

    path = tmp_path / "zen.db"
    legacy(path)
    original = path.read_bytes()
    monkeypatch.setattr(
        database, "MIGRATIONS", (*database.MIGRATIONS[:2], ("CREATE TABLE reminder (id INT)", "bad SQL"))
    )
    with pytest.raises(database.MemoryStartError, match="migration"):
        database.open_database(tmp_path)
    assert path.read_bytes() == original


def _linked_legacy_rows(path, version):
    from zen_glasses.memory.database import COLUMNS_BY_VERSION, MIGRATIONS

    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        for statements in MIGRATIONS[:version]:
            for statement in statements:
                db.execute(statement)
        db.execute(f"PRAGMA user_version = {version}")
        db.execute("INSERT INTO entity VALUES (7, 'Bottle', 'bottle', 'item', 'bottle', NULL, NULL)")
        db.execute("INSERT INTO entity VALUES (31, 'Person', 'person', 'person', NULL, NULL, NULL)")
        db.execute("INSERT INTO capture_session VALUES (3, 'phone', 'headset', 'start', 'end')")
        db.execute("INSERT INTO sighting VALUES (5, 7, 3, 'seen', 0.9, 0, 0, 1, 1, 'picture', 'model', NULL)")
        db.execute("INSERT INTO sighting_other VALUES (5, 31, 0)")
        if version >= 2:
            db.execute("INSERT INTO example VALUES (7, 'closeup', 'model', 'key', x'0102')")
        if version >= 3:
            db.execute("INSERT INTO reminder VALUES (11, 7, 'Pack', 'pending', 0, 'created', NULL, 2)")
        return {
            table: db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()  # noqa: S608
            for table in COLUMNS_BY_VERSION[version]
        }


@pytest.mark.parametrize("version", [1, 2, 3])
def test_forget_delete_all_migration_preserves_linked_rows(tmp_path, version):
    from zen_glasses.memory.database import open_database

    original = _linked_legacy_rows(tmp_path / "zen.db", version)
    with closing(open_database(tmp_path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 7
        for table, rows in original.items():
            assert [tuple(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY 1")] == rows  # noqa: S608
        assert db.execute("SELECT last_id FROM entity_counter").fetchone()[0] == 31
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


@pytest.mark.parametrize("version", [1, 2, 3])
def test_forget_delete_all_failed_version_four_rolls_back_upgrade(tmp_path, monkeypatch, version):
    from zen_glasses.memory import database

    path = tmp_path / "zen.db"
    _linked_legacy_rows(path, version)
    original = path.read_bytes()
    version_four = next(iter(database.MIGRATIONS[3:]), ())
    with monkeypatch.context() as patch:
        patch.setattr(database, "MIGRATIONS", (*database.MIGRATIONS[:3], (*version_four, "bad SQL")))
        with pytest.raises(database.MemoryStartError, match="migration"):
            database.open_database(tmp_path)
    assert path.read_bytes() == original
    with closing(database.open_database(tmp_path)) as db:
        assert db.execute("SELECT last_id FROM entity_counter").fetchone()[0] == 31


def test_forget_delete_all_entity_ids_survive_deletes_and_restart(tmp_path):
    from io import BytesIO

    from PIL import Image

    from zen_glasses.memory.store import MemoryStore

    output = BytesIO()
    Image.new("RGB", (256, 256)).save(output, "JPEG")
    examples = [(output.getvalue(), {"key": ("model", b"example")})]
    with MemoryStore(tmp_path) as store:
        first = store.add_entity("Bag", "item")
        store._db.execute("DELETE FROM entity WHERE id = ?", (first.id,))
        taught = store.save_examples("Bottle", "bottle", None, examples)
        assert taught.id > first.id
        store._db.execute(
            "INSERT INTO entity (id, name, name_key, type) VALUES (100, 'High', 'high', 'item')"
        )
        store._db.execute("DELETE FROM entity")
    with MemoryStore(tmp_path) as store:
        added = store.add_entity("Keys", "item")
        assert added.id == 101
        store._db.execute("DELETE FROM entity")
        assert store.save_examples("Wallet", "wallet", None, examples).id == 102


def _face_legacy_rows(path, version):
    from zen_glasses.memory.database import COLUMNS_BY_VERSION, MIGRATIONS

    _linked_legacy_rows(path, min(version, 3))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys = ON")
        for statements in MIGRATIONS[3:version]:
            for statement in statements:
                db.execute(statement)
        if version >= 4:
            db.execute("UPDATE entity_counter SET last_id = 51")
        if version == 5:
            db.execute("INSERT INTO video_job VALUES (?, 3, 'made-up.mp4', 'done', 'created')", ("a" * 32,))
        db.execute(f"PRAGMA user_version = {version}")
        tables = list(COLUMNS_BY_VERSION[version])
        if version >= 3:
            tables.append("sqlite_sequence")
        return {
            table: db.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()  # noqa: S608
            for table in tables
        }


@pytest.mark.parametrize("version", [1, 2, 3, 4, 5])
def test_faces_learn_on_naming_version_six_preserves_linked_rows(tmp_path, version):
    from zen_glasses.memory.database import open_database

    original = _face_legacy_rows(tmp_path / "zen.db", version)
    with closing(open_database(tmp_path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 7
        for table, rows in original.items():
            assert [tuple(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY 1")] == rows  # noqa: S608
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT * FROM face_example").fetchall() == []


@pytest.mark.parametrize("version", [1, 2, 3, 4, 5])
def test_faces_learn_on_naming_failed_version_six_preserves_file(tmp_path, monkeypatch, version):
    from zen_glasses.memory import database

    path = tmp_path / "zen.db"
    _face_legacy_rows(path, version)
    original = path.read_bytes()
    version_six = next(iter(database.MIGRATIONS[5:]), ())
    monkeypatch.setattr(database, "MIGRATIONS", (*database.MIGRATIONS[:5], (*version_six, "bad SQL")))
    with pytest.raises(database.MemoryStartError, match="migration"):
        database.open_database(tmp_path)
    assert path.read_bytes() == original
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == version


def test_faces_learn_on_naming_version_six_checks_examples_and_cascades(tmp_path):
    from zen_glasses.memory.database import open_database

    _face_legacy_rows(tmp_path / "zen.db", 5)
    with closing(open_database(tmp_path)) as db:
        insert = (
            "INSERT INTO face_example (entity_id, model_key, fingerprint, created_at) "
            "VALUES (31, ?, ?, 'now')"
        )
        for key, blob in [("", bytes(512)), ("key", bytes(511)), ("key", bytes(513))]:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(insert, (key, blob))
        db.execute(insert, ("key", bytes(512)))
        indexes = db.execute("SELECT name FROM pragma_index_list('face_example')").fetchall()
        assert any(
            [row[0] for row in db.execute("SELECT name FROM pragma_index_info(?)", (index,))] == ["entity_id"]
            for (index,) in indexes
        )
        db.execute("DELETE FROM entity WHERE id = 31")
        assert db.execute("SELECT COUNT(*) FROM face_example").fetchone()[0] == 0


@pytest.mark.parametrize(
    "damage", ["DROP TABLE face_example", "ALTER TABLE face_example RENAME COLUMN fingerprint TO wrong"]
)
def test_faces_learn_on_naming_refuses_damaged_version_six_schema(tmp_path, damage):
    from zen_glasses.memory.database import MemoryStartError, open_database

    with closing(open_database(tmp_path)) as db:
        db.execute(damage)
    path = tmp_path / "zen.db"
    original = path.read_bytes()
    with pytest.raises(MemoryStartError, match="damaged schema"):
        open_database(tmp_path)
    assert path.read_bytes() == original
