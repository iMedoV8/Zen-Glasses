import asyncio
import json
from base64 import b64encode
from io import BytesIO
from threading import Event

import httpx
import numpy as np
import pytest
from PIL import Image
from test_recognition import Embedder, Socket

from zen_glasses.api import live
from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore
from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.pipeline import PerceptionPipeline

PATH = "/api/enrolments"
BODY = {"type": "item", "name": "My  Charger!"}


class Detector:
    def __init__(self, objects=None):
        self.words = []
        self.objects = objects

    def set_prompts(self, words):
        self.words = words

    def detect(self, _frame):
        objects = self.objects
        if objects is None:
            objects = [(kind, (16, 16, 112, 112)) for kind in self.words]
        return [{"box": box, "prompt": kind, "conf": 0.9} for kind, box in objects if kind in self.words]


def picture():
    output = BytesIO()
    rgb = np.random.default_rng(304).integers(0, 256, (128, 128, 3), dtype=np.uint8)
    Image.fromarray(rgb).save(output, "JPEG")
    return b64encode(output.getvalue()).decode()


class EnrolmentSession:
    def __init__(self, store, *, clock=lambda: 0, mode="real", missing=None, objects=None):
        settings = load_settings().model_copy(update={"detections": mode})
        codes = []
        pairing = Pairing(announce=codes.append)
        self.token = pairing.pair(codes[0])
        model = ObjectMatcher(Embedder("frozen", [1, 0]), 0.8, "pretrained", "cpu", "verified")
        detector = None if missing == "detector" else Detector(objects)
        pipeline = PerceptionPipeline(
            detector,
            {} if missing == "models" else {"untrained": model},
            everyday_kinds=() if objects is None else ("phone",),
        )
        self.app = create_app(settings, pairing, pipeline=pipeline, store=store, enrolment_clock=clock)
        self.pipeline = pipeline
        transport = httpx.ASGITransport(app=self.app, client=("127.0.0.1", 50000))
        self.client = httpx.AsyncClient(transport=transport, base_url="https://testserver")
        self.auth = {"Authorization": f"Bearer {self.token}"}

    def socket(self, role="glasses", app=None):
        return Socket(app or self.app, self.token, role)

    def show_view(self, view):
        angle = view * 0.4
        self.pipeline.models["untrained"].embedder.fingerprint = [np.cos(angle), np.sin(angle)]

    async def post(self, **fields):
        return await self.client.post(PATH, json={**BODY, **fields}, headers=self.auth)

    async def get(self, identifier):
        return await self.client.get(f"{PATH}/{identifier}", headers=self.auth)


def error(response, code, status):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["error"]["code"] == code


def test_teach_start_api_item_full_returns_validation_error(tmp_path):
    async def run(store):
        jpeg = BytesIO()
        Image.new("RGB", (256, 256)).save(jpeg, "JPEG")
        store.save_examples(
            "Bottle", "bottle", None, [(jpeg.getvalue(), {"verified": ("frozen", b"vector")})] * 50
        )
        session = EnrolmentSession(store)
        async with session.app.router.lifespan_context(session.app), session.client:
            response = await session.post(name="bottle", add_to_existing=True)
            error(response, "VALIDATION_ERROR", 422)
            assert response.json()["error"]["message"] == (
                "Bottle already has 50 views, the most it can keep. "
                "Forget it and teach it again to start fresh."
            )

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_api_checks_token_codes_names_and_track_inputs(tmp_path):
    async def run(store):
        session = EnrolmentSession(store)
        store.add_entity("Already", "person")
        async with session.app.router.lifespan_context(session.app), session.client as client:
            error(await client.post(PATH, json=BODY), "NOT_PAIRED", 401)
            error(await client.get(PATH + "/en_none"), "NOT_PAIRED", 401)
            for track in (True, "1", 0, -1, 2**63, 2**1000, 1.0):
                error(await session.post(track_id=track), "VALIDATION_ERROR", 422)
            error(await session.post(track_id=1), "VALIDATION_ERROR", 422)
            error(await session.post(type="person"), "MODEL_NOT_READY", 503)
            error(await session.post(name="...!!!"), "VALIDATION_ERROR", 422)
            error(await session.post(name="Already"), "NAME_TAKEN", 409)
            error(await session.post(name="Already", add_to_existing=True), "NAME_TAKEN", 409)
            error(await session.post(add_to_existing=True), "ENTITY_NOT_FOUND", 404)
            error(await session.get("en_none"), "ENTITY_NOT_FOUND", 404)
            accepted = await session.post()
            assert accepted.status_code == 202 and accepted.headers["cache-control"] == "no-store"
            state = accepted.json()
            assert set(state) == {"id", "status", "message", "collected", "wanted", "entity_id"}
            assert state["id"].startswith("en_")
            assert (await session.get(state["id"])).json() == state
            error(await session.post(), "VALIDATION_ERROR", 409)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("missing", ["database", "detector", "models", "fake"])
def test_teach_start_api_requires_real_recognition_and_memory(tmp_path, missing):
    async def run(store):
        session = EnrolmentSession(
            None if missing == "database" else store,
            mode="fake" if missing == "fake" else "real",
            missing=missing,
        )
        async with session.client:
            error(await session.post(), "MODEL_NOT_READY", 503)
            error(await session.get("en_none"), "MODEL_NOT_READY", 503)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


async def until(socket, type, *, status=None, limit=30):
    for _ in range(limit):
        message = await socket.receive()
        if message["type"] == type and (status is None or message["status"] == status):
            return message
    pytest.fail(f"Did not receive {type} {status}")


def test_teach_live_message_includes_picture_counts(tmp_path):
    now = [0]

    async def run(store):
        session = EnrolmentSession(store, clock=lambda: now[0])
        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket() as headset,
        ):
            response = await session.post()
            assert response.status_code == 202
            identifier = response.json()["id"]
            collecting = await until(headset, "enrolment", status="collecting")

            headset.frame(0, picture())
            frame_messages = [await headset.receive() for _ in range(2)]
            by_type = {message["type"]: message for message in frame_messages}
            assert by_type["detections"]["frame_id"] == 0
            progress = by_type["enrolment"]
            assert (progress["id"], progress["status"]) == (identifier, "collecting")
            assert (progress["collected"], progress["wanted"]) == (1, 10)

            now[0] = 30  # Items now wait 30 seconds without a new close-up (304 follow-up).
            assert (await session.get(identifier)).json()["status"] == "failed"
            failed = await until(headset, "enrolment", status="failed")

            assert (collecting["collected"], collecting["wanted"]) == (0, 10)
            assert (failed["collected"], failed["wanted"]) == (1, 10)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("kind", ["button", "cup"])
def test_teach_start_saves_and_recognizes_the_item_on_the_dot(tmp_path, monkeypatch, kind):
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    jpg = picture()
    name = f"my {kind}"
    switched = kind == "button"
    saved_kind = "phone" if switched else kind
    switch_message = "I can't see a button, so I'm learning the phone on the dot as my button."
    objects = [("phone", (16, 16, 112, 112))]
    if not switched:
        objects.append(("cup", (16, 16, 112, 112)))

    async def run(store):
        session = EnrolmentSession(store, clock=lambda: now[0], objects=objects)
        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket() as headset,
        ):
            response = await session.post(name=f"  {name}  ")
            assert response.status_code == 202
            identifier = response.json()["id"]
            await until(headset, "enrolment", status="collecting")
            messages = []

            async def receive_picture(frame):
                now[0] += 0.26
                headset.frame(frame, jpg)
                while True:
                    message = await headset.receive()
                    if message["type"] == "detections":
                        assert message["frame_id"] == frame
                        return message
                    if message["type"] == "enrolment" and message["status"] == "collecting":
                        # Each picture now repeats the status (408): keep only changes of wording.
                        text = message["message"]
                        if text != "Keep the item in view and turn it slowly." and messages[-1:] != [text]:
                            messages.append(text)

            first_example = 2 if switched else 0
            for frame in range(first_example + 10):
                session.show_view(max(0, frame - first_example))
                await receive_picture(frame)
                if frame == first_example:
                    status = (await session.get(identifier)).json()
                    assert status["collected"] == 1
                    if switched:
                        assert status["message"] == switch_message
                        assert session.pipeline.detector.words == ["phone"]

            learned = await until(headset, "enrolment", status="learned")
            assert learned["id"] == identifier
            assert messages == (["Put it back on the dot.", switch_message] if switched else [])
            entity = store.get_entity_by_name(name)
            assert (entity.name, entity.kind) == (name, saved_kind)
            assert len(store.example_rows(entity.id)) == 10
            for frame in range(first_example + 10, first_example + 13):
                live_picture = await receive_picture(frame)
            assert any(item["label"] == name for item in live_picture["items"])

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("timeout_on_frame", [False, True])
def test_teach_start_times_out_when_other_kind_stays_off_the_dot(tmp_path, monkeypatch, timeout_on_frame):
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    jpg = picture()

    async def run(store):
        session = EnrolmentSession(store, clock=lambda: now[0], objects=[("phone", (0, 0, 60, 60))])
        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket() as headset,
        ):
            response = await session.post(name="my button")
            assert response.status_code == 202
            identifier = response.json()["id"]
            await until(headset, "enrolment", status="collecting")
            for frame in range(5):
                now[0] = 0.5 * frame
                headset.frame(frame, jpg)
                assert (await until(headset, "detections"))["frame_id"] == frame
            assert session.pipeline.detector.words == ["button", "phone"]

            now[0] = 30
            if timeout_on_frame:
                headset.frame(5, jpg)
            else:
                assert (await session.get(identifier)).json()["status"] == "failed"
            failed = await until(headset, "enrolment", status="failed")
            assert failed["id"] == identifier
            assert failed["message"] == "I didn't get a new picture for 30 seconds. Try again."
            assert store.get_entity_by_name("my button") is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_start_timeout_reaches_both_sockets_without_a_picture(tmp_path):
    now = [0]

    async def run(store):
        session = EnrolmentSession(store, clock=lambda: now[0])
        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket("audience") as audience,
            session.socket() as headset,
        ):
            request = await session.post()
            assert request.status_code == 202
            identifier = request.json()["id"]
            for socket in (headset, audience):
                assert (await until(socket, "enrolment", status="collecting"))["id"] == identifier
            now[0] = 30
            assert (await session.get(identifier)).json()["status"] == "failed"
            for socket in (headset, audience):
                assert (await until(socket, "enrolment", status="failed"))["id"] == identifier

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_reliable_demo_twice_enrolment_saves_off_live_path_and_preserves_status_for_slow_audience(
    tmp_path, monkeypatch
):
    saving, release_save = Event(), Event()
    now = [0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    jpg = picture()

    async def run(store):
        session = EnrolmentSession(store)
        audience_blocked, release_audience = asyncio.Event(), asyncio.Event()
        active_sends = set()

        async def checked(scope, receive, send):
            async def guarded(message):
                if message["type"] == "websocket.send":
                    assert scope["path"] not in active_sends
                    active_sends.add(scope["path"])
                    try:
                        value = json.loads(message["text"])
                        if (
                            scope["path"] == "/ws/audience"
                            and value["type"] == "detections"
                            and not audience_blocked.is_set()
                        ):
                            audience_blocked.set()
                            await asyncio.wait_for(release_audience.wait(), 5)
                        await send(message)
                    finally:
                        active_sends.remove(scope["path"])
                else:
                    await send(message)

            await session.app(scope, receive, guarded)

        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket("audience", checked) as audience,
            session.socket(app=checked) as headset,
        ):
            first = (await session.post()).json()
            await until(headset, "enrolment", status="collecting")
            await until(audience, "enrolment", status="collecting")
            try:
                for frame in range(10):
                    session.show_view(frame)
                    now[0] += 0.26
                    headset.frame(frame, jpg)
                    assert (await until(headset, "detections"))["frame_id"] == frame
                assert await asyncio.to_thread(saving.wait, 3)
                await asyncio.wait_for(audience_blocked.wait(), 3)
                assert (await session.get(first["id"])).json()["status"] == "saving"
                for frame in range(10, 13):
                    now[0] += 0.26
                    headset.frame(frame, jpg)
                    assert (await until(headset, "detections"))["frame_id"] == frame
                release_save.set()
                learned = await until(headset, "enrolment", status="learned")
                assert learned["id"] == first["id"]
                for frame in range(13, 16):
                    now[0] += 0.26
                    headset.frame(frame, jpg)
                    last = await until(headset, "detections")
                assert last["items"][0]["label"] == BODY["name"]
            finally:
                release_save.set()
                release_audience.set()
            assert await until(audience, "enrolment", status="learned") == learned
            assert (await session.get(first["id"])).json()["entity_id"]
            assert session.pipeline.detector.words == ["charger"]

    with MemoryStore(tmp_path) as store:
        original = store._closeups.write

        def write(*args):
            saving.set()
            assert release_save.wait(5)
            return original(*args)

        monkeypatch.setattr(store._closeups, "write", write)
        asyncio.run(run(store))


def test_privacy_stays_on_laptop_enrolment_errors_do_not_log_or_serve_private_data(tmp_path, caplog):
    jpg = picture()

    async def run(store):
        session = EnrolmentSession(store)

        def fail(*_):
            raise RuntimeError("private fingerprint and picture")

        session.pipeline.models["untrained"].embedder.embed = fail
        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket() as headset,
        ):
            status = (await session.post()).json()
            await until(headset, "enrolment", status="collecting")
            headset.frame(1, jpg)
            failed = await until(headset, "enrolment", status="failed")
            assert failed["id"] == status["id"] and "private" not in failed["message"]
            response = await session.client.get("/api/examples/1/a.jpg", headers=session.auth)
            assert response.status_code == 404 and response.headers["cache-control"] == "no-store"
            assert not list(tmp_path.glob("examples/*/*.jpg"))

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))
    assert (
        jpg not in caplog.text
        and "private fingerprint" not in caplog.text
        and BODY["name"] not in caplog.text
    )


def test_reliable_demo_twice_shutdown_waits_for_cancelled_enrolment_save(tmp_path, monkeypatch):
    writing, release = Event(), Event()
    now = [0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    jpg = picture()

    async def run(store):
        session = EnrolmentSession(store)
        lifespan = session.app.router.lifespan_context(session.app)
        await lifespan.__aenter__()
        shutdown_started = asyncio.Event()

        async def shutdown():
            shutdown_started.set()
            await lifespan.__aexit__(None, None, None)

        finish = None
        try:
            async with session.client, session.socket() as headset:
                assert (await session.post()).status_code == 202
                for frame in range(10):
                    session.show_view(frame)
                    now[0] += 0.26
                    headset.frame(frame, jpg)
                    await until(headset, "detections")
                assert await asyncio.to_thread(writing.wait, 3)
            finish = asyncio.create_task(shutdown())
            await asyncio.wait_for(shutdown_started.wait(), 3)
            assert not finish.done() and store.is_open
        finally:
            release.set()
            if finish is None:
                await lifespan.__aexit__(None, None, None)
            else:
                # Ten pictures are flushed to disk here. A slow disk can need over 3 seconds.
                await asyncio.wait_for(finish, 30)
        assert not store.is_open

    with MemoryStore(tmp_path) as store:
        original = store._closeups.write

        def held(*args):
            writing.set()
            assert release.wait(5)
            return original(*args)

        monkeypatch.setattr(store._closeups, "write", held)
        asyncio.run(run(store))
    with MemoryStore(tmp_path) as restarted:
        assert restarted.get_entity_by_name(BODY["name"]) is None
        assert not list(tmp_path.glob("examples/*/*.jpg"))


def test_teach_start_idle_timer_publishes_failure_without_a_GET(tmp_path, monkeypatch):
    async def run(store):
        loop = asyncio.get_running_loop()
        schedule = loop.call_later
        scheduled = []
        now = [0]

        def watch(delay, callback, *args, **kwargs):
            handle = schedule(delay, callback, *args, **kwargs)
            if getattr(callback, "__name__", "") == "_check_timeout":
                scheduled.append((handle, callback))
            return handle

        monkeypatch.setattr(loop, "call_later", watch)
        session = EnrolmentSession(store, clock=lambda: now[0])
        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket() as headset,
        ):
            response = await session.post()
            assert response.status_code == 202
            await until(headset, "enrolment", status="collecting")
            handle, timeout = scheduled[0]
            assert handle.when() - loop.time() == pytest.approx(30, abs=1)
            now[0] = 30
            handle.cancel()
            loop.call_soon(timeout)
            assert (await until(headset, "enrolment", status="failed"))["id"] == response.json()["id"]

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("ready", [False, True])
def test_teach_start_person_validation_and_shared_slot(tmp_path, ready):
    from types import SimpleNamespace

    from zen_glasses.perception.faces import Face

    async def run(store):
        session = EnrolmentSession(store if ready else None)
        if ready:
            session.pipeline.enable_faces(
                SimpleNamespace(
                    model_key="synthetic", find=lambda _: (Face((16, 16, 112, 112), ((32, 32),) * 5, 0.9),)
                ),
                0.363,
            )
            store.add_entity("Made-up item", "item", kind="bottle")
            store.add_entity("Made-up person", "person")
        async with session.app.router.lifespan_context(session.app), session.client as client:
            error(await client.post(PATH, json={"name": "Private", "type": "person"}), "NOT_PAIRED", 401)
            for kind in ("private kind", None):
                reply = await session.post(type="person", kind=kind)
                error(reply, "VALIDATION_ERROR", 422)
                assert "private kind" not in reply.text
            if not ready:
                error(await session.post(type="person"), "MODEL_NOT_READY", 503)
                return
            for add in (False, True):
                error(
                    await session.post(type="person", name="MADE-UP ITEM", add_to_existing=add),
                    "NAME_TAKEN",
                    409,
                )
                error(await session.post(name="MADE-UP PERSON", add_to_existing=add), "NAME_TAKEN", 409)
            error(await session.post(type="person", name="MADE-UP PERSON"), "NAME_TAKEN", 409)
            reply = await session.post(type="person", name="No such person", add_to_existing=True)
            error(reply, "ENTITY_NOT_FOUND", 404)
            assert reply.json()["error"]["message"] == "No person has that name."
            response = await session.post(type="person", name="!!!")
            assert response.status_code == 202 and response.headers["cache-control"] == "no-store"
            state = response.json()
            assert state["message"] == "Keep the face in view."
            assert (await session.get(state["id"])).json() == state
            error(await session.post(), "VALIDATION_ERROR", 409)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_no_retraining_live_hint_changes_only(tmp_path, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])

    async def run(store):
        session = EnrolmentSession(store, clock=lambda: now[0])
        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket() as headset,
        ):
            status = (await session.post()).json()
            await until(headset, "enrolment", status="collecting")
            jpg = picture()
            updates = []
            for frame, objects in enumerate(
                [[("charger", (34, 34, 94, 94))]] * 2 + [[("charger", (16, 16, 112, 112))]] * 3
            ):
                session.pipeline.detector.objects = objects
                now[0] += 0.26
                headset.frame(frame, jpg)
                while (message := await headset.receive())["type"] != "detections":
                    if message["type"] == "enrolment":
                        assert message["id"] == status["id"]
                        updates.append((message.get("hint"), message["message"], message["collected"]))
                assert message["frame_id"] == frame
            # One message per frame at most: a kept picture carries its new count and the cleared hint.
            assert updates == [
                ("too_small", "Hold it closer.", 0),
                (None, "Keep the item in view and turn it slowly.", 1),
                ("same_view", "Turn it a little.", 1),
            ]
            assert (await session.get(status["id"])).json()["collected"] == 1

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_no_retraining_delete_cancels_only_the_requested_enrolment(tmp_path):
    async def run(store):
        session = EnrolmentSession(store)
        async with session.app.router.lifespan_context(session.app), session.client as client:
            identifier = (await session.post()).json()["id"]
            target = f"{PATH}/{identifier}"
            error(await client.delete(target), "NOT_PAIRED", 401)
            error(await client.delete(PATH + "/missing", headers=session.auth), "ENTITY_NOT_FOUND", 404)
            cancelled = await client.delete(target, headers=session.auth)
            assert cancelled.status_code == 200
            assert cancelled.headers["cache-control"] == "no-store"
            assert cancelled.json()["status"] == "failed"
            assert cancelled.json()["message"] == "Teaching cancelled."
            assert (await session.get(identifier)).json() == cancelled.json()
            assert store.get_entity_by_name(BODY["name"]) is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_no_retraining_reconnect_replays_active_and_expired_status(tmp_path):
    now = [0.0]

    async def run(store):
        brain = EnrolmentSession(store, clock=lambda: now[0])
        async with brain.app.router.lifespan_context(brain.app), brain.client:
            async with brain.socket() as headset:
                identifier = (await brain.post()).json()["id"]
                first = await until(headset, "enrolment", status="collecting")
            now[0] = 5
            assert (await brain.get(identifier)).json()["status"] == "collecting"
            async with brain.socket() as headset:
                active = await until(headset, "enrolment", status="collecting")
                assert active["id"] == identifier and active["version"] >= first["version"]
            now[0] = 15
            async with brain.socket() as headset:
                final = await until(headset, "enrolment", status="failed")
                assert final["id"] == identifier and final["version"] > active["version"]
                assert final["message"] == "The headset disconnected. Try again."
            now[0] = 46
            async with brain.socket() as headset:
                assert (await headset.receive())["type"] == "heartbeat"

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_speed_4_fps_heartbeat_and_busy_reply_while_frame_is_held(tmp_path, monkeypatch):
    started, release = Event(), Event()

    async def run(store):
        brain = EnrolmentSession(store)
        original = brain.pipeline.detector.detect

        def held(frame):
            started.set()
            assert release.wait(5)
            return original(frame)

        monkeypatch.setattr(brain.pipeline.detector, "detect", held)
        async with brain.app.router.lifespan_context(brain.app), brain.socket() as headset, brain.client:
            await brain.post()
            await until(headset, "enrolment", status="collecting")
            try:
                headset.frame(21, picture())
                assert await asyncio.to_thread(started.wait, 2)
                headset.frame(22, picture())
                busy = await until(headset, "error")
                assert busy == {
                    "type": "error",
                    "code": "BUSY",
                    "frame_id": 22,
                    "retry_ms": 250,
                    "message": "The brain is busy. Send the next picture.",
                }
                heartbeat = await until(headset, "heartbeat")
                assert type(heartbeat["t"]) is int and heartbeat["t"] > 0
                assert not release.is_set()
            finally:
                release.set()
            assert (await until(headset, "detections"))["frame_id"] == 21

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_speed_4_fps_stalled_writer_closes_the_socket(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "WRITE_TIMEOUT", 0.05, raising=False)

    async def run(store):
        brain = EnrolmentSession(store, mode="fake")
        writing = asyncio.Event()

        async def hold_send(scope, receive, send):
            async def deliver(message):
                if message["type"] == "websocket.send":
                    writing.set()
                    await asyncio.Future()
                await send(message)

            await brain.app(scope, receive, deliver)

        async with brain.app.router.lifespan_context(brain.app), brain.socket(app=hold_send) as headset:
            headset.frame(10, picture())
            await asyncio.wait_for(writing.wait(), 1)
            closed = await asyncio.wait_for(headset.outgoing.get(), 0.5)
            assert closed["type"] == "websocket.close" and closed["code"] == 1011

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_teach_no_retraining_reconnect_discards_old_example_and_requires_identity(tmp_path, monkeypatch):
    started, release = Event(), Event()
    now = [0.0]

    async def run(store):
        worker = live._FrameWorker(None)

        def use_worker(pipeline):
            worker.pipeline = pipeline
            return worker

        monkeypatch.setattr(live, "_FrameWorker", use_worker)
        brain = EnrolmentSession(store, clock=lambda: now[0])
        model = brain.pipeline.models["untrained"]
        original = model.embedder.embed

        def held(crops):
            started.set()
            assert release.wait(5)
            return original(crops)

        async with brain.app.router.lifespan_context(brain.app), brain.client:
            try:
                async with brain.socket() as first:
                    identifier = (await brain.post()).json()["id"]
                    await until(first, "enrolment")
                    first.frame(1, picture())
                    await until(first, "detections")
                    assert (await brain.get(identifier)).json()["collected"] == 1
                    monkeypatch.setattr(model.embedder, "embed", held)
                    now[0] = 2
                    brain.show_view(1)
                    first.frame(2, picture())
                    assert await asyncio.to_thread(started.wait, 2)
                now[0] = 4
                async with brain.socket() as second:
                    status = await until(second, "enrolment", status="collecting")
                    assert status["id"] == identifier and status["collected"] == 1
                    release.set()
                    await asyncio.wait_for(worker.job, 2)
                    capture = brain.pipeline._capture
                    assert "kept=1" in capture.counts()
                    assert capture.seconds_left() == pytest.approx(28)
                    for frame_id in (3, 4):
                        second.frame(frame_id, picture())
                        await until(second, "detections")
                        assert (await brain.get(identifier)).json()["collected"] == frame_id - 2
            finally:
                release.set()

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))
