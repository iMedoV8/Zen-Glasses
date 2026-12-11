"""Paired requests to upload a video and read its search results."""

import asyncio
import re
from contextlib import suppress

from anyio import CancelScope
from fastapi import APIRouter, HTTPException, Request
from starlette.requests import ClientDisconnect

from zen_glasses.api.memory import MAX_ENTITY_ID, _require_store, _sighting_json
from zen_glasses.memory.store import MemoryStore, VideoRecord
from zen_glasses.perception.pipeline import PerceptionPipeline
from zen_glasses.perception.teaching import read_fingerprint
from zen_glasses.video import uploads
from zen_glasses.video.jobs import VideoBusy, VideoJob, VideoJobs

VIDEOS_PATH = "/api/videos"
VIDEO_ID = re.compile(r"[0-9a-f]{32}")


def is_video_path(path: str) -> bool:
    parts = path.split("/")
    return parts[:3] == ["", "api", "videos"] and (
        len(parts) == 4 or (len(parts) == 5 and parts[-1] == "last-seen")
    )


def _video_jobs(request: Request) -> VideoJobs | None:
    return getattr(request.app.state, "video_jobs", None)


def _decimal(values: list[str]) -> str | None:
    if len(values) != 1 or not values[0].isascii() or not values[0].isdecimal():
        return None
    return values[0].lstrip("0") or "0"


def _over_limit(digits: str, maximum: int) -> bool:
    # Check the length before converting so even a very long decimal gets the right error.
    return len(digits) > len(str(maximum)) or int(digits) > maximum


def _check_length(request: Request) -> None:
    values = request.headers.getlist("content-length")
    if values:
        digits = _decimal(values)
        if digits is None:
            raise HTTPException(422, "Send one non-negative whole number for Content-Length.")
        if _over_limit(digits, uploads.MAX_UPLOAD_BYTES):
            raise HTTPException(413, "The video upload is too large.")


def _entity_id(request: Request) -> int:
    digits = _decimal(request.query_params.getlist("entity_id"))
    if digits is None or digits == "0" or _over_limit(digits, MAX_ENTITY_ID):
        raise HTTPException(422, "Send one valid item ID.")
    return int(digits)


def _find_job(store: MemoryStore, job_id: str) -> VideoRecord:
    job = store.get_video_job(job_id)
    if job is None:
        raise HTTPException(404, "No video search has that ID.")
    return job


def _check_job_id(job_id: str) -> None:
    if not VIDEO_ID.fullmatch(job_id):
        raise HTTPException(422, "Send a valid video ID.")


def _has_searchable_item(store: MemoryStore, pipeline: PerceptionPipeline) -> bool:
    model = pipeline.models.get(pipeline.active_slot)
    if model is None or not model.model_key:
        return False
    for item in store.items_with_examples():
        if item.kind:
            for row in store.example_rows(item.id):
                if row["model_key"] != model.model_key:
                    continue
                try:
                    read_fingerprint(row["fingerprint"], model.gallery.dim)
                except ValueError:
                    continue
                return True
    return False


async def _upload(jobs: VideoJobs, request: Request, content_type: str) -> VideoJob:
    child = asyncio.create_task(jobs.upload(request.stream(), content_type))
    try:
        return await asyncio.shield(child)
    except asyncio.CancelledError:
        if not asyncio.current_task().cancelling():
            raise HTTPException(503, "The video upload stopped.") from None
        child.cancel()
        # The server can cancel an entire AnyIO scope. Let the child finish removing its file.
        with CancelScope(shield=True):
            cleanup = asyncio.gather(child, return_exceptions=True)
            while not cleanup.done():
                with suppress(asyncio.CancelledError):
                    await asyncio.shield(cleanup)
        raise
    except VideoBusy:
        raise HTTPException(409, "A video is already in use or uploads are blocked.") from None
    except uploads.UploadTooLarge:
        raise HTTPException(413, "The video upload is too large.") from None
    except uploads.InvalidVideoType:
        raise HTTPException(415, "Send an MP4 or MOV video that matches its Content-Type.") from None
    except TimeoutError:
        raise HTTPException(408, "The video upload timed out.") from None
    except ClientDisconnect:
        raise HTTPException(503, "The video upload was disconnected.") from None
    except OSError:
        raise HTTPException(503, "The video upload could not be stored or removed.") from None


def create_video_router(pipeline: PerceptionPipeline | None) -> APIRouter:
    router = APIRouter()

    @router.post(VIDEOS_PATH, status_code=202)
    async def upload(request: Request) -> VideoJob:
        jobs = _video_jobs(request)
        if jobs is None or pipeline is None:
            raise HTTPException(503, "Video search is not ready.")
        store = _require_store(request)
        types = request.headers.getlist("content-type")
        if len(types) != 1 or types[0] not in {"video/mp4", "video/quicktime"}:
            raise HTTPException(415, "Send an MP4 or MOV video.")
        _check_length(request)
        if not await asyncio.to_thread(_has_searchable_item, store, pipeline):
            raise HTTPException(409, "Teach an item for the active object model before searching video.")
        return await _upload(jobs, request, types[0])

    @router.get(VIDEOS_PATH + "/{job_id}")
    def status(job_id: str, request: Request) -> VideoJob:
        _check_job_id(job_id)
        row = _find_job(_require_store(request), job_id)
        jobs = _video_jobs(request)
        current = jobs.status(job_id) if jobs is not None else None
        state = row.status
        if state == "queued" and current is not None and current.status in {"processing", "failed"}:
            state = current.status
        return VideoJob(job_id, state, current.pictures_done if current is not None else 0)

    @router.get(VIDEOS_PATH + "/{job_id}/last-seen")
    def last_seen(job_id: str, request: Request) -> dict:
        _check_job_id(job_id)
        entity_id = _entity_id(request)
        store = _require_store(request)
        row = _find_job(store, job_id)
        entity = store.get_entity(entity_id)
        if entity is None or entity.type != "item":
            raise HTTPException(404, "No item has that ID.")
        if row.status != "done":
            raise HTTPException(409, "The video search has no finished results.")
        answer = store.video_last_seen(job_id, entity_id)
        if answer is None:
            raise HTTPException(404, "No video search or item has that ID.")
        return {
            "entity_id": answer.entity.id,
            "answer": answer.answer,
            "sighting": _sighting_json(answer.sighting) if answer.sighting is not None else None,
        }

    return router
