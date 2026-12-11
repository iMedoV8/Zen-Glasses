import asyncio
import json
import re
import sqlite3
from collections import deque
from contextlib import closing
from queue import Queue

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse
from test_assistant_chat import NOT_UNDERSTOOD
from test_enrolment import EnrolmentSession
from test_live_forget import _save_sighting
from test_recognition import Socket
from test_voice_worker import fake_voice_factory

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.assistant.cloud import FakeCloud
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore

HELLO = {"type": "hello", "rate": 16000, "format": "pcm16le", "frame_ms": 20}
ORIGIN = {"Origin": "https://testserver"}


class FakeProcess:
    def __init__(self):
        self.alive = False

    def start(self):
        self.alive = True

    def is_alive(self):
        return self.alive

    def kill(self):
        self.alive = False

    def join(self, timeout=None):
        pass

    def close(self):
        pass


class FakeContext:
    def __init__(self):
        self.processes = []

    def Queue(self, maxsize):
        return Queue(maxsize)

    def Process(self, **kwargs):
        process = FakeProcess()
        self.processes.append(process)
        return process


def _link(*, handle=None, clock=lambda: 0):
    from zen_glasses.assistant.voice_link import VoiceLink

    async def no_command_expected(text, proposal):
        pytest.fail("No command should be received")

    return VoiceLink(
        load_settings().model_copy(update={"voice_stack": "local"}),
        handle or no_command_expected,
        factory=fake_voice_factory,
        context=FakeContext(),
        clock=clock,
    )


def test_voice_speech_to_text_queue_overflow_keeps_most_recent_audio():
    async def run():
        link = _link()
        await link.start()
        try:
            session = link.open_stream()
            for number in range(60):
                link.frame(bytes([number]) * 640)
            assert link.dropped_frames == 10
            packets = list(link.pending)
            assert [packet.audio[0] for packet in packets if packet.audio] == list(range(10, 60))
            assert all(packet.session == session for packet in packets)
        finally:
            await link.close()

    asyncio.run(run())


@pytest.mark.parametrize("death", ["process", "heartbeat"])
def test_voice_speech_to_text_restarts_and_recovers_with_fresh_queues(death):
    async def run():
        now = 0.0
        link = _link(clock=lambda: now)
        pushed = []
        link.push = pushed.append
        await link.start()
        try:
            link.open_stream()
            link.confirm_stream()
            link.events.put({"kind": "ready", "generation": 1})
            await link.poll()
            assert link.state == "idle"
            old_events = link.events
            if death == "process":
                link.process.kill()
            else:
                now = 5.0
            await link.poll()
            assert pushed[-1] == {"type": "voice", "state": "restarting"}
            now += 0.9
            await link.poll()
            assert len(link.context.processes) == 1
            now += 0.1
            await link.poll()
            assert len(link.context.processes) == 2 and link.events is not old_events
            link.events.put({"kind": "ready", "generation": 2})
            await link.poll()
            assert pushed[-1] == {"type": "voice", "state": "idle"}
        finally:
            await link.close()

    asyncio.run(run())


def test_voice_fixed_commands_stale_generation_turn_deadline_and_socket_are_rejected():
    async def run():
        calls = []

        async def handle(text, proposal):
            from zen_glasses.assistant.service import Reply

            calls.append(text)
            return Reply("OK")

        link = _link(handle=handle, clock=lambda: 10)
        await link.start()
        try:
            session = link.open_stream()
            link.events.put({"kind": "ready", "generation": 1})
            base = {"session": session, "generation": 1, "turn": 1, "expires_at": 15}
            link.events.put(base | {"kind": "thinking"})
            for override in (
                {"generation": 0},
                {"session": session - 1},
                {"turn": 2},
                {"expires_at": 10},
                {},
                {},
            ):
                link.events.put(base | {"kind": "command", "text": "only once", "proposal": None} | override)
            await link.poll()
            await asyncio.sleep(0)
            assert calls == ["only once"]
        finally:
            await link.close()

    asyncio.run(run())


class RouteLink:
    state = "idle"
    session = None

    def __init__(self, *args, **kwargs):
        self.inputs = deque()

    def open_stream(self):
        if self.session is not None:
            return None
        self.session = 1
        return self.session

    def close_stream(self, session):
        assert self.session == session
        self.session = None

    def confirm_stream(self):
        pass

    def frame(self, data):
        self.inputs.append(data)

    def control(self, kind):
        self.inputs.append(kind)


@pytest.fixture
def audio_client(monkeypatch):
    from zen_glasses.api import app as brain_app

    monkeypatch.setattr(brain_app, "VoiceLink", RouteLink, raising=False)
    codes = []
    app = create_app(load_settings(), Pairing(announce=codes.append))
    client = TestClient(app, client=("127.0.0.1", 12345))
    token = client.post("/api/pair", json={"code": codes[0]}).json()["token"]
    return client, f"/ws/audio?token={token}"


def test_voice_speech_to_text_audio_hello_frames_and_control_messages(audio_client):
    client, path = audio_client
    with client.websocket_connect(path, headers=ORIGIN) as socket:
        socket.send_json(HELLO)
        socket.send_json({"type": "talk"})
        socket.send_bytes(bytes(640))
        socket.send_json({"type": "speaking"})
        socket.send_json({"type": "quiet"})
        socket.send_bytes(bytes(639))
        assert socket.receive()["code"] == 1003
    assert list(client.app.state.voice_link.inputs) == ["talk", bytes(640), "speaking", "quiet"]


@pytest.mark.parametrize("bad", [HELLO | {"rate": 48000}, HELLO | {"format": "pcm"}, {"type": "talk"}, None])
def test_voice_speech_to_text_audio_rejects_wrong_format_or_missing_hello(audio_client, bad):
    client, path = audio_client
    with client.websocket_connect(path, headers=ORIGIN) as socket:
        if bad is None:
            socket.send_bytes(bytes(640))
        else:
            socket.send_json(bad)
        assert socket.receive()["code"] == 1003
    assert not client.app.state.voice_link.inputs


def test_voice_speech_to_text_refuses_a_second_audio_stream(audio_client):
    client, path = audio_client
    with (
        client.websocket_connect(path, headers=ORIGIN),
        client.websocket_connect(path, headers=ORIGIN) as second,
    ):
        assert second.receive()["code"] == 4409
    with client.websocket_connect(path, headers=ORIGIN) as replacement:
        replacement.send_bytes(bytes(640))
        assert replacement.receive()["code"] == 1003


@pytest.mark.parametrize(
    "token, origin, status", [(False, ORIGIN, 401), (True, {"Origin": "https://other.test"}, 403)]
)
def test_privacy_stays_on_laptop_audio_denies_bad_origin_or_missing_pairing(
    audio_client, token, origin, status
):
    client, path = audio_client
    with pytest.raises(WebSocketDenialResponse) as denied:
        with client.websocket_connect(path if token else "/ws/audio", headers=origin):
            pytest.fail("The audio stream was accepted")
    assert denied.value.status_code == status


def test_voice_speech_to_text_spawned_worker_replies_on_glasses_and_audience(tmp_path, capsys):
    async def run(store):
        codes = []
        pairing = Pairing(announce=codes.append)
        # Explicit local mode and synthetic paths let this run with clip mode elsewhere.
        settings = load_settings().model_copy(update={"voice_stack": "local"})
        cloud = FakeCloud()
        app = create_app(settings, pairing, store=store, cloud=cloud, voice_factory=fake_voice_factory)
        token = pairing.pair(codes[0])
        async with (
            app.router.lifespan_context(app),
            Socket(app, token, "glasses") as glasses,
            Socket(app, token, "audience") as audience,
        ):
            link = app.state.voice_link
            async with asyncio.timeout(10):
                while link.state != "idle":
                    await asyncio.sleep(0.02)
            assert link.process.pid
            async with Socket(app, token, "audio") as audio:
                for packet in (
                    {"text": json.dumps(HELLO)},
                    {"text": '{"type":"talk"}'},
                    {"bytes": bytes(640)},
                ):
                    audio.incoming.put_nowait({"type": "websocket.receive", **packet})
                replies = []
                async with asyncio.timeout(5):
                    while not replies or replies[-1].get("type") != "assistant":
                        message = await glasses.receive()
                        if message["type"] != "heartbeat":
                            replies.append(message)
                assert [message["state"] for message in replies[:-1]] == ["idle", "listening", "thinking"]
                assert replies[-1] == {
                    "type": "assistant",
                    "reply": "You have no reminders.",
                    "heard": "show reminders",
                    "speak": True,
                }
                assert await audience.receive() == {
                    "type": "assistant",
                    "reply": "You have no reminders.",
                    "speak": True,
                }
                assert (await glasses.receive()) == {"type": "voice", "state": "idle"}
            assert not cloud.calls

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))
        with closing(sqlite3.connect(tmp_path / "zen.db")) as db:
            assert db.execute("SELECT command, ok FROM command_log").fetchall() == [("list_reminders", 1)]
    assert not (tmp_path / "voice-tmp").exists()
    # The socket open/close lines (304 diagnostics) may also print; the voice line carries timings only.
    lines = [line for line in capsys.readouterr().out.splitlines() if not line.startswith("headset socket:")]
    assert len(lines) == 1
    assert re.fullmatch(
        r"voice ms wake_to_end=\d+ end_to_text=\d+ text_to_proposal=\d+ proposal_to_reply=\d+", lines[0]
    )


@pytest.mark.parametrize(
    "proposal",
    [None, {"tool": "unknown"}, {"tool": "list_reminders", "extra": True}, {"tool": "none"}],
)
def test_voice_fallback_parser_invalid_empty_or_timed_out_proposal_uses_rules(reminder_brain, proposal):
    async def run():
        brain = reminder_brain
        cloud = FakeCloud(command={"tool": "forget", "name": brain.item.name})
        app = create_app(load_settings(), store=brain.store, cloud=cloud)
        async with app.router.lifespan_context(app):
            assistant = app.state.assistant
            reply = await assistant.handle_voice_command("show reminders", proposal)
            assert (reply.reply, reply.command, reply.path) == (
                "You have no reminders.",
                "list_reminders",
                "rules",
            )
            assert (
                await assistant.handle_voice_command("an unrelated sentence", proposal)
            ).reply == NOT_UNDERSTOOD
            assert not cloud.calls

    asyncio.run(run())


def test_voice_fixed_commands_valid_proposal_reuses_local_memory_without_cloud(reminder_brain):
    async def run():
        brain = reminder_brain
        _save_sighting(brain.store, brain.item)
        cloud = FakeCloud(answer="Wrong cloud answer")
        app = create_app(load_settings(), store=brain.store, cloud=cloud)
        async with app.router.lifespan_context(app):
            reply = await app.state.assistant.handle_voice_command(
                "Can you tell me what spot I left it in?",
                {"tool": "where_last_seen", "name": brain.item.name},
            )
            assert reply.reply == brain.store.last_seen(brain.item.id).answer
            assert reply.command == "where_last_seen"
            assert not cloud.calls

    asyncio.run(run())


def test_voice_fixed_commands_local_delete_runs_immediately_and_blocks_bulk(reminder_brain):
    async def run():
        brain = reminder_brain
        other = brain.store.add_entity("Wallet", "item")
        app = create_app(load_settings(), store=brain.store)
        async with app.router.lifespan_context(app):
            assistant = app.state.assistant
            proposed = {"tool": "forget", "name": brain.item.name, "confirmed": True}
            reply = await assistant.handle_voice_command("Delete the item", proposed)
            assert not reply.confirm
            assert reply.reply.startswith("Forgot")
            assert brain.store.get_entity(brain.item.id) is None
            bulk = await assistant.handle_voice_command(
                "Forget all", {"tool": "forget", "name": "everything"}
            )
            assert bulk.reply == "Use the memory page for that."
            assert brain.store.get_entity(other.id) == other

    asyncio.run(run())


def test_voice_fixed_commands_confirm_flag_sent_over_glasses_socket():
    from zen_glasses.assistant.service import Reply

    async def run():
        pushed = []

        async def handle(text, proposal):
            return Reply("Add views from here? Say yes or no.", confirm=True)

        link = _link(handle=handle)
        link.push = pushed.append
        await link.start()
        try:
            session = link.open_stream()
            link.confirm_stream()
            link.events.put({"kind": "ready", "generation": link.generation})
            await link.poll()
            link.events.put(
                {
                    "kind": "thinking",
                    "generation": link.generation,
                    "session": session,
                    "turn": 1,
                    "expires_at": 100.0,
                }
            )
            link.events.put(
                {
                    "kind": "command",
                    "generation": link.generation,
                    "session": session,
                    "turn": 1,
                    "expires_at": 100.0,
                    "text": "this is my keys",
                    "proposal": None,
                }
            )
            await link.poll()
            await asyncio.gather(*link._commands)
            assistant_messages = [m for m in pushed if m["type"] == "assistant"]
            assert assistant_messages == [
                {
                    "type": "assistant",
                    "reply": "Add views from here? Say yes or no.",
                    "heard": "this is my keys",
                    "speak": True,
                    "confirm": True,
                }
            ]
        finally:
            await link.close()

    asyncio.run(run())


def test_voice_fixed_commands_local_cancel_bypasses_an_active_turn(tmp_path):
    async def run(store):
        brain = EnrolmentSession(store)
        async with brain.app.router.lifespan_context(brain.app), brain.client:
            first = (await brain.post()).json()
            assistant = brain.app.state.assistant
            async with assistant._turn:
                cancelled = await asyncio.wait_for(
                    assistant.handle_voice_command("cancel this teaching", {"tool": "list_reminders"}), 0.5
                )
                assert cancelled.reply == "Teaching cancelled."
                assert (await brain.get(first["id"])).json()["status"] == "failed"

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("stack", ["local", "clips"])
def test_voice_speech_to_text_missing_models_or_clip_mode_leave_the_worker_unavailable(tmp_path, stack):
    from zen_glasses.assistant.voice_link import VoiceLink

    async def run(store):
        context = FakeContext()
        settings = load_settings().model_copy(
            update={
                "voice_stack": stack,
                "voice_parakeet_dir": str(tmp_path / "parakeet"),
                "voice_qwen_dir": str(tmp_path / "qwen"),
                "voice_vad_path": str(tmp_path / "vad.onnx"),
                "voice_whisper_dir": str(tmp_path / "whisper"),
            }
        )
        link = VoiceLink(settings, store.log_command, context=context)
        await link.start()
        try:
            assert link.state == "unavailable"
            assert context.processes == []
        finally:
            await link.close()

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_voice_speech_to_text_restart_when_startup_stops_heartbeating():
    async def run():
        now = 0.0
        link = _link(clock=lambda: now)
        await link.start()
        try:
            now = 5.0
            await link.poll()
            assert not link.context.processes[0].alive
            now = 6.0
            await link.poll()
            assert len(link.context.processes) == 2
        finally:
            await link.close()

    asyncio.run(run())
