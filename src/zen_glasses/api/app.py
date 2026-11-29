"""Build the brain's FastAPI application."""

from ipaddress import IPv6Address, ip_address, ip_network

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.requests import HTTPConnection

from zen_glasses.api.live import create_live_router
from zen_glasses.api.pairing import WAIT_SECONDS, Pairing
from zen_glasses.config import BrainSettings
from zen_glasses.perception.matcher import ModelSlot
from zen_glasses.perception.pipeline import ModelNotReady, PerceptionPipeline

PUBLIC_REQUESTS = {("GET", "/api/health"), ("POST", "/api/pair")}
LOCAL_NETWORKS = tuple(
    ip_network(network)
    for network in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "169.254.0.0/16",
        "fc00::/7",
        "fe80::/10",
    )
)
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


def _http_error(exc: StarletteHTTPException) -> JSONResponse:
    code = HTTP_ERROR_CODES.get(exc.status_code, "VALIDATION_ERROR")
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
) -> FastAPI:
    app = FastAPI()
    if settings.detections == "fake":
        pipeline = None
    models = pipeline.models if pipeline is not None else {}
    app.state.pairing = pairing if pairing is not None else Pairing()

    @app.middleware("http")
    async def protect_http(request: Request, call_next):
        try:
            check_connection(request)
            if (request.method, request.scope["path"]) not in PUBLIC_REQUESTS:
                require_token(request)
        except HTTPException as exc:
            return _http_error(exc)
        return await call_next(request)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_connection: HTTPConnection, exc: StarletteHTTPException) -> JSONResponse:
        return _http_error(exc)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError) -> JSONResponse:
        return _http_error(HTTPException(422, "Check the request fields."))

    @app.get("/api/health")
    async def health():
        detector_ready = pipeline is not None and pipeline.detector is not None
        return {
            "status": "ok",
            "models": {
                "object_detector": "ready" if detector_ready else "not_loaded",
                "object_matcher": "ready" if models else "not_loaded",
                "trained": "ready" if "trained" in models else "not_loaded",
                "untrained": "ready" if "untrained" in models else "not_loaded",
                "face_detector": "not_loaded",
                "face_recognizer": "not_loaded",
            },
            "database": "not_loaded",
            "detections": settings.detections,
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

    @app.post("/api/pair")
    async def pair(request: PairRequest):
        token = app.state.pairing.pair(request.code)
        if token is None and app.state.pairing.is_locked():
            raise HTTPException(
                401,
                f"Too many wrong codes. Wait {WAIT_SECONDS} seconds, then use the new code on the laptop.",
            )
        if token is None:
            raise HTTPException(401, "Wrong pairing code.")
        return {"token": token}

    app.include_router(
        create_live_router(settings, pipeline),
        dependencies=[Depends(check_connection), Depends(require_token)],
    )
    return app
