import asyncio
from contextlib import asynccontextmanager
from datetime import timedelta, timezone

import httpx
import pytest
from test_live_forget import _save_sighting
from test_recognition import Socket

from zen_glasses.api.app import create_app
from zen_glasses.api.messages import BRAIN_MESSAGE
from zen_glasses.api.pairing import Pairing
from zen_glasses.assistant.cloud import FakeCloud
from zen_glasses.assistant.commands import TOOL_SCHEMAS
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore

CHAT = "/api/assistant/chat"
SWITCH = "/api/settings/cloud"


@asynccontextmanager
async def _client(store, cloud=None, *, enabled=True, mode="real"):
    codes = []
    pairing = Pairing(announce=codes.append)
    settings = load_settings().model_copy(update={"cloud_enabled": enabled, "detections": mode})
    app = create_app(settings, pairing, store=store, cloud=cloud)
    token = pairing.pair(codes[0])
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12345))
    headers = {"Authorization": f"Bearer {token}"}
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="https://testserver", headers=headers) as client,
    ):
        yield client, app, token


async def _chat(client, text):
    response = await client.post(CHAT, json={"text": text})
    assert response.status_code == 200, response.text
    return response.json()


async def _switch(client, enabled):
    payload = {"cloud_enabled": enabled}
    response = await client.put(SWITCH, json=payload)
    assert response.status_code == 200
    assert response.json() == payload


def test_voice_fallback_parser_cloud_good_command_runs(reminder_brain):
    async def run():
        text = "Tell me if I have anything to remember."
        fake = FakeCloud(command={"tool": "list_reminders"})
        async with _client(reminder_brain.store, fake) as (client, _, _):
            reply = await _chat(client, text)
            assert (reply["command"], reply["path"], reply["reply"]) == (
                "list_reminders",
                "cloud",
                "You have no reminders.",
            )
        assert fake.calls == [("pick_command", text, TOOL_SCHEMAS, 5.0)]

    asyncio.run(run())


@pytest.mark.parametrize(
    "command",
    [
        {"tool": "invented"},
        {"tool": "list_reminders", "extra": True},
        {"tool": "forget", "name": []},
        '[{"tool": "list_reminders"}]',
    ],
)
def test_voice_fallback_parser_cloud_invalid_command_uses_rules(reminder_brain, command):
    async def run():
        fake = FakeCloud(command=command)
        async with _client(reminder_brain.store, fake) as (client, _, _):
            reply = await _chat(client, "list my reminders")
            assert (reply["path"], reply["reply"]) == ("rules", "You have no reminders.")
        assert fake.calls == [("pick_command", "list my reminders", TOOL_SCHEMAS, 5.0)]

    asyncio.run(run())


def test_voice_fallback_parser_cloud_error_uses_rules_and_unavailable(reminder_brain):
    async def run():
        fake = FakeCloud(error=RuntimeError("made-up provider problem"))
        async with _client(reminder_brain.store, fake) as (client, app, token):
            async with Socket(app, token, "glasses") as headset:
                reply = await _chat(client, "list my reminders")
                assert (reply["path"], reply["reply"]) == ("rules", "You have no reminders.")
                assert await headset.receive() == {"type": "cloud", "state": "sending"}
                assert await headset.receive() == {"type": "cloud", "state": "unavailable"}

    asyncio.run(run())


def test_ask_cloud_switch_off_sends_nothing(reminder_brain):
    async def run():
        brain = reminder_brain
        _save_sighting(brain.store, brain.item)
        local = brain.store.last_seen(brain.item.id).answer
        question = "Where is Private item?"
        fake = FakeCloud(command={"tool": "where_last_seen", "name": "Private item"}, answer="A fake answer.")
        async with _client(brain.store, fake) as (client, _, _):
            await _switch(client, False)
            assert (await _chat(client, "list my reminders"))["path"] == "rules"
            assert (await _chat(client, question))["reply"] == local
            assert fake.calls == []
            await _switch(client, True)
            reply = await _chat(client, question)
            assert (reply["path"], reply["reply"]) == ("cloud", "A fake answer.")
            assert [call[0] for call in fake.calls] == ["pick_command", "answer_memory"]
        with MemoryStore(brain.data, clock=lambda: brain.wall) as store:
            async with _client(store) as (client, _, _):
                reply = await _chat(client, question)
                assert (reply["path"], reply["reply"]) == ("rules", local)

    asyncio.run(run())


def test_ask_cloud_switch_saved_strict_and_requires_pairing(tmp_path):
    async def run():
        fake = FakeCloud(command={"tool": "list_reminders"})
        with MemoryStore(tmp_path) as store:
            async with _client(store, fake, enabled=False) as (client, _, _):
                assert (await _chat(client, "list my reminders"))["path"] == "rules"
                token = client.headers.pop("Authorization")
                unpaired = await client.put(SWITCH, json={"cloud_enabled": True})
                assert unpaired.status_code == 401
                assert unpaired.json()["error"]["code"] == "NOT_PAIRED"
                client.headers["Authorization"] = token
                for body in (
                    {},
                    {"cloud_enabled": "true"},
                    {"cloud_enabled": 1},
                    {"cloud_enabled": False, "x": 1},
                ):
                    response = await client.put(SWITCH, json=body)
                    assert response.status_code == 422
                    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
                await _switch(client, True)
        with MemoryStore(tmp_path) as store:
            async with _client(store, fake, enabled=False) as (client, _, _):
                assert (await _chat(client, "list my reminders"))["path"] == "cloud"
                await _switch(client, False)
        with MemoryStore(tmp_path) as store:
            async with _client(store, fake, enabled=True) as (client, _, _):
                assert (await _chat(client, "list my reminders"))["path"] == "rules"
        assert fake.calls == [("pick_command", "list my reminders", TOOL_SCHEMAS, 5.0)]

    asyncio.run(run())


def test_ask_cloud_switch_requires_open_memory(tmp_path):
    async def run():
        with MemoryStore(tmp_path) as store:
            async with _client(store, mode="fake") as (client, _, _):
                switch = await client.put(SWITCH, json={"cloud_enabled": False})
                chat = await client.post(CHAT, json={"text": "hello"})
                assert switch.status_code == chat.status_code == 503
                assert switch.json() == chat.json()

    asyncio.run(run())


def test_ask_memory_context_where_sends_target_only_and_keeps_evidence(reminder_brain, monkeypatch):
    async def run():
        brain = reminder_brain
        monkeypatch.setattr(brain.store, "_local_tz", timezone(timedelta(hours=-10)))
        nearby_item = brain.store.add_entity("Fictional charger", "item")
        nearby_person = brain.store.add_entity("Fictional neighbor", "person")
        sighting = _save_sighting(brain.store, brain.item, nearby_item, nearby_person)
        local = brain.store.last_seen(brain.item.id).answer
        assert nearby_item.name in local and nearby_person.name in local
        fake = FakeCloud(command={"tool": "where_last_seen", "name": "Private item"}, answer=" At 22:12. ")
        question = "Where is Private item?"
        async with _client(brain.store, fake) as (client, app, token):
            async with Socket(app, token, "audience") as audience:
                reply = await _chat(client, question)
                assert reply["reply"] == "At 22:12."
                assert (reply["source"], reply["trained_by"]) == ("cloud_language", "pretrained")
                assert reply["evidence"] == [{"snapshot_url": f"/api/{sighting.snapshot_path}"}]
                for state in ("sending", "idle", "sending", "idle"):
                    assert await audience.receive() == {"type": "cloud", "state": state}
                message = await audience.receive()
                assert message == {
                    "type": "assistant",
                    "reply": "At 22:12.",
                    "speak": True,
                    "source": "cloud_language",
                    "trained_by": "pretrained",
                    "evidence": reply["evidence"],
                }
                assert BRAIN_MESSAGE.validate_python(message).source == "cloud_language"
        assert fake.calls == [
            ("pick_command", question, TOOL_SCHEMAS, 5.0),
            (
                "answer_memory",
                question,
                [{"name": "Private item", "last_seen_local": "22:12", "last_seen_date_local": "2026-11-28"}],
                5.0,
            ),
        ]
        sent = repr(fake.calls[-1][2])
        for private in ("snapshot", "/api/", ".jpg", nearby_item.name, nearby_person.name, local):
            assert private not in sent

    asyncio.run(run())


def test_ask_memory_context_who_sends_only_matching_names_and_times(reminder_brain, monkeypatch):
    async def run():
        brain = reminder_brain
        monkeypatch.setattr(brain.store, "_local_tz", timezone(timedelta(hours=2)))
        omar = brain.store.add_entity("Omar", "person")
        sara = brain.store.add_entity("Sara", "person")
        unseen = brain.store.add_entity("Unseen person", "person")
        _save_sighting(brain.store, omar, brain.item, unseen, now=brain.wall - timedelta(minutes=17))
        _save_sighting(brain.store, sara, now=brain.wall - timedelta(minutes=7))
        _save_sighting(brain.store, omar, brain.item, unseen)
        fake = FakeCloud(command={"tool": "who_did_i_see"}, answer="You saw Omar and Sara.")
        question = "Who did I see today?"
        async with _client(brain.store, fake) as (client, _, _):
            reply = await _chat(client, question)
            assert (reply["reply"], reply["source"]) == ("You saw Omar and Sara.", "cloud_language")
            assert reply["trained_by"] == "pretrained"
            assert reply["evidence"] is None
        assert fake.calls == [
            ("pick_command", question, TOOL_SCHEMAS, 5.0),
            (
                "answer_memory",
                question,
                [
                    {"name": "Omar", "first_seen_local": "09:55", "last_seen_local": "10:12"},
                    {"name": "Sara", "first_seen_local": "10:05", "last_seen_local": "10:05"},
                ],
                5.0,
            ),
        ]
        for private in ("snapshot", "/api/", ".jpg", brain.item.name, unseen.name):
            assert private not in repr(fake.calls[-1][2])

    asyncio.run(run())


@pytest.mark.parametrize("answer", ["", "   ", "x" * 501, {"reply": "invalid"}, RuntimeError("fake failure")])
def test_ask_memory_context_invalid_or_failing_answer_keeps_local(reminder_brain, monkeypatch, answer):
    async def run():
        brain = reminder_brain
        _save_sighting(brain.store, brain.item)
        local = brain.store.last_seen(brain.item.id).answer
        fake = FakeCloud(command={"tool": "where_last_seen", "name": brain.item.name}, answer=answer)
        if isinstance(answer, Exception):
            answer_memory = fake.answer_memory

            def fail_answer(*args):
                fake.error = answer
                return answer_memory(*args)

            monkeypatch.setattr(fake, "answer_memory", fail_answer)
        async with _client(brain.store, fake) as (client, _, _):
            reply = await _chat(client, "Where is Private item?")
            assert (reply["reply"], reply["path"]) == (local, "cloud")
            assert reply.get("source") is None and reply.get("trained_by") is None
        assert [call[0] for call in fake.calls] == ["pick_command", "answer_memory"]

    asyncio.run(run())


def test_voice_fixed_commands_cloud_forget_and_yes_never_goes_to_cloud(reminder_brain):
    from io import BytesIO

    from PIL import Image

    from zen_glasses.enrolment.items import Status

    buf = BytesIO()
    Image.new("RGB", (256, 256), (10, 20, 30)).save(buf, format="JPEG")

    class FakeTeaching:
        def cancellable_item_id(self, *, collecting_only=False):
            return None

        def check_start_allowed(self, type):
            pass

        async def start(self, name, type, **options):
            return Status("en_1")

    async def run():
        brain = reminder_brain
        omar = brain.store.add_entity("Omar", "person")
        brain.store.save_examples("Keys", "keys", None, [(buf.getvalue(), {"m": (1, b"\x00" * 16)})])
        fake = FakeCloud(command={"tool": "forget", "name": "Omar", "confirmed": True})
        async with _client(brain.store, fake) as (client, app, _):
            app.state.assistant.teaching = FakeTeaching()
            reply = await _chat(client, "forget Omar")
            assert reply["reply"].startswith("Forgot Omar.")
            assert (reply["path"], reply["confirm"]) == ("cloud", False)
            assert brain.store.get_entity(omar.id) is None

            fake.command = {"tool": "name_this", "name": "Keys", "type": "item"}
            question = await _chat(client, "this is my Keys")
            assert question["confirm"] and question["path"] == "cloud"
            confirm = await _chat(client, "yes")
            assert confirm["path"] == "rules"
            assert confirm["command"] == "name_this"
        assert fake.calls == [
            ("pick_command", "forget Omar", TOOL_SCHEMAS, 5.0),
            ("pick_command", "this is my Keys", TOOL_SCHEMAS, 5.0),
        ]

    asyncio.run(run())


def test_ask_cloud_switch_live_routes_states_and_deduplicates_unavailable(reminder_brain):
    async def run():
        fake = FakeCloud(command={"tool": "invented"})
        async with _client(reminder_brain.store, fake) as (client, app, token):
            async with (
                Socket(app, token, "glasses") as headset,
                Socket(app, token, "audience") as first,
                Socket(app, token, "audience") as second,
            ):
                await _chat(client, "list my reminders")
                for socket in (headset, first, second):
                    assert await socket.receive() == {"type": "cloud", "state": "sending"}
                    assert await socket.receive() == {"type": "cloud", "state": "idle"}
                message = {"type": "assistant", "reply": "You have no reminders.", "speak": True}
                assert await first.receive() == await second.receive() == message
                await _switch(client, False)
                await _chat(client, "list my reminders")
                await _chat(client, "list my reminders")
                for socket in (headset, first, second):
                    assert await socket.receive() == {"type": "cloud", "state": "unavailable"}
                for audience in (first, second):
                    assert await audience.receive() == message
                    assert await audience.receive() == message
                    assert audience.outgoing.empty()
                assert headset.outgoing.empty()
        assert len(fake.calls) == 1

    asyncio.run(run())


@pytest.mark.parametrize("source", ["cloud_language", "cloud_vision"])
def test_ask_memory_context_live_schema_accepts_both_cloud_sources(source):
    message = {
        "type": "assistant",
        "reply": "A made-up answer.",
        "speak": True,
        "source": source,
        "trained_by": "pretrained",
    }
    assert BRAIN_MESSAGE.validate_python(message).model_dump(exclude_none=True) == message


def test_privacy_nothing_in_git_api_key_not_in_startup_replies_or_errors(
    tmp_path, monkeypatch, capsys, caplog
):
    from zen_glasses.api import __main__ as brain_main

    example = "fixture-value-8392"
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("ZEN_CLOUD_API_KEY", raising=False)
    monkeypatch.setenv("ZEN_DETECTIONS", "fake")
    for filename, variable in (("cert.pem", "ZEN_SSL_CERTFILE"), ("key.pem", "ZEN_SSL_KEYFILE")):
        path = tmp_path / filename
        path.touch()
        monkeypatch.setenv(variable, str(path))
    (tmp_path / ".env").write_text(f"ZEN_CLOUD_API_KEY={example}\n", encoding="utf-8")
    monkeypatch.setattr(brain_main.uvicorn, "run", lambda *_args, **_kwargs: None)
    brain_main.main()
    (tmp_path / ".env").unlink()
    brain_main.main()
    captured = capsys.readouterr()
    assert "cloud key: set" in captured.out and "cloud key: not set" in captured.out
    assert example not in captured.out and example not in captured.err

    async def run():
        fake = FakeCloud(error=RuntimeError(example))
        with MemoryStore(tmp_path / "memory") as store:
            async with _client(store, fake) as (client, _, _):
                reply = await _chat(client, "list my reminders")
                assert reply["path"] == "rules"
                assert example not in repr(reply)
                error = await client.put(SWITCH, json={"cloud_enabled": example})
                assert error.status_code == 422 and example not in error.text

    asyncio.run(run())
    assert example not in caplog.text
