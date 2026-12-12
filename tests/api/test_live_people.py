import asyncio
from datetime import UTC, datetime
from io import BytesIO
from threading import get_ident
from types import SimpleNamespace

import numpy as np
import pytest
import uvicorn
from fastapi.testclient import TestClient
from PIL import Image
from test_recognition import Embedder

from zen_glasses.api import __main__ as brain
from zen_glasses.api import app as brain_app
from zen_glasses.api import startup
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore, utc_text
from zen_glasses.perception.faces import Face, FaceModels
from zen_glasses.perception.fingerprints import fingerprint_bytes
from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.pipeline import PerceptionPipeline
from zen_glasses.video.models import VideoModels

NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
FACE_KEY = "synthetic-face-key"
ITEM_KEY = "synthetic-item-key"
PICTURE = np.zeros((16, 16, 3), dtype=np.uint8)
KNOWN_FACE = Face((0, 8, 8, 16), ((4, 12),) * 5, 0.95)
OTHER_FACE = Face((8, 8, 16, 16), ((12, 12),) * 5, 0.95)
KNOWN, OTHER = np.eye(128, dtype=np.float32)[:2]


class ItemDetector:
    def set_prompts(self, prompts):
        assert prompts == ["bottle"]

    def detect(self, _):
        return [{"box": (0, 0, 8, 8), "prompt": "bottle", "conf": 0.9}]


def _pipeline(*, faces=True):
    model = ObjectMatcher(Embedder("trained", [1, 0]), 0.8, "us", "cpu", ITEM_KEY)
    pipeline = PerceptionPipeline(ItemDetector(), {"trained": model})
    if faces:
        pipeline.enable_faces(_face_models(), 0.363)
    return pipeline


def _face_models():
    return SimpleNamespace(
        model_key=FACE_KEY,
        find=lambda _: (KNOWN_FACE, OTHER_FACE),
        fingerprint=lambda _, face: KNOWN if face == KNOWN_FACE else OTHER,
    )


def _store(data):
    return MemoryStore(data, clock=lambda: NOW)


def _save_person(store, name, vector=KNOWN, key=FACE_KEY):
    return store.save_person(name, None, key, [fingerprint_bytes(vector)] * 10)


def _save_item(store):
    output = BytesIO()
    Image.new("RGB", (256, 256), "red").save(output, "JPEG")
    fingerprint = np.array([1, 0], dtype="<f4").tobytes()
    return store.save_examples(
        "Bottle", "bottle", None, [(output.getvalue(), {ITEM_KEY: ("trained", fingerprint)})]
    )


def _app(pipeline, store):
    settings = load_settings().model_copy(update={"detections": "real"})
    return brain_app.create_app(settings, pipeline=pipeline, store=store)


def test_faces_learn_on_naming_restores_after_restart_with_only_people(tmp_path, capsys):
    with _store(tmp_path) as store:
        known = _save_person(store, "Private known person")
        stale = _save_person(store, "Private old-model person", OTHER, "older face model")
        store._db.executemany(
            "INSERT INTO face_example (entity_id, model_key, fingerprint, created_at) VALUES (?, ?, ?, ?)",
            [
                (known.id, FACE_KEY, blob, utc_text(NOW))
                for blob in (bytes(512), np.full(128, np.nan, dtype="<f4").tobytes())
            ],
        )
        assert store.items_with_examples() == []
    db = tmp_path / "zen.db"
    before = db.read_bytes()

    first_pipeline, restarted_pipeline = _pipeline(), _pipeline()
    for pipeline in (first_pipeline, restarted_pipeline):
        assert pipeline.faces.names == {}
        with _store(tmp_path) as store:
            with TestClient(_app(pipeline, store), client=("127.0.0.1", 12345)) as client:
                assert client.get("/api/health").status_code == 200
                assert pipeline.faces.names == {known.id: known.name}
                for time in (1, 2):
                    result = pipeline.process(PICTURE, arrived_at=time)
                    assert [person.entity_id for person in result.people] == [None, None]
                result = pipeline.process(PICTURE, arrived_at=3)
                assert result.items == []
                taught, unknown = result.people
                assert (taught.entity_id, taught.label, taught.confirmed_since) == (known.id, known.name, 1)
                assert (unknown.entity_id, unknown.label, unknown.confidence, unknown.confirmed_since) == (
                    None,
                    None,
                    0,
                    None,
                )
    assert db.read_bytes() == before
    terminal = capsys.readouterr().out
    counts = (
        "Restored 1 people. Unreadable fingerprints: 2. "
        "Fingerprints from another model: 10. Failed people: 0."
    )
    assert terminal.count(counts) == 2
    assert known.name not in terminal and stale.name not in terminal


def test_faces_learn_on_naming_bad_person_leaves_no_partial_gallery_entry(tmp_path, monkeypatch, capsys):
    pipeline = _pipeline()
    with _store(tmp_path) as store:
        bad = _save_person(store, "Private invalid person", OTHER)
        good = _save_person(store, "Private valid person", KNOWN)
        read = store.people_with_fingerprints

        def read_with_bad_vector(key):
            people, unreadable, stale = read(key)
            return (
                [
                    (person, [*vectors, np.zeros(128)] if person.id == bad.id else vectors)
                    for person, vectors in people
                ],
                unreadable,
                stale,
            )

        monkeypatch.setattr(store, "people_with_fingerprints", read_with_bad_vector)
        startup.restore_people(store, pipeline)

    assert pipeline.faces.names == {good.id: good.name}
    assert pipeline.faces.gallery.best_match(OTHER, {bad.id}) == (None, 0)
    assert pipeline.faces.gallery.best_match(KNOWN) == (good.id, 1)
    terminal = capsys.readouterr().out
    assert "Restored 1 people." in terminal and "Failed people: 1." in terminal
    assert bad.name not in terminal and good.name not in terminal


def test_faces_learn_on_naming_name_failure_leaves_no_gallery_rows(monkeypatch):
    pipeline = _pipeline()

    class FullNames(dict):
        def copy(self):
            return FullNames(self)

        def __setitem__(self, key, value):
            raise MemoryError("Injected name storage failure")

    monkeypatch.setattr(pipeline.faces, "names", FullNames())
    with pytest.raises(MemoryError, match="Injected name storage failure"):
        pipeline.add_person(10, "Private person", [KNOWN])
    assert pipeline.faces.names == {}
    assert pipeline.faces.gallery.best_match(KNOWN) == (None, 0)


def test_faces_learn_on_naming_repeat_restore_does_not_add_duplicates(tmp_path, capsys):
    pipeline = _pipeline()
    with _store(tmp_path) as store:
        person = _save_person(store, "Private repeated person")
        startup.restore_people(store, pipeline)
        startup.restore_people(store, pipeline)

    assert pipeline.faces.names == {person.id: person.name}
    assert list(pipeline.faces.gallery._entities) == [person.id] * 10
    terminal = capsys.readouterr().out
    assert "Restored 1 people." in terminal and "Restored 0 people." in terminal
    assert person.name not in terminal


def test_faces_learn_on_naming_restores_on_worker_after_item_restore_fails(tmp_path, monkeypatch, caplog):
    pipeline = _pipeline()

    async def run():
        loop_thread = get_ident()
        order = []
        with _store(tmp_path) as store:
            person = _save_person(store, "Private person after item failure")
            read, add = store.people_with_fingerprints, pipeline.add_person

            def items_failed(*_):
                order.append("items")
                raise ValueError("Private item restoration detail")

            def read_people(key):
                assert key == FACE_KEY and get_ident() != loop_thread
                assert not pipeline._lock.locked()
                order.append("read")
                return read(key)

            def add_person(*args):
                assert get_ident() != loop_thread and not store._lock.locked()
                order.append("add")
                return add(*args)

            monkeypatch.setattr(brain_app, "restore_items", items_failed)
            monkeypatch.setattr(store, "people_with_fingerprints", read_people)
            monkeypatch.setattr(pipeline, "add_person", add_person)
            app = _app(pipeline, store)
            async with app.router.lifespan_context(app):
                assert order == ["items", "read", "add"]
                assert pipeline.faces.names == {person.id: person.name}

    asyncio.run(run())
    assert "Item fingerprint restoration failed: ValueError" in caplog.text
    assert "Private item restoration detail" not in caplog.text


def test_faces_learn_on_naming_people_read_failure_keeps_starting_services(tmp_path, monkeypatch, caplog):
    pipeline = _pipeline()
    with _store(tmp_path) as store:
        item = _save_item(store)
        reminder = store.create_reminder(item.id, "Bring bottle")
        _save_person(store, "Private unreadable person")

        def fail_read(_):
            raise RuntimeError("Private people read detail")

        monkeypatch.setattr(store, "people_with_fingerprints", fail_read)
        settings = load_settings().model_copy(update={"detections": "real", "video_search": True})
        app = brain_app.create_app(
            settings,
            pipeline=pipeline,
            store=store,
            video_model_loader=lambda _: VideoModels(ItemDetector(), pipeline.models),
        )
        with TestClient(app, client=("127.0.0.1", 12345)) as client:
            assert client.get("/api/health").json()["database"] == "ready"
            assert pipeline.faces.names == {}
            assert app.state.video_jobs is not None
            assert app.state.reminders.engine._pending == {reminder.id: reminder}
            for _ in range(3):
                result = pipeline.process(PICTURE)
            assert result.items[0].entity_id == item.id

    assert "Face fingerprint restoration failed: RuntimeError" in caplog.text
    assert "Private people read detail" not in caplog.text


@pytest.mark.parametrize("state", ["ready", "YuNet", "SFace", "no pipeline"])
def test_faces_startup_main_keeps_other_services_available(tmp_path, monkeypatch, capsys, state):
    data = tmp_path / "memory"
    monkeypatch.chdir(tmp_path)
    for file, variable in (("cert.pem", "ZEN_SSL_CERTFILE"), ("key.pem", "ZEN_SSL_KEYFILE")):
        path = tmp_path / file
        path.touch()
        monkeypatch.setenv(variable, str(path))
    monkeypatch.setenv("ZEN_DATA_DIR", str(data))
    monkeypatch.setenv("ZEN_DETECTIONS", "real")
    monkeypatch.setenv("ZEN_VIDEO_SEARCH", "true")
    monkeypatch.setenv("ZEN_FACE_THRESHOLD", "0.67")
    monkeypatch.setattr(startup, "ROOT", tmp_path)

    with _store(data) as store:
        item = _save_item(store)
        reminder = store.create_reminder(item.id, "Bring bottle")
        person = _save_person(store, "Private face at startup")

    pipeline = None if state == "no pipeline" else _pipeline(faces=False)
    calls = []

    def load_objects(
        *,
        everyday_kinds,
        everyday_min_confidence,
        trained_object_threshold,
        match_top_k,
        match_margin,
    ):
        assert "cup" in everyday_kinds
        assert everyday_min_confidence == 0.3
        assert trained_object_threshold == 0.78
        assert match_top_k == 3
        assert match_margin == 0.05
        return pipeline

    def load_face_assets(folder):
        calls.append(folder)
        if state != "ready":
            raise ValueError(f"{state} model could not be verified at {folder}")
        return _face_models()

    def create_app(*args, **kwargs):
        return brain_app.create_app(
            *args,
            **kwargs,
            video_model_loader=lambda live_pipeline: VideoModels(ItemDetector(), live_pipeline.models),
        )

    def run(app, **_):
        with TestClient(app, client=("127.0.0.1", 12345)) as client:
            response = client.get("/api/health")
            models = response.json()["models"]
            expected = "ready" if state == "ready" else "not_loaded"
            assert (models["face_detector"], models["face_recognizer"]) == (expected, expected)
            assert response.json()["database"] == "ready"
            assert str(tmp_path) not in response.text and "could not be verified" not in response.text
            assert app.state.memory_store.get_entity(item.id) == item
            assert app.state.reminders.engine._pending == {reminder.id: reminder}
            assert (app.state.video_jobs is not None) == (pipeline is not None)
            if pipeline is not None:
                for _ in range(3):
                    result = pipeline.process(PICTURE)
                assert result.items[0].entity_id == item.id
                if state == "ready":
                    assert pipeline.faces.threshold == 0.67
                    assert result.people[0].entity_id == person.id
                else:
                    assert pipeline.faces is None and result.people == []

    monkeypatch.setattr(startup, "load_recognition", load_objects)
    monkeypatch.setattr(FaceModels, "load", load_face_assets)
    monkeypatch.setattr(brain, "create_app", create_app)
    monkeypatch.setattr(uvicorn, "run", run)
    brain.main()
    assert calls == ([] if pipeline is None else [tmp_path / "artifacts"])
    terminal = capsys.readouterr().out
    assert person.name not in terminal
    if state in ("YuNet", "SFace"):
        assert f"{state} model could not be verified" in terminal


@pytest.mark.parametrize("mode", ["new", "already live", "not live"])
def test_faces_learn_on_naming_app_saves_only_fingerprints_and_names_after_restart(
    tmp_path, monkeypatch, caplog, mode
):
    from test_enrolment import EnrolmentSession, picture, until

    from zen_glasses.api import live
    from zen_glasses.api.startup import restore_people
    from zen_glasses.perception.fingerprints import FACE_EXAMPLES

    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    jpg = picture()
    name = "Private made-up person"
    face = Face((16, 16, 112, 112), ((32, 32),) * 5, 0.9)
    captured = []

    def fingerprint(*_):
        vector = KNOWN * (len(captured) + 1)
        captured.append(fingerprint_bytes(vector))
        return vector

    box_models = SimpleNamespace(model_key=FACE_KEY, find=lambda _: (face,), fingerprint=fingerprint)

    def files():
        return {
            path.relative_to(tmp_path): None if path.is_dir() else path.read_bytes()
            for path in tmp_path.rglob("*")
            if path.name != "zen.db"
        }

    def forbidden(*args, **kwargs):
        pytest.fail("Face enrolment tried to save an image or use a detector word")

    async def run(store):
        old = _save_person(store, name, OTHER) if mode != "new" else None
        old_rows = [tuple(row) for row in store._db.execute("SELECT * FROM face_example ORDER BY id")]
        worker_type = live._FrameWorker
        workers = []

        def make_worker(pipeline):
            worker = worker_type(pipeline)
            workers.append(worker)
            return worker

        monkeypatch.setattr(live, "_FrameWorker", make_worker)
        session = EnrolmentSession(store)
        (worker,) = workers
        session.pipeline.enable_faces(box_models, 0.363)
        monkeypatch.setattr(session.pipeline.detector, "set_prompts", forbidden)
        monkeypatch.setattr(store, "save_examples", forbidden)
        monkeypatch.setattr(store._closeups, "create_folder", forbidden)
        monkeypatch.setattr(store._snapshots, "write", forbidden)
        before, db_before = files(), (tmp_path / "zen.db").read_bytes()
        async with (
            session.app.router.lifespan_context(session.app),
            session.client,
            session.socket() as headset,
        ):
            if mode == "not live":
                session.pipeline.forget(old.id)
            assert bool(session.pipeline.faces.names) == (mode == "already live")
            if old is not None:
                from zen_glasses.perception.fingerprints import read_face_fingerprint
                from zen_glasses.perception.gallery import Gallery

                old_gallery = Gallery(128)
                old_gallery.add(old.id, np.stack([read_face_fingerprint(row[3]) for row in old_rows]))
                assert old_gallery.best_match(KNOWN)[1] < session.pipeline.faces.threshold
            response = await session.post(type="person", name=name, add_to_existing=old is not None)
            assert response.status_code == 202 and response.headers["cache-control"] == "no-store"
            status = response.json()
            assert set(status) == {"id", "status", "message", "collected", "wanted", "entity_id"}
            assert name not in response.text
            assert (await until(headset, "enrolment", status="collecting"))[
                "message"
            ] == "Keep the face in view."
            for index in range(FACE_EXAMPLES):
                now[0] += 0.26
                headset.frame(index, jpg)
                detection = await until(headset, "detections")
                (entry,) = detection["items"]
                assert (
                    entry["type"],
                    entry["state"],
                    entry["entity_id"],
                    entry["label"],
                    entry["confidence"],
                ) == ("person", "unknown", None, None, 0)
                assert "people" not in detection
                await asyncio.wait_for(worker.job, 3)
            learned = await until(headset, "enrolment", status="learned")
            assert learned["message"] == "The person is learned." and name not in repr(learned)
            assert set(learned) == {
                "type",
                "id",
                "status",
                "message",
                "version",
                "collected",
                "wanted",
                "entity_id",
            }
            assert learned["collected"] == learned["wanted"] == FACE_EXAMPLES
            assert learned["version"] > 1
            assert learned["entity_id"] == store.get_entity_by_name(name).id
            latest = await session.get(status["id"])
            assert latest.status_code == 200 and latest.headers["cache-control"] == "no-store"
            state = latest.json()
            assert {key: state[key] for key in ("id", "status", "message")} == {
                key: learned[key] for key in ("id", "status", "message")
            }
            assert (state["collected"], state["wanted"]) == (FACE_EXAMPLES, FACE_EXAMPLES)
            identifier = state["entity_id"]
            assert old is None or identifier == old.id
            assert name not in latest.text
            new_rows = [tuple(row) for row in store._db.execute("SELECT * FROM face_example ORDER BY id")]
            assert new_rows[: len(old_rows)] == old_rows
            assert len(new_rows) == len(old_rows) + FACE_EXAMPLES
            assert [row[3] for row in new_rows[len(old_rows) :]] == captured == captured[:FACE_EXAMPLES]
            assert store._db.execute("SELECT COUNT(*) FROM example").fetchone()[0] == 0
            assert session.pipeline.faces.names[identifier] == name
            expected_gallery_rows = FACE_EXAMPLES if mode == "not live" else len(new_rows)
            assert len(session.pipeline.faces.gallery._entities) == expected_gallery_rows
            # Start a fresh run to check the three-picture rule after teaching.
            session.pipeline.reset_tracks()
            taught = [
                session.pipeline.process(np.zeros((128, 128, 3), dtype=np.uint8)).people[0].label
                for _ in range(3)
            ]
            assert taught == [None, None, name]
            assert files() == before and (tmp_path / "zen.db").read_bytes() != db_before
        return identifier

    with _store(tmp_path) as store:
        identifier = asyncio.run(run(store))
    with _store(tmp_path) as store:
        restarted = _pipeline(faces=False)
        restarted.enable_faces(box_models, 0.363)
        restore_people(store, restarted)
        taught = [
            restarted.process(np.zeros((128, 128, 3), dtype=np.uint8)).people[0].entity_id for _ in range(3)
        ]
        assert taught == [None, None, identifier]
        assert store.get_entity(identifier).name == name
    assert name not in caplog.text and jpg not in caplog.text


class _PeopleLive:
    def __init__(self, store, pipeline, monkeypatch):
        import httpx

        from zen_glasses.api import live
        from zen_glasses.api.pairing import Pairing

        self.now = 0.0
        self.frame_id = 0
        self.worker = live._FrameWorker(pipeline)
        monkeypatch.setattr(live, "monotonic", lambda: self.now)
        monkeypatch.setattr(live, "_FrameWorker", lambda _: self.worker)
        codes = []
        pairing = Pairing(announce=codes.append)
        settings = load_settings().model_copy(update={"detections": "real"})
        self.app = brain_app.create_app(
            settings,
            pairing,
            pipeline=pipeline,
            store=store,
            enrolment_clock=lambda: self.now,
        )
        self.token = pairing.pair(codes[0])
        transport = httpx.ASGITransport(app=self.app, client=("127.0.0.1", 12345))
        self.client = httpx.AsyncClient(
            transport=transport,
            base_url="https://testserver",
            headers={"Authorization": f"Bearer {self.token}"},
        )
        self.memory = self.app.state.reminders.memory

    def socket(self, role="glasses"):
        from test_recognition import Socket

        return Socket(self.app, self.token, role)

    def send_frame(self, headset, *args):
        self.frame_id += 1
        self.now += 0.26
        headset.frame(self.frame_id, *args)

    async def picture(self, headset, *args):
        from test_enrolment import until

        self.send_frame(headset, *args)
        answer = await until(headset, "detections")
        assert answer["frame_id"] == self.frame_id
        await asyncio.wait_for(self.worker.job, 3)
        return answer

    async def drain_memory(self):
        await asyncio.wait_for(asyncio.wrap_future(self.memory.submit(lambda: None)), 3)


def _data_files(folder):
    return {
        path.relative_to(folder): None if path.is_dir() else path.read_bytes() for path in folder.rglob("*")
    }


@pytest.mark.parametrize("beside", ["nobody", "item", "person"])
def test_faces_strangers_unknown_saves_nothing(tmp_path, monkeypatch, caplog, beside):
    from test_enrolment import until

    async def run(store):
        pipeline = _pipeline()
        entity = None
        if beside == "item":
            entity = store.add_entity("Synthetic bottle", "item", kind="bottle")
            pipeline.add_item(entity.id, entity.name, entity.kind, [PICTURE])
        elif beside == "person":
            entity = _save_person(store, "Synthetic person")

        example_rows = store._db.execute("SELECT * FROM face_example ORDER BY id").fetchall()
        entity_rows = store._db.execute("SELECT * FROM entity ORDER BY id").fetchall()
        before = _data_files(tmp_path)
        brain = _PeopleLive(store, pipeline, monkeypatch)
        async with (
            brain.app.router.lifespan_context(brain.app),
            brain.client,
            brain.socket() as headset,
            brain.socket("audience") as audience,
        ):
            names = pipeline.faces.names.copy()
            vectors = pipeline.faces.gallery._vectors.copy()
            for index in range(3):
                answer = await brain.picture(headset)
                assert await until(audience, "detections") == answer
                assert "people" not in answer
                faces = [entry for entry in answer["items"] if entry["type"] == "person"]
                assert len(faces) == 2
                assert faces[-1] == {
                    "track_id": faces[-1]["track_id"],
                    "entity_id": None,
                    "label": None,
                    "type": "person",
                    "kind": None,
                    "confidence": 0,
                    "state": "unknown",
                    "box": [0.5, 0.5, 1, 1],
                }
                expected = (
                    (entity.id, entity.name, 1, "confirmed")
                    if beside == "person" and index == 2
                    else (None, None, 0, "unknown")
                )
                assert tuple(faces[0][k] for k in ("entity_id", "label", "confidence", "state")) == expected
                await brain.drain_memory()
                assert len(store.list_sightings()) == int(entity is not None and index == 2)
            assert pipeline.faces.names == names
            np.testing.assert_array_equal(pipeline.faces.gallery._vectors, vectors)
            assert store._db.execute("SELECT * FROM face_example ORDER BY id").fetchall() == example_rows
            assert store._db.execute("SELECT * FROM entity ORDER BY id").fetchall() == entity_rows
            if entity is None:
                assert store.list_sessions() == []
                assert _data_files(tmp_path) == before
            else:
                (row,) = store.list_sightings()
                assert row.entity_id == entity.id and row.other_entity_ids == ()
                assert row.model == ("sface" if beside == "person" else "trained")
                assert len(store.list_sessions()) == 1
                assert [p.relative_to(tmp_path).as_posix() for p in tmp_path.glob("snapshots/*/*.jpg")] == [
                    row.snapshot_path
                ]

    with _store(tmp_path) as store:
        asyncio.run(run(store))
    if beside == "nobody":
        with _store(tmp_path) as reopened:
            assert reopened.list_sessions() == [] and reopened.list_sightings() == []
    assert "Synthetic person" not in caplog.text and "Synthetic bottle" not in caplog.text


def test_faces_name_if_sure_a_lost_name_needs_three_new_matches_before_saving(tmp_path, monkeypatch):
    from datetime import timedelta

    when = [NOW]
    pipeline = _pipeline()
    models = pipeline.faces.models
    models.find = lambda _: (KNOWN_FACE,)

    async def run(store):
        person = _save_person(store, "Made-up person")
        brain = _PeopleLive(store, pipeline, monkeypatch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            for expected in ("unknown", "unknown", "confirmed"):
                (entry,) = (await brain.picture(headset))["items"]
                assert entry["state"] == expected
                await brain.drain_memory()
            assert len(store.list_sightings()) == 1

            when[0] += timedelta(seconds=10)
            models.find = lambda _: (OTHER_FACE,)
            (entry,) = (await brain.picture(headset))["items"]
            assert entry["state"] == "unknown"
            models.find = lambda _: (KNOWN_FACE,)
            for count in range(3):
                (entry,) = (await brain.picture(headset))["items"]
                assert entry["entity_id"] == (person.id if count == 2 else None)
                await brain.drain_memory()
                assert len(store.list_sightings()) == 1 + (count == 2)
            assert store.last_sighting(person.id).seen_at == when[0]

    with MemoryStore(tmp_path, clock=lambda: when[0]) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("beside", ["item", "person"])
def test_faces_name_if_sure_forget_deletes_every_picture_listing_the_person(tmp_path, monkeypatch, beside):
    from datetime import timedelta

    when = [NOW]
    pipeline = _pipeline()
    models = pipeline.faces.models
    models.find = lambda _: ()

    async def run(store):
        person = _save_person(store, "Made-up person")
        item = store.add_entity("Synthetic bottle", "item", kind="bottle")
        pipeline.add_item(item.id, item.name, item.kind, [PICTURE])
        other = _save_person(store, "Other person", OTHER) if beside == "person" else item
        brain = _PeopleLive(store, pipeline, monkeypatch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            for _ in range(3):
                await brain.picture(headset)
                await brain.drain_memory()
            (unlisted,) = store.list_sightings()
            untouched = (tmp_path / unlisted.snapshot_path).read_bytes()
            models.find = lambda _: (KNOWN_FACE, OTHER_FACE)
            if beside == "person":
                monkeypatch.setattr(pipeline.detector, "detect", lambda _: [])
            when[0] += timedelta(seconds=9.9)
            for _ in range(2):
                await brain.picture(headset)
                await brain.drain_memory()
            when[0] += timedelta(seconds=0.1)
            await brain.picture(headset)
            await brain.drain_memory()
            at_same_time = {row.entity_id: row for row in store.list_sightings() if row.seen_at == when[0]}
            assert set(at_same_time) == {person.id, other.id}
            own, nearby = at_same_time[person.id], at_same_time[other.id]
            assert own.other_entity_ids == (other.id,) and nearby.other_entity_ids == (person.id,)
            for row in (own, nearby):
                assert (tmp_path / row.snapshot_path).is_file()

            response = await brain.client.delete(f"/api/entities/{person.id}", params={"confirm": "true"})
            assert response.status_code == 200 and response.json()["status"] == "finished"
            assert response.json()["files"]["deleted"] == 2
            assert response.json()["counts"]["other_sightings_without_picture"] == 1
            remaining = {row.id: row for row in store.list_sightings()}
            assert set(remaining) == {unlisted.id, nearby.id}
            assert remaining[nearby.id].snapshot_path == f"removed/{nearby.id}"
            assert remaining[nearby.id].other_entity_ids == ()
            assert remaining[unlisted.id] == unlisted
            assert (tmp_path / unlisted.snapshot_path).read_bytes() == untouched
            assert not any((tmp_path / row.snapshot_path).exists() for row in (own, nearby))

    with MemoryStore(tmp_path, clock=lambda: when[0]) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("target", ["item", "person"])
def test_faces_name_if_sure_picture_waiting_on_worker_cannot_save_after_forget(tmp_path, monkeypatch, target):
    from threading import Event

    reached, release = Event(), Event()
    pipeline = _pipeline()
    process = pipeline.process
    results = []

    def wait_before_result(frame, **kwargs):
        result = process(frame, **kwargs)
        results.append(result)
        if len(results) == 3:
            reached.set()
            assert release.wait(5)
        return result

    monkeypatch.setattr(pipeline, "process", wait_before_result)

    async def run(store):
        person = _save_person(store, "Made-up person")
        item = store.add_entity("Synthetic bottle", "item", kind="bottle")
        pipeline.add_item(item.id, item.name, item.kind, [PICTURE])
        brain = _PeopleLive(store, pipeline, monkeypatch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            try:
                for _ in range(2):
                    answer = await brain.picture(headset)
                    assert [entry["state"] for entry in answer["items"]] == ["unsure", "unknown", "unknown"]
                brain.send_frame(headset)
                assert await asyncio.to_thread(reached.wait, 3)
                result = results[-1]
                assert result.items[0].entity_id == item.id and result.people[0].entity_id == person.id
                erased = item if target == "item" else person
                response = await brain.client.delete(f"/api/entities/{erased.id}", params={"confirm": "true"})
                assert response.status_code == 200 and response.json()["counts"]["sightings"] == 0
                after_forget = _data_files(tmp_path)
            finally:
                release.set()
            answer = await headset.receive()
            assert answer["type"] == "detections" and answer["frame_id"] == 3 and answer["items"] == []
            await asyncio.wait_for(brain.worker.job, 3)
            await brain.drain_memory()
            assert store.list_sightings() == [] and store.list_sessions() == []
            assert _data_files(tmp_path) == after_forget

    with _store(tmp_path) as store:
        asyncio.run(run(store))


def test_faces_learn_on_naming_already_recognised_person_only_saves_ordinary_live_pictures(
    tmp_path, monkeypatch, caplog
):
    from datetime import timedelta

    from test_enrolment import PATH, picture, until

    jpg = picture()
    face = Face((16, 16, 112, 112), ((32, 32),) * 5, 0.9)
    when = [NOW]
    pipeline = _pipeline(faces=False)
    pipeline.enable_faces(
        SimpleNamespace(model_key=FACE_KEY, find=lambda _: (face,), fingerprint=lambda *_: KNOWN),
        0.363,
    )

    def forbid(*args, **kwargs):
        pytest.fail("Person teaching used item close-up storage")

    async def run(store):
        person = _save_person(store, "Made-up person")
        item = store.add_entity("Synthetic bottle", "item", kind="bottle")
        pipeline.add_item(item.id, item.name, item.kind, [PICTURE])
        old_rows = store._db.execute("SELECT * FROM face_example ORDER BY id").fetchall()
        before_files = _data_files(tmp_path)
        monkeypatch.setattr(store, "save_examples", forbid)
        monkeypatch.setattr(store._closeups, "create_folder", forbid)
        monkeypatch.setattr(store._closeups, "write", forbid)
        brain = _PeopleLive(store, pipeline, monkeypatch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            for _ in range(3):
                answer = await brain.picture(headset, jpg)
                await brain.drain_memory()
            assert [entry["entity_id"] for entry in answer["items"]] == [item.id, person.id]
            assert len(store.list_sightings()) == 2
            response = await brain.client.post(
                PATH,
                json={"type": "person", "name": person.name, "add_to_existing": True},
            )
            assert response.status_code == 202
            await until(headset, "enrolment", status="collecting")
            when[0] = NOW + timedelta(seconds=9.9)
            await brain.picture(headset, jpg)
            await brain.drain_memory()
            assert len(store.list_sightings()) == 2
            when[0] = NOW + timedelta(seconds=10)
            for _ in range(9):
                await brain.picture(headset, jpg)
                await brain.drain_memory()
            assert (await until(headset, "enrolment", status="learned"))[
                "message"
            ] == "The person is learned."
            saved = store._db.execute("SELECT * FROM face_example ORDER BY id").fetchall()
            assert saved[:10] == old_rows and len(saved) == 20
            assert all(
                row["entity_id"] == person.id and row["fingerprint"] == fingerprint_bytes(KNOWN)
                for row in saved[10:]
            )
            assert store._db.execute("SELECT * FROM example").fetchall() == []
            rows = store.list_sightings()
            assert len(rows) == 4
            for moment in (NOW, when[0]):
                found = {row.entity_id: row for row in rows if row.seen_at == moment}
                assert set(found) == {item.id, person.id}
                assert (found[person.id].model, found[person.id].other_entity_ids) == ("sface", (item.id,))
                assert (found[item.id].model, found[item.id].other_entity_ids) == ("trained", (person.id,))
                for row in found.values():
                    with Image.open(tmp_path / row.snapshot_path) as saved_picture:
                        assert saved_picture.size == (128, 128)
            after_files = _data_files(tmp_path)
            assert {
                p.as_posix() for p, data in after_files.items() if p not in before_files and data is not None
            } == {row.snapshot_path for row in rows}
            assert all(data == after_files[p] for p, data in before_files.items() if p.name != "zen.db")
            assert not (tmp_path / "examples").exists()

    with MemoryStore(tmp_path, clock=lambda: when[0]) as store:
        asyncio.run(run(store))
    assert "Made-up person" not in caplog.text and jpg not in caplog.text


PEOPLE_SEEN = "/api/people/seen"


def test_faces_who_today_api_defaults_to_midnight_and_accepts_inclusive_since(tmp_path):
    from datetime import timedelta
    from zoneinfo import ZoneInfo

    from test_memory import make_client

    from zen_glasses.memory.store import NewSession, SeenItem

    midnight = datetime(2026, 12, 1, 22, tzinfo=UTC)
    before = midnight - timedelta(microseconds=1)
    with MemoryStore(tmp_path, clock=lambda: NOW, local_tz=ZoneInfo("Africa/Cairo")) as store:
        person = store.add_entity("Made-up person", "person")
        yesterday = store.add_entity("Made-up visitor", "person")
        for entity, when in ((yesterday, before), (person, midnight), (person, NOW)):
            assert (
                store.save_sighting(
                    SeenItem(entity.id, 0.9, (0, 0, 1, 1)),
                    frame=PICTURE,
                    seen_at=when,
                    session=NewSession("phone", "headset", before),
                    model="sface",
                )
                is not None
            )
        client, auth = make_client(store)
        unpaired = client.get(PEOPLE_SEEN)
        assert unpaired.status_code == 401
        assert unpaired.headers["cache-control"] == "no-store"
        for params in ({}, {"since": "2026-12-02T00:00:00+02:00"}):
            response = client.get(PEOPLE_SEEN, params=params, headers=auth)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            assert response.json() == {
                "since": utc_text(midnight),
                "people": [
                    {
                        "entity_id": person.id,
                        "name": person.name,
                        "first_seen": utc_text(midnight),
                        "last_seen": utc_text(NOW),
                    }
                ],
            }
        response = client.get(
            PEOPLE_SEEN, params={"since": utc_text(midnight + timedelta(microseconds=1))}, headers=auth
        )
        assert response.json()["people"] == [
            {
                "entity_id": person.id,
                "name": person.name,
                "first_seen": utc_text(NOW),
                "last_seen": utc_text(NOW),
            }
        ]
        future = utc_text(NOW + timedelta(microseconds=1))
        response = client.get(PEOPLE_SEEN, params={"since": future}, headers=auth)
        assert response.json() == {"since": future, "people": []}


@pytest.mark.parametrize(
    "since", ["", "Private invalid date", "2026-12-02T00:00:00", "0001-01-01T00:00:00+01:00"]
)
def test_faces_who_today_api_rejects_bad_times(tmp_path, since):
    from test_memory import make_client

    with _store(tmp_path) as store:
        client, auth = make_client(store)
        response = client.get(PEOPLE_SEEN, params={"since": since}, headers=auth)
        assert response.status_code == 422 and response.json()["error"]["code"] == "VALIDATION_ERROR"
        assert response.headers["cache-control"] == "no-store"
        assert "Private invalid date" not in response.text


def test_faces_who_today_api_handles_closed_store_and_private_query_error(tmp_path, monkeypatch, caplog):
    from test_memory import make_client

    with _store(tmp_path) as store:
        client, auth = make_client(store)

        def fail(since):
            with pytest.raises(RuntimeError, match="no running event loop"):
                asyncio.get_running_loop()
            assert since == NOW
            raise OSError("Private person at /private/picture.jpg")

        monkeypatch.setattr(store, "people_seen_since", fail, raising=False)
        response = client.get(PEOPLE_SEEN, params={"since": utc_text(NOW)}, headers=auth)
        assert response.status_code == 503 and response.json()["error"]["code"] == "MODEL_NOT_READY"
        assert response.headers["cache-control"] == "no-store"
        assert "OSError" in caplog.text
        assert "Private person" not in response.text + caplog.text
        assert "/private/picture.jpg" not in response.text + caplog.text
    response = client.get(PEOPLE_SEEN, headers=auth)
    assert response.status_code == 503 and response.json()["error"]["code"] == "MODEL_NOT_READY"
    assert response.headers["cache-control"] == "no-store"


def _reminder_frame(brain, headset, when):
    brain.now = when
    brain.frame_id += 1
    headset.frame(brain.frame_id)


async def _reminder_picture(brain, headset, when):
    _reminder_frame(brain, headset, when)
    answer = await headset.receive()
    assert answer["type"] == "detections" and answer["frame_id"] == brain.frame_id
    await asyncio.wait_for(brain.worker.job, 3)
    return answer["items"]


async def _expect_person_reminder(headset, reminder, person, *, text=None):
    message = await headset.receive()
    assert message == {
        "type": "reminder",
        "reminder_id": reminder.id,
        "text": reminder.text if text is None else text,
        "trigger": {"id": person.id, "name": person.name},
        "speak": True,
    }
    return message


def _intercept_headset(brain, inspect_message):
    import json

    headset = brain.socket()

    async def app(scope, receive, send):
        async def deliver(message):
            if message["type"] == "websocket.send":
                await inspect_message(json.loads(message["text"]))
            await send(message)

        await brain.app(scope, receive, deliver)

    headset.app = app
    return headset


@pytest.mark.parametrize("third_match", [0.99, 1.0])
def test_remind_on_person_counts_from_first_of_three_matches(tmp_path, monkeypatch, caplog, third_match):
    async def run(store):
        person = _save_person(store, "Private example person")
        reminder = store.create_reminder(person.id, "Check the notes")
        pipeline = _pipeline()
        if third_match == 1:
            pipeline.faces.models.find = lambda _: (KNOWN_FACE,)
        brain = _PeopleLive(store, pipeline, monkeypatch)
        engine = brain.app.state.reminders.engine
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            for when in (0, 0.5):
                faces = await _reminder_picture(brain, headset, when)
                assert all(face["state"] == "unknown" for face in faces)
                assert headset.outgoing.empty()
                assert engine._last_confirmed == {}
            faces = await _reminder_picture(brain, headset, third_match)
            assert faces[0]["entity_id"] == person.id and faces[0]["state"] == "confirmed"
            assert engine._last_confirmed == {person.id: third_match}
            if third_match < 1:
                assert faces[1]["state"] == "unknown" and faces[1]["entity_id"] is None
                assert headset.outgoing.empty()
                await _reminder_picture(brain, headset, 1.25)
            await _expect_person_reminder(headset, reminder, person)
            await _reminder_picture(brain, headset, 2)
            assert headset.outgoing.empty()
            await brain.drain_memory()
            assert [row.id for row in store.list_reminders("delivered")] == [reminder.id]

    with _store(tmp_path) as store:
        asyncio.run(run(store))
    assert "Private example person" not in caplog.text


def test_remind_on_person_two_people_and_repeat_after_five_minutes(tmp_path, monkeypatch):
    async def run(store):
        fern = _save_person(store, "Fern")
        lake = _save_person(store, "Lake", OTHER)
        repeating = store.create_reminder(lake.id, "Repeating note", repeat=True)
        once = store.create_reminder(fern.id, "One-time note")
        pipeline = _pipeline()
        models = pipeline.faces.models
        brain = _PeopleLive(store, pipeline, monkeypatch)
        engine = brain.app.state.reminders.engine

        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            for when in (0, 0.5, 1):
                await _reminder_picture(brain, headset, when)
            assert list(engine._last_confirmed) == [fern.id, lake.id]
            await _expect_person_reminder(headset, repeating, lake)
            await _expect_person_reminder(headset, once, fern)
            models.find = lambda _: ()
            await _reminder_picture(brain, headset, 2)
            models.find = lambda _: (KNOWN_FACE, OTHER_FACE)
            for when in (299.75, 300.25, 300.99):
                await _reminder_picture(brain, headset, when)
                assert headset.outgoing.empty()
            assert engine._last_confirmed == {fern.id: 300.99, lake.id: 300.99}
            models.find = lambda _: ()
            await _reminder_picture(brain, headset, 302)
            models.find = lambda _: (KNOWN_FACE, OTHER_FACE)
            for when in (600.25, 600.75, 601.25):
                await _reminder_picture(brain, headset, when)
            await _expect_person_reminder(headset, repeating, lake)
            assert headset.outgoing.empty()
            await brain.drain_memory()
            assert [row.id for row in store.list_reminders("pending")] == [repeating.id]
            assert [row.id for row in store.list_reminders("delivered")] == [once.id]

    with _store(tmp_path) as store:
        asyncio.run(run(store))


def test_remind_on_person_lost_name_edit_dismiss_and_retry_to_headset_and_audience(
    tmp_path, monkeypatch, caplog
):
    from starlette.websockets import WebSocketDisconnect
    from test_enrolment import until

    async def run(store):
        person = _save_person(store, "Private example person")
        edited = store.create_reminder(person.id, "Before edit")
        dismissed = store.create_reminder(person.id, "Dismiss this")
        pipeline = _pipeline()
        models = pipeline.faces.models
        brain = _PeopleLive(store, pipeline, monkeypatch)
        attempts = []

        async def fail_once(message):
            if message["type"] == "reminder":
                attempts.append(message)
                if len(attempts) == 1:
                    raise WebSocketDisconnect()

        async with (
            brain.app.router.lifespan_context(brain.app),
            brain.client,
            brain.socket("audience") as audience,
            _intercept_headset(brain, fail_once) as headset,
        ):
            response = await brain.client.patch(f"/api/reminders/{edited.id}", json={"text": "After edit"})
            assert response.status_code == 200 and response.json()["text"] == "After edit"
            response = await brain.client.patch(
                f"/api/reminders/{dismissed.id}", json={"status": "dismissed"}
            )
            assert response.status_code == 200 and response.json()["status"] == "dismissed"
            for when in (0, 0.4, 0.8):
                faces = await _reminder_picture(brain, headset, when)
            assert faces[0]["entity_id"] == person.id and not attempts
            models.find = lambda _: (OTHER_FACE,)
            faces = await _reminder_picture(brain, headset, 1.1)
            assert [face["state"] for face in faces] == ["unknown"]
            models.find = lambda _: (KNOWN_FACE, OTHER_FACE)
            for when in (1.4, 1.9, 2.39):
                await _reminder_picture(brain, headset, when)
                assert not attempts and headset.outgoing.empty()
            await _reminder_picture(brain, headset, 2.5)
            assert len(attempts) == 1 and headset.outgoing.empty()
            assert [row.id for row in store.list_reminders("pending")] == [edited.id]

            await _reminder_picture(brain, headset, 3)
            message = await _expect_person_reminder(headset, edited, person, text="After edit")
            assert attempts == [message, message]
            assert await until(audience, "reminder") == message
            await brain.drain_memory()
            assert [row.id for row in store.list_reminders("dismissed")] == [dismissed.id]
            assert [row.id for row in store.list_reminders("delivered")] == [edited.id]

    with _store(tmp_path) as store:
        asyncio.run(run(store))
    assert "Private example person" not in caplog.text


def test_remind_on_person_forget_while_waiting_to_send_and_restart(tmp_path, monkeypatch, caplog):
    async def first_run(store):
        kept = _save_person(store, "Private kept person")
        forgotten = _save_person(store, "Private forgotten person", OTHER)
        first = store.create_reminder(kept.id, "First reminder")
        queued = store.create_reminder(forgotten.id, "Waiting reminder")
        brain = _PeopleLive(store, _pipeline(), monkeypatch)
        sending, release = asyncio.Event(), asyncio.Event()
        sent_ids = []

        async def hold_first(message):
            if message["type"] == "reminder":
                sent_ids.append(message["reminder_id"])
                if message["reminder_id"] == first.id:
                    sending.set()
                    await asyncio.wait_for(release.wait(), 3)

        async with brain.app.router.lifespan_context(brain.app), brain.client:
            async with _intercept_headset(brain, hold_first) as headset:
                await _reminder_picture(brain, headset, 0)
                await _reminder_picture(brain, headset, 0.5)
                _reminder_frame(brain, headset, 1)
                assert (await headset.receive())["type"] == "detections"
                try:
                    await asyncio.wait_for(sending.wait(), 3)
                    response = await brain.client.delete(
                        f"/api/entities/{forgotten.id}", params={"confirm": "true"}
                    )
                    assert response.status_code == 200 and response.json()["counts"]["reminders"] == 1
                    assert not brain.app.state.reminders.engine.is_current(queued)
                    assert brain.app.state.reminders.engine._last_confirmed == {kept.id: 1}
                finally:
                    release.set()
                await asyncio.wait_for(brain.worker.job, 3)
                await _expect_person_reminder(headset, first, kept)
                assert sent_ids == [first.id] and headset.outgoing.empty()

            pending = store.create_reminder(kept.id, "After restart")
            return kept, pending

    async def after_restart(store, kept, pending):
        assert store.list_reminders("pending") == [pending]
        brain = _PeopleLive(store, _pipeline(), monkeypatch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            for when in (0, 0.5, 1):
                faces = await _reminder_picture(brain, headset, when)
            assert [face["entity_id"] for face in faces] == [kept.id, None]
            await _expect_person_reminder(headset, pending, kept)
            assert headset.outgoing.empty()

    with _store(tmp_path) as store:
        kept, pending = asyncio.run(first_run(store))
    with _store(tmp_path) as store:
        asyncio.run(after_restart(store, kept, pending))
    assert "Private kept person" not in caplog.text
    assert "Private forgotten person" not in caplog.text


def test_remind_on_person_failed_detections_count_as_seen_without_sending_reminder(tmp_path, monkeypatch):
    from starlette.websockets import WebSocketDisconnect

    async def run(store):
        person = _save_person(store, "Fern")
        reminder = store.create_reminder(person.id, "Check the notes")
        brain = _PeopleLive(store, _pipeline(), monkeypatch)
        failed = asyncio.Event()

        async def fail_third(message):
            if message.get("frame_id") == 3:
                failed.set()
                raise WebSocketDisconnect()

        async with brain.app.router.lifespan_context(brain.app), brain.client:
            async with _intercept_headset(brain, fail_third) as headset:
                await _reminder_picture(brain, headset, 0)
                await _reminder_picture(brain, headset, 0.5)
                _reminder_frame(brain, headset, 1)
                await asyncio.wait_for(failed.wait(), 3)
                await asyncio.wait_for(brain.worker.job, 3)
                assert brain.app.state.reminders.engine._last_confirmed == {person.id: 1}
                assert headset.outgoing.empty()
                assert store.list_sightings() == []
                assert store.list_reminders("pending") == [reminder]

                await _reminder_picture(brain, headset, 1.5)
                await _expect_person_reminder(headset, reminder, person)

    with _store(tmp_path) as store:
        asyncio.run(run(store))


@pytest.mark.parametrize("interruption", ["disconnect", "forget"])
def test_remind_on_person_drops_a_confirmation_from_an_old_picture(tmp_path, monkeypatch, interruption):
    from threading import Event

    async def run(store):
        person = _save_person(store, "Fern")
        reminder = store.create_reminder(person.id, "Check the notes")
        item = store.add_entity("Torch", "item")
        pipeline = _pipeline()
        brain = _PeopleLive(store, pipeline, monkeypatch)
        engine = brain.app.state.reminders.engine
        processing, release = Event(), Event()
        process = pipeline.process

        def hold_third(picture, *, arrived_at):
            result = process(picture, arrived_at=arrived_at)
            if arrived_at == 1:
                assert result.people[0].entity_id == person.id
                processing.set()
                assert release.wait(5)
            return result

        monkeypatch.setattr(pipeline, "process", hold_third)
        async with brain.app.router.lifespan_context(brain.app), brain.client:
            async with brain.socket() as headset:
                await _reminder_picture(brain, headset, 0)
                await _reminder_picture(brain, headset, 0.5)
                _reminder_frame(brain, headset, 1)
                try:
                    assert await asyncio.to_thread(processing.wait, 3)
                    if interruption == "disconnect":
                        await headset.disconnect()
                    else:
                        response = await brain.client.delete(
                            f"/api/entities/{item.id}", params={"confirm": "true"}
                        )
                        assert response.status_code == 200
                finally:
                    release.set()
                await asyncio.wait_for(brain.worker.job, 3)
                if interruption == "forget":
                    assert (await headset.receive())["items"] == []
                assert engine._last_confirmed == {}
                assert store.list_reminders("pending") == [reminder]
                assert headset.outgoing.empty()

            async with brain.socket() as headset:
                for when in (2, 2.5, 3):
                    await _reminder_picture(brain, headset, when)
                assert engine._last_confirmed == {person.id: 3}
                await _expect_person_reminder(headset, reminder, person)

    with _store(tmp_path) as store:
        asyncio.run(run(store))
