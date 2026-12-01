"""Paired requests to preview and confirm forgetting."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request
from fastapi.responses import JSONResponse

from zen_glasses.api.live_forget import LiveForget, VideoStopFailed
from zen_glasses.memory.snapshots import MAX_ENTITY_ID

PERSON_NOTICE = (
    "They may still be visible in pictures where the app did not recognise them. "
    "Snapshots are deleted at the first brain start after 7 days. "
    "Teaching close-ups are kept until their item is forgotten."
)


def create_forget_router(service: LiveForget | None) -> APIRouter:
    router = APIRouter()

    async def forget(request: Request, entity_id: int | None):
        if service is None or not service.is_open:
            raise HTTPException(503, "The memory database is not ready.")
        if request.query_params.getlist("confirm") == ["true"]:
            try:
                result = await service.forget(entity_id, video=getattr(request.app.state, "video_jobs", None))
            except VideoStopFailed:
                raise HTTPException(
                    503,
                    "Video could not be stopped, so nothing was forgotten. "
                    "Restart the brain, then try again.",
                ) from None
            if result is not None:
                files_left = result.file_cleanup_failed or result.files["left"] > 0
                return {
                    "status": "files_left" if files_left else "finished",
                    "counts": result.counts,
                    "files": result.files,
                    "notice": PERSON_NOTICE if result.type == "person" else None,
                }
        else:
            preview = await asyncio.to_thread(service.memory.store.forget_preview, entity_id)
            if preview is not None:
                return JSONResponse(
                    {
                        "error": {
                            "code": "CONFIRMATION_REQUIRED",
                            "message": "Confirm before forgetting.",
                            "details": {
                                "name": preview.name,
                                "type": preview.type,
                                "counts": preview.counts,
                                "notice": PERSON_NOTICE if preview.type == "person" else None,
                            },
                        }
                    },
                    status_code=409,
                )
        return JSONResponse(
            {"error": {"code": "ENTITY_NOT_FOUND", "message": "No item or person has that ID."}},
            status_code=404,
        )

    @router.delete("/api/entities/{entity_id}")
    async def forget_entity(entity_id: Annotated[str, Path(pattern=r"^[1-9][0-9]{0,18}$")], request: Request):
        value = int(entity_id)
        if value > MAX_ENTITY_ID:
            raise HTTPException(422, "Choose a valid entity ID.")
        return await forget(request, value)

    @router.post("/api/admin/forget-everything")
    async def forget_everything(request: Request):
        return await forget(request, None)

    return router
