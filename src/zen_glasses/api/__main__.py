"""Start the brain over HTTPS with the local certificate."""

import logging
from pathlib import Path

import uvicorn
from uvicorn.protocols.websockets.websockets_sansio_impl import WebSocketsSansIOProtocol

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.assistant.cloud import load_api_key, make_clouds
from zen_glasses.assistant.speech import WhisperSpeech
from zen_glasses.config import load_settings
from zen_glasses.memory.database import MemoryStartError
from zen_glasses.memory.store import MemoryStore


class _WebSocketLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Uvicorn logs WebSocket handshakes on uvicorn.error even with access logging off.
        if isinstance(record.args, tuple) and str(record.msg).startswith('%s - "WebSocket %s"'):
            client, path, *rest = record.args
            record.args = (client, path.partition("?")[0], *rest)
        return True


def _load_laptop_speech(model_dir: Path, *, eager: bool) -> WhisperSpeech | None:
    if not model_dir.is_dir():
        print("laptop speech: not loaded (FileNotFoundError)", flush=True)
        return None
    try:
        speech = WhisperSpeech(model_dir, eager=eager)
    except Exception as exc:
        print(f"laptop speech: not loaded ({type(exc).__name__})", flush=True)
        return None
    print("laptop speech: ready" if eager else "laptop speech: clip backup on request", flush=True)
    return speech


class BrainWebSocket(WebSocketsSansIOProtocol):
    def keepalive_timeout(self) -> None:
        super().keepalive_timeout()
        # A lost phone cannot answer the TLS goodbye. Waiting for it would hold its place for 30 more seconds.
        self.transport.abort()


def main() -> None:
    try:
        settings = load_settings()
    except ValueError as exc:
        raise SystemExit(str(exc)) from None

    if not all(Path(path).is_file() for path in (settings.ssl_certfile, settings.ssl_keyfile)):
        raise SystemExit('TLS certificate or key is missing. See "Starting the brain" in docs/README.md.')

    try:
        store = MemoryStore(Path(settings.data_dir)) if settings.detections == "real" else None
    except MemoryStartError as exc:
        raise SystemExit(str(exc)) from None

    try:
        api_key = load_api_key()
        gemini_key = load_api_key(variable="GEMINI_API_KEY")
        print("cloud key: set" if api_key or gemini_key else "cloud key: not set", flush=True)
        clouds = make_clouds(settings, api_key, gemini_key)
        local_speech = None
        if settings.detections == "real":
            local_speech = _load_laptop_speech(
                Path(settings.voice_whisper_dir), eager=settings.voice_stack == "clips"
            )
        pairing = Pairing(announce=lambda code: print(f"Pairing code: {code}", flush=True))
        pipeline = None
        if settings.detections == "real":
            from zen_glasses.api.startup import load_faces, load_recognition

            pipeline = load_recognition(
                everyday_kinds=settings.everyday_kinds,
                everyday_min_confidence=settings.everyday_min_confidence,
                trained_object_threshold=settings.trained_object_threshold,
                match_top_k=settings.match_top_k,
                match_margin=settings.match_margin,
            )
            if pipeline is not None:
                load_faces(pipeline, settings.face_threshold)
        app = create_app(
            settings, pairing, pipeline=pipeline, store=store, clouds=clouds, local_speech=local_speech
        )
        server_log = logging.getLogger("uvicorn.error")
        log_filter = _WebSocketLogFilter()
        server_log.addFilter(log_filter)
        try:
            uvicorn.run(
                app,
                host=settings.host,
                port=settings.port,
                ssl_certfile=settings.ssl_certfile,
                ssl_keyfile=settings.ssl_keyfile,
                access_log=False,
                log_level="info",
                proxy_headers=False,
                # Notice a lost headset soon, so its one place is free when it reconnects.
                ws=BrainWebSocket,
                ws_ping_interval=2.0,
                ws_ping_timeout=2.0,
                ws_per_message_deflate=False,
            )
        finally:
            server_log.removeFilter(log_filter)
    finally:
        if store is not None:
            store.close()  # Also release the lock if startup failed before the ASGI lifespan.


if __name__ == "__main__":
    main()
