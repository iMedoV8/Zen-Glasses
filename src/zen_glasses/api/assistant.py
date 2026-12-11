"""The paired requests for commands and the cloud switch."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict, replace
from pathlib import Path
from typing import Annotated

from anyio import CancelScope
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from zen_glasses.api.videos import _decimal, _over_limit
from zen_glasses.assistant.service import Assistant, Reply
from zen_glasses.assistant.speaker import LaptopSpeaker
from zen_glasses.assistant.speech import (
    MAX_UPLOAD_BYTES,
    AudioTooLarge,
    InvalidAudio,
    SpeechUnavailable,
    VoiceUploads,
)

MAX_VOICE_BODY_BYTES = MAX_UPLOAD_BYTES + 16 * 1024
_AUDIO_BODY = {
    "requestBody": {
        "required": True,
        "content": {
            "multipart/form-data": {
                "schema": {
                    "type": "object",
                    "required": ["audio"],
                    "properties": {"audio": {"type": "string", "format": "binary"}},
                }
            }
        },
    }
}


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class CloudSetting(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    cloud_enabled: bool


def _reply_json(reply: Reply, *, include_heard: bool = False, wake: bool | None = None) -> JSONResponse:
    payload = asdict(reply)
    if payload["source"] is None:
        del payload["source"], payload["trained_by"]
    if not include_heard:
        del payload["heard"]
    if wake is not None:
        payload["wake"] = wake
    return JSONResponse(payload)


def _check_voice_length(request: Request) -> None:
    lengths = request.headers.getlist("content-length")
    chunked = any(
        coding.strip().casefold() == "chunked"
        for value in request.headers.getlist("transfer-encoding")
        for coding in value.split(",")
    )
    if not lengths or chunked:
        raise HTTPException(411, "Send a Content-Length for the audio upload.")
    digits = _decimal(lengths)
    if digits is None:
        raise HTTPException(422, "Send one non-negative whole number for Content-Length.")
    if _over_limit(digits, MAX_VOICE_BODY_BYTES):
        raise HTTPException(413, "The audio upload is too large.")


def create_assistant_router(
    assistant: Assistant | None,
    uploads: VoiceUploads | None,
    *,
    voice_output: Callable[[], str] = lambda: "phone",
    speaker: LaptopSpeaker | None = None,
    open_follow_up: Callable[[], None] | None = None,
) -> APIRouter:
    router = APIRouter()

    def require_assistant() -> Assistant:
        if assistant is None or not assistant.store.is_open:
            raise HTTPException(503, "The memory database is not ready.")
        return assistant

    def route_speech(reply: Reply) -> Reply:
        if voice_output() == "laptop" and speaker is not None and reply.reply and reply.speak:
            speaker.speak(reply.reply, on_done=open_follow_up if reply.confirm else None)
            return replace(reply, speak=False)
        return reply

    @router.post("/api/assistant/chat", response_model=Reply)
    async def chat(request: ChatRequest) -> JSONResponse:
        return _reply_json(route_speech(await require_assistant().handle_text(request.text)))

    @asynccontextmanager
    async def receive_audio(request: Request) -> AsyncIterator[tuple[Assistant, Path]]:
        _check_voice_length(request)
        service = require_assistant()
        if uploads is None:
            raise HTTPException(503, "The memory database is not ready.")
        try:
            form = await request.form(max_files=1, max_fields=1)
        except StarletteHTTPException as exc:
            if exc.status_code != 400:
                raise
            raise HTTPException(422, "Send exactly one audio file in the audio field.") from None
        try:
            audio = form.get("audio")
            if len(form.multi_items()) != 1 or not isinstance(audio, UploadFile):
                raise HTTPException(422, "Send exactly one audio file in the audio field.")
            async with uploads.save(audio) as path:
                yield service, path
        except AudioTooLarge as exc:
            raise HTTPException(413, str(exc)) from None
        except InvalidAudio as exc:
            raise HTTPException(415, str(exc)) from None
        except OSError:
            raise HTTPException(503, "The audio upload could not be stored or removed.") from None
        finally:
            with CancelScope(shield=True):
                await form.close()

    @router.post("/api/assistant/voice", response_model=Reply, openapi_extra=_AUDIO_BODY)
    async def voice(request: Request) -> JSONResponse:
        async with receive_audio(request) as (service, path):
            reply = await service.handle_audio(path)
        return _reply_json(route_speech(reply), include_heard=True)

    @router.post("/api/assistant/listen", openapi_extra=_AUDIO_BODY)
    async def listen(request: Request) -> JSONResponse:
        try:
            async with receive_audio(request) as (service, path):
                reply = await service.handle_wake_audio(path)
        except SpeechUnavailable:
            return JSONResponse({"wake": False, "speech": "unavailable"})
        if reply is None:
            return JSONResponse({"wake": False})
        if not reply.reply:
            return JSONResponse({"wake": True, "heard": reply.heard})
        return _reply_json(route_speech(reply), include_heard=True, wake=reply.heard is not None)

    @router.put("/api/settings/cloud")
    async def set_cloud(request: CloudSetting) -> CloudSetting:
        await require_assistant().set_cloud_enabled(request.cloud_enabled)
        return request

    return router
