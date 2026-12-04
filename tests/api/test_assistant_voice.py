import asyncio
import logging
import sqlite3
import wave
from contextlib import asynccontextmanager, closing
from io import BytesIO
from threading import Event

import httpx
import pytest
from test_live_forget import _save_sighting
from test_recognition import Socket

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.assistant.cloud import FakeCloud
from zen_glasses.assistant.speech import WhisperSpeech
from zen_glasses.config import load_settings

VOICE = "/api/assistant/voice"
LISTEN = "/api/assistant/listen"
WAV_HEADER = b"RIFF1234WAVE"
MAX_BYTES = 2 * 1024 * 1024
TYPE_INSTEAD = "I can't understand speech right now. You can type instead."


class FakeLocalSpeech:
    def __init__(self, text="list my reminders", *, duration=None, error=None):
        self.text = text
        self.check_duration = duration
        self.error = error
        self.files = []

    def transcribe(self, audio):
        assert audio.is_file()
        self.files.append(audio)
        if self.error is not None:
            raise self.error
        return self.text

    def duration(self, audio):
        return self.check_duration(audio) if self.check_duration else 1.0


@asynccontextmanager
async def _client(brain, local=None, cloud=None, *, mode="real"):
    codes = []
    pairing = Pairing(announce=codes.append)
    settings = load_settings().model_copy(update={"detections": mode})
    app = create_app(settings, pairing, store=brain.store, local_speech=local, cloud=cloud)
    token = pairing.pair(codes[0])
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12345))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="https://testserver") as client,
    ):
        yield client, app, token


def _files(content):
    return {"audio": ("../../evil.wav", content, "image/jpeg")}


async def _voice(client, token, content=WAV_HEADER):
    return await client.post(VOICE, headers={"Authorization": f"Bearer {token}"}, files=_files(content))


async def _listen(client, token, content=WAV_HEADER):
    return await client.post(LISTEN, headers={"Authorization": f"Bearer {token}"}, files=_files(content))


def _silence(seconds):
    output = BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setparams((1, 2, 8_000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x00" * 8_000 * seconds)
    return output.getvalue()


def test_voice_push_to_talk_voice_route_local_reply_and_pairing(reminder_brain):
    async def run():
        brain = reminder_brain
        keys = brain.store.add_entity("keys", "item")
        _save_sighting(brain.store, keys)
        answer = brain.store.last_seen(keys.id).answer
        local = FakeLocalSpeech("where are my keys")
        async with _client(brain, local) as (client, _, token):
            health = await client.get("/api/health")
            assert health.json()["speech"] == "ready"
            unpaired = await client.post(VOICE, files=_files(WAV_HEADER))
            assert unpaired.status_code == 401
            assert unpaired.json()["error"]["code"] == "NOT_PAIRED"
            assert not local.files
            response = await _voice(client, token)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            reply = response.json()
            assert (reply["reply"], reply["heard"], reply["path"]) == (answer, "where are my keys", "rules")
            assert reply["evidence"][0]["snapshot_url"].startswith("/api/snapshots/")
            (audio,) = local.files
            assert audio.name == "audio.wav" and audio.parent.parent == brain.data / "voice-tmp"
            assert not audio.exists() and not audio.parent.exists()

    asyncio.run(run())


def test_voice_push_to_talk_voice_route_memory_unavailable(reminder_brain):
    async def run():
        async with _client(reminder_brain, mode="fake") as (client, _, token):
            response = await _voice(client, token)
            chat = await client.post(
                "/api/assistant/chat", json={"text": "hello"}, headers={"Authorization": f"Bearer {token}"}
            )
            assert response.status_code == chat.status_code == 503
            assert response.json() == chat.json()
            assert (await client.get("/api/health")).json()["speech"] == "not_loaded"

    asyncio.run(run())


@pytest.mark.parametrize(
    ("cloud_error", "transcript", "local_error", "expected"),
    [
        (False, None, False, TYPE_INSTEAD),
        (True, "list my reminders", False, "You have no reminders."),
        (False, "list my reminders", True, TYPE_INSTEAD),
        (False, "  ", False, "Sorry, I didn't catch that."),
    ],
)
def test_voice_speech_to_text_audio_always_deleted_after_transcription(
    reminder_brain, cloud_error, transcript, local_error, expected
):
    async def run():
        local = (
            None
            if transcript is None
            else FakeLocalSpeech(
                transcript, error=RuntimeError("fictional laptop problem") if local_error else None
            )
        )
        cloud = FakeCloud(error=RuntimeError("fictional cloud problem")) if cloud_error else None
        async with _client(reminder_brain, local, cloud) as (client, _, token):
            response = await _voice(client, token, _silence(1))
            assert response.status_code == 200
            assert response.json()["reply"] == expected
            assert response.json()["heard"] == (transcript if cloud_error else None)
            assert list((reminder_brain.data / "voice-tmp").iterdir()) == []
            if cloud_error:
                assert cloud.calls[0][0] == "transcribe"
                assert not cloud.calls[0][1].exists()

    asyncio.run(run())


def test_voice_speech_to_text_cloud_first_routes_states_and_cleans_file(reminder_brain):
    async def run():
        cloud = FakeCloud(text=" list my reminders ", command={"tool": "list_reminders"})
        local = FakeLocalSpeech()
        async with _client(reminder_brain, local, cloud) as (client, app, token):
            async with Socket(app, token, "glasses") as headset:
                response = await _voice(client, token)
                assert response.status_code == 200
                reply = response.json()
                assert (reply["heard"], reply["path"]) == ("list my reminders", "cloud")
                for state in ("sending", "idle", "sending", "idle"):
                    assert await headset.receive() == {"type": "cloud", "state": state}
                assert headset.outgoing.empty()
            assert not local.files
            assert [call[0] for call in cloud.calls] == ["transcribe", "pick_command"]
            assert list((reminder_brain.data / "voice-tmp").iterdir()) == []

    asyncio.run(run())


def test_voice_speech_to_text_upload_checks_byte_limit_and_unsupported_headers(reminder_brain):
    async def run():
        local = FakeLocalSpeech()
        async with _client(reminder_brain, local) as (client, _, token):
            body = b"OggS" + b"\x00" * (MAX_BYTES - 4)
            accepted = await _voice(client, token, body)
            assert accepted.status_code == 200
            assert local.files[-1].name == "audio.ogg"
            for content, status, code in [
                (body + b"\x00", 413, "FILE_TOO_LARGE"),
                (b"", 415, "UNSUPPORTED_MEDIA"),
                (b"plain text", 415, "UNSUPPORTED_MEDIA"),
                (b"<html>", 415, "UNSUPPORTED_MEDIA"),
                (b"\xff\xd8\xffJPEG", 415, "UNSUPPORTED_MEDIA"),
            ]:
                response = await _voice(client, token, content)
                assert response.status_code == status
                assert response.json()["error"]["code"] == code
                assert list((reminder_brain.data / "voice-tmp").iterdir()) == []
            assert len(local.files) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    ("length_headers", "status", "code"),
    [
        ([("content-length", str(MAX_BYTES + 16 * 1024 + 1))], 413, "FILE_TOO_LARGE"),
        ([], 411, "VALIDATION_ERROR"),
        ([("transfer-encoding", "chunked"), ("content-length", "100")], 411, "VALIDATION_ERROR"),
        ([("content-length", "-1")], 422, "VALIDATION_ERROR"),
        ([("content-length", "100"), ("content-length", "100")], 422, "VALIDATION_ERROR"),
    ],
)
def test_voice_speech_to_text_rejects_bad_length_before_reading_body(
    reminder_brain, length_headers, status, code
):
    class ProbeBody(httpx.AsyncByteStream):
        reads = 0

        async def __aiter__(self):
            self.reads += 1
            yield b"unexpected body read"

    async def run():
        async with _client(reminder_brain, FakeLocalSpeech()) as (client, _, token):
            stream = ProbeBody()
            request = httpx.Request(
                "POST",
                f"https://testserver{VOICE}",
                headers=[
                    ("authorization", f"Bearer {token}"),
                    ("content-type", "multipart/form-data; boundary=fictional"),
                    *length_headers,
                ],
                stream=stream,
            )
            response = await client.send(request)
            assert stream.reads == 0
            assert response.status_code == status
            assert response.json()["error"]["code"] == code

    asyncio.run(run())


@pytest.mark.parametrize(
    "parts",
    [
        [("audio", ("one.wav", WAV_HEADER)), ("audio", ("two.wav", WAV_HEADER))],
        [("audio", ("one.wav", WAV_HEADER)), ("note", (None, "unexpected"))],
        [("note", ("one.wav", WAV_HEADER))],
        [("audio", (None, "not a file"))],
    ],
)
def test_voice_speech_to_text_requires_only_one_audio_file(reminder_brain, parts):
    async def run():
        local = FakeLocalSpeech()
        async with _client(reminder_brain, local) as (client, _, token):
            response = await client.post(VOICE, headers={"Authorization": f"Bearer {token}"}, files=parts)
            assert response.status_code == 422
            assert response.json()["error"]["code"] == "VALIDATION_ERROR"
            assert local.files == []

    asyncio.run(run())


def test_voice_speech_to_text_uses_public_memory_directory(reminder_brain):
    assert reminder_brain.store.data_dir == reminder_brain.data


def test_voice_speech_to_text_duration_rejects_long_and_unreadable_before_cloud(reminder_brain):
    async def run():
        local = FakeLocalSpeech(duration=WhisperSpeech.duration)
        fake = FakeCloud(text="list my reminders", command={"tool": "list_reminders"})
        async with _client(reminder_brain, local, fake) as (client, _, token):
            long = await _voice(client, token, _silence(16))
            assert long.status_code == 413
            assert long.json()["error"] == {
                "code": "FILE_TOO_LARGE",
                "message": "Recordings can be at most 15 seconds.",
            }
            assert list((reminder_brain.data / "voice-tmp").iterdir()) == []
            unreadable = await _voice(client, token, WAV_HEADER + b"garbage")
            assert unreadable.status_code == 415
            assert unreadable.json()["error"]["code"] == "UNSUPPORTED_MEDIA"
            assert list((reminder_brain.data / "voice-tmp").iterdir()) == []
            assert fake.calls == local.files == []
            assert (await _voice(client, token, _silence(15))).status_code == 200

    asyncio.run(run())


@pytest.mark.parametrize(
    ("content", "status", "expected"),
    [
        (_silence(16), 413, "FILE_TOO_LARGE"),
        (WAV_HEADER + b"garbage", 415, "UNSUPPORTED_MEDIA"),
        (_silence(1), 200, "list my reminders"),
    ],
)
def test_voice_speech_to_text_duration_without_laptop_model(reminder_brain, content, status, expected):
    async def run():
        fake = FakeCloud(text=" list my reminders ", command={"tool": "list_reminders"})
        async with _client(reminder_brain, cloud=fake) as (client, _, token):
            response = await _voice(client, token, content)
            assert response.status_code == status
            if status == 200:
                assert response.json()["heard"] == expected
                assert [call[0] for call in fake.calls] == ["transcribe", "pick_command"]
            else:
                assert response.json()["error"]["code"] == expected
                assert fake.calls == []
            assert list((reminder_brain.data / "voice-tmp").iterdir()) == []

    asyncio.run(run())


def test_voice_speech_to_text_audio_always_deleted_after_request_cancellation(reminder_brain, monkeypatch):
    async def run():
        started, release = Event(), Event()
        local = FakeLocalSpeech()
        paths = []

        def transcribe(path):
            paths.append(path)
            started.set()
            assert release.wait(3)
            return "list my reminders"

        monkeypatch.setattr(local, "transcribe", transcribe)
        async with _client(reminder_brain, local) as (client, _, token):
            task = asyncio.create_task(_voice(client, token))
            try:
                assert await asyncio.to_thread(started.wait, 2)
                assert paths[0].is_file()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
                assert not paths[0].exists() and not paths[0].parent.exists()
                assert list((reminder_brain.data / "voice-tmp").iterdir()) == []
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_voice_speech_to_text_audio_always_deleted_at_startup(reminder_brain):
    async def run():
        root = reminder_brain.data / "voice-tmp"
        orphan = root / "interrupted"
        orphan.mkdir(parents=True)
        (orphan / "audio.wav").write_bytes(b"unfinished")
        async with _client(reminder_brain, FakeLocalSpeech()):
            assert list(root.iterdir()) == []

    asyncio.run(run())


def test_privacy_stays_on_laptop_speech_not_logged(reminder_brain, caplog, capsys):
    async def run():
        caplog.set_level(logging.DEBUG)
        brain = reminder_brain
        unique = "fictional-transcript-marker-3029"
        async with _client(brain, FakeLocalSpeech(unique)) as (client, app, token):
            async with Socket(app, token, "audience") as audience:
                response = await _voice(client, token)
                assert response.status_code == 200
                assert response.json()["heard"] == unique
                state = await audience.receive()
                assert state == {"type": "cloud", "state": "unavailable"}
                message = await audience.receive()
                assert message["type"] == "assistant" and "heard" not in message
                assert unique not in repr(message)
            with closing(sqlite3.connect(brain.data / "zen.db")) as db:
                rows = db.execute("SELECT * FROM command_log").fetchall()
            assert len(rows) == 1 and unique not in repr(rows)
            assert unique not in caplog.text and unique not in repr(capsys.readouterr())

    asyncio.run(run())


def _command_count(brain):
    with closing(sqlite3.connect(brain.data / "zen.db")) as db:
        return db.execute("SELECT COUNT(*) FROM command_log").fetchone()[0]


def test_privacy_stays_on_laptop_non_wake_speech_is_dropped(reminder_brain, caplog, capsys):
    async def run():
        caplog.set_level(logging.DEBUG)
        brain = reminder_brain
        unique = "fictional-background-speech-404"
        local = FakeLocalSpeech(unique)
        cloud = FakeCloud(text="list my reminders", command={"tool": "list_reminders"})
        async with _client(brain, local, cloud) as (client, _, token):
            settings = await client.put(
                "/api/settings/cloud",
                json={"cloud_enabled": True},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert settings.status_code == 200
            count = _command_count(brain)
            response = await _listen(client, token)
            assert response.status_code == 200
            assert response.json() == {"wake": False}
            assert cloud.calls == []
            assert _command_count(brain) == count
            (audio,) = local.files
            assert not audio.exists() and not audio.parent.exists()
            assert list((brain.data / "voice-tmp").iterdir()) == []
            assert unique not in caplog.text and unique not in repr(capsys.readouterr())

    asyncio.run(run())


def test_voice_wake_phrase_wake_only_waits_for_next_clip(reminder_brain):
    async def run():
        brain = reminder_brain
        local = FakeLocalSpeech("hey zen", duration=WhisperSpeech.duration)
        cloud = FakeCloud()
        async with _client(brain, local, cloud) as (client, _, token):
            count = _command_count(brain)
            response = await _listen(client, token, _silence(6))
            assert response.status_code == 200
            assert response.json() == {"wake": True, "heard": "hey zen"}
            assert cloud.calls == []
            assert _command_count(brain) == count

    asyncio.run(run())


def test_voice_wake_phrase_uses_separate_local_transcription(reminder_brain):
    class FakeWakeSpeech(FakeLocalSpeech):
        def transcribe_wake(self, audio):
            assert audio.is_file()
            return "Hey Zen"

    async def run():
        local = FakeWakeSpeech()
        async with _client(reminder_brain, local) as (client, _, token):
            wake = await _listen(client, token)
            assert wake.status_code == 200
            assert wake.json() == {"wake": True, "heard": "Hey Zen"}
            assert local.files == []

            command = await _voice(client, token)
            assert command.status_code == 200
            assert command.json()["heard"] == "list my reminders"
            assert len(local.files) == 1

    asyncio.run(run())


def test_voice_wake_phrase_command_follows_chat_path(reminder_brain):
    async def run():
        brain = reminder_brain
        command = "list my reminders"
        local = FakeLocalSpeech(f"Hey, Zen! {command}")
        cloud = FakeCloud(command={"tool": "list_reminders"})
        async with _client(brain, local, cloud) as (client, _, token):
            count = _command_count(brain)
            chat = await client.post(
                "/api/assistant/chat", json={"text": command}, headers={"Authorization": f"Bearer {token}"}
            )
            assert chat.status_code == 200
            response = await _listen(client, token)
            assert response.status_code == 200
            assert response.json() == {**chat.json(), "wake": True, "heard": command}
            assert [(call[0], call[1]) for call in cloud.calls] == [("pick_command", command)] * 2
            assert _command_count(brain) == count + 2

    asyncio.run(run())


@pytest.mark.parametrize(
    ("content", "status", "code", "message"),
    [
        (_silence(7), 413, "FILE_TOO_LARGE", "Wake clips can be at most 6 seconds."),
        (b"garbage", 415, "UNSUPPORTED_MEDIA", "Send a WebM, Ogg, WAV or M4A recording."),
        (WAV_HEADER + b"garbage", 415, "UNSUPPORTED_MEDIA", "The audio could not be read."),
    ],
    ids=["too-long", "unsupported-header", "unreadable"],
)
def test_voice_wake_phrase_rejects_invalid_uploads(reminder_brain, content, status, code, message):
    async def run():
        local = FakeLocalSpeech("hey zen", duration=WhisperSpeech.duration)
        cloud = FakeCloud()
        async with _client(reminder_brain, local, cloud) as (client, _, token):
            response = await _listen(client, token, content)
            assert response.status_code == status
            assert response.json()["error"] == {"code": code, "message": message}
            assert cloud.calls == local.files == []
            assert list((reminder_brain.data / "voice-tmp").glob("*")) == []

    asyncio.run(run())


def test_voice_wake_phrase_requires_pairing(reminder_brain):
    async def run():
        local = FakeLocalSpeech("hey zen")
        async with _client(reminder_brain, local) as (client, _, token):
            response = await client.post(LISTEN, files=_files(WAV_HEADER))
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "NOT_PAIRED"
            assert local.files == []
            assert (await _listen(client, token)).status_code == 200

    asyncio.run(run())


@pytest.mark.parametrize("local_available", [False, True], ids=["missing", "failed"])
def test_privacy_stays_on_laptop_wake_does_not_fall_back_to_cloud(
    reminder_brain, local_available, caplog, capsys
):
    async def run():
        caplog.set_level(logging.DEBUG)
        unique = "fictional-wake-speech-error-404"
        local = FakeLocalSpeech(error=RuntimeError(unique)) if local_available else None
        cloud = FakeCloud(text="hey zen", command={"tool": "list_reminders"})
        async with _client(reminder_brain, local, cloud) as (client, _, token):
            count = _command_count(reminder_brain)
            response = await _listen(client, token, _silence(1))
            assert response.status_code == 200
            assert response.json() == {"wake": False, "speech": "unavailable"}
            assert cloud.calls == []
            assert _command_count(reminder_brain) == count
            assert list((reminder_brain.data / "voice-tmp").iterdir()) == []
            assert unique not in caplog.text and unique not in repr(capsys.readouterr())

    asyncio.run(run())
