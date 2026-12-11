import asyncio
from copy import deepcopy
from datetime import UTC, datetime
from threading import Event, current_thread, get_ident

import pytest
from test_videos import MP4, MP4_START, VIDEOS, asgi_request, error, video_files, video_rows
from test_videos_live import CONTENT_TYPE, FRAME, Brain, decoder

from zen_glasses.api import app as app_module
from zen_glasses.api import live_forget
from zen_glasses.api.live_video import VIDEO_STOP_SECONDS
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore, NewVideoSighting, SeenItem

FORGET_ALL = "/api/admin/forget-everything?confirm=true"
STOP_ERROR = "Video could not be stopped, so nothing was forgotten. Restart the brain, then try again."
EARLIER = "a" * 32


def forget_item(entity_id):
    return f"/api/entities/{entity_id}?confirm=true"


async def wait_thread(event):
    assert await asyncio.to_thread(event.wait, 4), "Expected thread did not reach the event"


async def upload(client):
    response = await client.post(VIDEOS, content=MP4_START, headers={"Content-Type": CONTENT_TYPE})
    assert response.status_code == 202
    return response.json()["id"]


def saved_files(data):
    return sorted(
        path
        for folder in ("snapshots", "examples", "videos")
        for path in (data / folder).rglob("*")
        if path.is_file()
    )


def earlier_result(store, entity_id, others=(), *, job_id=EARLIER):
    store.create_video_job(job_id, f"{job_id}.mp4")
    store.save_video_results(
        job_id,
        datetime.now(UTC),
        "synthetic",
        [NewVideoSighting(SeenItem(entity_id, 0.9, (0, 0, 0.5, 0.5)), FRAME, 0.5, others)],
    )
    return store.video_last_seen(job_id, entity_id).sighting


def hold_detection(brain, monkeypatch):
    entered, release = Event(), Event()

    def detect():
        entered.set()
        assert release.wait(8)

    monkeypatch.setattr(brain.video_models.detector, "detecting", detect)
    return entered, release


@pytest.fixture
def make_brain(tmp_path, monkeypatch):
    def make(store, **options):
        services = []
        create_service = live_forget.LiveForget

        def capture(*args, **kwargs):
            service = create_service(*args, **kwargs)
            services.append(service)
            return service

        monkeypatch.setattr(app_module, "LiveForget", capture)
        brain = Brain(store, tmp_path, **options)
        return brain, services[0]

    return make


@pytest.mark.parametrize("via_forget", [False, True])
def test_forget_stopped_search_rejects_save_already_queued_on_memory_worker(
    tmp_path, make_brain, monkeypatch, via_forget
):
    async def run(brain, service):
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            entered, release_detection = hold_detection(brain, monkeypatch)
            worker_held, release_worker, queued = Event(), Event(), Event()
            submit = service.memory.submit
            original_forget = brain.store.forget
            states_during_forget = []

            def result_state():
                job = brain.store.get_video_job(job_id)
                return job.status, len(brain.store.list_sightings(entity_id=brain.item.id))

            def observe_forget(entity_id):
                states_during_forget.append(result_state())
                return original_forget(entity_id)

            def hold_worker():
                worker_held.set()
                assert release_worker.wait(8)

            def observe_submit(*args, **kwargs):
                future = submit(*args, **kwargs)
                if current_thread().name == "video-search":
                    queued.set()
                return future

            stopping = None
            try:
                job_id = await upload(client)
                await wait_thread(entered)
                blocker = submit(hold_worker)
                await wait_thread(worker_held)
                monkeypatch.setattr(service.memory, "submit", observe_submit)
                release_detection.set()
                await wait_thread(queued)
                assert brain.store.get_video_job(job_id).status == "queued"
                if via_forget:
                    monkeypatch.setattr(brain.store, "forget", observe_forget)
                    stopping = asyncio.create_task(client.delete(forget_item(brain.item.id)))
                else:
                    stopping = asyncio.create_task(asyncio.to_thread(jobs.stop, VIDEO_STOP_SECONDS))
                await wait_thread(jobs._run.stopped)
                assert not stopping.done()
            finally:
                release_detection.set()
                release_worker.set()
                if stopping is not None:
                    result = await stopping
            await asyncio.wrap_future(blocker)
            if via_forget:
                assert result.json()["status"] == "finished"
                assert states_during_forget == [("failed", 0)]
            else:
                assert result is True
            assert video_files(tmp_path) == []
            status, count = result_state()
            assert (status, count) == ("failed", 0), f"status={status}, sightings={count}"
            assert not list((tmp_path / "snapshots").rglob("*.jpg"))

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(*make_brain(store)))


def test_forget_delete_all_includes_video(tmp_path, make_brain, monkeypatch):
    async def run(brain, service):
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            entered, release = hold_detection(brain, monkeypatch)
            saved = []
            original = brain.store.forget

            def check_before_save(entity_id):
                saved.append((video_files(tmp_path), brain.store.get_video_job(job_id).status))
                return original(entity_id)

            monkeypatch.setattr(brain.store, "forget", check_before_save)
            request = None
            try:
                assert set(brain.pipeline.detector.words) == {"bottle", "cable"}
                job_id = await upload(client)
                await wait_thread(entered)
                request = asyncio.create_task(client.delete(forget_item(brain.item.id)))
                await wait_thread(jobs._run.stopped)
                assert not request.done() and not service.busy
                assert not service.reminders._change_lock.locked()
                assert brain.store.get_entity(brain.item.id) is not None
                async with brain.socket() as headset:
                    for index in range(3):
                        headset.frame(index)
                        answer = await headset.receive()
                    assert any(
                        item["state"] == "confirmed" and item["entity_id"] == brain.item.id
                        for item in answer["items"]
                    )
            finally:
                release.set()
                if request is not None:
                    await asyncio.gather(request, return_exceptions=True)
            assert (await request).json()["status"] == "finished"
            assert saved == [([], "failed")]
            assert brain.store.get_entity(brain.item.id) is None
            assert not brain.store.list_sightings(entity_id=brain.item.id)
            assert not brain.store.example_rows(brain.item.id)
            assert brain.store.list_reminders() == []
            assert not (tmp_path / example["closeup_path"]).exists()
            assert not (tmp_path / forgotten.snapshot_path).exists()
            assert jobs.wait(job_id, 0)
            assert brain.store.video_last_seen(EARLIER, other.id).sighting == earlier
            assert (tmp_path / earlier.snapshot_path).is_file()
            assert brain.pipeline.detector.words == ["cable"]
            assert await upload(client) != job_id

    with MemoryStore(tmp_path) as store:
        brain, service = make_brain(store)
        example = store.example_rows(brain.item.id)[0]
        photo = store.read_closeup(brain.item.id, example["closeup_path"])
        other = store.save_examples(
            "Test cable",
            "cable",
            None,
            [
                (
                    photo,
                    {
                        "fake-key": (
                            example["model_name"],
                            example["fingerprint"],
                        )
                    },
                )
            ],
        )
        earlier = earlier_result(store, other.id)
        forgotten = earlier_result(store, brain.item.id, job_id="b" * 32)
        store.create_reminder(brain.item.id, "Test reminder")
        asyncio.run(run(brain, service))


@pytest.mark.parametrize("activity", ["search", "upload"])
def test_forget_by_name_everything_includes_video(tmp_path, make_brain, monkeypatch, activity):
    def empty(store):
        counters = ('INSERT INTO "entity_counter" ', 'INSERT INTO "sqlite_sequence" ')
        assert [
            row
            for row in store._db.iterdump()
            if row.startswith("INSERT INTO ") and not row.startswith(counters)
        ] == []
        assert saved_files(tmp_path) == []

    async def run(brain):
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            entered, release = hold_detection(brain, monkeypatch)
            body_read = asyncio.Event()
            upload_on_disk = asyncio.Event()
            upload_request = None
            forget_request = None
            original_forget = brain.store.forget

            def check_upload_removed(entity_id):
                assert video_files(tmp_path) == []
                return original_forget(entity_id)

            monkeypatch.setattr(brain.store, "forget", check_upload_removed)

            async def receive():
                if body_read.is_set():
                    upload_on_disk.set()
                    await asyncio.Future()
                body_read.set()
                return {"type": "http.request", "body": MP4_START, "more_body": True}

            try:
                if activity == "search":
                    await upload(client)
                    await wait_thread(entered)
                else:
                    upload_request = asyncio.create_task(
                        asgi_request(brain, "POST", VIDEOS, headers=MP4, receive=receive)
                    )
                    await asyncio.wait_for(upload_on_disk.wait(), 4)
                    assert len(video_files(tmp_path)) == 1
                run = jobs._run
                forget_request = asyncio.create_task(client.post(FORGET_ALL))
                await wait_thread(run.stopped)
                release.set()
                assert (await forget_request).json()["status"] == "finished"
                assert run.done.is_set()
                if upload_request is not None:
                    error(await upload_request, 503, "MODEL_NOT_READY")
                empty(brain.store)
                for job_id in (EARLIER, run.job.id):
                    error(await client.get(f"{VIDEOS}/{job_id}"), 404, "ENTITY_NOT_FOUND")
                return run.job.id
            finally:
                release.set()
                if upload_request is not None and not upload_request.done():
                    upload_request.cancel()
                await asyncio.gather(
                    *(task for task in (upload_request, forget_request) if task is not None),
                    return_exceptions=True,
                )

    async def restart(brain, store, job_id):
        settings = load_settings().model_copy(
            update={"detections": "real", "data_dir": str(tmp_path), "video_search": True}
        )
        brain.app = app_module.create_app(settings, brain.app.state.pairing, store=store)
        async with brain.lifespan(), brain.client() as client:
            empty(store)
            for forgotten in (EARLIER, job_id):
                error(await client.get(f"{VIDEOS}/{forgotten}"), 404, "ENTITY_NOT_FOUND")
                answer = await client.get(f"{VIDEOS}/{forgotten}/last-seen?entity_id={brain.item.id}")
                error(answer, 404, "ENTITY_NOT_FOUND")

    with MemoryStore(tmp_path) as store:
        brain, _ = make_brain(store)
        other = store.add_entity("Test cable", "item")
        assert earlier_result(store, brain.item.id, (SeenItem(other.id, 0.8, (0.5, 0.5, 1, 1)),))
        store.create_reminder(brain.item.id, "Test reminder")
        job_id = asyncio.run(run(brain))
    with MemoryStore(tmp_path) as reopened:
        asyncio.run(restart(brain, reopened, job_id))


@pytest.mark.parametrize("timeout", [False, True])
def test_forget_waits_for_admitted_video_save(tmp_path, make_brain, monkeypatch, timeout):
    async def run(brain, service):
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            entered, release = Event(), Event()
            write = brain.store._snapshots.write

            def held_write(*args):
                path = write(*args)
                entered.set()
                assert release.wait(8)
                return path

            monkeypatch.setattr(brain.store._snapshots, "write", held_write)
            if timeout:
                monkeypatch.setattr(live_forget, "VIDEO_STOP_SECONDS", 0, raising=False)
            request = None
            try:
                job_id = await upload(client)
                await wait_thread(entered)
                before = state(brain, service, tmp_path)
                stop_results = []
                status_at_forget = []
                stop = jobs.stop
                forget = brain.store.forget

                def observe_stop(seconds):
                    result = stop(seconds)
                    stop_results.append(result)
                    return result

                def observe_forget(entity_id):
                    status_at_forget.append(brain.store.get_video_job(job_id).status)
                    return forget(entity_id)

                monkeypatch.setattr(jobs, "stop", observe_stop)
                monkeypatch.setattr(brain.store, "forget", observe_forget)
                request = asyncio.create_task(client.post(FORGET_ALL))
                await wait_thread(jobs._run.stopped)
                if timeout:
                    response = await asyncio.wait_for(request, 4)
                    error(response, 503, "MODEL_NOT_READY")
                    assert response.json()["error"]["message"] == STOP_ERROR
                    assert stop_results == [False]
                    assert state(brain, service, tmp_path) == before
                else:
                    assert not request.done()
                    assert state(brain, service, tmp_path) == before
            finally:
                release.set()
                if request is not None:
                    await asyncio.gather(request, return_exceptions=True)
            assert await asyncio.to_thread(jobs.wait, job_id, 4)
            if timeout:
                assert not status_at_forget
                assert brain.store.get_video_job(job_id).status == "done"
                assert brain.store.video_last_seen(job_id, brain.item.id).sighting is not None
                await refused_upload(brain)
            else:
                assert (await request).json()["status"] == "finished"
                assert stop_results == [True]
                assert status_at_forget == ["done"]
                assert not brain.store.get_video_job(job_id) and saved_files(tmp_path) == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(*make_brain(store)))


def state(brain, service, data):
    with brain.store._lock:
        database = tuple(brain.store._db.iterdump())
    gallery = brain.pipeline.models["trained"].gallery
    return (
        database,
        [(path, path.read_bytes()) for path in saved_files(data)],
        gallery._vectors.tobytes(),
        gallery._entities.tobytes(),
        list(brain.pipeline.detector.words),
        deepcopy(vars(service.reminders.engine)),
        service.version,
        service.busy,
    )


async def refused_upload(brain):
    error(await asgi_request(brain, "POST", VIDEOS, headers=MP4), 409, "VALIDATION_ERROR")


@pytest.mark.parametrize("raises", [False, True])
def test_forget_failed_video_stop_changes_nothing(tmp_path, make_brain, monkeypatch, caplog, raises):
    async def run(brain, service):
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            checks = []
            forbidden = []

            def stop(seconds):
                checks.append((seconds, get_ident()))
                if raises:
                    raise ValueError("private path /synthetic/hidden.mp4")
                return False

            monkeypatch.setattr(jobs, "stop", stop)
            monkeypatch.setattr(service, "clear_audience", lambda: forbidden.append("audience"))
            monkeypatch.setattr(service.teaching, "forget", lambda _: forbidden.append("teaching"))
            memory_worker = await asyncio.wrap_future(service.memory.submit(get_ident))
            before = state(brain, service, tmp_path)
            response = await client.delete(forget_item(brain.item.id))
            error(response, 503, "MODEL_NOT_READY")
            assert response.json()["error"]["message"] == STOP_ERROR
            assert len(checks) == 1 and checks[0][0] == VIDEO_STOP_SECONDS
            assert checks[0][1] not in {get_ident(), memory_worker}
            assert state(brain, service, tmp_path) == before and not forbidden
            await refused_upload(brain)
            assert not jobs.resume_uploads()

    with MemoryStore(tmp_path) as store:
        brain, service = make_brain(store)
        earlier_result(store, brain.item.id)
        store.create_reminder(brain.item.id, "Test reminder")
        asyncio.run(run(brain, service))
    if raises:
        assert "ValueError" in caplog.text and "/synthetic/hidden.mp4" not in caplog.text


def test_forget_only_known_and_confirmed_requests_stop_video(tmp_path, make_brain, monkeypatch):
    async def run(brain):
        person = brain.store.add_entity("Test person", "person")
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            stopped = []
            stop = jobs.stop

            def observe_stop(seconds):
                stopped.append(seconds)
                return stop(seconds)

            monkeypatch.setattr(jobs, "stop", observe_stop)
            for path in (f"/api/entities/{person.id}", "/api/admin/forget-everything"):
                answer = await client.request("DELETE" if "entities" in path else "POST", path)
                assert answer.status_code == 409
                assert answer.json()["error"]["code"] == "CONFIRMATION_REQUIRED"
            error(await client.delete(forget_item(999)), 404, "ENTITY_NOT_FOUND")
            assert not stopped
            assert (await client.delete(forget_item(person.id))).json()["status"] == "finished"
            assert stopped == [VIDEO_STOP_SECONDS]
            assert brain.store.get_entity(person.id) is None
            assert await upload(client)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(make_brain(store)[0]))


def test_forget_item_disappearing_during_stop_changes_nothing_else(tmp_path, make_brain, monkeypatch):
    async def run(brain, service):
        other = brain.store.add_entity("Test cable", "item")
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            stop = jobs.stop
            original_forget = brain.store.forget
            calls = []
            after_disappearance = []

            def disappear(seconds):
                if not after_disappearance:
                    assert stop(seconds)
                    assert original_forget(other.id) is not None
                    after_disappearance.append(state(brain, service, tmp_path))
                return True

            def forget(entity_id):
                calls.append(entity_id)
                return original_forget(entity_id)

            monkeypatch.setattr(jobs, "stop", disappear)
            monkeypatch.setattr(brain.store, "forget", forget)
            error(await client.delete(forget_item(other.id)), 404, "ENTITY_NOT_FOUND")
            assert not calls and len(after_disappearance) == 1
            assert state(brain, service, tmp_path) == after_disappearance[0]
            assert await upload(client)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(*make_brain(store)))


@pytest.mark.parametrize(("failure", "status"), [("save", 503), ("files", 200), ("words", 200)])
def test_forget_releases_uploads_after_follow_up_error(tmp_path, make_brain, monkeypatch, failure, status):
    async def run(brain, service):
        other = brain.store.add_entity("Test cable", "item")
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            entered, release = Event(), Event()
            owner, name = {
                "save": (brain.store, "forget"),
                "files": (brain.store, "_clean_up_files"),
                "words": (brain.pipeline, "refresh_prompts"),
            }[failure]

            def fail(*_args):
                entered.set()
                assert release.wait(8)
                raise OSError("synthetic failure")

            monkeypatch.setattr(owner, name, fail)
            request = asyncio.create_task(client.delete(forget_item(other.id)))
            try:
                await wait_thread(entered)
                assert jobs._paused, "Uploads were open during a forget follow-up"
                await refused_upload(brain)
            finally:
                release.set()
                await asyncio.gather(request, return_exceptions=True)
            response = await request
            assert response.status_code == status
            if failure == "files":
                assert response.json()["status"] == "files_left"
            if failure == "words":
                assert response.json()["status"] == "finished"
            assert service.version == (0 if failure == "save" else 1)
            assert jobs._paused is False
            assert await upload(client)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(*make_brain(store)))


def test_forget_client_disconnect_keeps_uploads_blocked_until_words_are_updated(
    tmp_path, make_brain, monkeypatch
):
    async def run(brain, service):
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            entered, release = Event(), Event()
            refresh = brain.pipeline.refresh_prompts

            def held_refresh():
                entered.set()
                assert release.wait(8)
                refresh()

            monkeypatch.setattr(brain.pipeline, "refresh_prompts", held_refresh)
            request = asyncio.create_task(client.delete(forget_item(brain.item.id)))
            try:
                await wait_thread(entered)
                request.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await request
                assert jobs._paused, "Uploads reopened before the disconnected forget refreshed words"
                assert service.reminders._changes
            finally:
                release.set()
                await asyncio.gather(request, *service.reminders._changes, return_exceptions=True)
            assert service.version == 1 and brain.store.get_entity(brain.item.id) is None
            assert brain.pipeline.detector.words == [] and not jobs._paused

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(*make_brain(store)))


def test_forget_overlapping_requests_only_reopen_uploads_after_the_last(tmp_path, make_brain, monkeypatch):
    async def run(brain, service):
        first = brain.store.add_entity("Test cable", "item")
        second = brain.store.add_entity("Test tape", "item")
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            first_refresh, second_refresh = Event(), Event()
            release_first, release_second = Event(), Event()
            second_queued = asyncio.Event()
            events = []
            refresh = brain.pipeline.refresh_prompts
            run_change = service.reminders.run_change
            resume = jobs.resume_uploads
            changes = 0

            def held_refresh():
                if not first_refresh.is_set():
                    events.append("first")
                    first_refresh.set()
                    assert release_first.wait(8)
                else:
                    events.append("second")
                    second_refresh.set()
                    assert release_second.wait(8)
                refresh()

            async def observe_change(change):
                nonlocal changes
                changes += 1
                if changes == 2:
                    second_queued.set()
                return await run_change(change)

            def observe_resume():
                events.append("resume")
                return resume()

            monkeypatch.setattr(brain.pipeline, "refresh_prompts", held_refresh)
            monkeypatch.setattr(service.reminders, "run_change", observe_change)
            monkeypatch.setattr(jobs, "resume_uploads", observe_resume)
            one = asyncio.create_task(client.delete(forget_item(first.id)))
            two = None
            try:
                await wait_thread(first_refresh)
                two = asyncio.create_task(client.delete(forget_item(second.id)))
                await asyncio.wait_for(second_queued.wait(), 4)
                assert brain.store.get_entity(second.id) is not None
                release_first.set()
                await wait_thread(second_refresh)
                assert events == ["first", "second"]
                assert jobs._paused, "Uploads were open during overlapping forgets"
                await refused_upload(brain)
            finally:
                release_first.set()
                release_second.set()
                await asyncio.gather(
                    *(task for task in (one, two) if task is not None), return_exceptions=True
                )
            assert [(await request).json()["status"] for request in (one, two)] == ["finished", "finished"]
            assert events == ["first", "second", "resume"]
            assert await upload(client)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(*make_brain(store)))


def test_forget_cannot_reopen_uploads_after_video_shutdown(tmp_path, make_brain, monkeypatch):
    async def run(brain):
        other = brain.store.add_entity("Test cable", "item")
        async with brain.client() as client:
            lifespan = brain.lifespan()
            await lifespan.__aenter__()
            jobs = brain.app.state.video_jobs
            entered, release, stopped = Event(), Event(), Event()
            refresh = brain.pipeline.refresh_prompts
            stop = jobs.stop

            def held_refresh():
                entered.set()
                assert release.wait(8)
                refresh()

            def observe_stop(seconds):
                result = stop(seconds)
                if shutting_down:
                    stopped.set()
                return result

            monkeypatch.setattr(brain.pipeline, "refresh_prompts", held_refresh)
            monkeypatch.setattr(jobs, "stop", observe_stop)
            shutting_down = False
            shutdown = None
            request = asyncio.create_task(client.delete(forget_item(other.id)))
            try:
                await wait_thread(entered)
                shutting_down = True
                shutdown = asyncio.create_task(lifespan.__aexit__(None, None, None))
                await wait_thread(stopped)
                assert not shutdown.done()
                assert not jobs.resume_uploads(), "Shutdown allowed uploads to resume"
                await refused_upload(brain)
            finally:
                release.set()
                await asyncio.gather(request, return_exceptions=True)
                if shutdown is None:
                    await lifespan.__aexit__(None, None, None)
                else:
                    await shutdown
            assert (await request).json()["status"] == "finished"
            assert not jobs.resume_uploads()

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(make_brain(store)[0]))


def test_forget_works_when_video_service_did_not_start(tmp_path, make_brain):
    def failed_load(_pipeline):
        raise ValueError("synthetic model failure")

    async def run(brain, service):
        async with brain.lifespan(), brain.client() as client:
            assert brain.app.state.video_jobs is None
            earlier_result(brain.store, brain.item.id)
            response = await client.post(FORGET_ALL)
            assert response.json()["status"] == "finished"
            assert service.version == 1 and brain.pipeline.detector.words == []
            assert not video_rows(brain.store) and saved_files(tmp_path) == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(*make_brain(store, loader=failed_load)))


def test_forget_works_when_video_search_is_off(tmp_path, make_brain, monkeypatch):
    monkeypatch.delenv("ZEN_VIDEO_SEARCH", raising=False)

    def must_not_load(_pipeline):
        pytest.fail("Video model loader ran while video_search is off")

    async def run(brain, service):
        other = brain.store.add_entity("Test cable", "item")
        async with brain.lifespan(), brain.client() as client:
            assert brain.app.state.video_jobs is None
            first = await client.delete(forget_item(other.id))
            assert first.status_code == 200 and first.json()["status"] == "finished"
            assert brain.store.get_entity(other.id) is None
            everything = await client.post(FORGET_ALL)
            assert everything.status_code == 200 and everything.json()["status"] == "finished"
            assert service.version == 2 and brain.pipeline.detector.words == []
            assert not video_rows(brain.store) and saved_files(tmp_path) == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(*make_brain(store, loader=must_not_load, video_search=False)))
