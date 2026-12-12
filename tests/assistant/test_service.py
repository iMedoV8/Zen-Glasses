import asyncio
import sqlite3
from contextlib import asynccontextmanager, closing
from io import BytesIO

import pytest
from PIL import Image

from zen_glasses.api.live_forget import LiveForget
from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.assistant.commands import Forget
from zen_glasses.enrolment.items import Status, TeachingBusy
from zen_glasses.memory.database import MIGRATIONS
from zen_glasses.memory.store import MemoryStore, NameTaken


@asynccontextmanager
async def _assistant(store, clock=lambda: 0, *, teaching=None):
    from zen_glasses.assistant.service import Assistant

    memory = LiveMemory(store)
    reminders = LiveReminders(memory, 0)
    forget = LiveForget(memory, reminders)
    try:
        yield Assistant(store, reminders, teaching, forget, lambda: None, clock=clock)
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


def test_forget_by_name_voice_deletes_immediately(tmp_path):
    async def run(store):
        item = store.add_entity("Keys", "item")
        async with _assistant(store) as assistant:
            reply = await assistant.handle_text("forget Keys")
            assert reply.reply == "Forgot Keys."
            assert (reply.command, reply.path, reply.confirm) == ("forget", "rules", False)
            assert store.get_entity(item.id) is None
            assert (await assistant.handle_text("yes")).command is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_forget_by_name_voice_missing_or_already_gone_is_safe(tmp_path):
    async def run(store):
        item = store.add_entity("Keys", "item")
        async with _assistant(store) as assistant:
            assert (await assistant.handle_text("forget Keys")).reply == "Forgot Keys."
            again = await assistant.handle_text("forget Keys")
            assert again.reply == "I don't know anything called 'Keys' yet."
            assert not again.confirm
            assert store.get_entity(item.id) is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_voice_fixed_commands_cloud_forget_named_item_and_blocks_bulk(tmp_path, monkeypatch):
    async def run(store):
        item = store.add_entity("Keys", "item")
        other = store.add_entity("Wallet", "item")
        async with _assistant(store) as assistant:
            understand = assistant._understand

            async def from_model(text):
                if text == "forget Keys":
                    return Forget(tool="forget", name="Keys", confirmed=True), "cloud"
                if text == "forget everything":
                    return Forget(tool="forget", name="everything", confirmed=True), "cloud"
                return await understand(text)

            monkeypatch.setattr(assistant, "_understand", from_model)
            reply = await assistant.handle_text("forget Keys")
            assert (reply.reply, reply.path, reply.confirm) == ("Forgot Keys.", "cloud", False)
            assert store.get_entity(item.id) is None

            bulk = await assistant.handle_text("forget everything")
            assert (bulk.reply, bulk.path, bulk.confirm) == ("Use the memory page for that.", "cloud", False)
            assert store.get_entity(other.id) == other

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


class _Teaching:
    def __init__(self):
        self.calls = []
        self.busy = False

    def cancellable_item_id(self, *, collecting_only=False):
        return None

    def check_start_allowed(self, type):
        if self.busy:
            raise TeachingBusy("One item is already being taught.")

    async def start(self, name, type, **options):
        self.calls.append((name, type, options))
        self.check_start_allowed(type)
        if not options.get("add_to_existing"):
            raise NameTaken("This name is taken.")
        return Status("en_test")


def _save_keys(store, count=10):
    jpeg = BytesIO()
    Image.new("RGB", (256, 256)).save(jpeg, "JPEG")
    return store.save_examples(
        "Keys", "keys", None, [(jpeg.getvalue(), {"verified": ("trained", b"vector")})] * count
    )


def test_teach_start_add_views_question(tmp_path):
    async def run(store):
        _save_keys(store)
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            reply = await assistant.handle_text("this is my keys")
            assert reply.reply == "You already taught Keys. Add views from here? Say yes or no."
            assert reply.confirm
            assert teaching.calls == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_add_views_yes(tmp_path):
    async def run(store):
        _save_keys(store)
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            await assistant.handle_text("this is my keys")
            reply = await assistant.handle_text("yes")
            assert (reply.command, reply.path) == ("name_this", "rules")
            assert reply.reply == "Keep the item in view and turn it slowly."
            assert teaching.calls == [("Keys", "item", {"add_to_existing": True})]
            with closing(sqlite3.connect(tmp_path / "zen.db")) as db:
                assert db.execute("SELECT command, path, ok FROM command_log ORDER BY id").fetchall() == [
                    ("name_this", "rules", 1),
                    ("name_this", "rules", 1),
                ]

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_add_views_no(tmp_path):
    async def run(store):
        _save_keys(store)
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            await assistant.handle_text("this is my keys")
            reply = await assistant.handle_text("no")
            assert reply.reply == "OK, I kept Keys as it was. Use another name to teach something new."
            assert (reply.command, reply.path, reply.confirm) == ("name_this", "rules", False)
            assert teaching.calls == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_add_views_timeout(tmp_path):
    async def run(store):
        now = 10
        _save_keys(store)
        teaching = _Teaching()
        async with _assistant(store, clock=lambda: now, teaching=teaching) as assistant:
            await assistant.handle_text("this is my keys")
            now += 30
            assert (await assistant.handle_text("yes")).command is None
            assert (await assistant.handle_text("yes")).command is None
            assert teaching.calls == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_add_views_unrelated_reply_drops_question(tmp_path):
    async def run(store):
        _save_keys(store)
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            await assistant.handle_text("this is my keys")
            assert (await assistant.handle_text("list my reminders")).command == "list_reminders"
            assert (await assistant.handle_text("yes")).command is None
            assert teaching.calls == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("change", ["forgotten", "replaced", "renamed", "person"])
def test_teach_start_add_views_item_changed(tmp_path, change):
    async def run(store):
        item = _save_keys(store)
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            await assistant.handle_text("this is my keys")
            if change in {"forgotten", "replaced"}:
                assert await assistant.forget.forget(item.id) is not None
                if change == "replaced":
                    _save_keys(store)
            else:
                with closing(sqlite3.connect(tmp_path / "zen.db")) as db, db:
                    if change == "renamed":
                        db.execute("UPDATE entity SET name = 'KEYS' WHERE id = ?", (item.id,))
                    else:
                        db.execute("UPDATE entity SET type = 'person', kind = NULL WHERE id = ?", (item.id,))
            assert (await assistant.handle_text("yes")).reply == "Keys is already gone."
            assert teaching.calls == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("type", ["person", "item"], ids=["person_name", "item_without_kind"])
def test_teach_start_add_views_name_taken(tmp_path, type):
    async def run(store):
        store.add_entity("Keys", type)
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            reply = await assistant.handle_text("this is my keys")
            assert reply.reply == "That name is already in use."
            assert not reply.confirm
            assert (await assistant.handle_text("yes")).command is None
            assert teaching.calls == [("keys", "item", {"kind": None})]

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_add_views_item_full(tmp_path):
    async def run(store):
        _save_keys(store, count=45)
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            reply = await assistant.handle_text("this is my keys")
            assert reply.reply == (
                "Keys already has 50 views, the most it can keep. "
                "Forget it and teach it again to start fresh."
            )
            assert not reply.confirm
            assert (await assistant.handle_text("yes")).command is None
            assert teaching.calls == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_add_views_newer_forget_clears_waiting_and_deletes(tmp_path):
    async def run(store):
        item = _save_keys(store)
        other = store.add_entity("Bottle", "item")
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            assert (await assistant.handle_text("this is my keys")).confirm
            reply = await assistant.handle_text("forget Bottle")
            assert (reply.reply, reply.command, reply.confirm) == ("Forgot Bottle.", "forget", False)
            assert (await assistant.handle_text("yes")).command is None
            assert teaching.calls == []
            assert store.get_entity(item.id) == item
            assert store.get_entity(other.id) is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_add_views_explicit_cancel_wins(tmp_path):
    async def run(store):
        _save_keys(store)
        teaching = _Teaching()
        async with _assistant(store, teaching=teaching) as assistant:
            await assistant.handle_text("this is my keys")
            reply = await assistant.handle_text("cancel teaching")
            assert (reply.reply, reply.command) == ("Nothing is being taught.", "cancel_teaching")
            assert (await assistant.handle_text("yes")).command is None
            assert teaching.calls == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_add_views_busy(tmp_path):
    async def run(store):
        _save_keys(store)
        teaching = _Teaching()
        teaching.busy = True
        async with _assistant(store, teaching=teaching) as assistant:
            reply = await assistant.handle_text("this is my keys")
            assert reply.reply == "One item is already being taught."
            assert not reply.confirm
            assert (await assistant.handle_text("yes")).command is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))
