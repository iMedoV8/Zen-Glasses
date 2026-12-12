import queue
import re
import time

import pytest

from zen_glasses.assistant.commands import TOOL_SCHEMAS


class FakeEndpointer:
    def __init__(self, duration=0.5):
        self.duration = duration

    def reset(self):
        pass

    def accept(self, samples, at):
        from zen_glasses.assistant.voice_worker import SpeechSegment

        # Tiny frames stand in for completed speech. Arrival is the speech end.
        return [SpeechSegment(samples[:1].copy(), at - self.duration, at)]


class FakeTranscriber:
    def __init__(self, *texts):
        self.texts = iter(texts)

    def transcribe(self, samples):
        assert samples.dtype.name == "float32"
        return next(self.texts)


class FakeWakeConfirm:
    def __init__(self, text="", *, expected=False):
        self.text = text
        self.expected = expected
        self.calls = 0

    def transcribe(self, samples):
        assert self.expected, "Whisper should only confirm a close opening"
        self.calls += 1
        return self.text


class FakeProposer:
    def __init__(self, output='{"tool":"list_reminders"}'):
        self.output = output

    def propose(self, text, deadline):
        return self.output


def fake_voice_factory(settings):
    from zen_glasses.assistant.voice_worker import VoiceModels

    return VoiceModels(
        FakeEndpointer(duration=0), FakeTranscriber("show reminders"), FakeWakeConfirm(), FakeProposer()
    )


def _run(texts, packets, *, confirm=None, proposer=None):
    from zen_glasses.assistant.voice_worker import VoiceInput, VoiceModels, run_worker

    incoming, outgoing = queue.Queue(), queue.Queue()
    models = VoiceModels(
        FakeEndpointer(), FakeTranscriber(*texts), confirm or FakeWakeConfirm(), proposer or FakeProposer()
    )
    for at, speaking, talk_at, audio in packets:
        incoming.put(
            VoiceInput(9, at, speaking=speaking, talk_at=talk_at, audio=bytes(640) if audio else None)
        )
    incoming.put(None)
    run_worker(3, incoming, outgoing, lambda _: models, None)
    return [event for event in outgoing.queue if event["kind"] not in {"ready", "heartbeat"}]


def _commands(events):
    return [event for event in events if event["kind"] == "command"]


def test_voice_wake_phrase_in_same_segment_runs_the_command():
    events = _run(["Hey Zen, show reminders"], [(2, False, None, True)])
    (command,) = _commands(events)
    assert [event["kind"] for event in events] == ["listening", "thinking", "command"]
    assert (command["generation"], command["session"], command["turn"]) == (3, 9, 1)
    assert command["text"] == "show reminders"
    assert command["proposal"] == {"tool": "list_reminders"}


@pytest.mark.parametrize("end, expected", [(9.4, ["show reminders"]), (9.5, []), (10, [])])
def test_voice_wake_phrase_window_uses_start_of_speech(end, expected):
    events = _run(["Hey Zen", "show reminders"], [(2, False, None, True), (end, False, None, True)])
    assert [event["text"] for event in _commands(events)] == expected


def test_voice_push_to_talk_listens_before_the_next_segment():
    events = _run(["show reminders"], [(1, False, 1, False), (2, False, 1, True)])
    assert [event["kind"] for event in events] == ["listening", "thinking", "command"]
    assert _commands(events)[0]["text"] == "show reminders"


def test_voice_wake_phrase_only_confirms_close_openings():
    confirm = FakeWakeConfirm("Hey Zen, show reminders", expected=True)
    events = _run(
        ["Where did you go?", "Hey Zane, show reminders"],
        [(2, False, None, True), (4, False, None, True)],
        confirm=confirm,
    )
    assert confirm.calls == 1
    assert [event["text"] for event in _commands(events)] == ["show reminders"]


def test_voice_wake_phrase_barge_in_drops_echo_and_emits_listening():
    events = _run(
        ["show reminders", "Hey Zen", "show reminders"],
        [(2, True, None, True), (4, True, None, True), (5, False, None, False), (6, False, None, True)],
    )
    assert [event["kind"] for event in events] == ["listening", "thinking", "command"]
    assert _commands(events)[0]["text"] == "show reminders"


def test_voice_push_to_talk_barges_in_while_speaking():
    events = _run(["show reminders"], [(1, True, 1, False), (1.1, False, 1, False), (2, False, 1, True)])
    assert [event["kind"] for event in events] == ["listening", "thinking", "command"]


def test_privacy_stays_on_laptop_background_speech_produces_no_events_files_or_logs(
    tmp_path, monkeypatch, capsys, caplog
):
    monkeypatch.chdir(tmp_path)
    assert not _run(["Private background words"], [(2, False, None, True)])
    assert not list(tmp_path.iterdir())
    assert capsys.readouterr().out == caplog.text == ""


@pytest.mark.parametrize(
    "output, expected",
    [
        ('prefix {"tool":"none"} {"tool":"forget","name":"keys"}', {"tool": "none"}),
        ('[{"tool":"forget","name":"keys"}]', None),
        ('{"tool":"forget","tool":"list_reminders"}', None),
        ("garbled output", None),
    ],
)
def test_voice_fallback_parser_worker_decodes_only_first_json_object(output, expected):
    (event,) = _commands(_run(["show reminders"], [(2, False, 1, True)], proposer=FakeProposer(output)))
    assert event["proposal"] == expected


def test_voice_fallback_parser_worker_times_out_without_waiting_for_model(monkeypatch):
    from zen_glasses.assistant import voice_worker

    class SlowProposer:
        def propose(self, text, deadline):
            time.sleep(0.5)
            return '{"tool":"forget","name":"keys"}'

    monkeypatch.setattr(voice_worker, "PROPOSAL_SECONDS", 0.04)
    before = time.monotonic()
    events = _run(["show reminders"], [(2, False, 1, True)], proposer=SlowProposer())
    assert time.monotonic() - before < 0.4
    assert _commands(events)[0]["proposal"] is None


def test_voice_fixed_commands_cancel_phrase_never_waits_for_a_proposal():
    class UnusedProposer:
        def propose(self, text, deadline):
            pytest.fail("An explicit cancel must bypass the model")

    (event,) = _commands(
        _run(["Hey Zen, cancel this teaching"], [(2, False, None, True)], proposer=UnusedProposer())
    )
    assert event["proposal"] is None


def test_voice_fixed_commands_prompt_lists_only_existing_tools_plus_cancel_and_none():
    from zen_glasses.assistant.voice_worker import COMMAND_PROMPT

    assert set(re.findall(r'"name": "([a-z_]+)"', COMMAND_PROMPT)) == {
        *(tool["name"] for tool in TOOL_SCHEMAS),
        "cancel_teaching",
        "none",
    }


def test_voice_speech_to_text_silero_config_and_hard_speech_cap(monkeypatch):
    import sys
    from types import SimpleNamespace

    import numpy as np

    from zen_glasses.assistant.voice_worker import SileroEndpointer

    class FakeVad:
        def __init__(self, config, buffer_size_in_seconds):
            assert config.silero_vad.min_silence_duration == 0.6
            assert config.silero_vad.max_speech_duration == 12
            assert config.sample_rate == 16000
            self.sample_count = 0

        def accept_waveform(self, samples):
            assert len(samples) == 512
            self.sample_count += len(samples)

        def is_speech_detected(self):
            return self.sample_count > 16000

        def empty(self):
            return True

        @property
        def current_segment(self):
            return SimpleNamespace(start=16000, samples=np.ones(self.sample_count - 16000, dtype=np.float32))

        def reset(self):
            self.sample_count = 0

    def fake_config():
        return SimpleNamespace(silero_vad=SimpleNamespace(window_size=512))

    monkeypatch.setitem(
        sys.modules, "sherpa_onnx", SimpleNamespace(VadModelConfig=fake_config, VoiceActivityDetector=FakeVad)
    )
    endpointer = SileroEndpointer("unused.onnx")
    segments = []
    for number in range(700):
        segments.extend(endpointer.accept(np.ones(320, dtype=np.float32), (number + 1) / 50))
    (segment,) = segments
    assert 1 <= segment.started_at <= 1.1
    assert segment.ended_at - segment.started_at == pytest.approx(12, abs=0.033)
    assert 12 <= len(segment.samples) / 16000 <= 13.033


def test_voice_wake_phrase_close_opening_is_confirmed_even_in_a_talk_window():
    confirm = FakeWakeConfirm("Hey Zen, show reminders", expected=True)
    events = _run(["Hey Zane, show reminders"], [(1, False, 1, False), (2, False, 1, True)], confirm=confirm)
    assert confirm.calls == 1
    assert _commands(events)[0]["text"] == "show reminders"


def test_voice_speech_to_text_endpointer_waits_for_silence_and_keeps_one_second_prefix(monkeypatch):
    import sys
    from types import SimpleNamespace

    import numpy as np

    from zen_glasses.assistant.voice_worker import SileroEndpointer

    class FakeVad:
        def __init__(self, config, buffer_size_in_seconds):
            self.reset()

        def reset(self):
            self.count = 0
            self.silence = 0
            self.start = None
            self.speech_size = 0

        def accept_waveform(self, samples):
            if samples.max() > 0:
                if self.start is None:
                    self.start = self.count
                self.speech_size += len(samples)
            elif self.start is not None:
                self.silence += len(samples)
            self.count += len(samples)

        def is_speech_detected(self):
            return self.start is not None

        def empty(self):
            return self.silence < 9600

        @property
        def current_segment(self):
            return SimpleNamespace(start=self.start, samples=np.ones(self.speech_size, dtype=np.float32))

        @property
        def front(self):
            return self.current_segment

    def fake_config():
        return SimpleNamespace(silero_vad=SimpleNamespace(window_size=512))

    monkeypatch.setitem(
        sys.modules, "sherpa_onnx", SimpleNamespace(VadModelConfig=fake_config, VoiceActivityDetector=FakeVad)
    )
    vad = SileroEndpointer("unused.onnx")
    for index in range(50):
        assert vad.accept(np.zeros(512, dtype=np.float32), (index + 1) * 0.032) == []
    assert vad.accept(np.ones(512, dtype=np.float32), 51 * 0.032) == []
    for index in range(18):
        assert vad.accept(np.zeros(512, dtype=np.float32), (52 + index) * 0.032) == []
    (segment,) = vad.accept(np.zeros(512, dtype=np.float32), 70 * 0.032)
    assert segment.started_at == pytest.approx(1.6)
    assert segment.ended_at == pytest.approx(1.632)
    assert np.count_nonzero(segment.samples) == 512
    assert len(segment.samples) <= 16_512
    assert len(segment.samples) >= 16_000


def test_voice_wake_phrase_ignores_bare_zen_echo_while_speaking_but_keeps_hey_zen():
    confirm = FakeWakeConfirm("Hey Zen, show reminders", expected=False)
    events = _run(
        ["Zen is ready", "Zen, show reminders", "zenith", "Hey Zen, show reminders"],
        [
            (2, True, None, True),
            (3, True, None, True),
            (4, True, None, True),
            (5, True, None, True),
        ],
        confirm=confirm,
    )
    assert confirm.calls == 0
    assert [event["kind"] for event in events] == ["listening", "thinking", "command"]
    assert _commands(events)[0]["text"] == "show reminders"


def test_voice_fixed_commands_yes_or_no_skips_proposer():
    calls = []

    class UnusedProposer:
        def propose(self, text, deadline):
            calls.append(text)
            return '{"tool":"none"}'

    for answer in ("yes", "no", "yes please", "cancel"):
        events = _run([answer], [(1, False, 1, False), (2, False, 1, True)], proposer=UnusedProposer())
        (command,) = _commands(events)
        assert command["text"] == answer
        assert command["proposal"] is None
    assert calls == []


def test_voice_speech_to_text_worker_emits_heartbeats_during_command_stages():
    from zen_glasses.assistant.voice_worker import VoiceInput, VoiceModels, run_worker

    incoming, outgoing = queue.Queue(), queue.Queue()
    models = VoiceModels(
        FakeEndpointer(),
        FakeTranscriber("Hey Zen, show reminders"),
        FakeWakeConfirm(),
        FakeProposer(),
    )
    incoming.put(VoiceInput(9, 2.0, speaking=False, talk_at=None, audio=bytes(640)))
    incoming.put(None)
    run_worker(3, incoming, outgoing, lambda _: models, None)
    kinds = [event["kind"] for event in outgoing.queue]
    assert kinds.count("heartbeat") >= 2
    assert "command" in kinds
