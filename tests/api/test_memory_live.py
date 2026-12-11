import asyncio
import json
from datetime import UTC, datetime, timedelta
from threading import Event

from test_recognition import Socket

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore
from zen_glasses.perception.pipeline import FrameResult, ItemDetection

START = datetime(2026, 11, 29, 8, 12, tzinfo=UTC)
BOX = (0.0, 0.0, 0.5, 0.5)


class Pipeline:
    models = {}
    detector = None

    def __init__(self, items):
        self.items = items

    def reset_tracks(self):
        pass

    def process(self, frame, **kwargs):
        return FrameResult(self.items, "zen-ft", "us")


def app_and_socket(store, pipeline):
    codes = []
    pairing = Pairing(announce=codes.append)
    settings = load_settings().model_copy(update={"detections": "real"})
    app = create_app(settings, pairing, pipeline=pipeline, store=store)
    token = pairing.pair(codes[0])
    return app, lambda asgi=app: Socket(asgi, token, "glasses")


def item(entity_id):
    return ItemDetection(1, entity_id, "private recognition label", 0.93, BOX)


def test_where_log_sightings_sends_before_saving_and_skips_a_busy_save_across_connections(
    tmp_path, monkeypatch
):
    arrived, received = Event(), Event()
    start_save, release_save, end_saved = Event(), Event(), Event()
    now = [START]
    device = "synthetic-device-" + "x" * 200
    store = MemoryStore(tmp_path, clock=lambda: now[0])
    entity = store.add_entity("charger", "item")
    pipeline = Pipeline([item(entity.id)])
    run_pipeline = pipeline.process
    save = store.save_sighting

    def advance_time(frame, **kwargs):
        arrived.set()
        now[0] += timedelta(seconds=11)
        return run_pipeline(frame, **kwargs)

    def hold_first_save(*args, **kwargs):
        if not start_save.is_set():
            assert received.is_set(), "Saving started before detections were sent"
            start_save.set()
            assert release_save.wait(5)
        return save(*args, **kwargs)

    def signal_end(session_id, ended_at):
        end_session(session_id, ended_at)
        end_saved.set()

    monkeypatch.setattr(pipeline, "process", advance_time)
    monkeypatch.setattr(store, "save_sighting", hold_first_save)
    end_session = store.end_session
    monkeypatch.setattr(store, "end_session", signal_end)
    app, socket = app_and_socket(store, pipeline)

    async def observe_send(scope, receive, send):
        async def send_checked(message):
            await send(message)
            if message["type"] == "websocket.send" and json.loads(message["text"]).get("frame_id") == 1:
                received.set()

        await app(scope, receive, send_checked)

    async def run():
        async with app.router.lifespan_context(app):
            try:
                async with socket(observe_send) as first:
                    first.incoming.put_nowait(
                        {
                            "type": "websocket.receive",
                            "text": json.dumps({"type": "hello", "mode": "headset", "device": device}),
                        }
                    )
                    first.frame(1)
                    assert (await first.receive())["frame_id"] == 1
                    assert await asyncio.to_thread(start_save.wait, 2)
                    assert arrived.is_set()
                    assert store.list_sessions() == []
                async with socket() as second:
                    second.frame(2)
                    assert (await second.receive())["frame_id"] == 2
                    assert store.last_sighting(entity.id) is None
                    release_save.set()
                    assert await asyncio.to_thread(end_saved.wait, 2)
                    saved = store.last_sighting(entity.id)
                    assert saved.seen_at == START
                    (first_session,) = store.list_sessions()
                    assert first_session.started_at == START
                    assert first_session.ended_at == START + timedelta(seconds=11)
                    assert first_session.device == device[:100]
                    assert first_session.mode == "headset"
                    second.frame(3)
                    assert (await second.receive())["frame_id"] == 3
            finally:
                release_save.set()

    try:
        asyncio.run(run())
        with MemoryStore(tmp_path, clock=lambda: START) as reopened:
            sightings = reopened.list_sightings()
            assert [s.seen_at for s in sightings] == [START + timedelta(seconds=22), START]
            assert len({s.session_id for s in sightings}) == 2
            assert all(session.ended_at is not None for session in reopened.list_sessions())
    finally:
        store.close()


def test_reliable_demo_twice_live_save_failure_keeps_other_items_and_logs_only_the_kind(
    tmp_path, monkeypatch, caplog
):
    store = MemoryStore(tmp_path, clock=lambda: START)
    fail, first, second = [store.add_entity(name, "item") for name in ("private label", "first", "second")]
    pipeline = Pipeline([item(fail.id), item(first.id), item(999), item(second.id), item(None)])
    app, socket = app_and_socket(store, pipeline)
    saved = Event()
    save = store.save_sighting

    def fail_one(detection, **kwargs):
        if detection.entity_id == fail.id:
            raise OSError("private label and file name")
        result = save(detection, **kwargs)
        if detection.entity_id == second.id:
            saved.set()
        return result

    monkeypatch.setattr(store, "save_sighting", fail_one)

    async def run():
        async with app.router.lifespan_context(app), socket() as headset:
            headset.frame(1)
            result = await headset.receive()
            assert len(result["items"]) == 5
            assert result["items"][-1]["state"] == "unsure"
            assert await asyncio.to_thread(saved.wait, 2)
            pipeline.items = [item(None)]
            headset.frame(2)
            assert (await headset.receive())["frame_id"] == 2

    try:
        asyncio.run(run())
        assert "OSError" in caplog.text
        assert "private" not in caplog.text
        with MemoryStore(tmp_path, clock=lambda: START) as reopened:
            sightings = reopened.list_sightings()
            assert {s.entity_id for s in sightings} == {first.id, second.id}
            assert len({s.session_id for s in sightings}) == 1
            assert len({s.snapshot_path for s in sightings}) == 2
            assert all((tmp_path / s.snapshot_path).is_file() for s in sightings)
            assert len(list((tmp_path / "snapshots").rglob("*.jpg"))) == 2
    finally:
        store.close()


def test_privacy_no_video_stored_disconnection_before_detections_finishes_without_saving(tmp_path):
    store = MemoryStore(tmp_path, clock=lambda: START)
    entity = store.add_entity("charger", "item")
    app, socket = app_and_socket(store, Pipeline([item(entity.id)]))

    async def run():
        attempted, allow_send, returned = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def hold_send(scope, receive, send):
            async def delayed(message):
                if message["type"] == "websocket.send":
                    attempted.set()
                    await asyncio.wait_for(allow_send.wait(), 3)
                    returned.set()
                    return  # the disconnected peer did not receive this message
                await send(message)

            await app(scope, receive, delayed)

        async with app.router.lifespan_context(app):
            try:
                async with socket(hold_send) as headset:
                    headset.frame(1)
                    await asyncio.wait_for(attempted.wait(), 3)
            finally:
                allow_send.set()
            await asyncio.wait_for(returned.wait(), 3)

    try:
        asyncio.run(run())
        with MemoryStore(tmp_path, clock=lambda: START) as reopened:
            assert reopened.last_sighting(entity.id) is None
            assert reopened.list_sessions() == []
    finally:
        store.close()


def test_reliable_demo_twice_shutdown_waits_for_sighting_and_session_end(tmp_path, monkeypatch):
    store = MemoryStore(tmp_path, clock=lambda: START)
    entity = store.add_entity("charger", "item")
    app, socket = app_and_socket(store, Pipeline([item(entity.id)]))
    saving, release = Event(), Event()
    save = store.save_sighting

    def hold_save(*args, **kwargs):
        saving.set()
        assert release.wait(5)
        return save(*args, **kwargs)

    monkeypatch.setattr(store, "save_sighting", hold_save)

    async def run():
        lifespan = app.router.lifespan_context(app)
        await lifespan.__aenter__()
        began = asyncio.Event()

        async def shut_down():
            began.set()
            await lifespan.__aexit__(None, None, None)

        finish = None
        try:
            async with socket() as headset:
                headset.frame(1)
                assert (await headset.receive())["frame_id"] == 1
                assert await asyncio.to_thread(saving.wait, 2)
            finish = asyncio.create_task(shut_down())
            await asyncio.wait_for(began.wait(), 3)
            assert not finish.done()
        finally:
            release.set()
            if finish is None:
                await lifespan.__aexit__(None, None, None)
            else:
                await asyncio.wait_for(finish, 3)

    try:
        asyncio.run(run())
        with MemoryStore(tmp_path, clock=lambda: START) as reopened:
            sighting = reopened.last_sighting(entity.id)
            assert (tmp_path / sighting.snapshot_path).is_file()
            assert reopened.list_sessions()[0].ended_at == START
    finally:
        store.close()


def test_privacy_no_video_stored_unsure_picture_does_not_open_session(tmp_path):
    store = MemoryStore(tmp_path, clock=lambda: START)
    app, socket = app_and_socket(store, Pipeline([item(None)]))

    async def run():
        async with app.router.lifespan_context(app), socket() as headset:
            headset.frame(1)
            assert (await headset.receive())["items"][0]["state"] == "unsure"

    try:
        asyncio.run(run())
        with MemoryStore(tmp_path, clock=lambda: START) as reopened:
            assert reopened.list_sessions() == []
            assert reopened.list_sightings() == []
            assert not (tmp_path / "snapshots").exists()
    finally:
        store.close()


class PeoplePipeline(Pipeline):
    def __init__(self, items, people):
        super().__init__(items)
        self.people = people

    def process(self, frame, **kwargs):
        return FrameResult(self.items, "zen-ft", "us", people=self.people)


def test_faces_name_if_sure_mixed_saves_share_the_full_near_list_and_continue_after_failure(
    tmp_path, monkeypatch, caplog
):
    from zen_glasses.perception.faces import PersonDetection

    with MemoryStore(tmp_path, clock=lambda: START) as store:
        one, two = [store.add_entity(name, "item") for name in ("Bottle", "Keys")]
        person, other = [store.add_entity(name, "person") for name in ("Made-up person", "Other person")]
        items = [
            ItemDetection(1, one.id, one.name, 0.8, (0, 0, 0.2, 0.2)),
            ItemDetection(2, two.id, two.name, 0.8, (0.2, 0, 0.4, 0.2)),
            ItemDetection(3, None, None, 0.25, (0.4, 0, 0.6, 0.2)),
        ]
        people = [
            PersonDetection(4, person.id, person.name, 0.9, (0.6, 0, 0.8, 0.2), 1.0),
            PersonDetection(5, other.id, other.name, 0.85, (0.8, 0, 1, 0.2), 1.0),
            PersonDetection(6, None, "Private tentative name", 0.35, (0.8, 0.5, 1, 1)),
        ]
        pipeline = PeoplePipeline(items, people)
        app, socket = app_and_socket(store, pipeline)
        calls = []
        save = store.save_sighting

        def fail_middle(detection, **kwargs):
            calls.append((detection.entity_id, kwargs["model"], kwargs["others"]))
            if detection.entity_id == person.id:
                raise OSError("Private person and local path")
            return save(detection, **kwargs)

        monkeypatch.setattr(store, "save_sighting", fail_middle)

        async def run():
            async with app.router.lifespan_context(app), socket() as headset:
                headset.frame(1)
                answer = await headset.receive()
                assert [entry["track_id"] for entry in answer["items"]] == list(range(1, 7))
                assert answer["items"][2]["state"] == "unsure"
                assert answer["items"][5] == {
                    "track_id": 6,
                    "entity_id": None,
                    "label": None,
                    "type": "person",
                    "kind": None,
                    "confidence": 0,
                    "state": "unknown",
                    "box": [0.8, 0.5, 1, 1],
                }
                memory = app.state.reminders.memory
                await asyncio.wait_for(asyncio.wrap_future(memory.submit(lambda: None)), 3)
                assert [(id_, model) for id_, model, _ in calls] == [
                    (one.id, "zen-ft"),
                    (two.id, "zen-ft"),
                    (person.id, "sface"),
                    (other.id, "sface"),
                ]
                full = calls[0][2]
                assert [entry.entity_id for entry in full] == [one.id, two.id, person.id, other.id]
                assert all(others is full for _, _, others in calls)
                rows = store.list_sightings()
                assert {row.entity_id for row in rows} == {one.id, two.id, other.id}
                for row in rows:
                    assert set(row.other_entity_ids) == {one.id, two.id, person.id, other.id} - {
                        row.entity_id
                    }
                    assert (tmp_path / row.snapshot_path).is_file()
                assert len(list(tmp_path.glob("snapshots/*/*.jpg"))) == 3

        asyncio.run(run())
    assert "Memory save failed: OSError" in caplog.text
    assert "Private person and local path" not in caplog.text and "Private tentative name" not in caplog.text


def test_faces_name_if_sure_busy_person_save_starts_a_session_and_never_queues_later_pictures(
    tmp_path, monkeypatch
):
    from zen_glasses.api import live
    from zen_glasses.perception.faces import PersonDetection

    now = [START]
    monotonic = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: monotonic[0])
    release, saving, sent = Event(), Event(), Event()
    with MemoryStore(tmp_path, clock=lambda: now[0]) as store:
        people = [store.add_entity(name, "person") for name in ("Person A", "Person B")]
        pipeline = PeoplePipeline(
            [],
            [
                PersonDetection(index, entity.id, entity.name, 0.9, BOX, 0.0)
                for index, entity in enumerate(people, 1)
            ],
        )
        calls = []
        save = store.save_sighting

        def hold(detection, **kwargs):
            assert sent.is_set()
            calls.append((detection.entity_id, kwargs["seen_at"]))
            if not saving.is_set():
                saving.set()
                assert release.wait(5)
            return save(detection, **kwargs)

        monkeypatch.setattr(store, "save_sighting", hold)
        worker = live._FrameWorker(pipeline)
        monkeypatch.setattr(live, "_FrameWorker", lambda _: worker)
        app, socket = app_and_socket(store, pipeline)

        async def observe_send(scope, receive, send):
            async def checked(message):
                await send(message)
                if message["type"] == "websocket.send" and json.loads(message["text"]).get("frame_id") == 1:
                    sent.set()

            await app(scope, receive, checked)

        async def run():
            memory = app.state.reminders.memory
            async with app.router.lifespan_context(app):
                try:
                    async with socket(observe_send) as headset:
                        for frame_id, offset in enumerate((0, 11, 22), 1):
                            now[0] = START + timedelta(seconds=offset)
                            monotonic[0] = float(offset)
                            headset.frame(frame_id)
                            result = await headset.receive()
                            assert result["frame_id"] == frame_id
                            assert [entry["entity_id"] for entry in result["items"]] == [p.id for p in people]
                            await asyncio.wait_for(worker.job, 3)
                            if frame_id == 1:
                                assert await asyncio.to_thread(saving.wait, 3)
                        assert calls == [(people[0].id, START)]
                        assert store.list_sessions() == []
                        release.set()
                        await asyncio.wait_for(asyncio.wrap_future(memory.submit(lambda: None)), 3)
                        assert calls == [(person.id, START) for person in people]

                        now[0] = START + timedelta(seconds=33)
                        monotonic[0] = 33.0
                        headset.frame(4)
                        assert (await headset.receive())["frame_id"] == 4
                        await asyncio.wait_for(worker.job, 3)
                finally:
                    release.set()
                await asyncio.wait_for(asyncio.wrap_future(memory.submit(lambda: None)), 3)
                assert calls == [(person.id, time) for time in (START, now[0]) for person in people]
                (session,) = store.list_sessions()
                assert (session.started_at, session.ended_at, session.mode) == (START, now[0], "headset")
                assert len(store.list_sightings()) == 4

        asyncio.run(run())
