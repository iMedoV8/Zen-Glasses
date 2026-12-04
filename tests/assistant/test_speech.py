import asyncio
import sys
import wave
from hashlib import sha256
from io import BytesIO
from math import sin, tau
from pathlib import Path
from stat import S_IMODE
from struct import pack
from types import SimpleNamespace

import numpy as np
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


def _write_tone(path, sample_rate, seconds, channel_gains=(1,)):
    samples = (
        round(16_000 * sin(tau * 440 * index / sample_rate)) for index in range(int(sample_rate * seconds))
    )
    frames = b"".join(pack("<h", sample * gain) for sample in samples for gain in channel_gains)
    with wave.open(str(path), "wb") as wav:
        wav.setparams((len(channel_gains), 2, sample_rate, 0, "NONE", "not compressed"))
        wav.writeframes(frames)


def test_voice_speech_to_text_laptop_decodes_audio_itself(tmp_path, monkeypatch):
    captured = []

    class FakeWhisperModel:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, audio, **options):
            captured.append((audio, options))
            return [SimpleNamespace(text=" fake transcript ")], None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeWhisperModel))
    model = b"fake model"
    (tmp_path / "model.bin").write_bytes(model)
    files = {"model.bin": (len(model), sha256(model).hexdigest())}
    tone = tmp_path / "tone.wav"
    _write_tone(tone, sample_rate=16_000, seconds=1)

    assert WhisperSpeech(tmp_path, files=files).transcribe(tone) == "fake transcript"
    ((audio, options),) = captured
    assert options == {"language": "en", "beam_size": 1}
    assert not isinstance(audio, (str, Path))
    assert isinstance(audio, np.ndarray)
    assert audio.dtype == np.float32
    assert audio.shape == (16_000,)
    assert -1.0 <= audio.min() < 0 < audio.max() <= 1.0


def test_voice_wake_phrase_whisper_pads_decoded_audio(tmp_path):
    from zen_glasses.assistant.speech import decode_for_whisper

    captured = []

    class FakeWhisperModel:
        def transcribe(self, audio, **options):
            captured.append((audio, options))
            return [SimpleNamespace(text=" Hey Zen. ")], None

    tone = tmp_path / "tone.wav"
    _write_tone(tone, sample_rate=16_000, seconds=1)
    decoded = decode_for_whisper(tone)
    speech = WhisperSpeech.__new__(WhisperSpeech)
    speech.model = FakeWhisperModel()

    assert speech.transcribe_wake(tone) == "Hey Zen."
    ((audio, options),) = captured
    assert options == {"language": "en", "beam_size": 1, "hotwords": "Hey Zen"}
    assert audio.dtype == decoded.dtype
    assert audio.shape == (32_000,)
    np.testing.assert_array_equal(audio[:8_000], 0.0)
    np.testing.assert_array_equal(audio[8_000:-8_000], decoded)
    np.testing.assert_array_equal(audio[-8_000:], 0.0)


def test_voice_speech_to_text_decode_resamples_and_mixes_stereo(tmp_path):
    from zen_glasses.assistant.speech import decode_for_whisper

    tone = tmp_path / "stereo.wav"
    # The channels have opposite signs, so mixing them cancels the tone.
    _write_tone(tone, sample_rate=8_000, seconds=0.5, channel_gains=(1, -1))
    audio = decode_for_whisper(tone)
    assert audio.dtype == np.float32
    assert audio.shape == (8_000,)
    assert np.max(np.abs(audio)) <= 1 / 32768


@pytest.mark.parametrize("missing_av", [False, True])
def test_voice_speech_to_text_decode_rejects_unreadable_audio(tmp_path, monkeypatch, missing_av):
    from zen_glasses.assistant.speech import decode_for_whisper

    audio = tmp_path / "garbage.wav"
    audio.write_bytes(b"garbage")
    if missing_av:
        monkeypatch.setitem(sys.modules, "av", None)
    with pytest.raises(ValueError, match="The audio could not be read"):
        decode_for_whisper(audio)


@pytest.mark.parametrize("change", [None, "missing", "same size", "wrong size", "directory"])
def test_voice_speech_to_text_model_files_pinned(tmp_path, change):
    from zen_glasses.assistant.speech import check_model_files

    contents = {"config.json": b"fake config", "model.bin": b"fake model"}
    files = {name: (len(content), sha256(content).hexdigest()) for name, content in contents.items()}
    for name, content in contents.items():
        (tmp_path / name).write_bytes(content)

    if change is None:
        check_model_files(tmp_path, files)
        return

    model = tmp_path / "model.bin"
    if change == "missing":
        model.unlink()
    elif change == "same size":
        model.write_bytes(b"Fake model")
    elif change == "wrong size":
        model.write_bytes(b"short")
    elif change == "directory":
        model.unlink()
        model.mkdir()

    with pytest.raises(SpeechUnavailable, match="do not match the pinned versions"):
        check_model_files(tmp_path, files)


def test_voice_speech_to_text_model_mismatch_stops_before_import(tmp_path, monkeypatch):
    calls = []

    class FakeWhisper:
        def __getattr__(self, name):
            if name != "WhisperModel":
                raise AttributeError(name)
            calls.append("import")
            return lambda *args, **kwargs: calls.append("load")

    monkeypatch.setitem(sys.modules, "faster_whisper", FakeWhisper())
    (tmp_path / "model.bin").write_bytes(b"fake model")
    files = {"model.bin": (10, sha256(b"Fake model").hexdigest())}
    with pytest.raises(SpeechUnavailable, match="do not match the pinned versions"):
        WhisperSpeech(tmp_path, files=files)
    assert calls == []


def test_voice_speech_to_text_whisper_small_manifest():
    from zen_glasses.assistant.speech import WHISPER_SMALL_FILES

    assert WHISPER_SMALL_FILES == {
        "config.json": (2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828"),
        "model.bin": (483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671"),
        "tokenizer.json": (2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab"),
        "vocabulary.txt": (459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913"),
    }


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


def test_voice_speech_to_text_streaming_startup_defers_loading_the_clip_backup(tmp_path, monkeypatch):
    loaded = []

    class FakeWhisperModel:
        def __init__(self, path, **kwargs):
            loaded.append(path)

        def transcribe(self, samples, **options):
            return [SimpleNamespace(text=" synthetic transcript ")], None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=FakeWhisperModel))
    model = b"fake model"
    (tmp_path / "model.bin").write_bytes(model)
    files = {"model.bin": (len(model), sha256(model).hexdigest())}
    speech = WhisperSpeech(tmp_path, files=files, eager=False)
    assert loaded == []
    assert speech.transcribe_samples(np.zeros(16000, dtype=np.float32)) == "synthetic transcript"
    assert speech.transcribe_samples(np.zeros(16000, dtype=np.float32)) == "synthetic transcript"
    assert loaded == [str(tmp_path)]
