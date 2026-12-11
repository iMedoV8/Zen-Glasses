"""The paired requests for teaching an item or a person."""

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, field_validator

from zen_glasses.enrolment.items import PERSON_KIND_ERROR, ItemEnrolments, MissingItem, Status, TeachingBusy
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


def _status_json(status: Status) -> dict:
    payload = asdict(status)
    payload.pop("version")
    return payload


def create_enrolment_router(service: ItemEnrolments | None) -> APIRouter:
    router = APIRouter()

    def require_service(type: str = "item") -> ItemEnrolments:
        if service is None or not service.start_allowed():
            raise HTTPException(503, f"{type.capitalize()} teaching is not ready.")
        return service

    @router.post(ENROLMENT_PATH, status_code=202)
    async def start(request: EnrolmentRequest):
        if request.type == "person" and "kind" in request.model_fields_set:
            raise HTTPException(422, PERSON_KIND_ERROR)
        teaching = require_service(request.type)
        try:
            return _status_json(await teaching.start(**request.model_dump()))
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
            raise HTTPException(503, f"{request.type.capitalize()} teaching is not ready.") from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @router.get(ENROLMENT_PATH + "/{enrolment_id}")
    async def status(enrolment_id: str):
        result = require_service().get(enrolment_id)
        if result is None:
            raise HTTPException(404, "No enrolment has that ID.")
        return _status_json(result)

    @router.delete(ENROLMENT_PATH + "/{enrolment_id}")
    async def cancel(enrolment_id: str):
        teaching = require_service()
        if teaching.get(enrolment_id) is None or not teaching.cancel(enrolment_id):
            raise HTTPException(404, "No active item enrolment has that ID.")
        return _status_json(teaching.get(enrolment_id))

    return router
