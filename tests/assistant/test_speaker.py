import asyncio

from zen_glasses.assistant.speaker import LaptopSpeaker, sanitize_speech


class _FakeProcess:
    def __init__(self, gate: asyncio.Event | None = None):
        self.gate = gate or asyncio.Event()
        self.returncode: int | None = None
        self.terminated = False
        self.killed = False

    def finish(self, code: int = 0) -> None:
        self.returncode = code
        self.gate.set()

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = -15
        self.gate.set()

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9
        self.gate.set()

    async def wait(self) -> int:
        await self.gate.wait()
        return 0 if self.returncode is None else self.returncode


def test_voice_push_to_talk_speaker_sanitizes_control_chars_directives_and_length():
    assert sanitize_speech("  \n\t\x00\x07  ") == ""
    assert sanitize_speech("Hello\x00\n  world\t[[volm 1.0]]!") == "Hello world [ [volm 1.0]]!"
    assert len(sanitize_speech("a" * 700)) == 500


def test_voice_push_to_talk_speaker_blocks_flag_injection_and_reports_lifecycle():
    async def run():
        commands = []
        states = []
        done = []
        proc = _FakeProcess()

        async def runner(cmd):
            commands.append(cmd)
            return proc

        speaker = LaptopSpeaker(on_state=states.append, runner=runner)
        speaker.speak("-o /tmp/evil.aiff --interactive", on_done=lambda: done.append("ok"))
        await asyncio.sleep(0)
        assert commands == [["/usr/bin/say", "-r", "195", "--", "-o /tmp/evil.aiff --interactive"]]
        assert states == ["speaking"]
        assert done == []

        proc.finish(0)
        await speaker.close()
        assert states == ["speaking", "quiet"]
        assert done == ["ok"]

    asyncio.run(run())


def test_voice_push_to_talk_speaker_overlapping_and_barge_in_stop():
    async def run():
        procs = [_FakeProcess(), _FakeProcess()]
        commands = []
        states = []
        done = []

        async def runner(cmd):
            commands.append(cmd)
            return procs[len(commands) - 1]

        speaker = LaptopSpeaker(on_state=states.append, runner=runner)
        speaker.speak("First reply", on_done=lambda: done.append("first"))
        await asyncio.sleep(0)
        speaker.speak("Second reply", on_done=lambda: done.append("second"))
        await asyncio.sleep(0)
        assert procs[0].terminated
        assert not procs[1].terminated
        assert done == []

        speaker.stop()
        await asyncio.sleep(0)
        assert procs[1].terminated
        assert states[-1] == "quiet"
        assert done == []
        await speaker.close()

    asyncio.run(run())


def test_voice_push_to_talk_speaker_missing_binary_is_safe_noop():
    async def run():
        states = []
        done = []
        speaker = LaptopSpeaker(binary="/nonexistent/zen-say-missing", on_state=states.append)
        speaker.speak("Hello", on_done=lambda: done.append("done"))
        await asyncio.sleep(0)
        await speaker.close()
        assert states == []
        assert done == []

    asyncio.run(run())
