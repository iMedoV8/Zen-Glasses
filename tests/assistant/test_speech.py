import asyncio
import sys
import wave
from io import BytesIO
from stat import S_IMODE

import pytest
from starlette.datastructures import Headers, UploadFile

from zen_glasses.assistant.cloud import FakeCloud, NoCloud
from zen_glasses.assistant.speech import (
    AudioTooLarge,
    InvalidAudio,
    SpeechToText,
    SpeechUnavailable,
    VoiceUploads,
    WhisperSpeech,
)


class FakeLocalSpeech:
    def __init__(self):
        self.heard = []
        self.checked = []

    def transcribe(self, audio):
        self.heard.append(audio)
        return " laptop words "

    def duration(self, audio):
        self.checked.append(audio)
        return 1.0


async def _usable():
    return True


def test_voice_speech_to_text_cloud_first(tmp_path):
    audio = tmp_path / "fictional.wav"
    cloud = FakeCloud(text=" cloud words ")
    local = FakeLocalSpeech()
    speech = SpeechToText(cloud, local, _usable)
    assert asyncio.run(speech.transcribe(audio)) == ("cloud words", "cloud")
    assert cloud.calls == [("transcribe", audio, 5.0)]
    assert local.checked == [audio]
    assert local.heard == []


@pytest.mark.parametrize("case", ["off", "no key", "slow", "error", "bad text"])
def test_voice_speech_to_text_laptop_backup(tmp_path, case):
    async def run():
        cloud = NoCloud() if case == "no key" else FakeCloud(text="cloud words")
        if case == "slow":
            cloud.delay = 0.15
        if case == "error":
            cloud.error = RuntimeError("fictional error")
        if case == "bad text":
            cloud.text = ["invalid"]
        local = FakeLocalSpeech()

        async def usable():
            return case != "off" and cloud.has_key

        speech = SpeechToText(cloud, local, usable, timeout=0.05)
        upload = UploadFile(BytesIO(b"OggS"), filename="fictional.ogg")
        async with VoiceUploads(tmp_path).save(upload) as audio:
            assert await speech.transcribe(audio) == ("laptop words", "laptop")
            assert local.checked == local.heard == [audio]
            if case != "no key":
                assert cloud.calls == ([] if case == "off" else [("transcribe", audio, 0.05)])
        assert list((tmp_path / "voice-tmp").iterdir()) == []

    asyncio.run(run())


@pytest.mark.parametrize(
    ("signature", "extension"),
    [(b"\x1a\x45\xdf\xa3", "webm"), (b"OggS", "ogg"), (b"RIFF1234WAVE", "wav"), (b"1234ftypM4A ", "m4a")],
)
def test_voice_speech_to_text_upload_checks_first_bytes_and_generated_path(tmp_path, signature, extension):
    async def run():
        root = tmp_path / "voice-tmp"
        uploads = VoiceUploads(tmp_path)
        generated = []
        for _ in range(2):
            upload = UploadFile(
                BytesIO(signature), filename="../../evil.wav", headers=Headers({"content-type": "image/jpeg"})
            )
            async with uploads.save(upload) as path:
                assert path.name == f"audio.{extension}"
                assert path.parent.parent == root
                assert path.read_bytes() == signature
                assert S_IMODE(root.stat().st_mode) == 0o700
                assert S_IMODE(path.parent.stat().st_mode) == 0o700
                generated.append(path.parent)
            assert list(root.iterdir()) == []
        assert generated[0] != generated[1]

    asyncio.run(run())


def test_voice_speech_to_text_audio_always_deleted_crash_leftovers(tmp_path):
    root = tmp_path / "voice-tmp"
    orphan = root / "old-session"
    orphan.mkdir(parents=True)
    (orphan / "audio.wav").write_bytes(b"unfinished")
    (root / "loose").touch()
    outside = tmp_path / "keep"
    outside.mkdir()
    (outside / "marker").touch()
    (root / "outside-link").symlink_to(outside, target_is_directory=True)
    VoiceUploads(tmp_path).clean_leftovers()
    assert list(root.iterdir()) == []
    assert (outside / "marker").is_file()


@pytest.mark.parametrize("seconds", [1, 15, 16])
def test_voice_speech_to_text_duration_of_generated_wav(tmp_path, seconds):
    audio = tmp_path / "silence.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setparams((1, 2, 8_000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\x00\x00" * 8_000 * seconds)
    measured = WhisperSpeech.duration(audio)
    if seconds == 16:
        assert 15.5 < measured <= 16
    else:
        assert measured == pytest.approx(seconds, abs=0.1)


def test_voice_speech_to_text_missing_model_folder_is_unavailable(tmp_path):
    with pytest.raises(SpeechUnavailable):
        WhisperSpeech(tmp_path / "missing-model")


@pytest.mark.parametrize("error", [AudioTooLarge, InvalidAudio])
def test_voice_speech_to_text_duration_without_laptop_model(tmp_path, error):
    audio = tmp_path / "audio.wav"
    if error is AudioTooLarge:
        with wave.open(str(audio), "wb") as wav:
            wav.setparams((1, 2, 8_000, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x00\x00" * 8_000 * 16)
    else:
        audio.write_bytes(b"RIFF1234WAVEgarbage")
    cloud = FakeCloud(text="cloud words")
    speech = SpeechToText(cloud, None, _usable)
    with pytest.raises(error):
        asyncio.run(speech.transcribe(audio))
    assert cloud.calls == []


def test_voice_speech_to_text_duration_without_pyav(tmp_path, monkeypatch):
    from zen_glasses.assistant.speech import audio_duration

    monkeypatch.setitem(sys.modules, "av", None)
    with pytest.raises(ValueError, match="The audio could not be read"):
        audio_duration(tmp_path / "audio.wav")
