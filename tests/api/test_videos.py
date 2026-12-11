import asyncio
from threading import Event

import cv2
import httpx
import numpy as np
import pytest
from test_videos_live import CONTENT_TYPE, Brain, decoder

from zen_glasses.api.app import create_app
from zen_glasses.api.memory import MAX_ENTITY_ID
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore
from zen_glasses.video import uploads
from zen_glasses.video.jobs import VideoJob

VIDEOS = "/api/videos"
JOB_ID = "a" * 32
MP4_START = b"\x00\x00\x00\x18ftypisom"
MP4 = [(b"content-type", b"video/mp4")]


async def unread():
    pytest.fail("The request body was read before refusal")


async def asgi_request(brain, method, target, *, headers=(), receive=unread, paired=True):
    """Pass ASGI messages directly so the test controls each body read and disconnect."""
    path, _, query = target.partition("?")
    request_headers = [(b"host", b"testserver"), *headers]
    if paired:
        request_headers.append((b"authorization", f"Bearer {brain.token}".encode()))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "scheme": "https",
        "http_version": "1.1",
        "method": method,
        "path": path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "client": ("127.0.0.1", 12345),
        "headers": request_headers,
    }
    outgoing = []

    async def send(message):
        outgoing.append(message)

    await brain.app(scope, receive, send)
    start, *parts = outgoing
    assert start["type"] == "http.response.start"
    return httpx.Response(
        start["status"], headers=start["headers"], content=b"".join(part.get("body", b"") for part in parts)
    )


def error(response, status, code):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    details = response.json()
    assert set(details) == {"error"}
    assert set(details["error"]) == {"code", "message"}
    assert details["error"]["code"] == code


def video_files(data):
    folder = data / "videos"
    return list(folder.iterdir()) if folder.exists() else []


def video_rows(store):
    return [tuple(row) for row in store._db.execute("SELECT id, status FROM video_job ORDER BY id")]


def clip_bytes(path):
    writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*"mp4v"), 8, (32, 24))
    assert writer.isOpened()
    try:
        for index in range(8):
            writer.write(np.full((24, 32, 3), index * 16, dtype=np.uint8))
    finally:
        writer.release()
    return path.read_bytes()


def test_security_pairing_code_protects_video(tmp_path):
    async def run(brain):
        async with brain.lifespan():
            for headers in ([], [(b"authorization", b"Bearer wrong-token")]):
                for method, target in (
                    ("POST", VIDEOS),
                    ("GET", f"{VIDEOS}/{JOB_ID}"),
                    ("GET", f"{VIDEOS}/{JOB_ID}/last-seen?entity_id=1"),
                ):
                    error(
                        await asgi_request(brain, method, target, headers=headers, paired=False),
                        401,
                        "NOT_PAIRED",
                    )
            # With pairing the requests reach the video router. Its type check still reads no body.
            error(await asgi_request(brain, "POST", VIDEOS), 415, "UNSUPPORTED_MEDIA")
            assert video_rows(brain.store) == [] and video_files(tmp_path) == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


def test_video_last_seen_upload_to_answer(tmp_path, monkeypatch):
    clip = clip_bytes(tmp_path / "synthetic.mp4")
    monkeypatch.setattr(uploads, "MAX_UPLOAD_BYTES", len(clip))
    data = tmp_path / "data"
    entered, release = Event(), Event()
    seen_frames = 0

    def held_detection():
        nonlocal seen_frames
        seen_frames += 1
        if seen_frames == 2:
            entered.set()
            assert release.wait(6)

    async def run(brain):
        other = brain.store.add_entity("Test cable", "item")
        async with brain.lifespan(), brain.client() as client:
            brain.video_models.detector.detecting = held_detection
            try:
                uploaded = await client.post(
                    VIDEOS,
                    content=clip,
                    headers={
                        "Content-Type": CONTENT_TYPE,
                        "Content-Disposition": 'attachment; filename="client-name.mp4"',
                    },
                )
                assert uploaded.status_code == 202 and uploaded.headers["cache-control"] == "no-store"
                job_id = uploaded.json()["id"]
                assert uploaded.json() == {"id": job_id, "status": "queued", "pictures_done": 0}
                assert await asyncio.to_thread(entered.wait, 3)
                path = f"{VIDEOS}/{job_id}"
                progress = await client.get(path)
                assert progress.headers["cache-control"] == "no-store"
                assert progress.json() == {"id": job_id, "status": "processing", "pictures_done": 1}
                assert [p.name for p in video_files(data)] == [f"{job_id}.mp4"]
                error(
                    await client.get(f"{path}/last-seen", params={"entity_id": brain.item.id}),
                    409,
                    "VALIDATION_ERROR",
                )
            finally:
                release.set()
            jobs = brain.app.state.video_jobs
            assert await asyncio.to_thread(jobs.wait, job_id, 3)
            assert (await client.get(path)).json() == {"id": job_id, "status": "done", "pictures_done": 4}
            assert video_files(data) == []
            answer = await client.get(f"{path}/last-seen", params={"entity_id": brain.item.id})
            assert answer.status_code == 200 and answer.headers["cache-control"] == "no-store"
            result = answer.json()
            assert result["entity_id"] == brain.item.id
            assert result["answer"] == "Last clearly seen at 0:00 in this video."
            sighting = result["sighting"]
            assert sighting["video_offset"] == 0.75 and sighting["model"] == "synthetic"
            picture = await client.get(sighting["snapshot_url"])
            assert picture.status_code == 200 and picture.headers["content-type"] == "image/jpeg"
            assert picture.content.startswith(b"\xff\xd8")
            empty = await client.get(f"{path}/last-seen", params={"entity_id": other.id})
            assert empty.json() == {
                "entity_id": other.id,
                "answer": "I have no clear sighting of the Test cable in this video.",
                "sighting": None,
            }
            return path, result

    async def reopen(store, path, result):
        codes = []
        pairing = Pairing(announce=codes.append)
        token = pairing.pair(codes[0])
        settings = load_settings().model_copy(
            update={"detections": "real", "data_dir": str(data), "video_search": True}
        )
        app = create_app(settings, pairing, store=store)
        transport = httpx.ASGITransport(app=app, client=("127.0.0.1", 12345))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=transport,
                base_url="https://testserver",
                headers={"Authorization": f"Bearer {token}"},
            ) as client,
        ):
            assert app.state.video_jobs is None
            assert (await client.get(path)).json() == {
                "id": path.rsplit("/", 1)[-1],
                "status": "done",
                "pictures_done": 0,
            }
            assert (
                await client.get(f"{path}/last-seen", params={"entity_id": result["entity_id"]})
            ).json() == result

    with MemoryStore(data) as store:
        path, result = asyncio.run(run(Brain(store, data)))
    with MemoryStore(data) as store:
        asyncio.run(reopen(store, path, result))


@pytest.mark.parametrize(
    ("case", "headers", "status", "code"),
    [
        ("not ready", [(b"content-type", b"text/plain"), (b"content-length", b"-1")], 503, "MODEL_NOT_READY"),
        ("type", [(b"content-type", b"video/avi"), (b"content-length", b"-1")], 415, "UNSUPPORTED_MEDIA"),
        ("length", [*MP4, (b"content-length", b"-1")], 422, "VALIDATION_ERROR"),
        ("length", [*MP4, (b"content-length", b"+1")], 422, "VALIDATION_ERROR"),
        ("length", [*MP4, (b"content-length", b"1.0")], 422, "VALIDATION_ERROR"),
        ("length", [*MP4, (b"content-length", b" 1")], 422, "VALIDATION_ERROR"),
        ("length", [*MP4, (b"content-length", b"")], 422, "VALIDATION_ERROR"),
        ("length", [*MP4, (b"content-length", b"1"), (b"content-length", b"2")], 422, "VALIDATION_ERROR"),
        ("size", [*MP4, (b"content-length", b"209715201")], 413, "FILE_TOO_LARGE"),
        ("size", [*MP4, (b"content-length", b"9" * 4500)], 413, "FILE_TOO_LARGE"),
        ("no items", MP4, 409, "VALIDATION_ERROR"),
        ("wrong model", MP4, 409, "VALIDATION_ERROR"),
        ("bad fingerprint", MP4, 409, "VALIDATION_ERROR"),
        ("blocked", MP4, 409, "VALIDATION_ERROR"),
        ("create fails", MP4, 503, "MODEL_NOT_READY"),
    ],
)
def test_security_upload_checks_refuse_before_reading(tmp_path, monkeypatch, case, headers, status, code):
    async def run(brain):
        # Test not-ready before the lifespan attaches a video service.
        if case == "not ready":
            error(await asgi_request(brain, "POST", VIDEOS, headers=headers), status, code)
            assert video_rows(brain.store) == [] and video_files(tmp_path) == []
            return
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            if case in {"no items", "type", "size", "length"}:
                brain.store.forget(brain.item.id)
            if case == "wrong model":
                brain.store._db.execute("UPDATE example SET model_key = 'another-model'")
            if case == "bad fingerprint":
                invalid = np.asarray([float("nan"), 0], dtype="<f4").tobytes()
                brain.store._db.execute("UPDATE example SET fingerprint = ?", (invalid,))
            if case == "blocked":
                assert await asyncio.to_thread(jobs.stop, 0)
            if case == "create fails":

                def fail(*_args):
                    raise OSError("private failure path")

                monkeypatch.setattr(brain.store, "create_video_job", fail)
            response = await asgi_request(brain, "POST", VIDEOS, headers=headers)
            error(response, status, code)
            assert "private failure path" not in response.text
            assert video_rows(brain.store) == [] and video_files(tmp_path) == []
            if case == "create fails":
                assert jobs._run.done.is_set()
            else:
                assert jobs._run is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


def test_speed_4_fps_upload_streams_before_the_last_part(tmp_path, monkeypatch):
    async def run(brain):
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            waiting, release = asyncio.Event(), asyncio.Event()
            chunks = iter((MP4_START[:6], MP4_START[6:] + b"x" * 6000, b"x" * 6000))

            async def receive():
                piece = next(chunks, None)
                if piece is not None:
                    return {"type": "http.request", "body": piece, "more_body": True}
                waiting.set()
                await release.wait()
                return {"type": "http.request", "body": b"x" * 6000, "more_body": False}

            request = asyncio.create_task(asgi_request(brain, "POST", VIDEOS, headers=MP4, receive=receive))
            try:
                await asyncio.wait_for(waiting.wait(), 2)
                assert not request.done()
                (partial,) = video_files(tmp_path)
                assert 0 < partial.stat().st_size < 18_012
                assert (await asyncio.wait_for(client.get("/api/health"), 2)).status_code == 200
                before = video_rows(brain.store)
                assert before == [(partial.stem, "queued")]
                error(await asgi_request(brain, "POST", VIDEOS, headers=MP4), 409, "VALIDATION_ERROR")
                assert video_rows(brain.store) == before and video_files(tmp_path) == [partial]
            finally:
                release.set()
                response = await asyncio.wait_for(request, 3)
            assert response.status_code == 202
            assert await asyncio.to_thread(jobs.wait, response.json()["id"], 3)
            assert video_files(tmp_path) == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


@pytest.mark.parametrize(
    ("case", "status", "code"),
    [
        ("wrong bytes", 415, "UNSUPPORTED_MEDIA"),
        ("received size", 413, "FILE_TOO_LARGE"),
        ("timeout", 408, "VALIDATION_ERROR"),
        ("disk", 503, "MODEL_NOT_READY"),
        ("cleanup", 503, "MODEL_NOT_READY"),
    ],
)
def test_security_upload_checks_errors_while_reading(tmp_path, monkeypatch, case, status, code):
    async def run(brain):
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            now, first = 0, True
            monkeypatch.setattr(jobs, "_clock", lambda: now)

            def must_not_search(*_args, **_kwargs):
                pytest.fail("The rejected upload started a search")

            monkeypatch.setattr(jobs, "_open_frames", must_not_search)
            if case == "received size":
                monkeypatch.setattr(uploads, "MAX_UPLOAD_BYTES", len(MP4_START))
            if case == "disk":
                write = uploads._UploadFile.write

                def cannot_write(writer, *parts):
                    write(writer, *parts)
                    raise OSError("private failure path")

                monkeypatch.setattr(uploads._UploadFile, "write", cannot_write)
            if case == "cleanup":

                def cannot_delete(_path):
                    raise OSError("private failure path")

                monkeypatch.setattr(uploads, "delete_upload", cannot_delete)

            async def receive():
                nonlocal first, now
                if first:
                    first = False
                    piece = b"broken video" if case == "wrong bytes" else MP4_START
                    return {"type": "http.request", "body": piece, "more_body": True}
                if case == "timeout":
                    now = uploads.VIDEO_TIMEOUT
                if case == "cleanup":
                    return {"type": "http.disconnect"}
                return {"type": "http.request", "body": b"x", "more_body": False}

            response = await asgi_request(
                brain,
                "POST",
                VIDEOS,
                headers=[*MP4, (b"content-length", b"1")],
                receive=receive,
            )
            error(response, status, code)
            [(job, state)] = video_rows(brain.store)
            assert state == "failed" and job not in response.text
            assert "private failure path" not in response.text
            assert jobs._run.done.is_set()
            if case == "cleanup":
                assert [path.name for path in video_files(tmp_path)] == [f"{job}.mp4"]
                error(await asgi_request(brain, "POST", VIDEOS, headers=MP4), 409, "VALIDATION_ERROR")
            else:
                assert video_files(tmp_path) == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))
    if case == "cleanup":
        monkeypatch.undo()
        with MemoryStore(tmp_path) as reopened:
            # Startup without recognition still retries removal.
            settings = load_settings().model_copy(
                update={"detections": "real", "data_dir": str(tmp_path), "video_search": True}
            )
            app = create_app(settings, store=reopened)

            async def restart():
                async with app.router.lifespan_context(app):
                    assert video_files(tmp_path) == []

            asyncio.run(restart())


@pytest.mark.parametrize("interruption", ["stop", "disconnect", "cancel"])
def test_privacy_no_video_stored_interrupts_app_upload(tmp_path, monkeypatch, interruption):
    async def run(brain):
        async with brain.lifespan():
            jobs = brain.app.state.video_jobs
            waiting, drop = asyncio.Event(), asyncio.Event()
            cleaning, finish_cleanup = Event(), Event()
            first = True

            def must_not_search(*_args, **_kwargs):
                pytest.fail("An incomplete upload started a search")

            monkeypatch.setattr(jobs, "_open_frames", must_not_search)
            if interruption == "cancel":
                original_abort = uploads._UploadFile.abort

                def held_cleanup(writer):
                    cleaning.set()
                    assert finish_cleanup.wait(5)
                    original_abort(writer)

                monkeypatch.setattr(uploads._UploadFile, "abort", held_cleanup)

            async def receive():
                nonlocal first
                if first:
                    first = False
                    return {"type": "http.request", "body": MP4_START, "more_body": True}
                waiting.set()
                await drop.wait()
                return {"type": "http.disconnect"}

            request = asyncio.create_task(asgi_request(brain, "POST", VIDEOS, headers=MP4, receive=receive))
            try:
                await asyncio.wait_for(waiting.wait(), 2)
                assert len(video_files(tmp_path)) == 1
                if interruption == "stop":
                    stopped, response = await asyncio.wait_for(
                        asyncio.gather(asyncio.to_thread(jobs.stop, 2), request), 3
                    )
                    assert stopped
                    error(response, 503, "MODEL_NOT_READY")
                elif interruption == "disconnect":
                    drop.set()
                    error(await asyncio.wait_for(request, 3), 503, "MODEL_NOT_READY")
                else:
                    request.cancel()
                    assert await asyncio.to_thread(cleaning.wait, 2)
                    assert len(video_files(tmp_path)) == 1 and not request.done()
                    finish_cleanup.set()
                    with pytest.raises(asyncio.CancelledError):
                        await asyncio.wait_for(request, 3)
            finally:
                drop.set()
                finish_cleanup.set()
                await asyncio.gather(request, return_exceptions=True)
            assert video_files(tmp_path) == []
            [(job, state)] = video_rows(brain.store)
            assert state == "failed" and jobs.wait(job, 0)

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


@pytest.mark.parametrize("job_id", ["a" * 31, "a" * 33, "A" * 32, "g" * 32, "a" * 32 + "\n"])
def test_video_last_seen_validates_job_id(tmp_path, job_id):
    async def run(brain):
        async with brain.lifespan(), brain.client() as client:
            if job_id.endswith("\n"):
                job_path = f"{VIDEOS}/{job_id[:-1]}%0A"
            else:
                job_path = f"{VIDEOS}/{job_id}"
            error(await client.get(job_path), 422, "VALIDATION_ERROR")
            error(await client.get(job_path + "/last-seen?entity_id=1"), 422, "VALIDATION_ERROR")

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path, recognition=False)))


@pytest.mark.parametrize(
    "query",
    [
        "",
        "entity_id=",
        "entity_id=1&entity_id=1",
        "entity_id=1.0",
        "entity_id=0",
        "entity_id=-1",
        "entity_id=%2B1",
        f"entity_id={MAX_ENTITY_ID + 1}",
    ],
)
def test_video_last_seen_validates_entity_id(tmp_path, query):
    async def run(brain):
        async with brain.lifespan(), brain.client() as client:
            error(await client.get(f"{VIDEOS}/{JOB_ID}/last-seen?{query}"), 422, "VALIDATION_ERROR")

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path, recognition=False)))


def test_video_last_seen_uses_database_job_state(tmp_path, monkeypatch):
    async def run(brain):
        async with brain.lifespan(), brain.client() as client:
            path = f"{VIDEOS}/{JOB_ID}"
            entity = brain.item.id
            person = brain.store.add_entity("Test person", "person")
            answer = f"{path}/last-seen"
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "status", lambda job_id: VideoJob(job_id, "failed", 2))
            error(await client.get(path), 404, "ENTITY_NOT_FOUND")
            error(await client.get(answer, params={"entity_id": entity}), 404, "ENTITY_NOT_FOUND")

            brain.store.create_video_job(JOB_ID, JOB_ID + ".mp4")
            assert (await client.get(path)).json() == {"id": JOB_ID, "status": "failed", "pictures_done": 2}
            for missing in (person.id, MAX_ENTITY_ID):
                error(await client.get(answer, params={"entity_id": missing}), 404, "ENTITY_NOT_FOUND")
            error(await client.get(answer, params={"entity_id": entity}), 409, "VALIDATION_ERROR")

            monkeypatch.setattr(jobs, "status", lambda job_id: VideoJob(job_id, "done", 3))
            assert (await client.get(path)).json() == {"id": JOB_ID, "status": "queued", "pictures_done": 3}
            brain.store.finish_video_job(JOB_ID)
            assert (await client.get(path)).json() == {"id": JOB_ID, "status": "failed", "pictures_done": 3}
            error(await client.get(answer, params={"entity_id": entity}), 409, "VALIDATION_ERROR")

            done = "b" * 32
            brain.store.create_video_job(done, done + ".mp4")
            brain.store.save_video_results(done, brain.store.clock(), "synthetic", [])
            monkeypatch.setattr(jobs, "status", lambda job_id: VideoJob(job_id, "processing", 4))
            assert (await client.get(f"{VIDEOS}/{done}")).json() == {
                "id": done,
                "status": "done",
                "pictures_done": 4,
            }

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


def test_forget_delete_all_video_routes_follow_removed_database_row(tmp_path, monkeypatch):
    async def run(brain):
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            upload = await client.post(VIDEOS, content=MP4_START, headers={"content-type": CONTENT_TYPE})
            assert upload.status_code == 202
            job_id = upload.json()["id"]
            assert await asyncio.to_thread(jobs.wait, job_id, 3)
            assert (await client.post("/api/admin/forget-everything?confirm=true")).status_code == 200
            assert jobs.status(job_id).status == "done"
            path = f"{VIDEOS}/{job_id}"
            error(await client.get(path), 404, "ENTITY_NOT_FOUND")
            error(
                await client.get(f"{path}/last-seen", params={"entity_id": brain.item.id}),
                404,
                "ENTITY_NOT_FOUND",
            )

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


@pytest.mark.parametrize("forget_all", [False, True])
def test_video_last_seen_returns_404_if_forget_wins_the_race(tmp_path, monkeypatch, forget_all):
    async def run(brain):
        async with brain.lifespan(), brain.client() as client:
            brain.store.create_video_job(JOB_ID, JOB_ID + ".mp4")
            brain.store.save_video_results(JOB_ID, brain.store.clock(), "synthetic", [])
            lookup = brain.store.video_last_seen

            def forget_before_lookup(job, entity):
                brain.store.forget(None if forget_all else entity)
                return lookup(job, entity)

            monkeypatch.setattr(brain.store, "video_last_seen", forget_before_lookup)
            error(
                await client.get(f"{VIDEOS}/{JOB_ID}/last-seen", params={"entity_id": brain.item.id}),
                404,
                "ENTITY_NOT_FOUND",
            )
            assert brain.store.get_entity(brain.item.id) is None

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(Brain(store, tmp_path)))


def test_privacy_no_video_stored_video_search_off(tmp_path, monkeypatch):
    monkeypatch.delenv("ZEN_VIDEO_SEARCH", raising=False)
    loader_calls = []

    def must_not_load(pipeline):
        loader_calls.append(pipeline)
        pytest.fail("Video model loader ran while video_search is off")

    # An upload left by an earlier run with video search on is still removed at start.
    leftover = tmp_path / "videos" / ("a" * 32 + ".mp4")
    leftover.parent.mkdir()
    leftover.write_bytes(b"synthetic video")

    async def run(store):
        settings = load_settings().model_copy(update={"detections": "real", "data_dir": str(tmp_path)})
        assert settings.video_search is False
        brain = Brain(store, tmp_path, loader=must_not_load, video_search=settings.video_search)
        async with brain.lifespan(), brain.client() as client:
            assert not leftover.exists()
            assert brain.app.state.video_jobs is None
            assert loader_calls == []
            uploaded = await client.post(VIDEOS, content=MP4_START, headers={"content-type": CONTENT_TYPE})
            assert uploaded.status_code == 404
            assert (await client.get(f"{VIDEOS}/{JOB_ID}")).status_code == 404
            last_seen = await client.get(f"{VIDEOS}/{JOB_ID}/last-seen", params={"entity_id": brain.item.id})
            assert last_seen.status_code == 404
            assert video_rows(store) == [] and video_files(tmp_path) == []

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_video_last_seen_on_when_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_VIDEO_SEARCH", "true")

    async def run(store):
        settings = load_settings()
        assert settings.video_search is True
        brain = Brain(store, tmp_path, video_search=settings.video_search)
        async with brain.lifespan(), brain.client() as client:
            jobs = brain.app.state.video_jobs
            assert jobs is not None
            monkeypatch.setattr(jobs, "_open_frames", decoder)
            uploaded = await client.post(VIDEOS, content=MP4_START, headers={"content-type": CONTENT_TYPE})
            assert uploaded.status_code == 202
            job_id = uploaded.json()["id"]
            assert await asyncio.to_thread(jobs.wait, job_id, 3)
            status = await client.get(f"{VIDEOS}/{job_id}")
            assert status.status_code == 200 and status.json()["status"] == "done"

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))
