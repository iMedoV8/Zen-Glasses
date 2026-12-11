import asyncio
import sqlite3
from contextlib import asynccontextmanager, closing

from zen_glasses.api.live_forget import LiveForget
from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.assistant.commands import Forget
from zen_glasses.memory.database import MIGRATIONS
from zen_glasses.memory.store import MemoryStore


@asynccontextmanager
async def _assistant(store, clock=lambda: 0):
    from zen_glasses.assistant.service import Assistant

    memory = LiveMemory(store)
    reminders = LiveReminders(memory, 0)
    forget = LiveForget(memory, reminders)
    try:
        yield Assistant(store, reminders, None, forget, lambda: None, clock=clock)
    finally:
        await reminders.close()
        await asyncio.to_thread(memory.close)


def test_voice_fixed_commands_settings_survive_version_seven_upgrade_and_reopen(tmp_path):
    with closing(sqlite3.connect(tmp_path / "zen.db")) as db, db:
        for migration in MIGRATIONS[:6]:
            for statement in migration:
                db.execute(statement)
        db.execute("PRAGMA user_version = 6")
        db.execute("INSERT INTO entity (id, name, name_key, type) VALUES (1, 'Keys', 'keys', 'item')")

    with MemoryStore(tmp_path) as store:
        assert store.get_entity(1).name == "Keys"
        assert store.get_setting("fictional_setting") is None
        store.set_setting("fictional_setting", "first")
        store.set_setting("fictional_setting", "second")
    with MemoryStore(tmp_path) as store:
        assert store.get_setting("fictional_setting") == "second"


def test_voice_fixed_commands_log_is_bounded_and_forget_everything_clears_it(tmp_path):
    with MemoryStore(tmp_path) as store, closing(sqlite3.connect(tmp_path / "zen.db")) as db:
        store.set_setting("example", "value")
        for _ in range(2):
            store.log_command("name_this", "rules", True)
        for _ in range(1_000):
            store.log_command(None, None, False)
        assert db.execute("SELECT COUNT(*), MIN(id), MAX(id) FROM command_log").fetchone() == (1_000, 3, 1002)
        assert db.execute("SELECT DISTINCT command, path, ok FROM command_log").fetchall() == [
            (None, None, 0)
        ]
        assert store.forget(None) is not None
        assert db.execute("SELECT COUNT(*) FROM command_log").fetchone() == (0,)
        assert store.get_setting("example") == "value"


def test_forget_by_name_voice_confirmation_expires_at_thirty_seconds(tmp_path):
    async def run(store):
        now = 10
        item = store.add_entity("Keys", "item")
        async with _assistant(store, clock=lambda: now) as assistant:
            assert (await assistant.handle_text("forget Keys")).confirm
            now += 30
            assert (await assistant.handle_text("yes")).command is None
            assert (await assistant.handle_text("yes")).command is None
            assert store.get_entity(item.id) == item

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_forget_by_name_voice_confirmation_checks_same_id_and_exact_name(tmp_path):
    async def run(store):
        item = store.add_entity("Keys", "item")
        async with _assistant(store) as assistant:
            assert (await assistant.handle_text("forget Keys")).confirm
            with closing(sqlite3.connect(tmp_path / "zen.db")) as db, db:
                db.execute("UPDATE entity SET name = ? WHERE id = ?", ("KEYS", item.id))
            assert "already gone" in (await assistant.handle_text("yes")).reply
            assert store.get_entity(item.id).name == "KEYS"

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_voice_fixed_commands_confirmed_field_is_ignored(tmp_path, monkeypatch):
    async def run(store):
        item = store.add_entity("Keys", "item")
        async with _assistant(store) as assistant:
            understand = assistant._understand

            async def from_model(text):
                if text == "forget Keys":
                    return Forget(tool="forget", name="Keys", confirmed=True), "cloud"
                return await understand(text)

            monkeypatch.setattr(assistant, "_understand", from_model)
            reply = await assistant.handle_text("forget Keys")
            assert reply.confirm
            assert reply.path == "cloud"
            assert store.get_entity(item.id) == item

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))
