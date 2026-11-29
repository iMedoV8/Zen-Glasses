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
