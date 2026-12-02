"""Create and check the local SQLite database before memory starts."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager, suppress
from pathlib import Path

MIGRATIONS = (
    (
        """
        CREATE TABLE entity (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 60),
            name_key TEXT NOT NULL UNIQUE,
            type TEXT NOT NULL CHECK (type IN ('item', 'person')),
            kind TEXT,
            detector_prompt TEXT,
            lookalike_group TEXT
        )
        """,
        """
        CREATE TABLE capture_session (
            id INTEGER PRIMARY KEY,
            device TEXT NOT NULL CHECK (length(device) <= 100),
            mode TEXT NOT NULL CHECK (mode IN ('headset', 'laptop', 'video')),
            started_at TEXT NOT NULL,
            ended_at TEXT
        )
        """,
        """
        CREATE TABLE sighting (
            id INTEGER PRIMARY KEY,
            entity_id INTEGER NOT NULL REFERENCES entity (id) ON DELETE CASCADE,
            session_id INTEGER NOT NULL REFERENCES capture_session (id),
            seen_at TEXT NOT NULL,
            confidence REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
            x1 REAL NOT NULL CHECK (x1 BETWEEN 0 AND 1),
            y1 REAL NOT NULL CHECK (y1 BETWEEN 0 AND 1),
            x2 REAL NOT NULL CHECK (x2 BETWEEN x1 AND 1),
            y2 REAL NOT NULL CHECK (y2 BETWEEN y1 AND 1),
            snapshot_path TEXT NOT NULL UNIQUE,
            model TEXT NOT NULL,
            video_offset REAL
        )
        """,
        """
        CREATE TABLE sighting_other (
            sighting_id INTEGER NOT NULL REFERENCES sighting (id) ON DELETE CASCADE,
            entity_id INTEGER NOT NULL REFERENCES entity (id) ON DELETE CASCADE,
            position INTEGER NOT NULL CHECK (position >= 0),
            PRIMARY KEY (sighting_id, entity_id),
            UNIQUE (sighting_id, position)
        )
        """,
        "CREATE INDEX sighting_by_time ON sighting (seen_at DESC, id DESC)",
        "CREATE INDEX sighting_by_entity_time ON sighting (entity_id, seen_at DESC, id DESC)",
        "CREATE INDEX sighting_by_entity_insert ON sighting (entity_id, id DESC)",
        "CREATE INDEX sighting_other_by_entity ON sighting_other (entity_id)",
    ),
    (
        """
        CREATE TABLE example (
            entity_id INTEGER NOT NULL REFERENCES entity (id) ON DELETE CASCADE,
            closeup_path TEXT NOT NULL,
            model_name TEXT NOT NULL,
            model_key TEXT NOT NULL CHECK (length(model_key) > 0),
            fingerprint BLOB NOT NULL,
            PRIMARY KEY (entity_id, closeup_path, model_key)
        )
        """,
    ),
    (
        """
        CREATE TABLE reminder (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_id INTEGER NOT NULL REFERENCES entity (id) ON DELETE CASCADE,
            text TEXT NOT NULL CHECK (length(text) BETWEEN 1 AND 280),
            status TEXT NOT NULL CHECK (status IN ('pending', 'delivered', 'dismissed', 'cancelled')),
            repeat INTEGER NOT NULL CHECK (repeat IN (0, 1)),
            created_at TEXT NOT NULL,
            delivered_at TEXT,
            revision INTEGER NOT NULL DEFAULT 1
        )
        """,
        "CREATE INDEX reminder_by_entity ON reminder (entity_id)",
    ),
    (
        "CREATE TABLE entity_counter (last_id INTEGER NOT NULL)",
        "INSERT INTO entity_counter SELECT COALESCE(MAX(id), 0) FROM entity",
        # Record direct inserts too, even if that row is deleted before the store adds an entity.
        """
        CREATE TRIGGER remember_entity_id AFTER INSERT ON entity
        BEGIN
            UPDATE entity_counter SET last_id = MAX(last_id, NEW.id);
        END
        """,
    ),
    (
        """
        CREATE TABLE video_job (
            id TEXT PRIMARY KEY CHECK (length(id) = 32),
            session_id INTEGER REFERENCES capture_session (id) ON DELETE SET NULL,
            file_name TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('queued', 'done', 'failed')),
            created_at TEXT NOT NULL
        )
        """,
    ),
    (
        """
        CREATE TABLE face_example (
            id INTEGER PRIMARY KEY,
            entity_id INTEGER NOT NULL REFERENCES entity (id) ON DELETE CASCADE,
            model_key TEXT NOT NULL CHECK (length(model_key) > 0),
            fingerprint BLOB NOT NULL CHECK (length(fingerprint) = 512),
            created_at TEXT NOT NULL
        )
        """,
        "CREATE INDEX face_example_by_entity ON face_example (entity_id)",
    ),
    (
        "CREATE TABLE app_setting (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
        "CREATE TABLE command_log (id INTEGER PRIMARY KEY, at TEXT NOT NULL, command TEXT, path TEXT, "
        "ok INTEGER NOT NULL)",
    ),
)
VERSION_ONE_COLUMNS = {
    "entity": "id name name_key type kind detector_prompt lookalike_group",
    "capture_session": "id device mode started_at ended_at",
    "sighting": "id entity_id session_id seen_at confidence x1 y1 x2 y2 snapshot_path model video_offset",
    "sighting_other": "sighting_id entity_id position",
}
VERSION_TWO_COLUMNS = {
    **VERSION_ONE_COLUMNS,
    "example": "entity_id closeup_path model_name model_key fingerprint",
}
VERSION_THREE_COLUMNS = {
    **VERSION_TWO_COLUMNS,
    "reminder": "id entity_id text status repeat created_at delivered_at revision",
}
VERSION_FOUR_COLUMNS = {**VERSION_THREE_COLUMNS, "entity_counter": "last_id"}
VERSION_FIVE_COLUMNS = {**VERSION_FOUR_COLUMNS, "video_job": "id session_id file_name status created_at"}
VERSION_SIX_COLUMNS = {
    **VERSION_FIVE_COLUMNS,
    "face_example": "id entity_id model_key fingerprint created_at",
}
VERSION_SEVEN_COLUMNS = {
    **VERSION_SIX_COLUMNS,
    "app_setting": "key value",
    "command_log": "id at command path ok",
}
COLUMNS_BY_VERSION = (
    {},
    VERSION_ONE_COLUMNS,
    VERSION_TWO_COLUMNS,
    VERSION_THREE_COLUMNS,
    VERSION_FOUR_COLUMNS,
    VERSION_FIVE_COLUMNS,
    VERSION_SIX_COLUMNS,
    VERSION_SEVEN_COLUMNS,
)


class MemoryStartError(RuntimeError):
    """Memory cannot start safely."""


def prepare_data_dir(data_dir: Path) -> None:
    try:
        data_dir.mkdir(parents=True, mode=0o700, exist_ok=True)
        if data_dir.is_symlink():
            raise OSError
        if os.name != "nt":
            data_dir.chmod(0o700)
    except OSError:
        raise MemoryStartError("Make the memory data folder available to the brain.") from None


@contextmanager
def write_transaction(connection: sqlite3.Connection) -> Iterator[None]:
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield
        connection.execute("COMMIT")
    except BaseException:
        if connection.in_transaction:
            connection.execute("ROLLBACK")
        raise


def _check_database(connection: sqlite3.Connection) -> int:
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if version > len(MIGRATIONS):
        raise MemoryStartError("The memory database is from a newer version of the brain.")
    if version < 0 or connection.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise MemoryStartError("The memory database is damaged.")
    tables = {
        name
        for (name,) in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        if not name.startswith("sqlite_")
    }
    required_tables = COLUMNS_BY_VERSION[version]
    if (version == 0 and tables) or not required_tables.keys() <= tables:
        raise MemoryStartError("The memory database has a damaged schema.")
    for table, required in required_tables.items():
        columns = {name for (name,) in connection.execute("SELECT name FROM pragma_table_info(?)", (table,))}
        if not set(required.split()) <= columns:
            raise MemoryStartError("The memory database has a damaged schema.")
    if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise MemoryStartError("The memory database has damaged references.")
    return version


def _check_existing(path: Path) -> int:
    # Opening read-only first keeps rejected files untouched, including their version.
    try:
        with closing(sqlite3.connect(f"{path.absolute().as_uri()}?mode=ro", uri=True)) as connection:
            return _check_database(connection)
    except sqlite3.OperationalError as exc:
        if exc.sqlite_errorcode != sqlite3.SQLITE_READONLY_ROLLBACK:
            raise

    # A crash left a half-finished change. SQLite must undo it (its normal recovery) before the
    # database can be read. Never check a copy: after another crash, "forget" could not find it.
    with closing(sqlite3.connect(path, isolation_level=None)) as connection:
        return _check_database(connection)


def open_database(data_dir: Path) -> sqlite3.Connection:
    prepare_data_dir(data_dir)
    path = data_dir / "zen.db"
    try:
        existed = path.exists()
        if path.is_symlink() or (existed and (not path.is_file() or path.stat().st_size == 0)):
            raise MemoryStartError("The memory database is damaged.")
        version = _check_existing(path) if existed else 0
        connection = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    except (sqlite3.Error, OSError) as exc:
        raise MemoryStartError(
            f"The memory database is damaged or unavailable ({type(exc).__name__})."
        ) from None

    try:
        # Reading the real file allows SQLite to perform its normal recovery after validation.
        connection.execute("PRAGMA user_version").fetchone()
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA secure_delete = ON")
        if version < len(MIGRATIONS):
            with write_transaction(connection):
                for next_version, statements in enumerate(MIGRATIONS[version:], start=version + 1):
                    for statement in statements:
                        connection.execute(statement)
                    connection.execute(f"PRAGMA user_version = {next_version}")
        connection.row_factory = sqlite3.Row
        return connection
    except sqlite3.Error as exc:
        connection.close()
        if not existed:
            # A failed first migration can leave the empty file sqlite3.connect created.
            # Leave SQLite's journal alone.
            with suppress(OSError):
                if path.stat().st_size == 0 and not path.with_suffix(".db-journal").exists():
                    path.unlink()
        raise MemoryStartError(f"The memory database migration failed ({type(exc).__name__}).") from None


def lock_data_dir(data_dir: Path) -> int:
    """Return a lock descriptor. Closing it (including on a crash) releases the lock."""
    prepare_data_dir(data_dir)
    path = data_dir / ".memory.lock"
    try:
        if path.is_symlink():
            raise OSError
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(path, flags, 0o600)
    except OSError:
        raise MemoryStartError("The brain could not open the memory folder lock.") from None

    try:
        if os.name == "nt":
            import msvcrt

            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        raise MemoryStartError("The memory data folder is already in use by another brain.") from None
    return fd
