"""The paired endpoint for typed assistant commands."""

from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints

from zen_glasses.assistant.service import Assistant, Reply


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def create_assistant_router(assistant: Assistant | None) -> APIRouter:
    router = APIRouter()

    @router.post("/api/assistant/chat")
    async def chat(request: ChatRequest) -> Reply:
        if assistant is None or not assistant.store.is_open:
            raise HTTPException(503, "The memory database is not ready.")
        return await assistant.handle_text(request.text)

    return router
