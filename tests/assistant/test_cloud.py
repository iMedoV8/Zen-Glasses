import asyncio
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import numpy as np
import pytest

from zen_glasses.api.live_forget import LiveForget
from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.assistant.cloud import CloudUnavailable, FakeCloud, NoCloud, load_api_key, make_cloud
from zen_glasses.assistant.commands import TOOL_SCHEMAS
from zen_glasses.assistant.service import Assistant
from zen_glasses.memory.store import MemoryStore, NewSession, SeenItem


@asynccontextmanager
async def _assistant(store, cloud, messages):
    memory = LiveMemory(store)
    reminders = LiveReminders(memory, 0)
    try:
        yield Assistant(
            store,
            reminders,
            None,
            LiveForget(memory, reminders),
            lambda: None,
            cloud=cloud,
            cloud_timeout=0.05,
            push=messages.append,
        )
    finally:
        await reminders.close()
        await asyncio.to_thread(memory.close)


def test_privacy_nothing_in_git_api_key_env_wins(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("ZEN_CLOUD_API_KEY=made-up-file-value\n", encoding="utf-8")
    monkeypatch.setenv("ZEN_CLOUD_API_KEY", "made-up-environment-value")
    assert load_api_key(env_file) == "made-up-environment-value"
    monkeypatch.setenv("ZEN_CLOUD_API_KEY", "")
    assert load_api_key(env_file) is None


def test_privacy_nothing_in_git_api_key_file_does_not_change_environment(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ZEN_CLOUD_API_KEY", raising=False)
    env_file = tmp_path / ".env"
    assert load_api_key(env_file) is None
    env_file.write_text(
        "ZEN_CLOUD_API_KEY=made-up-file-value\nZEN_FAKE_OTHER=made-up-other\n", encoding="utf-8"
    )
    before = dict(os.environ)
    assert load_api_key(env_file) == "made-up-file-value"
    assert dict(os.environ) == before
    assert capsys.readouterr() == ("", "")
    env_file.write_text("ZEN_CLOUD_API_KEY=\n", encoding="utf-8")
    assert load_api_key(env_file) is None


def test_voice_fallback_parser_cloud_without_provider_is_unavailable(tmp_path):
    for client in (NoCloud(), make_cloud("made-up-value")):
        assert not client.has_key
        with pytest.raises(CloudUnavailable):
            client.pick_command("example", TOOL_SCHEMAS, 5.0)
        with pytest.raises(CloudUnavailable):
            client.answer_memory("example", [], 5.0)
        with pytest.raises(CloudUnavailable):
            client.transcribe(tmp_path / "missing.wav", 5.0)


def test_voice_fallback_parser_cloud_fake_records_arguments(tmp_path):
    command = {"tool": "list_reminders"}
    records = [{"name": "Keys", "last_seen_local": "08:12", "last_seen_date_local": "2026-11-29"}]
    audio = tmp_path / "missing.wav"
    fake = FakeCloud(command=command, answer="At 08:12.", text="Where are my keys?")
    assert fake.has_key
    assert fake.pick_command("Please list reminders", TOOL_SCHEMAS, 5.0) == command
    assert fake.answer_memory("Where are my keys?", records, 5.0) == "At 08:12."
    assert fake.transcribe(audio, 5.0) == "Where are my keys?"
    assert fake.calls == [
        ("pick_command", "Please list reminders", TOOL_SCHEMAS, 5.0),
        ("answer_memory", "Where are my keys?", records, 5.0),
        ("transcribe", audio, 5.0),
    ]


def test_voice_fallback_parser_cloud_command_timeout_uses_rules(tmp_path):
    async def run(store):
        fake = FakeCloud(command={"tool": "ask_about_view", "question": "What is this?"}, delay=0.15)
        messages = []
        async with _assistant(store, fake, messages) as assistant:
            reply = await assistant.handle_text("list my reminders")
            assert (reply.path, reply.reply) == ("rules", "You have no reminders.")
        assert fake.calls == [("pick_command", "list my reminders", TOOL_SCHEMAS, 0.05)]
        assert messages[:2] == [
            {"type": "cloud", "state": "sending"},
            {"type": "cloud", "state": "unavailable"},
        ]

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_ask_memory_context_answer_timeout_preserves_local_answer(tmp_path, monkeypatch):
    async def run(store):
        now = store.clock()
        entity = store.add_entity("Keys", "item")
        store.save_sighting(
            SeenItem(entity.id, 0.9, (0, 0, 1, 1)),
            frame=np.full((128, 128, 3), 180, dtype=np.uint8),
            seen_at=now,
            model="fictional",
            session=NewSession("Fictional headset", "headset", now),
        )
        fake = FakeCloud(command={"tool": "where_last_seen", "name": "Keys"}, answer="Too late.")
        answer_memory = fake.answer_memory

        def slow_answer(*args):
            fake.delay = 0.15
            return answer_memory(*args)

        monkeypatch.setattr(fake, "answer_memory", slow_answer)
        local = store.last_seen(entity.id)
        messages = []
        async with _assistant(store, fake, messages) as assistant:
            reply = await assistant.handle_text("Where are my keys?")
            assert reply.path == "cloud"
            assert reply.reply == local.answer
            assert reply.source is None and reply.trained_by is None
            assert reply.evidence == [{"snapshot_url": f"/api/{local.sighting.snapshot_path}"}]
        assert [call[0] for call in fake.calls] == ["pick_command", "answer_memory"]
        assert [message["state"] for message in messages if message["type"] == "cloud"] == [
            "sending",
            "idle",
            "sending",
            "unavailable",
        ]

    with MemoryStore(tmp_path, clock=lambda: datetime(2026, 11, 29, 8, 12, tzinfo=UTC)) as store:
        asyncio.run(run(store))
