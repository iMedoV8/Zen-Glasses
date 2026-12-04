import asyncio
import json
from base64 import b64encode
from threading import Event, get_ident

import httpx
import numpy as np
import pytest
from test_pictures import jpeg_bytes

from zen_glasses.api import live
from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings
from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.pipeline import PerceptionPipeline

JPEG = b64encode(jpeg_bytes()).decode()


class Embedder:
    dim = 2

    def __init__(self, name, fingerprint):
        self.name = name
        self.fingerprint = fingerprint

    def embed(self, crops):
        return np.tile(self.fingerprint, (len(crops), 1))


class Detector:
    def __init__(self, kind="bottle"):
        self.kind = kind

    def set_prompts(self, prompts):
        assert prompts == [self.kind]

    def detect(self, frame):
        return [{"box": (0, 0, 8, 8), "prompt": self.kind, "conf": 0.9}]


@pytest.fixture
def pipeline():
    models = {
        "trained": ObjectMatcher(Embedder("zen-ft", [1, 0]), 0.8, "us", "cpu"),
        "untrained": ObjectMatcher(Embedder("dinov3-frozen", [0, 1]), 0.9, "pretrained", "cpu"),
    }
    pipeline = PerceptionPipeline(Detector(), models)
    pipeline.add_item(1, "My bottle", "bottle", [np.zeros((8, 8, 3), dtype=np.uint8)])
    return pipeline


class Socket:
    """Drive the ASGI app in memory and bound every receive."""

    def __init__(self, app, token, role):
        self.app = app
        self.scope = {
            "type": "websocket",
            "scheme": "wss",
            "path": f"/ws/{role}",
            "query_string": f"token={token}".encode(),
            "client": ("127.0.0.1", 12345),
            "headers": [(b"host", b"testserver"), (b"origin", b"https://testserver")],
        }
        self.incoming = asyncio.Queue()
        self.outgoing = asyncio.Queue()

    async def __aenter__(self):
        self.incoming.put_nowait({"type": "websocket.connect"})
        self.task = asyncio.create_task(self.app(self.scope, self.incoming.get, self.outgoing.put))
        message = await asyncio.wait_for(self.outgoing.get(), 3)
        assert message["type"] == "websocket.accept"
        return self

    async def __aexit__(self, *exc):
        await self.disconnect()

    async def disconnect(self):
        self.incoming.put_nowait({"type": "websocket.disconnect", "code": 1000})
        await asyncio.wait_for(self.task, 3)

    def frame(self, frame_id, jpeg=JPEG):
        frame = {"type": "frame", "frame_id": frame_id, "ts": 0, "jpeg_b64": jpeg}
        self.incoming.put_nowait({"type": "websocket.receive", "text": json.dumps(frame)})

    async def receive(self):
        message = await asyncio.wait_for(self.outgoing.get(), 3)
        assert message["type"] == "websocket.send"
        return json.loads(message["text"])


class Session:
    def __init__(self, pipeline):
        codes = []
        pairing = Pairing(announce=codes.append)
        self.app = create_app(load_settings(), pairing, pipeline=pipeline)
        self.token = pairing.pair(codes[0])
        transport = httpx.ASGITransport(app=self.app, client=("127.0.0.1", 12345))
        self.client = httpx.AsyncClient(transport=transport, base_url="https://testserver")
        self.auth = {"Authorization": f"Bearer {self.token}"}

    def socket(self, role="glasses"):
        return Socket(self.app, self.token, role)


def test_mine_find_objects_live_everyday_has_no_sighting_or_reminder(tmp_path, monkeypatch, pipeline):
    from zen_glasses.memory.store import MemoryStore

    everyday = PerceptionPipeline(Detector("cup"), pipeline.models, everyday_kinds=("cup",))
    worker = live._FrameWorker(everyday)
    monkeypatch.setattr(live, "_FrameWorker", lambda _: worker)
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])

    async def run():
        with MemoryStore(tmp_path) as store:
            cup = store.add_entity("My cup", "item", kind="cup")
            reminder = store.create_reminder(cup.id, "Bring the cup")
            codes = []
            pairing = Pairing(announce=codes.append)
            settings = load_settings().model_copy(update={"detections": "real"})
            app = create_app(settings, pairing, pipeline=everyday, store=store, reminder_clock=lambda: 0)
            token = pairing.pair(codes[0])
            async with app.router.lifespan_context(app), Socket(app, token, "glasses") as headset:
                for frame_id in range(3):
                    now[0] = float(frame_id)
                    headset.frame(frame_id)
                    message = await headset.receive()
                    assert (message["type"], message["frame_id"]) == ("detections", frame_id)
                    (item,) = message["items"]
                    assert (item["state"], item["kind"], item["confidence"]) == ("everyday", "cup", 0.9)
                    assert item["entity_id"] is None and item["label"] is None
                    await asyncio.wait_for(worker.job, 3)
                assert headset.outgoing.empty()
                reminders = app.state.reminders
                await asyncio.wait_for(asyncio.wrap_future(reminders.memory.submit(lambda: None)), 3)
                assert not reminders.engine._last_confirmed
                assert store.list_sightings() == []
                assert store.list_reminders("pending") == [reminder]

    asyncio.run(run())


def test_mine_find_objects_live_preserves_a_sixty_character_taught_kind(pipeline):
    kind = "a" * 60
    long_kind_pipeline = PerceptionPipeline(Detector(kind), pipeline.models)
    long_kind_pipeline.add_item(2, "My item", kind, [np.zeros((8, 8, 3), dtype=np.uint8)])

    async def run():
        session = Session(long_kind_pipeline)
        async with session.client, session.socket() as headset:
            headset.frame(1)
            message = await headset.receive()
            assert message["type"] == "detections"
            (item,) = message["items"]
            assert item["kind"] == kind

    asyncio.run(run())


def test_mine_find_objects_live_cuts_a_kind_that_grows_when_lowercased(pipeline):
    # Enrolment checks 60 characters before lowercasing; "\u0130" lowercases to two characters.
    kind = ("\u0130" * 60).casefold()
    assert len(kind) > 60
    long_kind_pipeline = PerceptionPipeline(Detector(kind), pipeline.models)
    long_kind_pipeline.add_item(2, "My item", kind, [np.zeros((8, 8, 3), dtype=np.uint8)])

    async def run():
        session = Session(long_kind_pipeline)
        async with session.client, session.socket() as headset:
            headset.frame(1)
            message = await headset.receive()
            assert message["type"] == "detections"
            (item,) = message["items"]
            assert item["kind"] == kind[:60]

    asyncio.run(run())


def test_mine_model_switch_routes_require_token_and_list_loaded_models(pipeline):
    async def run():
        session = Session(pipeline)
        async with session.client as client:
            assert (await client.get("/api/models")).status_code == 401
            path = "/api/settings/object-model"
            assert (await client.put(path, json={"object_model": "untrained"})).status_code == 401
            assert (await client.get("/api/models", headers=session.auth)).json() == {
                "object_model": "trained",
                "models": [
                    {
                        "slot": "trained",
                        "name": "zen-ft",
                        "trained_by": "us",
                        "device": "cpu",
                        "threshold": 0.8,
                    },
                    {
                        "slot": "untrained",
                        "name": "dinov3-frozen",
                        "trained_by": "pretrained",
                        "device": "cpu",
                        "threshold": 0.9,
                    },
                ],
            }
            for body in ({"object_model": "other"}, {"object_model": "trained", "extra": 1}):
                assert (await client.put(path, headers=session.auth, json=body)).status_code == 422
            async with session.socket() as headset:
                for frame_id in range(3):
                    headset.frame(frame_id)
                    before = await headset.receive()
                assert before["items"][0]["state"] == "confirmed"
                body = {"object_model": "untrained"}
                assert (await client.put(path, json=body, headers=session.auth)).json() == body
                headset.frame(4)
                after = await headset.receive()
                assert after["items"][0]["state"] == "unsure"

    asyncio.run(run())


def test_mine_model_switch_unavailable_slot_keeps_current_model(pipeline):
    async def run():
        pipeline.models.pop("trained")
        fallback = PerceptionPipeline(pipeline.detector, pipeline.models)
        session = Session(fallback)
        async with session.client as client:
            response = await client.put(
                "/api/settings/object-model", headers=session.auth, json={"object_model": "trained"}
            )
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "MODEL_NOT_READY"
            assert (await client.get("/api/models", headers=session.auth)).json()[
                "object_model"
            ] == "untrained"
            health = (await client.get("/api/health")).json()["models"]
            assert health["trained"] == "not_loaded" and health["untrained"] == "ready"

    asyncio.run(run())


def test_reliable_demo_twice_missing_recognition_assets_keep_the_brain_available():
    async def run():
        session = Session(None)
        async with session.client as client, session.socket() as headset:
            health = (await client.get("/api/health")).json()
            assert health["status"] == "ok"
            assert all(
                health["models"][key] == "not_loaded" for key in ("object_detector", "trained", "untrained")
            )
            headset.frame(1)
            assert (await headset.receive())["code"] == "MODEL_NOT_READY"

    asyncio.run(run())


def test_reliable_demo_twice_worker_drops_busy_frames_and_keeps_health_responsive(pipeline, monkeypatch):
    started, release = Event(), Event()
    original = pipeline.process
    calls = []

    def process(frame, **kwargs):
        calls.append(get_ident())
        started.set()
        if not release.wait(5):
            raise RuntimeError("Worker was never released")
        return original(frame, **kwargs)

    monkeypatch.setattr(pipeline, "process", process)

    async def run():
        session = Session(pipeline)
        async with session.client as client, session.socket() as headset:
            headset.frame(1)
            try:
                assert await asyncio.to_thread(started.wait, 3)
                assert calls == [calls[0]] and calls[0] != get_ident()
                headset.frame(2)
                assert "busy" in (await headset.receive())["message"].lower()
                assert (await asyncio.wait_for(client.get("/api/health"), 3)).status_code == 200
            finally:
                release.set()
            assert (await headset.receive())["frame_id"] == 1
            headset.frame(3)
            assert (await headset.receive())["frame_id"] == 3
            assert len(calls) == 2

    asyncio.run(run())


def test_reliable_demo_twice_reconnected_headset_cannot_overlap_old_worker(pipeline, monkeypatch):
    started, release = Event(), Event()
    original = pipeline.process
    calls = []

    def process(frame, **kwargs):
        calls.append(frame.shape)
        started.set()
        if not release.wait(5):
            raise RuntimeError("Worker was never released")
        return original(frame, **kwargs)

    monkeypatch.setattr(pipeline, "process", process)

    async def run():
        session = Session(pipeline)
        async with session.client:
            try:
                async with session.socket() as first:
                    first.frame(1)
                    assert await asyncio.to_thread(started.wait, 3)
                async with session.socket() as second:
                    second.frame(2)
                    assert "busy" in (await second.receive())["message"].lower()
                    assert len(calls) == 1
            finally:
                release.set()

    asyncio.run(run())


def test_mine_name_only_if_sure_reconnected_headset_starts_fresh(pipeline):
    async def run():
        session = Session(pipeline)
        async with session.client:
            async with session.socket() as headset:
                for frame_id in range(3):
                    headset.frame(frame_id)
                    item = (await headset.receive())["items"][0]
                assert item["state"] == "confirmed"
            async with session.socket() as headset:
                headset.frame(3)
                new_item = (await headset.receive())["items"][0]
                assert new_item["track_id"] > item["track_id"]
                assert new_item["state"] == "unsure"

    asyncio.run(run())


def test_security_upload_checks_bad_jpeg_and_pipeline_error_keep_socket_open(pipeline, monkeypatch, caplog):
    original = pipeline.process

    def fail_once(frame, **kwargs):
        monkeypatch.setattr(pipeline, "process", original)
        raise RuntimeError("private content from the picture")

    monkeypatch.setattr(pipeline, "process", fail_once)

    async def run():
        session = Session(pipeline)
        async with session.client, session.socket() as headset:
            headset.frame(1, b64encode(b"\xff\xd8\xffbroken").decode())
            assert (await headset.receive())["code"] == "UNSUPPORTED_MEDIA"
            headset.frame(2)
            error = await headset.receive()
            assert error["code"] == "MODEL_NOT_READY"
            assert "private content" not in error["message"]
            headset.frame(3)
            assert (await headset.receive())["frame_id"] == 3

    asyncio.run(run())
    assert "private content" not in caplog.text
    assert "Recognition failed: RuntimeError" in caplog.text  # only the kind of error


def test_screen_audience_mirror_measured_metrics_travel_with_frame(pipeline, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    original = pipeline.process

    def process(frame, **kwargs):
        now[0] += 0.125
        return original(frame, **kwargs)

    monkeypatch.setattr(pipeline, "process", process)

    async def run():
        session = Session(pipeline)
        async with session.client, session.socket("audience") as audience, session.socket() as headset:
            for frame_id, arrived_at in enumerate([0.0, 0.875]):
                now[0] = arrived_at
                headset.frame(frame_id)
                detections = await headset.receive()
                assert detections["latency_ms"] == 125
                assert await audience.receive() == detections
                assert await audience.receive() == {
                    "type": "frame_preview",
                    "frame_id": frame_id,
                    "jpeg_b64": JPEG,
                }
            assert await audience.receive() == {
                "type": "metrics",
                "fps": 2,
                "latency_ms_p50": 125,
                "object_model": {"name": "zen-ft", "trained_by": "us"},
            }

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["real", "fake"])
def test_reliable_demo_twice_health_reports_detection_mode(monkeypatch, mode):
    monkeypatch.setenv("ZEN_DETECTIONS", mode)

    async def run():
        session = Session(None)
        async with session.client as client:
            assert (await client.get("/api/health")).json()["detections"] == mode
            if mode == "fake":
                async with session.socket("audience") as audience, session.socket() as headset:
                    for frame_id in range(2):
                        headset.frame(frame_id)
                        assert (await headset.receive())["frame_id"] == frame_id
                        assert (await audience.receive())["type"] == "detections"
                        assert (await audience.receive())["type"] == "frame_preview"

    asyncio.run(run())


def test_faces_strangers_unknown_live_messages_memory_and_reminders_include_confirmed_people(
    pipeline, tmp_path, monkeypatch
):
    from datetime import UTC, datetime
    from types import SimpleNamespace

    from zen_glasses.memory.store import MemoryStore
    from zen_glasses.perception.faces import Face

    person_face = Face((0, 8, 8, 16), ((4, 12),) * 5, 0.95)
    stranger_face = Face((8, 8, 16, 16), ((12, 12),) * 5, 0.95)
    known, unknown = np.eye(128)[:2]
    pipeline.enable_faces(
        SimpleNamespace(
            model_key="face-key",
            find=lambda _: (person_face, stranger_face),
            fingerprint=lambda _, face: known if face == person_face else unknown,
        ),
        0.363,
    )
    results = []
    process = pipeline.process

    def collect(*args, **kwargs):
        result = process(*args, **kwargs)
        results.append(result)
        return result

    monkeypatch.setattr(pipeline, "process", collect)
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    worker = live._FrameWorker(pipeline)
    monkeypatch.setattr(live, "_FrameWorker", lambda _: worker)
    stamp = datetime(2026, 12, 2, tzinfo=UTC)

    async def run():
        with MemoryStore(tmp_path, clock=lambda: stamp) as store:
            item = store.add_entity("My bottle", "item", kind="bottle")
            person = store.add_entity("Made-up private person", "person")
            pipeline.add_person(person.id, person.name, [known])
            person_reminder = store.create_reminder(person.id, "Private person reminder")
            item_reminder = store.create_reminder(item.id, "Bring the bottle")
            codes = []
            pairing = Pairing(announce=codes.append)
            settings = load_settings().model_copy(update={"detections": "real"})
            app = create_app(settings, pairing, pipeline=pipeline, store=store, reminder_clock=lambda: 0)
            token = pairing.pair(codes[0])

            async with app.router.lifespan_context(app):
                async with Socket(app, token, "glasses") as headset:
                    for frame_id in range(3):
                        now[0] = float(frame_id)
                        headset.frame(frame_id)
                        message = await headset.receive()
                        assert message["type"] == "detections"
                        assert [entry["type"] for entry in message["items"]] == ["item", "person", "person"]
                        expected = (
                            ("confirmed", person.id, person.name, 1)
                            if frame_id == 2
                            else ("unknown", None, None, 0)
                        )
                        known_face, unknown_face = message["items"][1:]
                        assert (
                            tuple(known_face[key] for key in ("state", "entity_id", "label", "confidence"))
                            == expected
                        )
                        assert tuple(
                            unknown_face[key] for key in ("state", "entity_id", "label", "confidence")
                        ) == ("unknown", None, None, 0)
                        assert "people" not in message
                        await asyncio.wait_for(worker.job, 3)
                    for row, entity in ((person_reminder, person), (item_reminder, item)):
                        reminder = await headset.receive()
                        assert reminder == {
                            "type": "reminder",
                            "reminder_id": row.id,
                            "text": row.text,
                            "trigger": {"id": entity.id, "name": entity.name},
                            "speak": True,
                        }
                    assert headset.outgoing.empty()
                reminders = app.state.reminders
                await asyncio.wait_for(asyncio.wrap_future(reminders.memory.submit(lambda: None)), 3)
                assert list(reminders.engine._last_confirmed) == [item.id, person.id]
                sightings = {sighting.entity_id: sighting for sighting in store.list_sightings()}
                assert set(sightings) == {item.id, person.id}
                assert sightings[item.id].other_entity_ids == (person.id,)
                assert sightings[person.id].other_entity_ids == (item.id,)
                assert len(list((tmp_path / "snapshots").rglob("*.jpg"))) == 2
                assert [row.entity_id for row in store.list_reminders("delivered")] == [person.id, item.id]
                assert [face.entity_id for face in results[-1].people] == [person.id, None]

    asyncio.run(run())


@pytest.mark.parametrize("faces_ready", [False, True])
def test_faces_health_reports_both_models_together(pipeline, faces_ready):
    from types import SimpleNamespace

    if faces_ready:
        pipeline.enable_faces(SimpleNamespace(model_key="private face model key"), 0.363)

    async def run():
        session = Session(pipeline)
        async with session.client as client:
            health = await client.get("/api/health")
        assert health.status_code == 200
        assert health.headers["cache-control"] == "no-store"
        models = health.json()["models"]
        ready = "ready" if faces_ready else "not_loaded"
        assert (models["face_detector"], models["face_recognizer"]) == (ready, ready)
        assert "private face model key" not in health.text

    asyncio.run(run())
