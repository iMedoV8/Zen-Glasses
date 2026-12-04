from base64 import b64encode
from contextlib import ExitStack
from time import monotonic

import anyio
import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

from zen_glasses.api import live
from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings

JPEG = b64encode(b"\xff\xd8\xffsynthetic test frame").decode()
ORIGIN = {"Origin": "https://testserver"}


@pytest.fixture
def paired_client():
    codes = []
    settings = load_settings().model_copy(update={"detections": "fake"})
    app = create_app(settings, Pairing(announce=codes.append))
    with TestClient(app, client=("192.168.1.20", 50000)) as client:
        token = client.post("/api/pair", json={"code": codes[0]}).json()["token"]
        yield client, token


def _connect(paired_client, role="glasses"):
    client, token = paired_client
    return client.websocket_connect(f"/ws/{role}?token={token}", headers=ORIGIN)


def _frame(frame_id=1042, jpeg_b64=JPEG):
    return {"type": "frame", "frame_id": frame_id, "ts": 1794048000123, "jpeg_b64": jpeg_b64}


@pytest.mark.parametrize("socket_error", [False, True], ids=["disconnect", "error"])
def test_screen_connect_page_headset_count_is_released(paired_client, monkeypatch, socket_error):
    client, _ = paired_client
    state = client.app.state
    assert state.headset_count == 0
    if socket_error:

        async def fail_after_message(websocket, *_args):
            await websocket.receive()
            raise RuntimeError("synthetic socket error")

        monkeypatch.setattr(live, "_receive_frames", fail_after_message)
        with pytest.raises(RuntimeError, match="synthetic socket error"), _connect(paired_client) as headset:
            assert state.headset_count == 1
            headset.send_text("test")
    else:
        with _connect(paired_client) as headset:
            headset.send_json(_frame())
            assert headset.receive_json()["type"] == "detections"
            assert state.headset_count == 1
    assert state.headset_count == 0


def test_security_pairing_code_headset_and_audience_message_shapes(paired_client):
    with _connect(paired_client, "audience") as audience, _connect(paired_client) as headset:
        headset.send_json({"type": "hello", "device": "phone-headset", "mode": "headset"})
        headset.send_json({"type": "tap", "track_id": 7})
        headset.send_json(_frame())

        detections = headset.receive_json()
        assert set(detections) == {"type", "frame_id", "latency_ms", "items"}
        assert detections["type"] == "detections"
        assert detections["frame_id"] == 1042
        assert detections["latency_ms"] >= 0
        assert {item["state"] for item in detections["items"]} == {"confirmed", "unsure", "everyday"}
        for item in detections["items"]:
            assert set(item) == {
                "track_id",
                "entity_id",
                "label",
                "type",
                "confidence",
                "state",
                "box",
                "kind",
            }
            assert item["type"] == "item" and 0 <= item["confidence"] <= 1
            assert len(item["box"]) == 4 and all(isinstance(x, float) and 0 <= x <= 1 for x in item["box"])
            if item["state"] == "confirmed":
                assert item["label"] == "Example item" and isinstance(item["entity_id"], int)
            else:
                assert item["label"] is None and item["entity_id"] is None
            if item["state"] == "everyday":
                assert (item["kind"], item["confidence"]) == ("cup", 0.8)
            else:
                assert item["kind"] == "bottle"

        assert audience.receive_json() == detections
        assert audience.receive_json() == {"type": "frame_preview", "frame_id": 1042, "jpeg_b64": JPEG}

    with _connect(paired_client) as headset:
        headset.send_json(_frame())
        assert headset.receive_json() == detections


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ({"type": "unknown"}, "VALIDATION_ERROR"),
        ({"type": "hello", "device": "phone-headset", "mode": "headset", "extra": True}, "VALIDATION_ERROR"),
        ({"type": "tap", "track_id": "7"}, "VALIDATION_ERROR"),
        (_frame(jpeg_b64="!!!"), "UNSUPPORTED_MEDIA"),
        (_frame(jpeg_b64=b64encode(b"not a jpeg").decode()), "UNSUPPORTED_MEDIA"),
    ],
)
def test_security_upload_checks_bad_messages_leave_connection_usable(paired_client, message, code):
    with _connect(paired_client) as headset:
        headset.send_json(message)
        error = headset.receive_json()
        expected_fields = {"type", "code", "message"}
        if message["type"] == "frame":
            expected_fields.add("frame_id")
            assert error["frame_id"] == message["frame_id"]
        assert set(error) == expected_fields
        assert error["type"] == "error" and error["code"] == code
        headset.send_json(_frame())
        assert headset.receive_json()["type"] == "detections"


def test_security_upload_checks_frames_use_decoded_byte_limit(paired_client):
    jpeg = b"\xff\xd8\xff" + b"x" * (2 * 1024 * 1024 - 3)
    with _connect(paired_client) as headset:
        # These two byte lengths have the same base64 length.
        headset.send_json(_frame(jpeg_b64=b64encode(jpeg + b"x").decode()))
        assert headset.receive_json()["code"] == "FILE_TOO_LARGE"
        headset.send_json(_frame(jpeg_b64=b64encode(jpeg).decode()))
        assert headset.receive_json()["type"] == "detections"


def test_security_upload_checks_fast_frames_are_dropped_and_never_broadcast(paired_client, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    with _connect(paired_client, "audience") as audience, _connect(paired_client) as headset:
        for frame_id, seconds in enumerate((0.0, 0.25, 0.50, 0.75)):
            now[0] = seconds
            headset.send_json(_frame(frame_id))
            detections = headset.receive_json()
            assert detections["frame_id"] == frame_id
            assert audience.receive_json() == detections
            assert audience.receive_json()["frame_id"] == frame_id

        now[0] = 0.90
        headset.send_json(_frame(4))
        assert headset.receive_json()["code"] == "VALIDATION_ERROR"

        now[0] = 1.0
        headset.send_json(_frame(5))
        assert headset.receive_json()["frame_id"] == 5
        assert audience.receive_json()["frame_id"] == 5
        assert audience.receive_json()["frame_id"] == 5


def test_security_upload_checks_four_frames_a_second_survive_network_jitter(paired_client, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    with _connect(paired_client) as headset:
        for frame_id in range(12):
            now[0] = 10 + frame_id * 0.25 + (0.02 if frame_id % 3 == 0 else -0.02)
            headset.send_json(_frame(frame_id))
            assert headset.receive_json().get("frame_id") == frame_id


def test_reliable_demo_twice_slow_audience_page_never_delays_the_headset(paired_client, monkeypatch):
    send_json = WebSocket.send_json

    async def slow_for_audience(self, data, mode="text"):
        if self.url.path == "/ws/audience":
            await anyio.sleep(1)
        await send_json(self, data, mode)

    monkeypatch.setattr(WebSocket, "send_json", slow_for_audience)
    with _connect(paired_client, "audience"), _connect(paired_client) as headset:
        started = monotonic()
        for frame_id in range(3):
            headset.send_json(_frame(frame_id))
            assert headset.receive_json()["frame_id"] == frame_id
        assert monotonic() - started < 1


@pytest.mark.parametrize(("role", "capacity"), [("glasses", 1), ("audience", 3)])
def test_security_pairing_code_limits_connections_and_releases_slots(paired_client, role, capacity):
    with ExitStack() as connections:
        for _ in range(capacity):
            connections.enter_context(_connect(paired_client, role))
        with pytest.raises(WebSocketDenialResponse) as denied, _connect(paired_client, role):
            pytest.fail("Accepted a connection over the limit")
        assert denied.value.status_code == 429
        assert denied.value.json()["error"]["code"] == "VALIDATION_ERROR"

    with _connect(paired_client, role):
        pass


@pytest.mark.parametrize(
    "message",
    [
        {
            "type": "detections",
            "frame_id": 1,
            "latency_ms": 3,
            "items": [
                {
                    "track_id": 9,
                    "entity_id": None,
                    "label": None,
                    "type": "item",
                    "confidence": 0.4,
                    "state": "unsure",
                    "box": [0.20, 0.55, 0.29, 0.88],
                },
            ],
        },
        {
            "type": "reminder",
            "reminder_id": 21,
            "text": "Ask about the deadline",
            "trigger": {"id": 3, "name": "Example item"},
            "speak": True,
        },
        {"type": "heartbeat", "t": 1794048000123},
        {
            "type": "error",
            "code": "BUSY",
            "frame_id": 1043,
            "retry_ms": 250,
            "message": "The brain is busy. Send the next picture.",
        },
        {
            "type": "enrolment",
            "id": "en_8f2",
            "version": 1,
            "status": "collecting",
            "collected": 0,
            "wanted": 10,
            "message": "Getting ready…",
            "hint": "preparing",
        },
        {
            "type": "assistant",
            "reply": "Last seen near the laptop.",
            "speak": True,
            "evidence": [{"snapshot_url": "/api/snapshots/2026-11-23/example.jpg"}],
        },
        {
            "type": "assistant",
            "reply": "A digital multimeter.",
            "speak": True,
            "source": "cloud_vision",
            "trained_by": "pretrained",
        },
        {"type": "cloud", "state": "sending"},
        {"type": "log", "ts": "2026-11-23T10:05:10Z", "line": "Sighting: Example item"},
        {
            "type": "metrics",
            "fps": 4.2,
            "latency_ms_p50": 230,
            "object_model": {"name": "zen-ft", "trained_by": "us"},
        },
    ],
)
def test_reliable_demo_twice_live_models_match_documented_messages(message):
    from zen_glasses.api.messages import BRAIN_MESSAGE

    model = BRAIN_MESSAGE.validate_python(message)
    assert model.model_dump(mode="json", exclude_unset=True) == message
