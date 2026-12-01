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
        settings = load_settings().model_copy(update={"detections": "real"})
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
    for file, variable in (("cert.pem", "ZEN_SSL_CERTFILE"), ("key.pem", "ZEN_SSL_KEYFILE")):
        path = tmp_path / file
        path.touch()
        monkeypatch.setenv(variable, str(path))
    monkeypatch.setenv("ZEN_DATA_DIR", str(data))
    monkeypatch.setenv("ZEN_DETECTIONS", "real")
    monkeypatch.setenv("ZEN_FACE_THRESHOLD", "0.67")
    monkeypatch.setattr(startup, "ROOT", tmp_path)

    with _store(data) as store:
        item = _save_item(store)
        reminder = store.create_reminder(item.id, "Bring bottle")
        person = _save_person(store, "Private face at startup")

    pipeline = None if state == "no pipeline" else _pipeline(faces=False)
    calls = []

    def load_objects():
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
        old = _save_person(store, name) if mode != "new" else None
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
                assert detection["items"] == [] and "people" not in detection
                await asyncio.wait_for(worker.job, 3)
            learned = await until(headset, "enrolment", status="learned")
            assert learned["message"] == "The person is learned." and name not in repr(learned)
            assert set(learned) == {"type", "id", "status", "message"}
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
