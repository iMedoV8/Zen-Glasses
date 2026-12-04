"""Receive the paired headset's local PCM stream."""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from zen_glasses.api.messages import AudioControl, AudioHello
from zen_glasses.assistant.voice_link import VoiceLink
from zen_glasses.assistant.voice_worker import FRAME_BYTES

MAX_CONTROL_BYTES = 256


def create_audio_router(voice: VoiceLink) -> APIRouter:
    router = APIRouter()

    @router.websocket("/ws/audio")
    async def audio_socket(websocket: WebSocket) -> None:
        session = voice.open_stream()
        try:
            await websocket.accept()
            if session is None:
                await websocket.close(code=4409)
                return

            initial = await websocket.receive()
            if initial["type"] == "websocket.disconnect":
                return
            hello = initial.get("text")
            if hello is None or len(hello) > MAX_CONTROL_BYTES:
                await websocket.close(code=1003)
                return
            AudioHello.model_validate_json(hello)
            voice.confirm_stream()
            if voice.state == "unavailable":
                await websocket.close(code=1013)
                return

            while True:
                packet = await websocket.receive()
                if packet["type"] == "websocket.disconnect":
                    return
                data = packet.get("bytes")
                if data is not None and len(data) == FRAME_BYTES:
                    voice.frame(data)
                    continue
                control = packet.get("text")
                if control is None or len(control) > MAX_CONTROL_BYTES:
                    await websocket.close(code=1003)
                    return
                voice.control(AudioControl.model_validate_json(control).type)
        except ValidationError:
            await websocket.close(code=1003)
        except WebSocketDisconnect:
            pass
        finally:
            if session is not None:
                voice.close_stream(session)

    return router
