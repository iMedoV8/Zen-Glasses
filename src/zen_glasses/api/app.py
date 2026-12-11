"""Build the brain's FastAPI application."""

import asyncio
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager
from ipaddress import IPv6Address, ip_address
from time import monotonic
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import HTTPConnection

from zen_glasses.api.assistant import create_assistant_router
from zen_glasses.api.audio import create_audio_router
from zen_glasses.api.connect import create_connect_router
from zen_glasses.api.enrolments import ENROLMENT_PATH, create_enrolment_router
from zen_glasses.api.forget import create_forget_router
from zen_glasses.api.live import create_live_router
from zen_glasses.api.live_forget import LiveForget
from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.api.live_video import VIDEO_STOP_SECONDS, load_video_models, start_video
from zen_glasses.api.memory import is_memory_path, is_snapshot_path
from zen_glasses.api.memory import router as memory_router
from zen_glasses.api.pages import PAGE_FILES
from zen_glasses.api.pages import router as page_router
from zen_glasses.api.pairing import WAIT_SECONDS, Pairing
from zen_glasses.api.people import router as people_router
from zen_glasses.api.reminders import REMINDER_PATH
from zen_glasses.api.reminders import router as reminder_router
from zen_glasses.api.startup import restore_items, restore_people
from zen_glasses.api.videos import create_video_router, is_video_path
from zen_glasses.assistant.cloud import CloudClient, CloudClients
from zen_glasses.assistant.service import Assistant, Reply
from zen_glasses.assistant.speaker import LaptopSpeaker
from zen_glasses.assistant.speech import LocalSpeech, VoiceUploads
from zen_glasses.assistant.voice_link import VoiceLink
from zen_glasses.assistant.voice_worker import VoiceFactory
from zen_glasses.config import LOCAL_NETWORKS, BrainSettings
from zen_glasses.enrolment.items import ItemEnrolments
from zen_glasses.memory.store import MemoryStore
from zen_glasses.perception.matcher import ModelSlot
from zen_glasses.perception.pipeline import ModelNotReady, PerceptionPipeline
from zen_glasses.video.models import VideoModels
from zen_glasses.video.uploads import remove_leftover_uploads

logger = logging.getLogger(__name__)

PUBLIC_REQUESTS = {
    ("GET", "/api/health"),
    ("POST", "/api/pair"),
    ("GET", "/api/connect/status"),
    ("GET", "/api/connect/qr.png"),
} | {("GET", address) for address in PAGE_FILES}
HTTP_ERROR_CODES = {
    401: "NOT_PAIRED",
    403: "NOT_PAIRED",
    413: "FILE_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA",
    503: "MODEL_NOT_READY",
}


class PairRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(pattern=r"^[0-9]{6}$")


class ObjectModelRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    object_model: ModelSlot


class VoiceOutputSetting(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    voice_output: Literal["phone", "laptop"]


def _is_local(host: str) -> bool:
    try:
        address = ip_address(host)
    except ValueError:
        return False
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return address.is_loopback or any(address in network for network in LOCAL_NETWORKS)


def check_connection(connection: HTTPConnection) -> None:
    if connection.client is None or not _is_local(connection.client.host):
        raise HTTPException(403, "Connect from the local network.")

    origins = connection.headers.getlist("origin")
    if not origins and connection.scope["type"] == "http":
        return
    hosts = connection.headers.getlist("host")
    if len(hosts) != 1 or not hosts[0] or origins != [f"https://{hosts[0]}"]:
        raise HTTPException(403, "Open the page from the brain's HTTPS address.")


def require_token(connection: HTTPConnection) -> None:
    """Require a bearer token for HTTP or a query token for WebSockets."""
    if connection.scope["type"] == "websocket":
        token = connection.query_params.get("token")
    else:
        scheme, _, credentials = connection.headers.get("authorization", "").partition(" ")
        token = credentials if scheme.lower() == "bearer" else None
    if not connection.app.state.pairing.has_token(token):
        raise HTTPException(401, "Pair with the brain first.")


def _http_error(exc: StarletteHTTPException, *, path: str = "") -> JSONResponse:
    code = HTTP_ERROR_CODES.get(exc.status_code, "VALIDATION_ERROR")
    if exc.status_code == 404 and (
        is_memory_path(path)
        or is_video_path(path)
        or path == REMINDER_PATH
        or (path.startswith((ENROLMENT_PATH + "/", REMINDER_PATH + "/")) and path.count("/") == 3)
    ):
        code = "ENTITY_NOT_FOUND"
    return JSONResponse(
        {"error": {"code": code, "message": exc.detail}},
        status_code=exc.status_code,
        headers=exc.headers,
    )


def create_app(
    settings: BrainSettings,
    pairing: Pairing | None = None,
    *,
    pipeline: PerceptionPipeline | None = None,
    store: MemoryStore | None = None,
    cloud: CloudClient | None = None,
    clouds: CloudClients | None = None,
    local_speech: LocalSpeech | None = None,
    voice_factory: VoiceFactory | None = None,
    speaker: LaptopSpeaker | None = None,
    enrolment_clock: Callable[[], float] = monotonic,
    reminder_clock: Callable[[], float] = monotonic,
    video_model_loader: Callable[[PerceptionPipeline], VideoModels | None] = load_video_models,
) -> FastAPI:
    if settings.detections == "fake":
        pipeline = None
        store = None
    memory = LiveMemory(store) if store is not None else None
    reminders = LiveReminders(memory, reminder_clock()) if memory is not None else None
    teaching = None
    if memory is not None and pipeline is not None and pipeline.detector is not None and pipeline.models:
        teaching = ItemEnrolments(pipeline, store, memory.save_enrolment, clock=enrolment_clock)
    forget = LiveForget(reminders.memory, reminders, pipeline, teaching) if reminders is not None else None
    uploads = VoiceUploads(store.data_dir) if store is not None else None

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        try:
            if uploads is not None and store.is_open:
                await asyncio.to_thread(uploads.clean_leftovers)
            if reminders is not None and store.is_open:
                await reminders.load()
            if pipeline is not None and store is not None and store.is_open:
                if pipeline.models:
                    try:
                        await asyncio.to_thread(restore_items, store, pipeline)
                    except Exception as exc:
                        logger.error("Item fingerprint restoration failed: %s", type(exc).__name__)
                if getattr(pipeline, "faces", None) is not None:
                    try:
                        await asyncio.to_thread(restore_people, store, pipeline)
                    except Exception as exc:
                        logger.error("Face fingerprint restoration failed: %s", type(exc).__name__)
            if memory is not None and store.is_open:
                if settings.video_search:
                    try:
                        app.state.video_jobs = await asyncio.to_thread(
                            start_video, memory, pipeline, teaching, video_model_loader
                        )
                    except Exception as exc:
                        logger.error("Video could not start: %s", type(exc).__name__)
                else:
                    # With video search off, still delete any upload an earlier run left behind.
                    try:
                        await asyncio.to_thread(
                            remove_leftover_uploads, store._snapshots._root.with_name("videos")
                        )
                    except Exception as exc:
                        logger.error("Old video uploads could not be removed: %s", type(exc).__name__)
            await voice.start()
            yield
        finally:
            await voice.close()
            await active_speaker.close()
            video = app.state.video_jobs
            try:
                if video is not None:
                    try:
                        video.close_uploads()
                        if not await asyncio.to_thread(video.stop, VIDEO_STOP_SECONDS):
                            logger.error("Video did not stop cleanly before shutdown.")
                    except Exception as exc:
                        logger.error("Video shutdown failed: %s", type(exc).__name__)
            finally:
                try:
                    if reminders is not None:
                        await reminders.close()
                finally:
                    try:
                        if teaching is not None:
                            await teaching.close()
                    finally:
                        if memory is not None:
                            await asyncio.to_thread(memory.close)
                            app.state.memory_store = None

    app = FastAPI(lifespan=lifespan)
    models = pipeline.models if pipeline is not None else {}
    app.state.memory_store = store
    app.state.reminders = reminders
    app.state.video_jobs = None
    app.state.pairing = pairing if pairing is not None else Pairing()
    assistant = (
        Assistant(
            store,
            reminders,
            teaching,
            forget,
            lambda: app.state.video_jobs,
            cloud=clouds.commands if clouds is not None else cloud,
            speech_cloud=clouds.speech if clouds is not None else None,
            vision_cloud=clouds.vision if clouds is not None else None,
            cloud_enabled=settings.cloud_enabled,
            local_speech=local_speech,
        )
        if store is not None and reminders is not None and forget is not None
        else None
    )

    app.state.assistant = assistant
    app.state.voice_output = settings.voice_output
    active_speaker = app.state.speaker = speaker if speaker is not None else LaptopSpeaker()
    voice = app.state.voice_link = VoiceLink(
        settings, assistant.handle_voice_command if assistant is not None else None, factory=voice_factory
    )
    set_laptop_speaking = getattr(voice, "set_laptop_speaking", None)
    if set_laptop_speaking is not None:
        active_speaker.set_on_state(lambda state: set_laptop_speaking(state == "speaking"))
    open_follow_up = getattr(voice, "open_follow_up", None)
    if hasattr(voice, "on_barge_in"):
        voice.on_barge_in = active_speaker.stop

    def speak_voice_reply(reply: Reply) -> bool:
        if app.state.voice_output != "laptop":
            return False
        active_speaker.speak(reply.reply, on_done=open_follow_up if reply.confirm else None)
        return True

    if hasattr(voice, "speak_reply"):
        voice.speak_reply = speak_voice_reply

    @app.middleware("http")
    async def protect_http(request: Request, call_next):
        path = request.scope["path"]
        api_request = path == "/api" or path.startswith("/api/")
        try:
            check_connection(request)
            if (request.method, path) not in PUBLIC_REQUESTS:
                require_token(request)
            response = await call_next(request)
        except HTTPException as exc:
            response = _http_error(exc, path=path)
        except Exception as exc:
            if not api_request:
                raise
            logger.error("API request failed: %s", type(exc).__name__)
            response = _http_error(HTTPException(503, "The brain could not answer this request."))
        if api_request:
            response.headers["Cache-Control"] = "no-store"
        if is_snapshot_path(path):
            response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(connection: HTTPConnection, exc: StarletteHTTPException) -> JSONResponse:
        return _http_error(exc, path=connection.scope["path"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return _http_error(HTTPException(422, "Check the request fields."))

    @app.get("/api/health")
    async def health():
        database = app.state.memory_store
        detector_ready = pipeline is not None and pipeline.detector is not None
        face_status = "ready" if getattr(pipeline, "faces", None) is not None else "not_loaded"
        return {
            "status": "ok",
            "models": {
                "object_detector": "ready" if detector_ready else "not_loaded",
                "object_matcher": "ready" if models else "not_loaded",
                "trained": "ready" if "trained" in models else "not_loaded",
                "untrained": "ready" if "untrained" in models else "not_loaded",
                "face_detector": face_status,
                "face_recognizer": face_status,
            },
            "database": "ready" if database is not None and database.is_open else "not_loaded",
            "detections": settings.detections,
            "speech": "ready" if local_speech is not None else "not_loaded",
        }

    @app.get("/api/models")
    async def model_list():
        return {
            "object_model": pipeline.active_slot if pipeline is not None else None,
            "models": [
                {
                    "slot": slot,
                    "name": model.name,
                    "trained_by": model.trained_by,
                    "device": model.device,
                    "threshold": model.threshold,
                }
                for slot, model in models.items()
            ],
        }

    @app.put("/api/settings/object-model")
    def set_object_model(request: ObjectModelRequest) -> ObjectModelRequest:
        # FastAPI runs this synchronous route in a thread. The switch can wait for a picture.
        try:
            if pipeline is None:
                raise ModelNotReady
            pipeline.set_object_model(request.object_model)
        except ModelNotReady:
            raise HTTPException(503, "That object model is not ready.") from None
        return request

    @app.get("/api/settings/voice-output", response_model=VoiceOutputSetting)
    async def get_voice_output() -> VoiceOutputSetting:
        return VoiceOutputSetting(voice_output=app.state.voice_output)

    @app.put("/api/settings/voice-output", response_model=VoiceOutputSetting)
    async def set_voice_output(request: VoiceOutputSetting) -> VoiceOutputSetting:
        app.state.voice_output = request.voice_output
        if request.voice_output == "phone":
            active_speaker.stop()
        return request

    @app.post("/api/pair")
    async def pair(request: PairRequest):
        token = app.state.pairing.pair(request.code)
        if token is None and app.state.pairing.is_locked():
            raise HTTPException(
                401,
                f"Too many wrong codes. Wait {WAIT_SECONDS} seconds, then use the new code on the laptop.",
                headers={"Retry-After": str(WAIT_SECONDS)},
            )
        if token is None:
            raise HTTPException(401, "Wrong pairing code.")
        return {"token": token}

    app.include_router(create_connect_router(settings, pipeline))
    app.include_router(page_router)
    app.include_router(memory_router)
    app.include_router(people_router)
    app.include_router(reminder_router)
    app.include_router(create_enrolment_router(teaching))
    app.include_router(create_forget_router(forget))
    app.include_router(
        create_assistant_router(
            assistant,
            uploads,
            voice_output=lambda: app.state.voice_output,
            speaker=active_speaker,
            open_follow_up=open_follow_up,
        )
    )
    if settings.video_search:
        app.include_router(create_video_router(pipeline))
    paired_socket = [Depends(check_connection), Depends(require_token)]
    app.include_router(
        create_live_router(
            settings,
            pipeline,
            memory,
            teaching,
            reminders,
            forget,
            assistant,
            voice,
            voice_output=lambda: app.state.voice_output,
            speaker=active_speaker,
        ),
        dependencies=paired_socket,
    )
    app.include_router(create_audio_router(voice), dependencies=paired_socket)
    return app
