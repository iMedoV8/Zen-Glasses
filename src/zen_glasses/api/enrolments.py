"""The paired requests for teaching an item."""

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, field_validator

from zen_glasses.enrolment.items import ItemEnrolments, MissingItem, TeachingBusy
from zen_glasses.memory.snapshots import MAX_ENTITY_ID
from zen_glasses.memory.store import NameTaken
from zen_glasses.perception.pipeline import ModelNotReady

ENROLMENT_PATH = "/api/enrolments"


class EnrolmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str
    type: Literal["item", "person"]
    kind: str | None = None
    track_id: int | None = None
    add_to_existing: bool = False

    @field_validator("track_id", mode="before")
    @classmethod
    def valid_track_id(cls, value):
        if value is not None and (type(value) is not int or not 1 <= value <= MAX_ENTITY_ID):
            raise ValueError("Choose a valid track ID.")
        return value


def create_enrolment_router(service: ItemEnrolments | None) -> APIRouter:
    router = APIRouter()

    def require_service() -> ItemEnrolments:
        if service is None or not service.start_allowed():
            raise HTTPException(503, "Item teaching is not ready.")
        return service

    @router.post(ENROLMENT_PATH, status_code=202)
    async def start(request: EnrolmentRequest):
        teaching = require_service()
        try:
            return asdict(await teaching.start(**request.model_dump()))
        except NameTaken:
            return JSONResponse(
                {"error": {"code": "NAME_TAKEN", "message": "That name is already in use."}},
                status_code=409,
            )
        except MissingItem as exc:
            return JSONResponse({"error": {"code": "ENTITY_NOT_FOUND", "message": str(exc)}}, status_code=404)
        except TeachingBusy as exc:
            raise HTTPException(409, str(exc)) from None
        except ModelNotReady:
            raise HTTPException(503, "Item teaching is not ready.") from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get(ENROLMENT_PATH + "/{enrolment_id}")
    async def status(enrolment_id: str):
        result = require_service().get(enrolment_id)
        if result is None:
            raise HTTPException(404, "No enrolment has that ID.")
        return asdict(result)

    return router
