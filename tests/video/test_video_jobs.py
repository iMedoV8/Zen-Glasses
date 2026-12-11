import asyncio
from contextlib import contextmanager
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest


async def body():
    yield b"\x00\x00\x00\x18ftypisom"


async def unread_body():
    pytest.fail("A refused upload read its body.")
    yield b""


class Clock:
    now = 0

    def __call__(self):
        return self.now


class Pipeline:
    active_slot = "trained"

    def __init__(self, groups):
        self.models = {"trained": SimpleNamespace(name="fake-model")}
        self.groups = iter(groups)
        self.on_picture = lambda _time: None

    def process(self, _frame, *, arrived_at):
        self.on_picture(arrived_at)
        items = [SimpleNamespace(entity_id=id_, confirmed_since=0) for id_ in next(self.groups)]
        return SimpleNamespace(items=items)


class Decoder:
    def __init__(self):
        self.path = None
        self.closed = False
        self.on_frame = lambda _number: None

    @contextmanager
    def open(self, path, *, before_read):
        self.path = path

        def frames():
            for number in range(4):
                before_read()
                self.on_frame(number)
                yield number / 4, np.full((2, 3, 3), number, dtype=np.uint8)

        try:
            yield frames()
        finally:
            self.closed = True


def test_video_last_seen_keeps_each_items_last_picture(tmp_path):
    from zen_glasses.video.jobs import VideoBusy, VideoJobs

    decoder = Decoder()
    pipeline = Pipeline([[7, 8], [8, 7, 9], [7], []])
    saved = []
    processing, release = Event(), Event()

    def on_picture(time):
        if time == 0.25:
            processing.set()
            assert release.wait(3)

    pipeline.on_picture = on_picture
    jobs = VideoJobs(
        tmp_path,
        lambda: pipeline,
        lambda *args: saved.append(args),
        open_frames=decoder.open,
    )

    async def run():
        receiving, finish_upload = asyncio.Event(), asyncio.Event()

        async def held_body():
            receiving.set()
            await finish_upload.wait()
            yield b"\x00\x00\x00\x18ftypisom"

        in_progress = asyncio.create_task(jobs.upload(held_body(), "video/mp4"))
        try:
            await asyncio.wait_for(receiving.wait(), 2)
            with pytest.raises(VideoBusy):
                await jobs.upload(unread_body(), "video/mp4")
        finally:
            finish_upload.set()
        return await in_progress

    job = asyncio.run(run())
    assert job.status == "queued"
    try:
        assert processing.wait(2)
        assert jobs.status(job.id).status == "processing"
        assert jobs.status(job.id).pictures_done == 1
        with pytest.raises(VideoBusy):
            asyncio.run(jobs.upload(unread_body(), "video/mp4"))
    finally:
        release.set()
    assert jobs.wait(job.id, 2)
    assert jobs.status(job.id).status == "done"
    assert jobs.status(job.id).pictures_done == 4
    [(job_id, seen_at, model, results)] = saved
    assert job_id == job.id and seen_at.utcoffset().total_seconds() == 0 and model == "fake-model"
    assert {entity: picture.video_time for entity, picture in results.items()} == {7: 0.5, 8: 0.25, 9: 0.25}
    assert [item.entity_id for item in results[7].items] == [7]
    assert [item.entity_id for item in results[8].items] == [8, 7, 9]
    assert results[8] is results[9]
    assert np.all(results[7].picture == 2) and np.all(results[8].picture == 1)


def test_speed_4_fps_live_use_pauses_video(tmp_path, monkeypatch):
    from zen_glasses.video.jobs import VideoJobs

    clock = Clock()
    decoder = Decoder()
    pipeline = Pipeline([[1], [], [], []])
    waiting, cooling, processed = Event(), Event(), Event()
    jobs = VideoJobs(tmp_path, lambda: pipeline, lambda *_args: None, open_frames=decoder.open, clock=clock)
    live = jobs.begin_live_picture()
    real_wait = jobs._changed.wait

    def note_wait(timeout):
        (cooling if clock.now == 1 else waiting).set()
        return real_wait(timeout)

    monkeypatch.setattr(jobs._changed, "wait", note_wait)
    pipeline.on_picture = lambda _time: processed.set()
    job = asyncio.run(jobs.upload(body(), "video/mp4"))
    try:
        assert waiting.wait(2)
        assert not processed.is_set()
        clock.now = 1
        jobs.end_live_picture(live)
        assert cooling.wait(2)
        assert not processed.is_set()
        clock.now = 2
        jobs.end_live_picture(live)
        assert processed.wait(2)
        assert jobs.wait(job.id, 2)
        assert jobs.status(job.id).status == "done"
    finally:
        jobs.stop(2)


@pytest.mark.parametrize("failure", [None, "decode", "deadline", "delete", "save"])
def test_privacy_no_video_stored_deletes_video_before_saving(tmp_path, monkeypatch, failure):
    from zen_glasses.video import jobs as jobs_module
    from zen_glasses.video.jobs import VideoBusy, VideoJobs

    clock = Clock()
    decoder = Decoder()
    pipeline = Pipeline([[1], [], [], []])
    saved = []
    deleted = jobs_module.delete_upload

    def on_frame(number):
        if failure == "decode" and number == 1:
            raise ValueError("Synthetic decoder failure")

    decoder.on_frame = on_frame

    def delete(path):
        assert decoder.closed
        if failure == "delete":
            raise OSError("Synthetic deletion failure")
        deleted(path)
        if failure == "deadline":
            clock.now = 3600

    monkeypatch.setattr(jobs_module, "delete_upload", delete)

    def save(*args):
        assert decoder.closed and not decoder.path.exists()
        if failure == "save":
            raise OSError("Synthetic save failure")
        saved.append(args)

    jobs = VideoJobs(tmp_path, lambda: pipeline, save, open_frames=decoder.open, clock=clock)
    job = asyncio.run(jobs.upload(body(), "video/mp4"))
    assert jobs.wait(job.id, 2)
    assert decoder.path.exists() == (failure == "delete")
    assert len(saved) == (1 if failure is None else 0)
    assert jobs.status(job.id).status == ("done" if failure is None else "failed")
    if failure == "delete":
        with pytest.raises(VideoBusy):
            asyncio.run(jobs.upload(unread_body(), "video/mp4"))


@pytest.mark.parametrize("stuck", [False, True])
def test_reliable_demo_twice_failed_stop_blocks_uploads(tmp_path, stuck):
    from zen_glasses.video.jobs import VideoBusy, VideoJobs

    decoder = Decoder()
    pipeline = Pipeline([[1], [], [], []])
    entered, release = Event(), Event()
    saved = []
    jobs = VideoJobs(tmp_path, lambda: pipeline, lambda *args: saved.append(args), open_frames=decoder.open)

    def on_frame(_number):
        entered.set()
        assert release.wait(3)

    decoder.on_frame = on_frame
    live = None if stuck else jobs.begin_live_picture()
    job = asyncio.run(jobs.upload(body(), "video/mp4"))
    try:
        if stuck:
            assert entered.wait(2)
            assert not jobs.stop(0)
            assert decoder.path.exists()
        else:
            assert jobs.stop(2)
        with pytest.raises(VideoBusy):
            asyncio.run(jobs.upload(unread_body(), "video/mp4"))
    finally:
        release.set()
        if live is not None:
            jobs.end_live_picture(live)
    assert jobs.wait(job.id, 2)
    assert not list(tmp_path.iterdir())
    assert jobs.status(job.id).status == "failed" and saved == []
    assert jobs.resume_uploads() == (not stuck)
    if stuck:
        with pytest.raises(VideoBusy):
            asyncio.run(jobs.upload(unread_body(), "video/mp4"))


def test_privacy_no_video_stored_stop_disconnects_an_upload(tmp_path):
    from zen_glasses.video.jobs import VideoJobs

    def reject(*_args):
        pytest.fail("A stopped upload started a search.")

    jobs = VideoJobs(tmp_path, reject, reject)

    async def run():
        receiving = asyncio.Event()

        async def stalled():
            yield b"\x00\x00\x00\x18ftypisom"
            receiving.set()
            await asyncio.Event().wait()

        transfer = asyncio.create_task(jobs.upload(stalled(), "video/mp4"))
        await asyncio.wait_for(receiving.wait(), 2)
        assert list(tmp_path.iterdir())
        assert await asyncio.to_thread(jobs.stop, 2)
        with pytest.raises(asyncio.CancelledError):
            await transfer

    asyncio.run(run())
    assert not list(tmp_path.iterdir())
