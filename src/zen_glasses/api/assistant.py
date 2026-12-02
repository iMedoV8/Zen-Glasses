"""The paired requests for typed commands and the cloud switch."""

from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints

from zen_glasses.assistant.service import Assistant, Reply


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class CloudSetting(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    cloud_enabled: bool


def create_assistant_router(assistant: Assistant | None) -> APIRouter:
    router = APIRouter()

    def require_assistant() -> Assistant:
        if assistant is None or not assistant.store.is_open:
            raise HTTPException(503, "The memory database is not ready.")
        return assistant

    @router.post("/api/assistant/chat", response_model=Reply)
    async def chat(request: ChatRequest) -> JSONResponse:
        reply = asdict(await require_assistant().handle_text(request.text))
        if reply["source"] is None:
            del reply["source"], reply["trained_by"]
        return JSONResponse(reply)

    @router.put("/api/settings/cloud")
    async def set_cloud(request: CloudSetting) -> CloudSetting:
        await require_assistant().set_cloud_enabled(request.cloud_enabled)
        return request

    return router
