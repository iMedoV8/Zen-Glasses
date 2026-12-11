"""Serve the laptop's start page and one-scan pairing details."""

import socket
from functools import cache
from ipaddress import IPv6Address, ip_address

import cv2
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from zen_glasses.api.pages import PAGE_FILES
from zen_glasses.config import BrainSettings, is_lan_address
from zen_glasses.perception.pipeline import PerceptionPipeline

NO_STORE = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


def _is_laptop(request: Request, port: int) -> bool:
    hosts = request.headers.getlist("host")
    allowed = {f"localhost:{port}", f"127.0.0.1:{port}", f"[::1]:{port}"}
    if request.client is None or len(hosts) != 1 or hosts[0] not in allowed:
        return False
    try:
        address = ip_address(request.client.host)
    except ValueError:
        return False
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return str(address) in ("127.0.0.1", "::1")


def _find_address() -> str | None:
    try:
        # UDP chooses an interface here without sending a packet.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            address = probe.getsockname()[0]
    except OSError:
        return None
    return address if is_lan_address(address) else None


def _qr_png(link: str) -> bytes:
    modules = cv2.QRCodeEncoder.create().encode(link)
    # Replace OpenCV's border with exactly four white modules.
    x, y, width, height = cv2.boundingRect(cv2.bitwise_not(modules))
    modules = modules[y : y + height, x : x + width]
    bordered = cv2.copyMakeBorder(modules, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)
    picture = cv2.resize(bordered, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
    ok, png = cv2.imencode(".png", picture)
    if not ok:
        raise HTTPException(503, "The brain could not draw the QR code.")
    return png.tobytes()


def create_connect_router(settings: BrainSettings, pipeline: PerceptionPipeline | None) -> APIRouter:
    router = APIRouter(include_in_schema=False)
    port = settings.port

    @cache
    def connect_address() -> str | None:
        if settings.connect_address:
            return settings.connect_address
        if settings.connect_hostname:
            return settings.connect_hostname
        if is_lan_address(settings.host):
            return settings.host
        return _find_address()

    @router.get("/")
    async def start_page(request: Request):
        if not _is_laptop(request, port):
            return RedirectResponse("/pair", headers=NO_STORE)
        file, media_type = PAGE_FILES["/"]
        return FileResponse(file, media_type=media_type, headers=NO_STORE)

    @router.get("/api/connect/status")
    async def status(request: Request):
        if not _is_laptop(request, port):
            raise HTTPException(404, "Not found.")
        state = request.app.state
        pairing = state.pairing
        return {
            "code": pairing.code,
            "code_number": pairing.code_number,
            "locked": pairing.is_locked(),
            "phone_connected": getattr(state, "headset_count", 0) > 0,
            "address": connect_address(),
            "port": port,
            "checks": [
                {"name": "Brain", "ready": True},
                {"name": "OURS model", "ready": pipeline is not None and "trained" in pipeline.models},
                {"name": "Detector", "ready": pipeline is not None and pipeline.detector is not None},
            ],
        }

    @router.get("/api/connect/qr.png")
    async def qr_picture(request: Request):
        if not _is_laptop(request, port):
            raise HTTPException(404, "Not found.")
        address = connect_address()
        if address is None:
            raise HTTPException(404, "Not found.")
        host = f"[{address}]" if ":" in address else address
        code = request.app.state.pairing.code
        picture = await run_in_threadpool(_qr_png, f"https://{host}:{port}/pair#code={code}")
        return Response(picture, media_type="image/png", headers=NO_STORE)

    return router
