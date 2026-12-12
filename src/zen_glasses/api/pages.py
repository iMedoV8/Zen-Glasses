"""Serve the small, fixed list of browser files."""

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

STATIC = Path(__file__).resolve().parent / "static"
PAGE_FILES = {
    "/": (STATIC / "home/index.html", "text/html"),
    "/home/home.css": (STATIC / "home/home.css", "text/css"),
    "/home/home.js": (STATIC / "home/home.js", "text/javascript"),
    "/pair": (STATIC / "pair/index.html", "text/html"),
    "/pair/": (STATIC / "pair/index.html", "text/html"),
    "/pair/pair.css": (STATIC / "pair/pair.css", "text/css"),
    "/pair/pair.js": (STATIC / "pair/pair.js", "text/javascript"),
    "/css/glass.css": (STATIC / "css/glass.css", "text/css"),
    "/css/fonts.css": (STATIC / "css/fonts.css", "text/css"),
    "/fonts/BarlowSemiCondensed-Regular.ttf": (STATIC / "fonts/BarlowSemiCondensed-Regular.ttf", "font/ttf"),
    "/fonts/BarlowSemiCondensed-Medium.ttf": (STATIC / "fonts/BarlowSemiCondensed-Medium.ttf", "font/ttf"),
    "/fonts/BarlowSemiCondensed-SemiBold.ttf": (
        STATIC / "fonts/BarlowSemiCondensed-SemiBold.ttf",
        "font/ttf",
    ),
    "/fonts/BarlowSemiCondensed-Bold.ttf": (STATIC / "fonts/BarlowSemiCondensed-Bold.ttf", "font/ttf"),
    "/js/api.js": (STATIC / "js/api.js", "text/javascript"),
    "/headset": (STATIC / "headset/index.html", "text/html"),
    "/headset/": (STATIC / "headset/index.html", "text/html"),
    "/headset/headset.css": (STATIC / "headset/headset.css", "text/css"),
    "/headset/headset.js": (STATIC / "headset/headset.js", "text/javascript"),
    "/headset/manifest.webmanifest": (STATIC / "headset/manifest.webmanifest", "application/manifest+json"),
    "/headset/maths.js": (STATIC / "headset/maths.js", "text/javascript"),
    "/headset/camera.js": (STATIC / "headset/camera.js", "text/javascript"),
    "/headset/mirror.js": (STATIC / "headset/mirror.js", "text/javascript"),
    "/headset/cards.js": (STATIC / "headset/cards.js", "text/javascript"),
    "/headset/voice.js": (STATIC / "headset/voice.js", "text/javascript"),
    "/headset/diag.js": (STATIC / "headset/diag.js", "text/javascript"),
    "/headset/audio-worklet.js": (STATIC / "headset/audio-worklet.js", "text/javascript"),
    "/js/live.js": (STATIC / "js/live.js", "text/javascript"),
    "/audience": (STATIC / "audience/index.html", "text/html"),
    "/audience/": (STATIC / "audience/index.html", "text/html"),
    "/audience/audience.css": (STATIC / "audience/audience.css", "text/css"),
    "/audience/audience.js": (STATIC / "audience/audience.js", "text/javascript"),
    "/memory": (STATIC / "memory/index.html", "text/html"),
    "/memory/": (STATIC / "memory/index.html", "text/html"),
    "/memory/memory.css": (STATIC / "memory/memory.css", "text/css"),
    "/memory/memory.js": (STATIC / "memory/memory.js", "text/javascript"),
}

router = APIRouter()


def _serve_file(file: Path, media_type: str):
    async def serve() -> FileResponse:
        return FileResponse(
            file,
            media_type=media_type,
            headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"},
        )

    return serve


for address, (file, media_type) in PAGE_FILES.items():
    if address != "/":  # The connect router serves this page after checking the laptop.
        router.add_api_route(address, _serve_file(file, media_type), methods=["GET"], include_in_schema=False)
