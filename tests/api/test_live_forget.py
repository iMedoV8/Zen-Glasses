import asyncio
from math import cos, pi, sin
from threading import Event

import pytest


@pytest.fixture(autouse=True)
def no_heartbeat_between_answers(monkeypatch):
    # These tests read the answers in order. On a slow machine the one-second heartbeat arrives in between.
    # The heartbeat has its own tests in test_live.py and test_enrolment.py.
    from zen_glasses.api import live

    monkeypatch.setattr(live, "HEARTBEAT_SECONDS", 3600)
    monkeypatch.setattr(live, "AUDIENCE_HEARTBEAT_SECONDS", 3600)


async def _wait_thread(event):
    assert await asyncio.to_thread(event.wait, 3)


@pytest.mark.parametrize("change", ["create", "patch"])
def test_forget_delete_all_waits_for_saved_reminder_change_and_drops_late_delivery(
    reminder_brain, monkeypatch, change
):
    from zen_glasses.api.live import _Audience
    from zen_glasses.reminders.records import Delivery

    brain = reminder_brain
    other = brain.store.add_entity("Other item", "item")
    keep = brain.store.create_reminder(other.id, "Keep it")
    old = brain.store.create_reminder(brain.item.id, "Old") if change == "patch" else None
    committed, release = Event(), Event()
    method = f"{change}_reminder"
    original = getattr(brain.store, method)

    def hold_after_save(*args, **kwargs):
        row = original(*args, **kwargs)
        committed.set()
        assert release.wait(5)
        return row

    monkeypatch.setattr(brain.store, method, hold_after_save)
    brain.build()

    async def run():
        async with brain.app.router.lifespan_context(brain.app):
            service = brain.app.state.reminders
            page = _Audience()
            service.notify_change = page.remove_reminder
            waiting = asyncio.Event()
            cleaned = asyncio.Event()
            request = asyncio.create_task(
                service.create(brain.item.id, "New", False)
                if change == "create"
                else service.patch(old.id, text="Edited")
            )

            async def forget():
                waiting.set()
                async with service._change_lock:
                    (row,) = [
                        entry for entry in brain.store.list_reminders() if entry.entity_id == brain.item.id
                    ]
                    assert service.engine.is_current(row)
                    assert service.engine.begin(row)
                    delivery = Delivery(row.id, row.revision, "2026-11-29T08:12:00.000000Z")
                    service._unsaved[row.id] = delivery
                    service._unsaved[keep.id] = Delivery(keep.id, keep.revision, delivery.delivered_at)
                    for reminder in (row, keep):
                        page.reminder({"reminder_id": reminder.id})
                    result = await asyncio.wrap_future(
                        service.memory.submit(lambda: brain.store.forget(brain.item.id))
                    )
                    service.forget(brain.item.id, result.reminder_ids)
                    service.finish(row, True)
                    cleaned.set()
                    return row

            deletion = None
            try:
                await _wait_thread(committed)
                deletion = asyncio.create_task(service.run_change(forget))
                await asyncio.wait_for(waiting.wait(), 3)
                assert not cleaned.is_set()
            finally:
                release.set()
                await asyncio.wait_for(request, 3)
            row = await asyncio.wait_for(deletion, 3)
            assert cleaned.is_set()
            assert not service.engine.is_current(row)
            assert set(service._unsaved) == {keep.id}
            assert list(page._reminders) == [{"reminder_id": keep.id}]
            assert brain.store.list_reminders() == [keep]

    asyncio.run(run())


class _Detector:
    def __init__(self):
        self.prompts = []
        self.boxes = [("bottle", (0, 0, 120, 120))]

    def set_prompts(self, prompts):
        self.prompts = prompts

    def detect(self, _frame):
        return [
            {"box": box, "prompt": word, "conf": 0.95} for word, box in self.boxes if word in self.prompts
        ]


def _pipeline():
    from test_recognition import Embedder

    from zen_glasses.perception.matcher import ObjectMatcher
    from zen_glasses.perception.pipeline import PerceptionPipeline

    return PerceptionPipeline(
        _Detector(),
        {
            "trained": ObjectMatcher(Embedder("trained", [1, 0]), 0.8, "us", "cpu", "trained-key"),
            "untrained": ObjectMatcher(Embedder("frozen", [0, 1]), 0.8, "pretrained", "cpu", "frozen-key"),
        },
    )


def _show_item_view(pipeline, view):
    for model in pipeline.models.values():
        angle = view * 0.4 + (0 if model.trained_by == "us" else pi / 2)
        model.embedder.fingerprint = [cos(angle), sin(angle)]


def _picture():
    import numpy as np

    return np.random.default_rng(306).integers(0, 256, (128, 128, 3), dtype=np.uint8)


def _live_services(store, pipeline=None, *, teaching=False):
    from zen_glasses.api.live_forget import LiveForget
    from zen_glasses.api.live_memory import LiveMemory
    from zen_glasses.api.live_reminders import LiveReminders
    from zen_glasses.enrolment.items import ItemEnrolments

    memory = LiveMemory(store)
    reminders = LiveReminders(memory, 0)
    enrolments = ItemEnrolments(pipeline, store, memory.save_enrolment, clock=lambda: 0) if teaching else None
    return LiveForget(memory, reminders, pipeline, enrolments), memory, reminders, enrolments


async def _close_services(memory, reminders, teaching=None):
    await reminders.close()
    if teaching is not None:
        await teaching.close()
    await asyncio.to_thread(memory.close)


def test_forget_delete_all_orders_jobs_and_releases_reminder_lock_during_files(reminder_brain, monkeypatch):
    from threading import get_ident

    brain = reminder_brain
    other = brain.store.add_entity("Other item", "item")
    original_forget = brain.store.forget
    cleanup = brain.store._clean_up_files
    deleting, release = Event(), Event()

    async def run():
        pipeline = _pipeline()
        service, memory, reminders, _ = _live_services(brain.store, pipeline)
        loop_thread = get_ident()
        order = []
        memory_threads = []

        def save(entity_id):
            assert service.busy and reminders._change_lock.locked()
            memory_threads.append(get_ident())
            order.append(("db", entity_id))
            return original_forget(entity_id)

        def clear_pipeline(entity_id):
            assert brain.store.get_entity(entity_id) is None
            assert get_ident() == memory_threads[-1]
            order.append(("pipeline", entity_id))

        def clear_audience():
            assert get_ident() == loop_thread
            assert service.busy and reminders._change_lock.locked()
            assert service.version in (1, 2)
            order.append(("audience", service.version))

        def files(paths):
            assert get_ident() == memory_threads[-1]
            assert not service.busy and not reminders._change_lock.locked()
            order.append(("files", service.version))
            deleting.set()
            assert release.wait(5)
            return cleanup(paths)

        def words():
            assert get_ident() not in {loop_thread, *memory_threads}
            order.append(("words", service.version))

        monkeypatch.setattr(brain.store, "forget", save)
        monkeypatch.setattr(brain.store, "_clean_up_files", files)
        monkeypatch.setattr(pipeline, "forget", clear_pipeline)
        monkeypatch.setattr(pipeline, "refresh_prompts", words)
        service.clear_audience = clear_audience
        entered = asyncio.Event()

        async def second():
            entered.set()
            return await service.forget(other.id)

        first = asyncio.create_task(service.forget(brain.item.id))
        following = None
        try:
            await _wait_thread(deleting)
            following = asyncio.create_task(second())
            await asyncio.wait_for(entered.wait(), 3)
            assert not following.done()
            async with reminders._change_lock:
                assert brain.store.get_entity(other.id) == other
        finally:
            release.set()
            await _close_services(memory, reminders)

        assert (await first).counts["entities"] == 1
        assert (await following).files == {"deleted": 0, "missing": 0, "left": 0}
        assert order == [
            ("db", brain.item.id),
            ("pipeline", brain.item.id),
            ("audience", 1),
            ("files", 1),
            ("words", 1),
            ("db", other.id),
            ("pipeline", other.id),
            ("audience", 2),
            ("files", 2),
            ("words", 2),
        ]

    asyncio.run(run())


@pytest.mark.parametrize("target", ["item", "all"])
@pytest.mark.parametrize("stage", ["before", "after"])
def test_forget_delete_all_teaching_save_cannot_restore_rows_galleries_or_results(
    reminder_brain, monkeypatch, target, stage
):
    from zen_glasses.enrolment.items import FORGOTTEN

    brain = reminder_brain
    existing = brain.store.add_entity("Bottle", "item", kind="bottle")
    pipeline = _pipeline()
    picture = _picture()
    save = brain.store.save_examples
    waiting, release = Event(), Event()
    clear = pipeline.clear_capture
    capture_cleared = Event()

    def pause(*args, **kwargs):
        if stage == "after":
            saved = save(*args, **kwargs)
        waiting.set()
        assert release.wait(5)
        return saved if stage == "after" else save(*args, **kwargs)

    def clear_capture(*args, **kwargs):
        clear(*args, **kwargs)
        capture_cleared.set()

    monkeypatch.setattr(brain.store, "save_examples", pause)
    monkeypatch.setattr(pipeline, "clear_capture", clear_capture)

    async def run():
        service, memory, reminders, teaching = _live_services(brain.store, pipeline, teaching=True)
        name = existing.name if target == "item" else "New bottle"
        seen = []
        teaching.notify = seen.append
        original_submit = memory.submit
        submitted = asyncio.Event()

        def observe_submit(work):
            if service.busy:
                assert teaching._active is None
                submitted.set()
            return original_submit(work)

        monkeypatch.setattr(memory, "submit", observe_submit)
        request = None
        try:
            status = await teaching.start(name, "item", add_to_existing=target == "item")
            for view in range(10):
                _show_item_view(pipeline, view)
                teaching.picture(pipeline.process(picture).teaching)
            await _wait_thread(waiting)
            request = asyncio.create_task(service.forget(existing.id if target == "item" else None))
            await asyncio.wait_for(submitted.wait(), 3)
            await _wait_thread(capture_cleared)
            assert pipeline.detector.prompts == ["bottle"]
            assert teaching.get(status.id) is None
            assert service.busy
            if target == "all":
                assert not teaching.start_allowed()
            release.set()
            assert (await asyncio.wait_for(request, 3)).counts["entities"] >= 1
            assert teaching.start_allowed()
            assert teaching.get(status.id) is None
            assert brain.store.get_entity_by_name(name) is None
            assert all(model.gallery.best_match([1, 0]) == (None, 0) for model in pipeline.models.values())
            statuses = [entry.status for entry in seen]
            assert set(statuses[:-2]) == {"collecting"}
            assert statuses[-2:] == ["saving", "failed"]
            final = seen[-1]
            assert (final.id, final.message, final.entity_id) == (status.id, FORGOTTEN, None)
            assert name not in repr(final)
            assert not list(brain.data.glob("examples/*/*.jpg"))
        finally:
            release.set()
            await _close_services(memory, reminders, teaching)
            if request is not None:
                await asyncio.gather(request, return_exceptions=True)

    asyncio.run(run())


def _detection(entity):
    from zen_glasses.api.messages import DetectionItem, Detections

    return Detections(
        frame_id=1,
        latency_ms=0,
        items=[
            DetectionItem(
                track_id=1,
                entity_id=entity.id,
                label=entity.name,
                type="item",
                confidence=0.9,
                state="confirmed",
                box=[0, 0, 1, 1],
            ),
        ],
    )


@pytest.mark.parametrize("reuse_for_external", [False, True])
def test_forget_delete_all_connected_headset_starts_new_session_and_ends_only_its_own(
    reminder_brain, reuse_for_external
):
    from datetime import timedelta

    from zen_glasses.api.live_memory import LiveSession
    from zen_glasses.memory.store import NewSession, SeenItem

    brain = reminder_brain
    other = brain.store.add_entity("Other item", "item")
    picture = _picture()

    async def run():
        service, memory, reminders, _ = _live_services(brain.store)
        session = LiveSession(brain.wall)
        try:
            memory.save_after_send(session, "Headset", picture, _detection(brain.item), "demo", brain.wall)
            await asyncio.wrap_future(memory.submit(lambda: None))
            old_id = session.id
            assert old_id is not None
            assert (await service.forget(brain.item.id)).counts["sessions"] == 1
            assert session.id is None
            if reuse_for_external:
                external = brain.store.save_sighting(
                    SeenItem(other.id, 1, (0, 0, 1, 1)),
                    frame=picture,
                    seen_at=brain.wall,
                    session=NewSession("Laptop", "laptop", brain.wall),
                    model="test",
                )
                assert external.session_id == old_id
            seen_at = brain.wall + timedelta(seconds=11)
            memory.save_after_send(session, "Headset", picture, _detection(other), "demo", seen_at)
            await asyncio.wrap_future(memory.submit(lambda: None))
            ended = seen_at + timedelta(seconds=1)
            memory.disconnect(session, ended)
            await asyncio.wrap_future(memory.submit(lambda: None))
            sessions = {row.device: row for row in brain.store.list_sessions()}
            assert sessions["Headset"].ended_at == ended
            if reuse_for_external:
                assert sessions["Laptop"].ended_at is None
            else:
                assert sessions["Headset"].id == old_id
        finally:
            await _close_services(memory, reminders)

    asyncio.run(run())


def test_forget_delete_all_failed_job_preserves_recognition_and_stops_teaching(reminder_brain):
    import sqlite3

    brain = reminder_brain
    item = brain.store.add_entity("Bottle", "item", kind="bottle")
    picture = _picture()
    pipeline = _pipeline()
    pipeline.add_item(item.id, item.name, item.kind, [picture])
    brain.store._db.execute(
        "CREATE TRIGGER refuse_delete BEFORE DELETE ON entity "
        "BEGIN SELECT RAISE(ABORT, 'private details'); END"
    )

    async def run():
        service, memory, reminders, teaching = _live_services(brain.store, pipeline, teaching=True)
        try:
            status = await teaching.start(item.name, "item", add_to_existing=True)
            with pytest.raises(sqlite3.IntegrityError):
                await service.forget(item.id)
            assert not service.busy and service.version == 0
            assert brain.store.get_entity(item.id) == item
            assert teaching.get(status.id) is None
            for time in range(3):
                result = pipeline.process(picture, arrived_at=time)
            assert result.items[0].label == item.name
            assert result.teaching is None
        finally:
            await _close_services(memory, reminders, teaching)

    asyncio.run(run())


def test_forget_delete_all_no_models_finishes_after_client_cancels_and_shutdown_waits(
    reminder_brain, monkeypatch
):
    brain = reminder_brain
    original = brain.store.forget
    pending, release = Event(), Event()

    def pause(entity_id):
        pending.set()
        assert release.wait(5)
        return original(entity_id)

    monkeypatch.setattr(brain.store, "forget", pause)

    async def run():
        service, memory, reminders, _ = _live_services(brain.store)
        stopping = asyncio.Event()

        async def stop():
            stopping.set()
            await _close_services(memory, reminders)

        request = asyncio.create_task(service.forget(brain.item.id))
        shutdown = None
        try:
            await _wait_thread(pending)
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request
            shutdown = asyncio.create_task(stop())
            await asyncio.wait_for(stopping.wait(), 3)
            assert not shutdown.done() and brain.store.is_open
            with pytest.raises(RuntimeError, match="closing"):
                await service.forget(None)
        finally:
            release.set()
            if shutdown is None:
                await _close_services(memory, reminders)
            else:
                await asyncio.wait_for(shutdown, 3)
        assert service.version == 1 and not brain.store.is_open

    asyncio.run(run())


def _drawn_jpeg():
    from base64 import b64encode
    from io import BytesIO

    from PIL import Image

    out = BytesIO()
    Image.fromarray(_picture()).save(out, "JPEG")
    return b64encode(out.getvalue()).decode()


def _websockets(brain, service, memory, reminders, teaching, pipeline, monkeypatch):
    from fastapi import FastAPI
    from test_recognition import Socket

    from zen_glasses.api import live
    from zen_glasses.config import load_settings

    worker = live._FrameWorker(pipeline)
    monkeypatch.setattr(live, "_FrameWorker", lambda _: worker)
    app = FastAPI()
    settings = load_settings().model_copy(update={"detections": "real"})
    app.include_router(
        live.create_live_router(settings, pipeline, memory, teaching, reminders, forget=service)
    )
    return app, worker, lambda role="glasses", wrapped=app: Socket(wrapped, "synthetic", role)


def _confirmed_result(pipeline, update=None):
    from zen_glasses.perception.pipeline import FrameResult, ItemDetection

    items = [
        ItemDetection(i, entity_id, entry.name, 0.99, (0, 0, 1, 1), 0)
        for i, (entity_id, entry) in enumerate(pipeline._items.items(), 1)
    ]
    return FrameResult(items, "synthetic", "us", update)


def _is_collecting(message, enrolment_id):
    return (
        message["type"] == "enrolment" and message["id"] == enrolment_id and message["status"] == "collecting"
    )


async def _receive_after_collecting(socket, enrolment_id):
    async with asyncio.timeout(3):
        while True:
            message = await socket.receive()
            if not _is_collecting(message, enrolment_id):
                return message


@pytest.mark.parametrize("paused", ["recognition", "send_lock"])
def test_forget_delete_all_older_picture_gets_one_empty_answer_but_can_teach_another_item(
    reminder_brain, monkeypatch, paused
):
    import json

    brain = reminder_brain
    other = brain.store.add_entity("Keep bottle", "item", kind="bottle")
    reminder = brain.store.create_reminder(other.id, "Keep this")
    pipeline = _pipeline()
    for item in (brain.item, other):
        pipeline.add_item(item.id, item.name, "bottle", [_picture()])
    recognizing, release_recognition = Event(), Event()
    process = pipeline.process

    def frame_result(picture, *, arrived_at):
        update = process(picture, arrived_at=arrived_at).teaching
        result = _confirmed_result(pipeline, update)
        if paused == "recognition" and not recognizing.is_set():
            recognizing.set()
            assert release_recognition.wait(5)
        return result

    monkeypatch.setattr(pipeline, "process", frame_result)

    async def run():
        service, memory, reminders, teaching = _live_services(brain.store, pipeline, teaching=True)
        await reminders.load()
        app, worker, socket = _websockets(brain, service, memory, reminders, teaching, pipeline, monkeypatch)
        send_started, release_send, worked = asyncio.Event(), asyncio.Event(), asyncio.Event()
        on_picture = teaching.picture

        def picture(update):
            on_picture(update)
            worked.set()

        monkeypatch.setattr(teaching, "picture", picture)

        async def hold_status(scope, receive, send):
            async def deliver(message):
                if message["type"] == "websocket.send" and json.loads(message["text"])["type"] == "enrolment":
                    send_started.set()
                    await asyncio.wait_for(release_send.wait(), 5)
                await send(message)

            await app(scope, receive, deliver)

        try:
            async with socket("audience") as page, socket(wrapped=hold_status) as headset:
                try:
                    status = await teaching.start(other.name, "item", add_to_existing=True)
                    await asyncio.wait_for(send_started.wait(), 3)
                    if paused == "recognition":
                        release_send.set()
                        assert (await headset.receive())["type"] == "enrolment"
                    brain.now = 1
                    headset.frame(1, _drawn_jpeg())
                    if paused == "recognition":
                        await _wait_thread(recognizing)
                    else:
                        await asyncio.wait_for(worked.wait(), 3)
                    assert (await service.forget(brain.item.id)).counts["entities"] == 1
                finally:
                    release_send.set()
                    release_recognition.set()

                if paused == "send_lock":
                    assert (await headset.receive())["type"] == "enrolment"
                answer = await _receive_after_collecting(headset, status.id)
                assert answer["type"] == "detections" and answer["frame_id"] == 1 and answer["items"] == []
                await asyncio.wait_for(worker.job, 3)
                # Only the unrelated item's teaching updates may accompany the empty answer.
                assert (await page.receive())["type"] == "enrolment"
                for connection in (headset, page):
                    while not connection.outgoing.empty():
                        assert _is_collecting(await connection.receive(), status.id)
                await asyncio.wrap_future(memory.submit(lambda: None))
                assert brain.store.list_sightings() == []
                assert brain.store.list_reminders() == [reminder]
                assert reminders.engine._last_confirmed == {}
                assert teaching.get(status.id).collected == 1

                brain.now = 2
                _show_item_view(pipeline, 1)
                headset.frame(2, _drawn_jpeg())
                fresh = await _receive_after_collecting(headset, status.id)
                assert (fresh["type"], fresh["frame_id"]) == ("detections", 2)
                assert [item["entity_id"] for item in fresh["items"]] == [other.id]
                assert (await headset.receive())["reminder_id"] == reminder.id
                fresh_audience = await _receive_after_collecting(page, status.id)
                assert (fresh_audience["type"], fresh_audience["frame_id"]) == ("detections", 2)
        finally:
            release_send.set()
            release_recognition.set()
            await _close_services(memory, reminders, teaching)

    asyncio.run(run())


def test_forget_delete_all_includes_an_earlier_sighting_save_and_suppresses_new_saves(
    reminder_brain, monkeypatch
):
    brain = reminder_brain
    pipeline = _pipeline()
    pipeline.add_item(brain.item.id, brain.item.name, "bottle", [_picture()])
    monkeypatch.setattr(pipeline, "process", lambda _picture, **_: _confirmed_result(pipeline))
    saving, release = Event(), Event()
    save = brain.store.save_sighting
    saves = []

    def hold(*args, **kwargs):
        saves.append(args[0].entity_id)
        saving.set()
        assert release.wait(5)
        return save(*args, **kwargs)

    monkeypatch.setattr(brain.store, "save_sighting", hold)

    async def run():
        service, memory, reminders, _ = _live_services(brain.store, pipeline)
        _, worker, socket = _websockets(brain, service, memory, reminders, None, pipeline, monkeypatch)
        submitted = asyncio.Event()
        submit = memory.submit

        def observe(work):
            future = submit(work)
            if service.busy:
                submitted.set()
            return future

        monkeypatch.setattr(memory, "submit", observe)
        forget = None
        try:
            async with socket() as headset:
                try:
                    brain.now = 1
                    headset.frame(1)
                    assert (await headset.receive())["items"][0]["entity_id"] == brain.item.id
                    await _wait_thread(saving)
                    await asyncio.wait_for(worker.job, 3)
                    forget = asyncio.create_task(service.forget(brain.item.id))
                    await asyncio.wait_for(submitted.wait(), 3)

                    brain.now = 2
                    headset.frame(2)
                    answer = await headset.receive()
                    assert answer["frame_id"] == 2 and answer["items"] == []
                    await asyncio.wait_for(worker.job, 3)
                    assert headset.outgoing.empty()
                    assert saves == [brain.item.id]
                finally:
                    release.set()
                report = await asyncio.wait_for(forget, 3)
                assert report.counts["sightings"] == 1
                assert report.files["deleted"] == 1
                assert brain.store.list_sessions() == [] and brain.store.list_sightings() == []
        finally:
            release.set()
            await _close_services(memory, reminders)
            if forget is not None:
                await asyncio.gather(forget, return_exceptions=True)

    asyncio.run(run())


def test_forget_delete_all_stops_old_audience_batch_and_pictures_still_work_during_file_delete(
    reminder_brain, monkeypatch
):
    import json

    brain = reminder_brain
    other = brain.store.add_entity("Keep", "item")
    pipeline = _pipeline()
    for item in (brain.item, other):
        pipeline.add_item(item.id, item.name, "bottle", [_picture()])
    monkeypatch.setattr(pipeline, "process", lambda _picture, **_: _confirmed_result(pipeline))
    deleting, release_files = Event(), Event()
    cleanup = brain.store._clean_up_files

    def hold_files(paths):
        deleting.set()
        assert release_files.wait(5)
        return cleanup(paths)

    monkeypatch.setattr(brain.store, "_clean_up_files", hold_files)

    async def run():
        service, memory, reminders, _ = _live_services(brain.store, pipeline)
        app, worker, socket = _websockets(brain, service, memory, reminders, None, pipeline, monkeypatch)
        sending, release_page = asyncio.Event(), asyncio.Event()

        async def hold_page(scope, receive, send):
            async def deliver(message):
                if message["type"] == "websocket.send":
                    payload = json.loads(message["text"])
                    if payload["type"] == "detections" and payload["frame_id"] == 1:
                        sending.set()
                        await asyncio.wait_for(release_page.wait(), 5)
                await send(message)

            await app(scope, receive, deliver)

        forget = None
        try:
            async with socket("audience", hold_page) as page, socket() as headset:
                try:
                    brain.now = 1
                    headset.frame(1)
                    assert len((await headset.receive())["items"]) == 2
                    await asyncio.wait_for(sending.wait(), 3)
                    await asyncio.wait_for(worker.job, 3)
                    forget = asyncio.create_task(service.forget(brain.item.id))
                    await _wait_thread(deleting)
                    assert not forget.done() and not reminders._change_lock.locked()

                    brain.now = 2
                    headset.frame(2)
                    assert [item["entity_id"] for item in (await headset.receive())["items"]] == [other.id]
                    release_page.set()
                    assert (await page.receive())["frame_id"] == 1  # The send had already started.
                    fresh = await page.receive()
                    assert (fresh["type"], fresh["frame_id"]) == ("detections", 2)
                    assert (await page.receive())["frame_id"] == 2
                    assert not forget.done()
                finally:
                    release_page.set()
                    release_files.set()
                assert (await asyncio.wait_for(forget, 3)).counts["entities"] == 1
        finally:
            release_page.set()
            release_files.set()
            await _close_services(memory, reminders)
            if forget is not None:
                await asyncio.gather(forget, return_exceptions=True)

    asyncio.run(run())


def test_forget_delete_all_failed_save_leaves_next_headset_picture_usable(reminder_brain, monkeypatch):
    import sqlite3

    brain = reminder_brain
    pipeline = _pipeline()
    pipeline.add_item(brain.item.id, brain.item.name, "bottle", [_picture()])
    monkeypatch.setattr(pipeline, "process", lambda _picture, **_: _confirmed_result(pipeline))

    def fail(_entity):
        raise sqlite3.OperationalError("private database error")

    monkeypatch.setattr(brain.store, "forget", fail)

    async def run():
        service, memory, reminders, _ = _live_services(brain.store, pipeline)
        _, _, socket = _websockets(brain, service, memory, reminders, None, pipeline, monkeypatch)
        try:
            async with socket() as headset:
                with pytest.raises(sqlite3.OperationalError):
                    await service.forget(brain.item.id)
                brain.now = 1
                headset.frame(1)
                assert (await headset.receive())["items"][0]["entity_id"] == brain.item.id
        finally:
            await _close_services(memory, reminders)

    asyncio.run(run())


RESET = "/api/admin/forget-everything"
PERSON_NOTICE = (
    "They may still be visible in pictures where the app did not recognise them. "
    "Snapshots are deleted at the first brain start after 7 days. "
    "Teaching close-ups are kept until their item is forgotten."
)


def _forget_url(entity_id):
    return f"/api/entities/{entity_id}"


def test_forget_delete_all_views_from_every_teaching(reminder_brain):
    from io import BytesIO

    from PIL import Image

    brain = reminder_brain
    item_id = None
    for color in ("red", "blue"):
        jpeg = BytesIO()
        Image.new("RGB", (256, 256), color).save(jpeg, "JPEG")
        examples = [(jpeg.getvalue(), {"verified": ("trained", b"vector")})] * 10
        item = brain.store.save_examples("Bottle", "bottle", item_id, examples)
        item_id = item.id

    rows = brain.store.example_rows(item.id)
    paths = {brain.data / row["closeup_path"] for row in rows}
    assert len(rows) == len(paths) == 20
    assert all(path.is_file() for path in paths)
    brain.build()

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            report = await client.delete(_forget_url(item.id), params={"confirm": "true"}, headers=brain.auth)
            assert report.status_code == 200
            assert report.json()["files"] == {"deleted": 20, "missing": 0, "left": 0}
            assert brain.store.get_entity(item.id) is None
            assert brain.store.example_rows(item.id) == []
            assert all(not path.exists() for path in paths)
            assert not list(brain.data.glob("examples/*/*.jpg"))

    asyncio.run(run())


def _save_sighting(store, item, *others, now=None, session=None):
    from zen_glasses.memory.store import NewSession, SeenItem

    now = store.clock() if now is None else now
    return store.save_sighting(
        SeenItem(item.id, 0.9, (0, 0, 1, 1)),
        frame=_picture(),
        seen_at=now,
        model="synthetic",
        session=NewSession("Synthetic headset", "headset", now) if session is None else session,
        others=tuple(SeenItem(other.id, 0.9, (0, 0, 1, 1)) for other in others),
    )


@pytest.mark.parametrize("method", ["DELETE", "POST"])
def test_forget_by_name_requires_pairing_and_exact_query_confirmation(reminder_brain, method):
    brain = reminder_brain
    saved = _save_sighting(brain.store, brain.item)
    reminder = brain.store.create_reminder(brain.item.id, "Private reminder")
    url = _forget_url(brain.item.id) if method == "DELETE" else RESET
    brain.build()

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            unauthenticated = await client.request(method, url + "?confirm=true")
            assert unauthenticated.status_code == 401
            assert unauthenticated.json()["error"]["code"] == "NOT_PAIRED"
            expected = {
                "error": {
                    "code": "CONFIRMATION_REQUIRED",
                    "message": "Confirm before forgetting.",
                    "details": {
                        "name": brain.item.name if method == "DELETE" else None,
                        "type": "item" if method == "DELETE" else None,
                        "counts": {
                            "entities": 1,
                            "fingerprints": 0,
                            "sightings": 1,
                            "reminders": 1,
                            "files": 1,
                            "other_sightings_without_picture": 0,
                        },
                        "notice": None,
                    },
                },
            }
            for suffix in (
                "",
                "?confirm=false",
                "?confirm=1",
                "?confirm=TRUE",
                "?confirmed=true",
                "?confirm=true&confirm=false",
                "?confirm=true&confirm=true",
            ):
                response = await client.request(method, url + suffix, headers=brain.auth)
                assert response.status_code == 409
                assert response.headers["cache-control"] == "no-store"
                assert response.json() == expected
            body_only = await client.request(method, url, headers=brain.auth, json={"confirm": True})
            assert body_only.status_code == 409 and body_only.json() == expected
            assert brain.store.get_entity(brain.item.id) == brain.item
            assert brain.store.last_sighting(brain.item.id) == saved
            report = await client.request(method, url + "?confirm=true", headers=brain.auth)
            assert report.status_code == 200
            assert report.json() == {
                "status": "finished",
                "notice": None,
                "counts": {
                    "entities": 1,
                    "fingerprints": 0,
                    "sightings": 1,
                    "reminders": 1,
                    "sessions": 1,
                    "other_sightings_without_picture": 0,
                },
                "files": {"deleted": 1, "missing": 0, "left": 0},
            }
            for secret in (brain.item.name, reminder.text, saved.snapshot_path):
                assert secret not in report.text
            again = await client.request(method, url + "?confirm=true", headers=brain.auth)
            if method == "DELETE":
                assert again.status_code == 404 and again.json()["error"]["code"] == "ENTITY_NOT_FOUND"
            else:
                assert again.status_code == 200 and all(
                    value == 0 for value in again.json()["counts"].values()
                )

    asyncio.run(run())


def test_forget_by_name_invalid_missing_and_unavailable_memory_errors_are_generic(reminder_brain):
    brain = reminder_brain
    brain.build(recognition=False)

    async def run():
        async with brain.client() as client:
            for bad_id in ("0", "-1", "0001", "1.0", "9223372036854775808", "private-name"):
                result = await client.delete(_forget_url(bad_id) + "?confirm=true", headers=brain.auth)
                assert result.status_code == 422
                assert result.json()["error"]["code"] == "VALIDATION_ERROR"
            for query in ("", "?confirm=true"):
                result = await client.delete(_forget_url(999) + query, headers=brain.auth)
                assert result.status_code == 404 and result.json()["error"]["code"] == "ENTITY_NOT_FOUND"
        brain.build(mode="fake")
        async with brain.client() as client:
            for method, url in (("DELETE", _forget_url(brain.item.id)), ("POST", RESET)):
                for query in ("", "?confirm=true"):
                    response = await client.request(method, url + query, headers=brain.auth)
                    assert response.status_code == 503
                    assert response.json()["error"]["code"] == "MODEL_NOT_READY"

    asyncio.run(run())


def test_forget_by_name_person_notice_files_left_and_safe_error_bodies(reminder_brain, monkeypatch, caplog):
    import sqlite3

    from zen_glasses.memory import snapshots

    brain = reminder_brain
    person = brain.store.add_entity("Private person", "person")
    nearby = _save_sighting(brain.store, brain.item, person)
    file = brain.data / nearby.snapshot_path
    unlink = snapshots.os.unlink
    forget = brain.store.forget
    brain.build(recognition=False)

    def fail(path, *args, **kwargs):
        if path == file:
            raise PermissionError(str(file))
        return unlink(path, *args, **kwargs)

    def fail_save(_):
        raise sqlite3.OperationalError(f"{person.name} {file}")

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            url = _forget_url(person.id)
            question = await client.delete(url, headers=brain.auth)
            assert question.status_code == 409
            assert question.json()["error"]["details"] == {
                "type": "person",
                "name": person.name,
                "notice": PERSON_NOTICE,
                "counts": {
                    "entities": 1,
                    "fingerprints": 0,
                    "sightings": 0,
                    "reminders": 0,
                    "files": 1,
                    "other_sightings_without_picture": 1,
                },
            }
            monkeypatch.setattr(brain.store, "forget", fail_save)
            failed = await client.delete(url + "?confirm=true", headers=brain.auth)
            assert failed.status_code == 503
            assert failed.json()["error"]["code"] == "MODEL_NOT_READY"
            assert brain.store.get_entity(person.id) == person and file.is_file()

            monkeypatch.setattr(brain.store, "forget", forget)
            with monkeypatch.context() as patch:
                patch.setattr(snapshots.os, "unlink", fail)
                response = await client.delete(url + "?confirm=true", headers=brain.auth)
            assert response.status_code == 200, response.text
            assert response.json() == {
                "status": "files_left",
                "notice": PERSON_NOTICE,
                "counts": {
                    "entities": 1,
                    "fingerprints": 0,
                    "sightings": 0,
                    "reminders": 0,
                    "sessions": 0,
                    "other_sightings_without_picture": 1,
                },
                "files": {"deleted": 0, "missing": 0, "left": 1},
            }
            assert file.is_file()
            old_picture = await client.get(f"/api/{nearby.snapshot_path}", headers=brain.auth)
            assert old_picture.status_code == 404
            for secret in (person.name, brain.item.name, file.name):
                assert all(secret not in text for text in (failed.text, response.text, caplog.text))
            assert "OperationalError" in caplog.text and "PermissionError" in caplog.text

    asyncio.run(run())


def test_forget_failed_database_save_does_not_restore_or_notify_teaching_twice(reminder_brain, monkeypatch):
    import sqlite3

    from zen_glasses.enrolment.items import FORGOTTEN

    store = reminder_brain.store
    item = store.add_entity("Private practice bottle", "item", kind="bottle")

    def fail(_entity_id):
        raise sqlite3.OperationalError("simulated failure")

    monkeypatch.setattr(store, "forget", fail)

    async def run():
        service, memory, reminders, teaching = _live_services(store, _pipeline(), teaching=True)
        updates = []
        teaching.notify = updates.append
        try:
            status = await teaching.start(item.name, "item", add_to_existing=True)
            with pytest.raises(sqlite3.OperationalError, match="simulated failure"):
                await service.forget(item.id)
            assert [entry.status for entry in updates] == ["collecting", "failed"]
            final = updates[-1]
            assert (final.id, final.message, final.entity_id) == (status.id, FORGOTTEN, None)
            assert item.name not in repr(final)
            assert teaching.get(status.id) is None
            assert store.get_entity(item.id) == item
        finally:
            await _close_services(memory, reminders, teaching)

    asyncio.run(run())


def test_forget_delete_all(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta
    from io import BytesIO

    import httpx
    import numpy as np
    from PIL import Image
    from test_recognition import Socket

    from zen_glasses.api import live
    from zen_glasses.api.app import create_app
    from zen_glasses.api.pairing import Pairing
    from zen_glasses.config import load_settings
    from zen_glasses.enrolment.items import FORGOTTEN
    from zen_glasses.memory.database import VERSION_SEVEN_COLUMNS
    from zen_glasses.memory.store import MemoryStore, utc_text

    now = datetime(2026, 12, 1, 12, tzinfo=UTC)
    arrival = [0.0]
    frame_id = 0
    monkeypatch.setattr(live, "monotonic", lambda: arrival[0])
    worker_type = live._FrameWorker
    settings = load_settings().model_copy(update={"detections": "real"})
    codes = []
    pairing = Pairing(announce=codes.append)
    token = pairing.pair(codes[0])
    auth = {"Authorization": f"Bearer {token}"}
    jpeg = _drawn_jpeg()
    box_by_kind = [
        ("bottle", (0, 0, 42, 120)),
        ("keys", (43, 0, 84, 120)),
        ("cup", (85, 0, 128, 120)),
    ]

    def brain(store):
        pipeline = _pipeline()
        pipeline.detector.boxes = box_by_kind
        worker = worker_type(pipeline)
        monkeypatch.setattr(live, "_FrameWorker", lambda _: worker)
        app = create_app(settings, pairing, store=store, pipeline=pipeline, enrolment_clock=lambda: 0)
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 12345)),
            base_url="https://testserver",
            headers=auth,
        )
        return app, client, pipeline, worker

    def files():
        return {
            path.relative_to(tmp_path).as_posix()
            for root in ("examples", "snapshots")
            for path in (tmp_path / root).rglob("*")
            if path.is_file() or path.is_symlink()
        }

    def gallery_ids(pipeline):
        return [set(map(int, model.gallery._entities)) for model in pipeline.models.values()]

    async def picture(headset, worker, *, enrolment_id=None):
        nonlocal frame_id
        frame_id += 1
        arrival[0] += 1
        headset.frame(frame_id, jpeg)
        answer = (
            await headset.receive()
            if enrolment_id is None
            else await _receive_after_collecting(headset, enrolment_id)
        )
        assert (answer["type"], answer["frame_id"]) == ("detections", frame_id)
        await asyncio.wait_for(worker.job, 3)
        return answer["items"]

    async def confirmed_labels(headset, worker):
        for _ in range(3):
            result = await picture(headset, worker)
        return {entry["label"] for entry in result if entry["state"] == "confirmed"}

    def verify_empty_store(store, counter):
        tables = {
            name
            for (name,) in store._db.execute(
                "SELECT name FROM sqlite_schema WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        assert store._db.execute("PRAGMA user_version").fetchone()[0] == 7
        assert tables == set(VERSION_SEVEN_COLUMNS)
        for table in sorted(tables - {"entity_counter"}):
            assert store._db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 0  # noqa: S608
        assert [row[0] for row in store._db.execute("SELECT last_id FROM entity_counter")] == [counter]

    async def run():
        with MemoryStore(tmp_path, clock=lambda: now) as store:
            closeup = BytesIO()
            Image.fromarray(_picture()).resize((256, 256)).save(closeup, "JPEG")
            fingerprints = {
                "trained-key": ("trained", np.array([1, 0], dtype="<f4").tobytes()),
                "frozen-key": ("frozen", np.array([0, 1], dtype="<f4").tobytes()),
            }
            forgotten, keys, cup = [
                store.save_examples(name, kind, None, [(closeup.getvalue(), fingerprints)])
                for name, kind in (("Silver bottle", "bottle"), ("Desk keys", "keys"), ("Blue cup", "cup"))
            ]
            person = store.add_entity("Made-up person", "person")
            examples = {
                item.id: store.example_rows(item.id)[0]["closeup_path"] for item in (forgotten, keys, cup)
            }
            store._closeups.create_folder(person.id)
            person_example = store._closeups.write(person.id, closeup.getvalue())
            store._db.execute(
                "INSERT INTO example VALUES (?, ?, 'fake face', 'fake face key', x'0001')",
                (person.id, person_example),
            )
            old = _save_sighting(store, cup, now=now - timedelta(days=8))
            item_sighting = _save_sighting(store, forgotten)
            near_keys = _save_sighting(store, keys, person, now=now - timedelta(seconds=11))
            near_cup = _save_sighting(store, cup, person)
            unlisted = _save_sighting(store, keys, forgotten, session=near_keys.session_id)
            own_person_path = store._snapshots.write(_picture(), now)
            store._db.execute(
                "INSERT INTO sighting (entity_id, session_id, seen_at, confidence, x1, y1, x2, y2,"
                " snapshot_path, model) VALUES (?, ?, ?, 0.9, 0, 0, 1, 1, ?, 'synthetic')",
                (person.id, near_cup.session_id, utc_text(now), own_person_path),
            )
            own_person = store.last_sighting(person.id)
            item_reminder = store.create_reminder(forgotten.id, "Pack the sample")
            kept_reminder = store.create_reminder(keys.id, "Leave this sample")
            # Seed a person reminder directly until the next task adds person reminders.
            store._db.execute(
                "INSERT INTO reminder (entity_id, text, status, repeat, created_at)"
                " VALUES (?, 'Greeting sample', 'pending', 0, ?)",
                (person.id, utc_text(now)),
            )
            # Keep stored reminders visible to the checks without firing them on the test frames.
            for reminder in store.list_reminders():
                store.patch_reminder(reminder.id, status="dismissed")

            app, client, pipeline, worker = brain(store)
            ids = {forgotten.id, keys.id, cup.id}
            survivor_ids = {keys.id, cup.id}
            pictures = (old, item_sighting, near_keys, near_cup, unlisted, own_person)
            before = {*examples.values(), person_example, *(row.snapshot_path for row in pictures)}
            assert files() == before
            assert {row.id for row in store.list_sightings()} == {row.id for row in pictures}
            for item in (forgotten, keys, cup, person):
                assert store.get_entity(item.id) == item and store.example_rows(item.id)
            assert {row.entity_id for row in store.list_reminders()} == {forgotten.id, keys.id, person.id}
            assert near_keys.other_entity_ids == near_cup.other_entity_ids == (person.id,)

            async with app.router.lifespan_context(app), client, Socket(app, token, "glasses") as headset:
                assert gallery_ids(pipeline) == [ids, ids]
                assert await confirmed_labels(headset, worker) == {forgotten.name, keys.name, cup.name}
                for sighting in pictures:
                    assert (await client.get(f"/api/{sighting.snapshot_path}")).status_code == 200

                item_url = _forget_url(forgotten.id)
                teaching = await client.post(
                    "/api/enrolments",
                    json={"name": forgotten.name, "type": "item", "add_to_existing": True},
                )
                assert teaching.status_code == 202
                enrolment_id = teaching.json()["id"]
                assert (await headset.receive())["status"] == "collecting"
                question = (await client.delete(item_url)).json()["error"]["details"]
                assert question["name"] == forgotten.name and question["counts"]["files"] == 2
                report = await client.delete(item_url + "?confirm=true")
                assert report.status_code == 200 and report.json()["files"]["deleted"] == 2
                stopped = await headset.receive()
                assert stopped == {
                    "type": "enrolment",
                    "id": enrolment_id,
                    "status": "failed",
                    "message": FORGOTTEN,
                    "version": 2,
                    "collected": 0,
                    "wanted": 10,
                }
                assert (await client.get(f"/api/enrolments/{enrolment_id}")).status_code == 404
                assert store.get_entity(forgotten.id) is None and not store.example_rows(forgotten.id)
                assert store.last_sighting(forgotten.id) is None
                assert item_reminder.id not in {row.id for row in store.list_reminders()}
                before -= {examples[forgotten.id], item_sighting.snapshot_path}
                assert files() == before and not (tmp_path / "examples" / str(forgotten.id)).exists()
                assert gallery_ids(pipeline) == [survivor_ids, survivor_ids]
                assert await confirmed_labels(headset, worker) == {keys.name, cup.name}
                assert (await client.get(f"/api/{item_sighting.snapshot_path}")).status_code == 404
                assert (await client.get(f"/api/{unlisted.snapshot_path}")).status_code == 200

                person_url = _forget_url(person.id)
                question = (await client.delete(person_url)).json()["error"]["details"]
                assert question["name"] == person.name and question["notice"] == PERSON_NOTICE
                report = await client.delete(person_url + "?confirm=true")
                assert report.status_code == 200 and report.json()["files"]["deleted"] == 4
                assert report.json()["counts"]["other_sightings_without_picture"] == 2
                assert store.get_entity(person.id) is None and not store.example_rows(person.id)
                assert store.last_sighting(person.id) is None
                assert [row.id for row in store.list_reminders()] == [kept_reminder.id]
                assert all(person.id not in row.other_entity_ids for row in store.list_sightings())
                removed = {near_keys.snapshot_path, near_cup.snapshot_path, own_person_path, person_example}
                assert files() == before - removed
                assert not (tmp_path / "examples" / str(person.id)).exists()
                for path in removed - {person_example}:
                    assert (await client.get(f"/api/{path}")).status_code == 404
                sightings = (await client.get("/api/sightings")).json()["sightings"]
                affected = {near_keys.id, near_cup.id}
                assert {row["id"] for row in sightings if row["snapshot_url"] is None} == affected
                assert store.last_sighting(keys.id).snapshot_path == unlisted.snapshot_path

        with MemoryStore(tmp_path, clock=lambda: now) as store:
            assert {row.id for row in store.list_sightings()} == {near_keys.id, near_cup.id, unlisted.id}
            survivor_paths = {examples[keys.id], examples[cup.id], unlisted.snapshot_path}
            assert files() == survivor_paths
            assert all(store.get_entity(entity_id) is None for entity_id in (forgotten.id, person.id))
            assert [row.id for row in store.list_reminders()] == [kept_reminder.id]
            app, client, pipeline, worker = brain(store)
            async with app.router.lifespan_context(app), client, Socket(app, token, "glasses") as headset:
                assert gallery_ids(pipeline) == [survivor_ids, survivor_ids]
                changed = await client.put("/api/settings/object-model", json={"object_model": "untrained"})
                assert changed.status_code == 200
                assert await confirmed_labels(headset, worker) == {keys.name, cup.name}
                before_reset = (await client.get("/api/models")).json()
                question = (await client.post(RESET)).json()["error"]["details"]
                assert (question["name"], question["type"]) == (None, None)
                assert question["counts"] == {
                    "entities": 2,
                    "fingerprints": 4,
                    "sightings": 3,
                    "reminders": 1,
                    "files": len(survivor_paths),
                    "other_sightings_without_picture": 0,
                }
                assert files() == survivor_paths
                unfinished, done = "a" * 32, "b" * 32
                for job in (unfinished, done):
                    store.create_video_job(job, job + ".mp4")
                store.save_video_results(done, now, "synthetic", [])
                assert store.get_video_job(unfinished).status == "queued"
                assert store.get_video_job(done).status == "done"
                report = await client.post(RESET + "?confirm=true")
                assert report.status_code == 200 and report.json()["files"]["deleted"] == len(survivor_paths)
                verify_empty_store(store, person.id)
                assert files() == set() and not list((tmp_path / "examples").iterdir())
                assert gallery_ids(pipeline) == [set(), set()]
                assert pipeline._items == pipeline._latest == {}
                assert pipeline.detector.prompts == []
                assert (await client.get("/api/models")).json() == before_reset
                assert (await client.get("/api/reminders")).json() == {"reminders": []}
                assert (await client.get("/api/sightings")).json() == {"sightings": []}
                assert await picture(headset, worker) == []

        with MemoryStore(tmp_path, clock=lambda: now) as store:
            verify_empty_store(store, person.id)
            assert files() == set()
            app, client, pipeline, worker = brain(store)
            async with app.router.lifespan_context(app), client, Socket(app, token, "glasses") as headset:
                assert await picture(headset, worker) == []
                pipeline.detector.boxes = [("bottle", (0, 0, 120, 120))]
                response = await client.post("/api/enrolments", json={"name": "Fresh bottle", "type": "item"})
                assert response.status_code == 202
                enrolment_id = response.json()["id"]
                assert (await headset.receive())["status"] == "collecting"
                for view in range(10):
                    _show_item_view(pipeline, view)
                    await picture(headset, worker, enrolment_id=enrolment_id)
                assert (await _receive_after_collecting(headset, enrolment_id))["status"] == "saving"
                assert (await headset.receive())["status"] == "learned"
                learned = (await client.get(f"/api/enrolments/{enrolment_id}")).json()
                assert learned["entity_id"] > person.id
                assert await confirmed_labels(headset, worker) == {"Fresh bottle"}

    asyncio.run(run())


@pytest.mark.parametrize("action", ["edited", "forgotten"])
def test_forget_distinguishes_a_reminder_edited_during_send_from_a_forgotten_reminder(
    reminder_brain, monkeypatch, action
):
    from zen_glasses.memory.store import utc_text

    brain = reminder_brain
    row = brain.store.create_reminder(brain.item.id, "Old text", repeat=True)
    original = brain.store.save_delivery
    writes = []

    def record(reminder_id, revision, delivered_at):
        result = original(reminder_id, revision, delivered_at)
        writes.append((reminder_id, revision, delivered_at, result))
        return result

    monkeypatch.setattr(brain.store, "save_delivery", record)

    async def run():
        forget, memory, reminders, _ = _live_services(brain.store)
        try:
            await reminders.load()
            assert reminders.engine.picture(1, [(brain.item.id, 0)]) == [row]
            assert reminders.engine.begin(row)
            if action == "edited":
                edited = await reminders.patch(row.id, text="Edited text")
                assert edited.revision == row.revision + 1
            else:
                assert (await forget.forget(brain.item.id)).counts["reminders"] == 1
            reminders.finish(row, True)
            await reminders.drain_saves()
            if action == "edited":
                # The original behavior attempts its own revision. SQLite keeps the newer row.
                assert writes == [(row.id, row.revision, utc_text(brain.wall), False)]
                assert brain.store.list_reminders() == [edited]
                assert reminders.engine.begin(edited)
                reminders.finish(edited, True)
                await reminders.drain_saves()
                assert reminders.engine.picture(2, [(brain.item.id, 0)]) == []
            else:
                assert writes == []
                assert not reminders._unsaved
                assert brain.store.list_reminders() == []
                assert reminders.engine.picture(2, []) == []
                assert not reminders.engine.begin(row)
        finally:
            await _close_services(memory, reminders)

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["files", "files-empty", "detector"])
def test_forget_reports_saved_counts_when_follow_up_fails(reminder_brain, monkeypatch, caplog, failure):
    from datetime import timedelta

    brain = reminder_brain
    sample = _picture()
    pipeline = brain.pipeline = _pipeline()
    pipeline.add_item(brain.item.id, brain.item.name, "bottle", [sample])
    pipeline.process(sample)
    assert pipeline.detector.prompts == ["bottle"]
    if failure == "files-empty":
        sightings = []
    else:
        sightings = [
            _save_sighting(brain.store, brain.item, now=brain.wall + timedelta(seconds=offset))
            for offset in (0, 11)
        ]
    paths = [brain.data / row.snapshot_path for row in sightings]
    secrets = [brain.item.name, *(path.name for path in paths)]

    def fail(_paths=()):
        # An unexpected sweep error can occur after some files have been removed.
        if failure == "files":
            paths[0].unlink()
        raise RuntimeError(" ".join(secrets))

    if failure == "detector":
        monkeypatch.setattr(pipeline, "refresh_prompts", fail)
    else:
        monkeypatch.setattr(brain.store, "_clean_up_files", fail)
    brain.build()

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            response = await client.delete(_forget_url(brain.item.id) + "?confirm=true", headers=brain.auth)
            assert response.status_code == 200
            report = response.json()
            assert report["counts"] == {
                "entities": 1,
                "fingerprints": 0,
                "reminders": 0,
                "sightings": len(sightings),
                "sessions": len(sightings),
                "other_sightings_without_picture": 0,
            }
            if failure == "detector":
                assert report["status"] == "finished"
                assert report["files"] == {"deleted": 2, "missing": 0, "left": 0}
                assert all(not path.exists() for path in paths)
                assert pipeline.detector.prompts == ["bottle"]
                assert pipeline.process(sample).items == []
            else:
                assert report["status"] == "files_left"
                assert report["files"] == {"deleted": 0, "missing": 0, "left": len(paths)}
                if paths:
                    assert not paths[0].exists() and paths[1].is_file()
            assert pipeline.detector.prompts == []
            assert brain.store.get_entity(brain.item.id) is None
            assert brain.store.list_sightings() == []
            assert all(secret not in response.text and secret not in caplog.text for secret in secrets)
            assert "RuntimeError" in caplog.text

    asyncio.run(run())


def test_forget_cancelled_request_continues_after_unexpected_file_error(reminder_brain, monkeypatch, caplog):
    brain = reminder_brain
    _save_sighting(brain.store, brain.item)
    brain.build()
    deleting, release, refreshed = Event(), Event(), Event()

    def fail(_paths):
        deleting.set()
        assert release.wait(5)
        raise RuntimeError("private file")

    monkeypatch.setattr(brain.store, "_clean_up_files", fail)
    monkeypatch.setattr(brain.pipeline, "refresh_prompts", refreshed.set)

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.client() as client:
            request = asyncio.create_task(
                client.delete(_forget_url(brain.item.id) + "?confirm=true", headers=brain.auth)
            )
            try:
                await _wait_thread(deleting)
                assert brain.store.get_entity(brain.item.id) is None
                request.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await asyncio.wait_for(request, 3)
            finally:
                release.set()
            await _wait_thread(refreshed)
            assert "RuntimeError" in caplog.text and "private file" not in caplog.text

    asyncio.run(run())


def test_forget_delete_all_erases_two_taught_people_and_item_in_memory_and_after_restart(
    tmp_path, monkeypatch
):
    from test_enrolment import picture
    from test_live_people import OTHER, _PeopleLive, _save_item, _save_person, _store
    from test_live_people import _pipeline as pipeline_with_faces

    jpeg = picture()

    async def run(store, patch, *, erase):
        pipeline = pipeline_with_faces()
        patch.setattr(pipeline.detector, "set_prompts", lambda _: None)
        brain = _PeopleLive(store, pipeline, patch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            for _ in range(3):
                answer = await brain.picture(headset, jpeg)
                await brain.drain_memory()

            if erase:
                assert [row["state"] for row in answer["items"]] == ["confirmed"] * 3
                assert len(pipeline.faces.latest) == len(pipeline.faces.tracker._tracks) == 2
                assert len(pipeline._latest) == len(pipeline._tracker._tracks) == 1
                preview = await brain.client.post(RESET)
                assert preview.status_code == 409
                expected = {
                    "entities": 3,
                    "fingerprints": 21,
                    "sightings": 3,
                    "reminders": 0,
                    "other_sightings_without_picture": 0,
                }
                assert preview.json()["error"]["details"]["counts"] == {**expected, "files": 4}
                response = await brain.client.post(RESET, params={"confirm": "true"})
                assert response.status_code == 200
                assert response.json()["counts"] == {**expected, "sessions": 1}
                assert response.json()["files"] == {"deleted": 4, "missing": 0, "left": 0}
                assert pipeline.faces.tracker._tracks == pipeline.faces.latest == {}
                assert pipeline._tracker._tracks == pipeline._latest == {}
                answer = await brain.picture(headset, jpeg)

            assert [(row["type"], row["state"]) for row in answer["items"]] == [("person", "unknown")] * 2
            assert all(row["entity_id"] is None for row in answer["items"])
            assert pipeline.faces.names == pipeline._items == {}
            assert len(pipeline.faces.gallery._entities) == len(pipeline.faces.gallery._vectors) == 0
            assert all(len(model.gallery._entities) == 0 for model in pipeline.models.values())
            assert store._db.execute("SELECT * FROM face_example").fetchall() == []
            assert store._db.execute("SELECT * FROM example").fetchall() == []
            assert store._db.execute("SELECT * FROM entity").fetchall() == []
            assert store.list_sightings() == []
            assert not list(tmp_path.rglob("*.jpg"))

    with monkeypatch.context() as patch, _store(tmp_path) as store:
        _save_person(store, "Fern")
        _save_person(store, "Lake", OTHER)
        _save_item(store)
        assert store._db.execute("SELECT COUNT(*) FROM face_example").fetchone()[0] == 20
        asyncio.run(run(store, patch, erase=True))
    with monkeypatch.context() as patch, _store(tmp_path) as store:
        asyncio.run(run(store, patch, erase=False))
