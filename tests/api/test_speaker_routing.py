import asyncio
from contextlib import asynccontextmanager

import httpx
from test_audio_stream import _link
from test_enrolment import EnrolmentSession

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.assistant.service import Reply
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore


class _StubSpeaker:
    def __init__(self):
        self.spoken: list[tuple[str, object]] = []
        self.stops = 0
        self.closed = False
        self.on_state = None

    def set_on_state(self, callback):
        self.on_state = callback

    def speak(self, text: str, *, on_done=None) -> None:
        self.spoken.append((text, on_done))
        if self.on_state is not None:
            self.on_state("speaking")

    def finish_last(self) -> None:
        if not self.spoken:
            return
        _, on_done = self.spoken[-1]
        if self.on_state is not None:
            self.on_state("quiet")
        if on_done is not None:
            on_done()

    def stop(self) -> None:
        self.stops += 1
        if self.on_state is not None:
            self.on_state("quiet")

    async def close(self) -> None:
        self.closed = True


@asynccontextmanager
async def _app_client(store, *, voice_output="phone", pipeline=None, speaker=None):
    codes = []
    pairing = Pairing(announce=codes.append)
    settings = load_settings().model_copy(update={"voice_output": voice_output})
    app = create_app(settings, pairing, store=store, pipeline=pipeline, speaker=speaker)
    token = pairing.pair(codes[0])
    transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12345))
    headers = {"Authorization": f"Bearer {token}"}
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="https://testserver") as client,
    ):
        yield client, app, token, headers


def test_voice_push_to_talk_voice_output_setting_endpoint(tmp_path):
    async def run(store):
        speaker = _StubSpeaker()
        async with _app_client(store, speaker=speaker) as (client, app, _, headers):
            assert (await client.get("/api/settings/voice-output")).status_code == 401
            assert (await client.get("/api/settings/voice-output", headers=headers)).json() == {
                "voice_output": "phone"
            }

            bad = await client.put(
                "/api/settings/voice-output", json={"voice_output": "bluetooth"}, headers=headers
            )
            assert bad.status_code == 422

            to_laptop = await client.put(
                "/api/settings/voice-output", json={"voice_output": "laptop"}, headers=headers
            )
            assert to_laptop.status_code == 200
            assert to_laptop.json() == {"voice_output": "laptop"}
            assert app.state.voice_output == "laptop"

            reply = await client.post("/api/assistant/chat", json={"text": "show reminders"}, headers=headers)
            assert reply.status_code == 200
            assert reply.json()["speak"] is False
            assert [text for text, _ in speaker.spoken] == ["You have no reminders."]

            to_phone = await client.put(
                "/api/settings/voice-output", json={"voice_output": "phone"}, headers=headers
            )
            assert to_phone.status_code == 200
            assert to_phone.json() == {"voice_output": "phone"}
            assert speaker.stops >= 1

            reply_phone = await client.post(
                "/api/assistant/chat", json={"text": "show reminders"}, headers=headers
            )
            assert reply_phone.json()["speak"] is True
            assert len(speaker.spoken) == 1
        assert speaker.closed

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_remind_fire_routes_to_laptop_speaker_when_enabled(reminder_brain):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Refill your bottle")
    speaker = _StubSpeaker()
    codes = []
    pairing = Pairing(announce=codes.append)
    settings = load_settings().model_copy(update={"voice_output": "laptop"})
    brain.app = create_app(
        settings,
        pairing,
        store=brain.store,
        pipeline=brain.pipeline,
        reminder_clock=lambda: brain.now,
        speaker=speaker,
    )
    brain.token = pairing.pair(codes[0])

    async def run():
        async with (
            brain.app.router.lifespan_context(brain.app),
            brain.socket("glasses") as headset,
        ):
            brain.now = 1
            headset.frame(1)
            assert (await headset.receive())["type"] == "detections"
            message = await headset.receive()
            assert message == {
                "type": "reminder",
                "reminder_id": reminder.id,
                "text": "Refill your bottle",
                "trigger": {"id": brain.item.id, "name": brain.item.name},
                "speak": False,
            }
            assert [text for text, _ in speaker.spoken] == ["Refill your bottle"]

    asyncio.run(run())


def test_teach_no_retraining_routes_teaching_result_to_laptop_speaker(tmp_path):
    async def run(store):
        speaker = _StubSpeaker()
        brain = EnrolmentSession(store)
        settings = load_settings().model_copy(update={"voice_output": "laptop"})
        codes = []
        pairing = Pairing(announce=codes.append)
        app = create_app(settings, pairing, store=store, pipeline=brain.pipeline, speaker=speaker)
        token = pairing.pair(codes[0])
        brain.app = app
        brain.token = token
        brain.auth = {"Authorization": f"Bearer {token}"}
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 12345)),
                base_url="https://testserver",
                headers=brain.auth,
            ) as client,
            brain.socket("glasses") as headset,
        ):
            started = await client.post("/api/enrolments", json={"name": "Blue bottle", "type": "item"})
            assert started.status_code == 202
            first_msg = await headset.receive()
            assert first_msg["type"] == "enrolment"
            assert "speak" not in first_msg

            cancelled = await client.post("/api/assistant/chat", json={"text": "cancel teaching"})
            assert cancelled.status_code == 200
            done_msg = await headset.receive()
            assert done_msg["type"] == "enrolment"
            assert done_msg["status"] == "failed"
            assert done_msg["speak"] is False
            assert "Teaching cancelled." in [text for text, _ in speaker.spoken]

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_voice_wake_phrase_laptop_speaker_confirm_followup_and_barge_in():
    async def run():
        pushed = []
        speaker = _StubSpeaker()

        async def handle(text, proposal):
            return Reply("Add views from here? Say yes or no.", confirm=True)

        link = _link(handle=handle)
        link.push = pushed.append
        link.on_barge_in = speaker.stop
        link.speak_reply = lambda reply: (
            speaker.speak(reply.reply, on_done=link.open_follow_up if reply.confirm else None) or True
        )
        speaker.set_on_state(lambda state: link.set_laptop_speaking(state == "speaking"))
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
                    "speak": False,
                }
            ]
            assert [text for text, _ in speaker.spoken] == ["Add views from here? Say yes or no."]
            assert link._speaking is True

            speaker.finish_last()
            assert link._speaking is False
            assert link._talk_at is not None

            # Barge-in stops laptop speaker immediately.
            stops_before = speaker.stops
            link.events.put({"kind": "listening", "generation": link.generation, "session": session})
            await link.poll()
            assert speaker.stops == stops_before + 1
        finally:
            await link.close()

    asyncio.run(run())
