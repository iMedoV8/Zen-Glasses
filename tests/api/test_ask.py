import asyncio
from base64 import b64decode, b64encode
from contextlib import asynccontextmanager
from io import BytesIO
from threading import Event

import httpx
import pytest
from PIL import Image
from test_assistant_cloud import _chat, _switch
from test_live_forget import _save_sighting
from test_recognition import Socket

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.assistant import cloud, service
from zen_glasses.assistant.cloud import CloudClients, CloudUnavailable, FakeCloud, NoCloud
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore

QUESTION = "What is this?"
ANSWER = "It looks like a red square."
CLOUD_UNAVAILABLE = "I can't reach the cloud right now."


@asynccontextmanager
async def _brain(tmp_path, vision, *, enabled=True, commands=None):
    codes = []
    pairing = Pairing(announce=codes.append)
    settings = load_settings().model_copy(
        update={"cloud_enabled": enabled, "detections": "real", "voice_stack": "clips"}
    )
    with MemoryStore(tmp_path) as store:
        app = create_app(
            settings, pairing, store=store, clouds=CloudClients(NoCloud(), commands or NoCloud(), vision)
        )
        token = pairing.pair(codes[0])
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12345))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=transport,
                base_url="https://testserver",
                headers={"Authorization": f"Bearer {token}"},
            ) as client,
            Socket(app, token, "glasses") as headset,
        ):
            yield client, headset, app, token, store


async def _picture(headset, frame_id=1, size=(1600, 800), color="red"):
    buffer = BytesIO()
    exif = Image.Exif()
    exif[270] = "hidden description"
    Image.new("RGB", size, color).save(
        buffer, "JPEG", exif=exif, icc_profile=b"hidden profile", comment=b"hidden comment"
    )
    headset.frame(frame_id, b64encode(buffer.getvalue()).decode("ascii"))
    # The ask can see the camera even without the local object model loaded.
    async with asyncio.timeout(3):
        while (result := await headset.receive()).get("frame_id") != frame_id:
            pass
    assert result["code"] == "MODEL_NOT_READY"


def test_ask_one_picture(tmp_path):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        async with _brain(tmp_path, fake) as (client, headset, app, token, _):
            async with Socket(app, token, "audience") as audience:
                await _picture(headset, size=(70, 90), color="blue")
                await _picture(headset, frame_id=2)
                reply = await _chat(client, QUESTION)
                assert (reply["reply"], reply["source"], reply["trained_by"], reply["speak"]) == (
                    ANSWER,
                    "cloud_vision",
                    "pretrained",
                    True,
                )
                (call,) = fake.calls
                method, question, jpeg, timeout = call
                assert (method, question, timeout) == ("describe_picture", QUESTION, 8.0)
                with Image.open(BytesIO(jpeg)) as sent:
                    assert sent.format == "JPEG"
                    assert sent.size == (1024, 512)
                    assert not sent.getexif()
                    assert not {"exif", "icc_profile", "comment"} & sent.info.keys()
                    assert sent.getpixel((40, 40))[0] > 240
                audience_sending = await audience.receive()
                assert audience_sending["type"] == "cloud" and audience_sending["state"] == "sending"
                assert b64decode(audience_sending["jpeg_b64"]) == jpeg
                assert await audience.receive() == {"type": "cloud", "state": "idle"}
                assert (await audience.receive())["source"] == "cloud_vision"
                assert await headset.receive() == {"type": "cloud", "state": "sending"}
                assert await headset.receive() == {"type": "cloud", "state": "idle"}
                assert "jpeg_b64" not in reply

    asyncio.run(run())


def test_ask_one_picture_nothing_stored(tmp_path):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        async with _brain(tmp_path, fake) as (client, headset, _, _, store):
            await _picture(headset)
            rows_before = list(store._db.iterdump())
            files_before = {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()}
            reply = await _chat(client, QUESTION)
            assert list(store._db.iterdump()) == rows_before
            assert {path: path.read_bytes() for path in tmp_path.rglob("*") if path.is_file()} == files_before
            assert reply["reply"] == ANSWER

    asyncio.run(run())


@pytest.mark.parametrize("has_frame", [True, False])
def test_ask_cloud_switch_off(tmp_path, has_frame):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        async with _brain(tmp_path, fake) as (client, headset, _, _, _):
            if has_frame:
                await _picture(headset)
            await _switch(client, False)
            assert (await _chat(client, QUESTION))["reply"] == CLOUD_UNAVAILABLE
            assert not fake.calls
            await _switch(client, True)
            if not has_frame:
                await _picture(headset)
            assert (await _chat(client, QUESTION))["reply"] == ANSWER

    asyncio.run(run())


def test_ask_cloud_switch_off_during_picture_preparation(tmp_path, monkeypatch):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        prepare = service.prepare_picture
        started, release = Event(), Event()

        def prepare_after_switch(jpeg):
            started.set()
            assert release.wait(3)
            return prepare(jpeg)

        monkeypatch.setattr(service, "prepare_picture", prepare_after_switch)
        async with _brain(tmp_path, fake) as (client, headset, app, token, _):
            async with Socket(app, token, "audience") as audience:
                await _picture(headset)
                ask = asyncio.create_task(_chat(client, QUESTION))
                try:
                    assert await asyncio.to_thread(started.wait, 2)
                    await _switch(client, False)
                finally:
                    release.set()
                    reply = await ask
                assert reply["reply"] == CLOUD_UNAVAILABLE
                assert not fake.calls
                assert await audience.receive() == {"type": "cloud", "state": "unavailable"}

    asyncio.run(run())


def test_ask_one_picture_prepare_error_does_not_start_cooldown(tmp_path, monkeypatch):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        prepare = service.prepare_picture

        def broken_picture(_):
            raise OSError("synthetic decode failure")

        async with _brain(tmp_path, fake) as (client, headset, app, _, _):
            app.state.assistant.clock = lambda: 10.0
            await _picture(headset)
            monkeypatch.setattr(service, "prepare_picture", broken_picture)
            assert (await _chat(client, QUESTION))["reply"] == "I can't see anything yet."
            assert not fake.calls
            monkeypatch.setattr(service, "prepare_picture", prepare)
            assert (await _chat(client, QUESTION))["reply"] == ANSWER
            assert len(fake.calls) == 1

    asyncio.run(run())


def test_ask_question_rate_limit(tmp_path):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        async with _brain(tmp_path, fake) as (client, headset, app, _, _):
            when = [10.0]
            app.state.assistant.clock = lambda: when[0]
            await _picture(headset)
            assert (await _chat(client, QUESTION))["reply"] == ANSWER
            when[0] = 12.99
            assert (await _chat(client, "Read this"))["reply"] == "One moment, I'm still looking."
            assert len(fake.calls) == 1
            when[0] = 13.0
            assert (await _chat(client, QUESTION))["reply"] == ANSWER
            assert len(fake.calls) == 2

    asyncio.run(run())


@pytest.mark.parametrize("elapsed", [0.0, 4.0])
def test_ask_question_rate_limit_while_first_is_sending(tmp_path, monkeypatch, elapsed):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        describe = fake.describe_picture
        started, release = Event(), Event()

        def wait_for_release(*args):
            started.set()
            assert release.wait(3)
            return describe(*args)

        monkeypatch.setattr(fake, "describe_picture", wait_for_release)
        async with _brain(tmp_path, fake) as (client, headset, app, _, _):
            when = [10.0]
            app.state.assistant.clock = lambda: when[0]
            await _picture(headset)
            first = asyncio.create_task(_chat(client, QUESTION))
            try:
                assert await asyncio.to_thread(started.wait, 2)
                when[0] += elapsed
                second = await asyncio.wait_for(_chat(client, "Read this"), 0.5)
                assert second["reply"] == "One moment, I'm still looking."
            finally:
                release.set()
                assert (await first)["reply"] == ANSWER
            assert len(fake.calls) == 1

    asyncio.run(run())


def test_ask_question_rate_limit_while_first_is_preparing(tmp_path, monkeypatch):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        prepare = service.prepare_picture
        started, release = Event(), Event()

        def prepare_when_released(jpeg):
            started.set()
            assert release.wait(3)
            return prepare(jpeg)

        monkeypatch.setattr(service, "prepare_picture", prepare_when_released)
        async with _brain(tmp_path, fake) as (client, headset, app, _, _):
            when = [10.0]
            app.state.assistant.clock = lambda: when[0]
            await _picture(headset)
            first = asyncio.create_task(_chat(client, QUESTION))
            try:
                assert await asyncio.to_thread(started.wait, 2)
                when[0] += 4.0
                second = await asyncio.wait_for(_chat(client, "Read this"), 0.5)
                assert second["reply"] == "One moment, I'm still looking."
                assert not fake.calls
            finally:
                release.set()
                assert (await first)["reply"] == ANSWER
            assert len(fake.calls) == 1

    asyncio.run(run())


def test_ask_question_rate_limit_clears_waiting_confirmation(tmp_path):
    from io import BytesIO

    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (256, 256), (10, 20, 30)).save(buf, format="JPEG")

    class StubTeaching:
        def __init__(self):
            self.starts = 0

        def cancellable_item_id(self, *, collecting_only=False):
            return None

        def check_start_allowed(self, type):
            pass

        async def start(self, name, type, **options):
            self.starts += 1
            raise AssertionError("Cleared confirmation must not start teaching")

    async def run():
        fake = FakeCloud(answer=ANSWER)
        teaching = StubTeaching()
        async with _brain(tmp_path, fake) as (client, headset, app, _, store):
            app.state.assistant.clock = lambda: 10.0
            app.state.assistant.teaching = teaching
            store.save_examples("Bottle", "bottle", None, [(buf.getvalue(), {"m": (1, b"\x00" * 16)})])
            await _picture(headset)
            assert (await _chat(client, QUESTION))["reply"] == ANSWER
            assert (await _chat(client, "This is my Bottle"))["confirm"]
            assert (await _chat(client, QUESTION))["reply"] == "One moment, I'm still looking."
            await _chat(client, "yes")
            assert teaching.starts == 0
            assert len(fake.calls) == 1

    asyncio.run(run())


@pytest.mark.parametrize("local_voice", [False, True], ids=["cloud", "streamed"])
def test_ask_question_non_ask_model_proposal_falls_back_to_rules(tmp_path, local_voice):
    async def run():
        vision = FakeCloud(answer=ANSWER)
        invented = {"tool": "ask_about_view", "question": QUESTION}
        commands = FakeCloud(command=invented)
        async with _brain(tmp_path, vision, commands=commands) as (client, headset, app, _, store):
            bottle = store.add_entity("Bottle", "item")
            _save_sighting(store, bottle)
            await _picture(headset)
            phrase = "where is my bottle"
            if local_voice:
                reply = await app.state.assistant.handle_voice_command(phrase, invented)
                actual = (reply.command, reply.path, reply.reply)
                assert not commands.calls
            else:
                reply = await _chat(client, phrase)
                actual = (reply["command"], reply["path"], reply["reply"])
                assert commands.calls[0][0] == "pick_command"
            assert actual == ("where_last_seen", "rules", store.last_seen(bottle.id).answer)
            assert not vision.calls

    asyncio.run(run())


def test_ask_question_fallback(tmp_path):
    async def run():
        first = FakeCloud(error=CloudUnavailable())
        second = FakeCloud(answer=ANSWER)
        async with _brain(tmp_path, cloud.FallbackCloud(first, second)) as (client, headset, _, _, _):
            await _picture(headset)
            assert (await _chat(client, QUESTION))["reply"] == ANSWER
            (first_call,), (second_call,) = first.calls, second.calls
            assert first_call[:3] == second_call[:3]
            assert first_call[3] == pytest.approx(4.8)
            assert 0.5 <= second_call[3] <= 8.0

    asyncio.run(run())


def test_ask_question_both_fail(tmp_path):
    async def run():
        first = FakeCloud(error=CloudUnavailable())
        second = FakeCloud(error=CloudUnavailable())
        async with _brain(tmp_path, cloud.FallbackCloud(first, second)) as (client, headset, _, _, _):
            await _picture(headset)
            assert (await _chat(client, QUESTION))["reply"] == CLOUD_UNAVAILABLE
            assert len(first.calls) == len(second.calls) == 1
            assert await headset.receive() == {"type": "cloud", "state": "sending"}
            assert await headset.receive() == {"type": "cloud", "state": "unavailable"}

    asyncio.run(run())


def test_ask_question_no_frame(tmp_path):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        async with _brain(tmp_path, fake) as (client, _, _, _, _):
            assert (await _chat(client, QUESTION))["reply"] == "I can't see anything yet."
            assert not fake.calls

    asyncio.run(run())


def test_ask_question_streamed_voice_sends_only_the_explicit_ask(tmp_path):
    async def run():
        fake = FakeCloud(answer=ANSWER)
        async with _brain(tmp_path, fake) as (_, headset, app, _, _):
            await _picture(headset)
            assistant = app.state.assistant
            invented = {"tool": "ask_about_view", "question": QUESTION}
            await assistant.handle_voice_command("Tell me a joke", invented)
            assert not fake.calls
            voice = app.state.voice_link
            voice._ready = True  # Stand in for a ready laptop speech worker.
            await voice._reply(
                {
                    "generation": voice.generation,
                    "session": voice.session,
                    "text": QUESTION,
                    "proposal": invented,
                    "expires_at": voice.clock() + 2,
                },
                voice._activity,
            )
            async with asyncio.timeout(3):
                while (reply := await headset.receive())["type"] != "assistant":
                    pass
            assert reply == {
                "type": "assistant",
                "reply": ANSWER,
                "heard": QUESTION,
                "speak": True,
                "source": "cloud_vision",
                "trained_by": "pretrained",
            }
            assert [call[0] for call in fake.calls] == ["describe_picture"]

    asyncio.run(run())


def test_ask_cloud_switch_timeout(tmp_path, monkeypatch):
    async def run():
        fake = FakeCloud(answer=ANSWER, delay=0.10)
        async with _brain(tmp_path, fake) as (client, headset, _, _, _):
            await _picture(headset)
            assert (await _chat(client, QUESTION))["reply"] == CLOUD_UNAVAILABLE
            assert fake.calls[0][-1] == 0.01
            assert await headset.receive() == {"type": "cloud", "state": "sending"}
            assert await headset.receive() == {"type": "cloud", "state": "unavailable"}

    monkeypatch.setattr(service, "ASK_TIMEOUT", 0.01, raising=False)
    asyncio.run(run())
