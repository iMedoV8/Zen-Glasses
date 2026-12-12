import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from io import BytesIO
from threading import Event, get_ident

import httpx
import numpy as np
import pytest
from PIL import Image
from test_recognition import Embedder, Socket

from zen_glasses.api.app import create_app
from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings
from zen_glasses.enrolment.items import ItemEnrolments
from zen_glasses.memory.store import MemoryStore
from zen_glasses.perception.detect import _LOAD_LOCK
from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.pipeline import ItemDetection, PerceptionPipeline
from zen_glasses.video.jobs import VideoBusy
from zen_glasses.video.models import VideoModels
from zen_glasses.video.search import VideoPicture

NOW = datetime(2026, 12, 1, 9, tzinfo=UTC)
BOX = (0, 0, 1, 1)
FRAME = np.zeros((16, 16, 3), dtype=np.uint8)
CONTENT_TYPE = "video/mp4"


async def body():
    yield b"\x00\x00\x00\x18ftypisom"


async def unread_body():
    pytest.fail("Upload body read after refusal")
    yield b""


class Detector:
    def __init__(self):
        self.words = []
        self.detecting = lambda: None

    def set_prompts(self, words):
        with _LOAD_LOCK:
            self.words = words

    def detect(self, _frame):
        self.detecting()
        return [{"box": (0, 0, 8, 8), "prompt": word, "conf": 0.9} for word in self.words]


def matcher():
    return ObjectMatcher(Embedder("synthetic", [1, 0]), 0.8, "us", "cpu", "fake-key")


def teach(store):
    output = BytesIO()
    Image.new("RGB", (256, 256)).save(output, format="JPEG")
    fingerprint = np.asarray([1, 0], dtype="<f4").tobytes()
    return store.save_examples(
        "Test bottle",
        "bottle",
        None,
        [
            (
                output.getvalue(),
                {
                    "fake-key": ("synthetic", fingerprint),
                },
            )
        ],
    )


class Brain:
    def __init__(self, store, data, *, recognition=True, loader=None, video_search=True):
        self.store = store
        self.pipeline = PerceptionPipeline(Detector(), {"trained": matcher()}) if recognition else None
        self.video_models = VideoModels(Detector(), {"trained": matcher()})
        self.item = teach(store)
        codes = []
        pairing = Pairing(announce=codes.append)
        self.token = pairing.pair(codes[0])
        settings = load_settings().model_copy(
            update={"detections": "real", "data_dir": str(data), "video_search": video_search}
        )
        self.app = create_app(
            settings,
            pairing,
            pipeline=self.pipeline,
            store=store,
            video_model_loader=loader if loader is not None else lambda _pipeline: self.video_models,
        )

    def socket(self):
        return Socket(self.app, self.token, "glasses")

    def client(self):
        transport = httpx.ASGITransport(app=self.app, client=("127.0.0.1", 12345))
        return httpx.AsyncClient(
            transport=transport,
            base_url="https://testserver",
            headers={"Authorization": f"Bearer {self.token}"},
        )

    def lifespan(self):
        return self.app.router.lifespan_context(self.app)


@contextmanager
def decoder(_path, *, before_read):
    def frames():
        for index in range(3):
            before_read()
            yield index / 4, FRAME

    yield frames()


def test_video_last_seen_save_survives_forget_cleanup(tmp_path, monkeypatch):
    from zen_glasses.api.live_video import save_video_results

    with MemoryStore(tmp_path, clock=lambda: NOW) as store:
        memory = LiveMemory(store)
        item = store.add_entity("Test box", "item")
        nearby = store.add_entity("Test tape", "item")
        forgotten = store.add_entity("Unrelated item", "item")
        job_id = "a" * 32
        store.create_video_job(job_id, job_id + ".mp4")
        first = ItemDetection(1, item.id, item.name, 0.9, BOX, 0.0)
        second = ItemDetection(2, nearby.id, nearby.name, 0.8, BOX, 0.0)
        pictures = {item.id: VideoPicture(1.5, FRAME, (first, second))}
        written, release = Event(), Event()
        writer_threads = []
        write = store._snapshots.write

        def paused_write(frame, seen_at):
            path = write(frame, seen_at)
            writer_threads.append(get_ident())
            written.set()
            assert release.wait(5)
            return path

        def forget():
            result = store.forget(forgotten.id)
            return store._clean_up_files(result.paths)

        monkeypatch.setattr(store._snapshots, "write", paused_write)
        try:
            worker = memory.submit(get_ident).result(5)
            with ThreadPoolExecutor(max_workers=1) as video:
                saving = video.submit(save_video_results, memory, job_id, NOW, "synthetic", pictures)
                try:
                    assert written.wait(3)
                    clean_up = memory.submit(forget)
                    # If the write bypassed the memory worker, let the sweep finish before adding the row.
                    if writer_threads[0] != worker:
                        clean_up.result(3)
                finally:
                    release.set()
                saving.result(3)
                clean_up.result(3)
            sighting = store.video_last_seen(job_id, item.id).sighting
            assert sighting.video_offset == 1.5 and sighting.other_entity_ids == (nearby.id,)
            assert (tmp_path / sighting.snapshot_path).is_file(), (
                "Forget swept the video picture before its row"
            )
            assert writer_threads == [worker]
        finally:
            memory.close()


def test_speed_4_fps_live_view_answers_during_video(tmp_path, monkeypatch):
    entered, release = Event(), Event()

    def held_detection():
        entered.set()
        assert release.wait(5)

    async def run(brain):
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            monkeypatch.setattr(brain.video_models.detector, "detecting", held_detection)
            try:
                await jobs.upload(body(), CONTENT_TYPE)
                assert await asyncio.to_thread(entered.wait, 3)
                async with brain.socket() as headset:
                    answers = []
                    for index in range(3):
                        headset.frame(index)
                        answers.append((await headset.receive())["items"][0])
                    assert [item["state"] for item in answers] == ["unsure", "unsure", "confirmed"]
                    assert len({item["track_id"] for item in answers}) == 1
                    assert answers[-1]["entity_id"] == brain.item.id
            finally:
                release.set()

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


def test_where_log_sightings_video_word_loading_leaves_memory_worker_free(tmp_path, monkeypatch):
    setting_words, release = Event(), Event()

    async def run(brain):
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            memory = brain.app.state.reminders.memory
            video_detector = brain.video_models.detector
            save_attempt = asyncio.get_running_loop().create_future()
            save_after_send = memory.save_after_send

            def held_set_prompts(words):
                with _LOAD_LOCK:
                    setting_words.set()
                    assert release.wait(8)
                    video_detector.words = words

            def observe_save(session, device, picture, detections, model, seen_at):
                save_after_send(session, device, picture, detections, model, seen_at)
                if detections.frame_id == 2:
                    save_attempt.set_result(session.scheduled)

            monkeypatch.setattr(video_detector, "set_prompts", held_set_prompts)
            monkeypatch.setattr(memory, "save_after_send", observe_save)
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            try:
                await jobs.upload(body(), CONTENT_TYPE)
                assert await asyncio.to_thread(setting_words.wait, 3)
                async with brain.socket() as headset:
                    for index in range(3):
                        headset.frame(index)
                        answer = await headset.receive()
                    assert answer["items"][0]["state"] == "confirmed"
                    assert answer["items"][0]["entity_id"] == brain.item.id
                    scheduled = await asyncio.wait_for(save_attempt, 3)
                    # This job queues behind the actual live save if it was accepted.
                    read = asyncio.wrap_future(
                        memory.submit(lambda: brain.store.last_sighting(brain.item.id))
                    )
                    done, _ = await asyncio.wait([read], timeout=2)
                    assert read in done, (
                        f"Memory worker blocked by video words (live save queued: {scheduled})"
                    )
                    sighting = read.result()
                    assert scheduled and sighting is not None and sighting.video_offset is None
                    assert brain.store.read_snapshot(*sighting.snapshot_path.split("/")[1:]) is not None
            finally:
                release.set()

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


def test_speed_4_fps_video_loading_does_not_block_live(tmp_path):
    async def run(brain):
        async with brain.lifespan(), brain.socket() as headset, brain.client() as client:
            with _LOAD_LOCK, brain.video_models.word_guard:
                headset.frame(0)
                first = (await headset.receive())["items"][0]
                assert first["state"] == "unsure"
                response = await asyncio.wait_for(
                    client.post(
                        "/api/enrolments",
                        json={
                            "type": "item",
                            "name": "Test cable",
                        },
                    ),
                    2,
                )
                assert response.status_code == 409
            assert not brain.video_models.word_guard.locked()
            response = await client.post("/api/enrolments", json={"type": "item", "name": "Test cable"})
            assert response.status_code == 202
            assert not brain.video_models.word_guard.locked()
            assert await asyncio.to_thread(brain.app.state.video_jobs._try_pipeline) is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


def test_speed_4_fps_live_pause_lasts_until_disconnected_worker_returns(tmp_path, monkeypatch):
    entered, release, ended = Event(), Event(), Event()
    events = []

    def detect():
        entered.set()
        assert release.wait(5)

    async def run(brain):
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            begin, end = jobs.begin_live_picture, jobs.end_live_picture

            def begin_picture(arrived_at):
                token = begin(arrived_at)
                events.append(("begin", token))
                return token

            def end_picture(token):
                events.append(("end", token))
                end(token)
                ended.set()

            monkeypatch.setattr(jobs, "begin_live_picture", begin_picture)
            monkeypatch.setattr(jobs, "end_live_picture", end_picture)
            brain.pipeline.detector.detecting = detect
            try:
                async with brain.socket() as headset:
                    headset.frame(0)
                    assert await asyncio.to_thread(entered.wait, 3)
                    headset.frame(1)
                    busy = await headset.receive()
                    assert (busy["code"], busy["frame_id"], busy["retry_ms"]) == ("BUSY", 1, 125)
                assert len(events) == 1 and events[0][0] == "begin"
                assert not ended.is_set()
            finally:
                release.set()
            assert await asyncio.to_thread(ended.wait, 3)
            assert events == [events[0], ("end", events[0][1])]

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


@pytest.mark.parametrize("shutdown", [False, True])
def test_speed_4_fps_teaching_releases_guard_when_start_is_interrupted(tmp_path, monkeypatch, shutdown):
    with MemoryStore(tmp_path) as store:
        pipeline = PerceptionPipeline(Detector(), {"trained": matcher()})
        service = ItemEnrolments(pipeline, store, submit=lambda _write: None)
        guard = VideoModels(Detector(), {"trained": matcher()}).word_guard
        service.word_guard = guard
        registering, release, cleaning, finish_cleanup = Event(), Event(), Event(), Event()
        start_capture = pipeline.start_capture

        def held_register(*args):
            registering.set()
            assert release.wait(5)
            return start_capture(*args)

        def held_cleanup(*_args, **_kwargs):
            cleaning.set()
            assert finish_cleanup.wait(5)

        monkeypatch.setattr(pipeline, "start_capture", held_register)
        monkeypatch.setattr(pipeline, "clear_capture", held_cleanup)

        async def run():
            starting = asyncio.create_task(service.start("Test box", "item"))
            closing = None
            try:
                assert await asyncio.to_thread(registering.wait, 3)
                assert guard.locked() and service.teaching_busy()
                if shutdown:
                    closing = asyncio.create_task(service.close())
                    # Let close set the cancellation flag before the registration can finish.
                    await asyncio.get_running_loop().run_in_executor(None, lambda: None)
                    assert not closing.done() and guard.locked()
                    release.set()
                    with pytest.raises(ValueError):
                        await asyncio.wait_for(starting, 3)
                else:
                    starting.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await starting
                assert await asyncio.to_thread(cleaning.wait, 3)
                assert not guard.locked() and service.teaching_busy()
            finally:
                release.set()
                finish_cleanup.set()
                await asyncio.gather(starting, return_exceptions=True)
                if closing is not None:
                    await closing
                else:
                    await service.close()
            assert not guard.locked() and not service.teaching_busy()

        asyncio.run(run())


def test_remind_fire_ignores_video(tmp_path, monkeypatch):
    async def run(brain):
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            reminders = brain.app.state.reminders

            def fired(*_args):
                pytest.fail("Video passed a picture to live reminders")

            monkeypatch.setattr(reminders.engine, "picture", fired)
            brain.store.create_reminder(brain.item.id, "Synthetic reminder")
            job = await jobs.upload(body(), CONTENT_TYPE)
            assert await asyncio.to_thread(jobs.wait, job.id, 3)
            assert brain.store.get_video_job(job.id).status == "done"
            assert brain.store.video_last_seen(job.id, brain.item.id).sighting.video_offset == 0.5
            assert brain.store.last_sighting(brain.item.id) is None
            assert len(brain.store.list_reminders(status="pending")) == 1

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


@pytest.mark.parametrize("failure", ["create", "decode", "finish"])
def test_video_last_seen_job_record_precedes_body_and_records_failures(
    tmp_path, monkeypatch, caplog, failure
):
    async def run(brain):
        jobs = brain.app.state.video_jobs
        real_create, real_finish = brain.store.create_video_job, brain.store.finish_video_job
        created, go = Event(), Event()
        calls = []

        def create(job_id, file_name):
            calls.append(("create", job_id, file_name, get_ident()))
            real_create(job_id, file_name)
            created.set()
            assert go.wait(5)
            if failure == "create" and len(calls) == 1:
                raise OSError("synthetic private path")

        def finish(job_id):
            calls.append(("finish", job_id, get_ident()))
            if failure == "finish":
                raise OSError("synthetic private path")
            real_finish(job_id)

        @contextmanager
        def broken_decoder(path, *, before_read):
            assert path.name == calls[0][2] == calls[0][1] + ".mp4"
            raise ValueError("synthetic private path")
            yield

        async def observed_body():
            assert go.is_set() and brain.store.get_video_job(calls[0][1]).status == "queued"
            async for part in body():
                yield part

        monkeypatch.setattr(brain.store, "create_video_job", create)
        monkeypatch.setattr(brain.store, "finish_video_job", finish)
        monkeypatch.setattr(jobs, "_open_frames", broken_decoder)
        transfer = asyncio.create_task(
            jobs.upload(unread_body() if failure == "create" else observed_body(), CONTENT_TYPE)
        )
        try:
            assert await asyncio.to_thread(created.wait, 3)
            assert not transfer.done()
            with pytest.raises(VideoBusy):
                await jobs.upload(unread_body(), CONTENT_TYPE)
        finally:
            go.set()
        if failure == "create":
            with pytest.raises(OSError):
                await transfer
        else:
            job = await transfer
            assert await asyncio.to_thread(jobs.wait, job.id, 3)
        assert calls[0][1] == calls[1][1]
        assert calls[0][-1] == calls[1][-1] != get_ident()
        assert brain.store.get_video_job(calls[0][1]).status == (
            "queued" if failure == "finish" else "failed"
        )
        assert jobs.status(calls[0][1]).status == "failed"
        assert "synthetic private path" not in caplog.text
        if failure == "finish":
            assert "OSError" in caplog.text
        if failure == "create":
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            replacement = await jobs.upload(body(), CONTENT_TYPE)
            assert await asyncio.to_thread(jobs.wait, replacement.id, 3)
            assert brain.store.get_video_job(replacement.id).status == "done"

    async def app_run(brain):
        async with brain.lifespan():
            await run(brain)

    with MemoryStore(tmp_path) as store:
        asyncio.run(app_run(Brain(store, tmp_path)))


def test_privacy_no_video_stored_stopping_upload_marks_its_job_failed(tmp_path):
    async def run(brain):
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            started = asyncio.Event()

            async def incomplete():
                async for part in body():
                    yield part
                started.set()
                await asyncio.Event().wait()

            transfer = asyncio.create_task(jobs.upload(incomplete(), CONTENT_TYPE))
            await asyncio.wait_for(started.wait(), 3)
            (path,) = (tmp_path / "videos").iterdir()
            assert brain.store.get_video_job(path.stem).status == "queued"
            assert await asyncio.to_thread(jobs.stop, 2)
            with pytest.raises(asyncio.CancelledError):
                await transfer
            assert brain.store.get_video_job(path.stem).status == "failed"
            assert not path.exists()

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


def test_reliable_demo_twice_timed_out_stop_marks_job_failed(tmp_path, monkeypatch):
    entered, release, recorded = Event(), Event(), Event()

    @contextmanager
    def stuck_decoder(_path, *, before_read):
        before_read()
        entered.set()
        assert release.wait(5)
        yield ()

    async def run(brain):
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            finish = brain.store.finish_video_job

            def record_failure(job_id):
                finish(job_id)
                recorded.set()

            monkeypatch.setattr(brain.store, "finish_video_job", record_failure)
            monkeypatch.setattr(jobs, "_open_frames", stuck_decoder)
            job = await jobs.upload(body(), CONTENT_TYPE)
            try:
                assert await asyncio.to_thread(entered.wait, 3)
                assert not await asyncio.to_thread(jobs.stop, 0)
                assert await asyncio.to_thread(recorded.wait, 2), (
                    "Stop did not record the stuck job's failure"
                )
                assert brain.store.get_video_job(job.id).status == "failed"
                assert not jobs.resume_uploads()
            finally:
                release.set()
            assert await asyncio.to_thread(jobs.wait, job.id, 3)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


@pytest.mark.parametrize("models", ["missing", "failed", "loaded"])
def test_privacy_no_video_stored_start_and_shutdown(tmp_path, monkeypatch, caplog, models):
    directory = tmp_path / "videos"
    directory.mkdir()
    leftover = directory / ("a" * 32 + ".mp4")
    leftover.write_bytes(b"synthetic video")
    events = []
    stopping, release = Event(), Event()

    def load(_pipeline):
        assert not leftover.exists()
        events.append("load")
        if models == "failed":
            raise OSError("synthetic private path")
        return brain.video_models

    async def run():
        lifespan = brain.lifespan()
        await lifespan.__aenter__()
        try:
            assert not leftover.exists()
            jobs = brain.app.state.video_jobs
            if models != "loaded":
                assert jobs is None
                assert events == ([] if models == "missing" else ["load"])
                if models == "failed":
                    assert "OSError" in caplog.text and "synthetic private path" not in caplog.text
                return

            def stop(timeout):
                assert 0 < timeout < 10 and brain.store.is_open
                events.append("stop")
                stopping.set()
                assert release.wait(5)
                return False

            close = brain.store.close

            def close_store():
                events.append("close")
                close()

            monkeypatch.setattr(jobs, "stop", stop)
            monkeypatch.setattr(brain.store, "close", close_store)
            assert events == ["load"]
        finally:
            shutdown = asyncio.create_task(lifespan.__aexit__(None, None, None))
            try:
                if models == "loaded":
                    assert await asyncio.to_thread(stopping.wait, 3)
                    assert not shutdown.done() and brain.store.is_open
            finally:
                release.set()
                await asyncio.wait_for(shutdown, 3)
        assert events == ["load", "stop", "close"] and not brain.store.is_open

    with MemoryStore(tmp_path) as store:
        brain = Brain(store, tmp_path, recognition=models != "missing", loader=load)
        asyncio.run(run())
