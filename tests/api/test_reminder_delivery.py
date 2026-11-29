import asyncio
import json
from datetime import timedelta
from threading import Event

import pytest
from starlette.websockets import WebSocketDisconnect

from zen_glasses.api import live
from zen_glasses.api.live import _Audience
from zen_glasses.memory.store import MemoryStore, utc_text


async def wait(event):
    await asyncio.wait_for(event.wait(), 3)


def test_remind_fire_failed_headset_send_is_retried_and_audience_waits(reminder_brain):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Private reminder")
    brain.build()

    async def run():
        failed = asyncio.Event()
        attempts = 0

        async def fail_first(scope, receive, send):
            async def deliver(message):
                nonlocal attempts
                if message["type"] == "websocket.send" and json.loads(message["text"])["type"] == "reminder":
                    attempts += 1
                    if attempts == 1:
                        failed.set()
                        raise WebSocketDisconnect()
                await send(message)

            await brain.app(scope, receive, deliver)

        async with (
            brain.app.router.lifespan_context(brain.app),
            brain.socket("audience") as page,
            brain.socket(app=fail_first) as headset,
        ):
            brain.now = 1
            headset.frame(1)
            assert (await headset.receive())["type"] == "detections"
            assert (await page.receive())["type"] == "detections"
            assert (await page.receive())["type"] == "frame_preview"
            await wait(failed)
            assert page.outgoing.empty()
            assert brain.store.list_reminders("pending") == [reminder]

            brain.now = 2
            headset.frame(2)
            assert (await headset.receive())["type"] == "detections"
            message = await headset.receive()
            assert message == {
                "type": "reminder",
                "reminder_id": reminder.id,
                "text": reminder.text,
                "trigger": {"id": brain.item.id, "name": brain.item.name},
                "speak": True,
            }
            while (audience_message := await page.receive())["type"] != "reminder":
                assert audience_message["type"] in {"detections", "frame_preview", "metrics"}
            assert audience_message == message

    asyncio.run(run())
    with MemoryStore(brain.data, clock=lambda: brain.wall) as reopened:
        (saved,) = reopened.list_reminders("delivered")
        assert saved.delivered_at == utc_text(brain.wall)


def test_remind_fire_rechecks_version_after_an_earlier_awaited_send(reminder_brain, monkeypatch):
    brain = reminder_brain
    first = brain.store.create_reminder(brain.item.id, "First")
    second = brain.store.create_reminder(brain.item.id, "Second")
    brain.build()
    saw_sighting = Event()
    original = brain.store.save_sighting

    def sighting(*args, **kwargs):
        result = original(*args, **kwargs)
        saw_sighting.set()
        return result

    monkeypatch.setattr(brain.store, "save_sighting", sighting)

    async def run():
        blocked, release = asyncio.Event(), asyncio.Event()

        async def hold_first(scope, receive, send):
            async def deliver(message):
                if message["type"] == "websocket.send":
                    payload = json.loads(message["text"])
                    if payload.get("reminder_id") == first.id:
                        blocked.set()
                        await wait(release)
                await send(message)

            await brain.app(scope, receive, deliver)

        async with brain.app.router.lifespan_context(brain.app), brain.socket(app=hold_first) as headset:
            try:
                brain.now = 1
                headset.frame(1)
                assert (await headset.receive())["type"] == "detections"
                await wait(blocked)
                assert await asyncio.to_thread(saw_sighting.wait, 3)
                edited = await asyncio.wait_for(brain.app.state.reminders.patch(second.id, text="Edited"), 3)
                assert edited.text == "Edited"
            finally:
                release.set()
            assert (await headset.receive())["reminder_id"] == first.id
            brain.now = 2
            headset.frame(2)
            assert (await headset.receive())["frame_id"] == 2
            assert (await headset.receive())["text"] == "Edited"

    asyncio.run(run())


@pytest.mark.parametrize("fail_save", [False, True])
def test_remind_fire_patch_repeat_off_uses_delivery_even_while_save_waits(
    reminder_brain, monkeypatch, fail_save
):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Private reminder", repeat=True)
    original = brain.store.save_delivery
    saving, release, patching = Event(), Event(), Event()

    def hold(*args):
        saving.set()
        assert release.wait(5)
        if fail_save:
            raise OSError("Private reminder")
        return original(*args)

    patch = brain.store.patch_reminder

    def observe(*args, **kwargs):
        patching.set()
        return patch(*args, **kwargs)

    monkeypatch.setattr(brain.store, "save_delivery", hold)
    monkeypatch.setattr(brain.store, "patch_reminder", observe)
    brain.build()

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.socket() as headset:
            try:
                brain.now = 1
                headset.frame(1)
                assert (await headset.receive())["type"] == "detections"
                assert (await headset.receive())["reminder_id"] == reminder.id
                assert await asyncio.to_thread(saving.wait, 3)
                service = brain.app.state.reminders
                submitted = asyncio.Event()
                submit = service.memory.submit

                def observe_submission(write):
                    result = submit(write)
                    submitted.set()
                    return result

                monkeypatch.setattr(service.memory, "submit", observe_submission)
                task = asyncio.create_task(service.patch(reminder.id, repeat=False))
                await wait(submitted)
                assert not patching.is_set()
                assert not task.done()
            finally:
                release.set()
            edited = await asyncio.wait_for(task, 3)
            assert (edited.status, edited.repeat, edited.delivered_at) == (
                "delivered",
                False,
                utc_text(brain.wall),
            )

    asyncio.run(run())


def test_reliable_demo_twice_delivery_retries_on_picture_and_close_using_original_time(
    reminder_brain, monkeypatch, caplog
):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Private reminder", repeat=True)
    original_time = utc_text(brain.wall)
    attempts = []
    original = brain.store.save_delivery

    def fail_twice(reminder_id, revision, timestamp):
        attempts.append((reminder_id, revision, timestamp))
        if len(attempts) <= 2:
            raise OSError("Private reminder and Private item")
        return original(reminder_id, revision, timestamp)

    monkeypatch.setattr(brain.store, "save_delivery", fail_twice)
    brain.build()

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.socket() as headset:
            service = brain.app.state.reminders
            brain.now = 1
            headset.frame(1)
            assert (await headset.receive())["type"] == "detections"
            assert (await headset.receive())["reminder_id"] == reminder.id
            await asyncio.wait_for(service.drain_saves(), 3)
            assert len(attempts) == 1

            brain.wall += timedelta(minutes=10)
            brain.now = 2
            headset.frame(2)
            assert (await headset.receive())["frame_id"] == 2
            await asyncio.wait_for(service.drain_saves(), 3)
            assert len(attempts) == 2
            assert headset.outgoing.empty()

    asyncio.run(run())
    assert attempts == [(reminder.id, reminder.revision, original_time)] * 3
    assert "OSError" in caplog.text
    assert "Private" not in caplog.text
    with MemoryStore(brain.data, clock=lambda: brain.wall) as reopened:
        assert reopened.list_reminders("pending")[0].delivered_at == original_time


def test_remind_fire_repeats_after_five_minutes_even_if_the_first_save_failed(reminder_brain, monkeypatch):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Private reminder", repeat=True)
    original, failing = brain.store.save_delivery, True

    def save(*args):
        if failing:
            raise OSError
        return original(*args)

    monkeypatch.setattr(brain.store, "save_delivery", save)
    brain.build()

    async def run():
        nonlocal failing
        async with brain.app.router.lifespan_context(brain.app), brain.socket() as headset:
            service = brain.app.state.reminders
            for frame, now in ((1, 1), (2, 300)):  # 299 seconds is too soon
                brain.now = now
                headset.frame(frame)
                assert (await headset.receive())["frame_id"] == frame
                if frame == 1:
                    assert (await headset.receive())["reminder_id"] == reminder.id
                await asyncio.wait_for(service.drain_saves(), 3)
                assert headset.outgoing.empty()
            brain.wall += timedelta(minutes=10)
            brain.now = 600  # exactly 300 seconds later
            headset.frame(3)
            assert (await headset.receive())["frame_id"] == 3
            assert (await headset.receive())["reminder_id"] == reminder.id
            failing = False

    asyncio.run(run())
    with MemoryStore(brain.data, clock=lambda: brain.wall) as reopened:
        assert reopened.list_reminders("pending")[0].delivered_at == utc_text(brain.wall)


def test_remind_fire_audience_queue_preserves_inflight_and_newest_twenty():
    async def run():
        page = _Audience()
        started, release, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()
        messages = []

        class SlowPage:
            async def send_json(self, payload):
                if payload == {"reminder": 0}:
                    started.set()
                    await wait(release)
                messages.append(payload)
                if payload == {"reminder": 25}:
                    finished.set()

        sender = asyncio.create_task(page.send(SlowPage()))
        try:
            page.reminder({"reminder": 0})
            await wait(started)
            for reminder in range(1, 26):
                page.reminder({"reminder": reminder})
            page.status({"status": "old"})
            page.status({"status": "latest"})
            page.picture(({"picture": "old"},))
            page.picture(({"picture": "latest"},))
            release.set()
            await wait(finished)
            assert messages == [
                {"reminder": 0},
                {"status": "latest"},
                {"picture": "latest"},
                *({"reminder": reminder} for reminder in range(6, 26)),
            ]
        finally:
            sender.cancel()
            await asyncio.wait_for(asyncio.gather(sender, return_exceptions=True), 3)

    asyncio.run(run())


@pytest.mark.parametrize("disconnect", [False, True])
def test_remind_fire_confirmation_counts_after_failed_detections_only_for_current_connection(
    reminder_brain, disconnect, monkeypatch
):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Private reminder", repeat=True)
    brain.store.save_delivery(reminder.id, reminder.revision, utc_text(brain.wall))
    worker = live._FrameWorker(brain.pipeline)
    monkeypatch.setattr(live, "_FrameWorker", lambda _: worker)
    brain.build()

    async def run():
        processing, release, done = Event(), Event(), asyncio.Event()
        process = brain.pipeline.process

        def hold_frame(frame, *, arrived_at):
            processing.set()
            assert release.wait(5)
            return process(frame, arrived_at=arrived_at)

        async def fail_detections(scope, receive, send):
            async def deliver(message):
                if message["type"] == "websocket.send":
                    done.set()
                    raise WebSocketDisconnect()
                await send(message)

            await brain.app(scope, receive, deliver)

        async with brain.app.router.lifespan_context(brain.app):
            connection = brain.socket(app=fail_detections)
            if disconnect:
                brain.pipeline.process = hold_frame
                async with connection as headset:
                    brain.now = 10
                    headset.frame(1)
                    assert await asyncio.to_thread(processing.wait, 3)
                brain.pipeline.process = process
                async with brain.socket() as headset:
                    brain.now = 11
                    headset.frame(2)
                    assert "busy" in (await headset.receive())["message"]
                    release.set()
                    await asyncio.wait_for(worker.job, 3)
                    assert headset.outgoing.empty()
            else:
                async with connection as headset:
                    brain.now = 10
                    headset.frame(1)
                    await wait(done)

            # A probe at 305 would be due without the failed detection at 10. Probe
            # the engine directly to avoid exposing the outcome through a socket timeout.
            service = brain.app.state.reminders
            due = service.engine.picture(305, [(brain.item.id, 304)])
            assert bool(due) is disconnect

    asyncio.run(run())


def test_reliable_demo_twice_worker_queues_deliveries_but_never_sightings(reminder_brain):
    from zen_glasses.api.live_memory import LiveMemory, LiveSession
    from zen_glasses.api.messages import DetectionItem, Detections

    brain = reminder_brain
    memory = LiveMemory(brain.store)
    old_running, release_old, new_running, release_new = Event(), Event(), Event(), Event()
    session = LiveSession(brain.wall)
    item = DetectionItem(
        track_id=1,
        entity_id=brain.item.id,
        label=brain.item.name,
        type="item",
        confidence=1,
        state="confirmed",
        box=[0, 0, 1, 1],
    )

    def old():
        old_running.set()
        assert release_old.wait(5)

    def new():
        new_running.set()
        assert release_new.wait(5)
        return True

    def sighting():
        memory.save_after_send(
            session, "", None, Detections(frame_id=1, latency_ms=0, items=[item]), "synthetic", brain.wall
        )

    try:
        memory.submit(old)
        assert old_running.wait(3)
        delivery = memory.submit(new)
        sighting()
        assert not session.scheduled
        release_old.set()
        assert new_running.wait(3)
        sighting()
        assert not session.scheduled
        release_new.set()
        assert delivery.result(timeout=3)
    finally:
        release_old.set()
        release_new.set()
        memory.close()


def test_remind_fire_disconnect_during_send_keeps_reminder_pending(reminder_brain, monkeypatch):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Example")
    worker = live._FrameWorker(brain.pipeline)
    monkeypatch.setattr(live, "_FrameWorker", lambda _: worker)
    brain.build()

    async def run():
        sending, release = asyncio.Event(), asyncio.Event()

        async def lose_send(scope, receive, send):
            async def deliver(message):
                if message["type"] == "websocket.send" and json.loads(message["text"])["type"] == "reminder":
                    sending.set()
                    await wait(release)
                    return
                await send(message)

            await brain.app(scope, receive, deliver)

        async with brain.app.router.lifespan_context(brain.app):
            try:
                async with brain.socket(app=lose_send) as first:
                    brain.now = 1
                    first.frame(1)
                    assert (await first.receive())["type"] == "detections"
                    await wait(sending)
                async with brain.socket() as second:
                    release.set()
                    await asyncio.wait_for(worker.job, 3)
                    assert brain.store.list_reminders("pending") == [reminder]
                    brain.now = 2
                    second.frame(2)
                    assert (await second.receive())["frame_id"] == 2
                    assert (await second.receive())["reminder_id"] == reminder.id
            finally:
                release.set()

    asyncio.run(run())


def test_reliable_demo_twice_shutdown_waits_for_cancelled_request_after_commit(reminder_brain, monkeypatch):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Example")
    patch = brain.store.patch_reminder
    committed, release = Event(), Event()

    def hold_return(*args, **kwargs):
        row = patch(*args, **kwargs)
        committed.set()
        assert release.wait(5)
        return row

    monkeypatch.setattr(brain.store, "patch_reminder", hold_return)
    brain.build()

    async def run():
        lifespan = brain.app.router.lifespan_context(brain.app)
        await lifespan.__aenter__()
        service = brain.app.state.reminders
        stopping = asyncio.Event()

        async def stop():
            stopping.set()
            await lifespan.__aexit__(None, None, None)

        shutdown = None
        try:
            request = asyncio.create_task(service.patch(reminder.id, text="Changed"))
            assert await asyncio.to_thread(committed.wait, 3)
            request.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(request, 3)
            shutdown = asyncio.create_task(stop())
            await wait(stopping)
            assert not shutdown.done()
            assert brain.store.is_open
        finally:
            release.set()
            if shutdown is None:
                await lifespan.__aexit__(None, None, None)
            else:
                await asyncio.wait_for(shutdown, 3)
        (updated,) = service.engine.picture(2, [(brain.item.id, 0)])
        assert updated.text == "Changed"
        assert not brain.store.is_open

    asyncio.run(run())


def test_reliable_demo_twice_reminder_save_submission_failure_is_retried(reminder_brain, monkeypatch, caplog):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Private reminder")
    brain.build()

    async def run():
        async with brain.app.router.lifespan_context(brain.app), brain.socket() as headset:
            service = brain.app.state.reminders
            original = service.memory.submit

            def fail(write):
                monkeypatch.setattr(service.memory, "submit", original)
                raise RuntimeError("Private reminder")

            monkeypatch.setattr(service.memory, "submit", fail)
            brain.now = 1
            headset.frame(1)
            assert (await headset.receive())["type"] == "detections"
            assert (await headset.receive())["reminder_id"] == reminder.id
            assert "Reminder delivery save failed: RuntimeError" in caplog.text
            assert "Private" not in caplog.text
            brain.now = 2
            headset.frame(2)
            assert (await headset.receive())["frame_id"] == 2
            await asyncio.wait_for(service.drain_saves(), 3)
            assert headset.outgoing.empty()
            assert brain.store.list_reminders("delivered")[0].id == reminder.id

    asyncio.run(run())


@pytest.mark.parametrize("blocked_role", ["audience", "headset"])
def test_remind_fire_audience_does_not_send_old_version_after_patch(reminder_brain, blocked_role):
    brain = reminder_brain
    reminder = brain.store.create_reminder(brain.item.id, "Old")
    brain.build()

    async def run():
        started, release = asyncio.Event(), asyncio.Event()

        async def hold_send(scope, receive, send):
            async def deliver(message):
                if message["type"] == "websocket.send" and not started.is_set():
                    payload = json.loads(message["text"])
                    if payload["type"] == ("detections" if blocked_role == "audience" else "reminder"):
                        started.set()
                        await wait(release)
                await send(message)

            await brain.app(scope, receive, deliver)

        async with (
            brain.app.router.lifespan_context(brain.app),
            brain.socket("audience", app=hold_send if blocked_role == "audience" else None) as page,
            brain.socket(app=hold_send if blocked_role == "headset" else None) as headset,
            brain.client() as client,
        ):
            try:
                brain.now = 1
                headset.frame(1)
                assert (await headset.receive())["type"] == "detections"
                await wait(started)
                if blocked_role == "audience":
                    assert (await headset.receive())["text"] == "Old"
                response = await client.patch(
                    f"/api/reminders/{reminder.id}",
                    json={"text": "New", "status": "pending"},
                    headers=brain.auth,
                )
                assert response.status_code == 200
            finally:
                release.set()
            if blocked_role == "headset":
                assert (await headset.receive())["text"] == "Old"
            brain.now = 2
            headset.frame(2)
            assert (await headset.receive())["frame_id"] == 2
            assert (await headset.receive())["text"] == "New"
            while (mirrored := await page.receive())["type"] != "reminder":
                assert mirrored["type"] in {"detections", "frame_preview", "metrics"}
            assert mirrored["text"] == "New"

    asyncio.run(run())
