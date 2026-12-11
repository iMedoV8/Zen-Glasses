import asyncio
import json
from base64 import b64encode
from contextlib import ExitStack
from time import monotonic

import anyio
import pytest
from fastapi import WebSocket
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse
from test_recognition import Socket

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


def _diag(**fields):
    return {"type": "diag", "page": "ab12cd34", "t": 42, "event": "camera_start", "detail": "", **fields}


def test_reliable_demo_twice_page_diag_keeps_all_four_frame_slots(paired_client, monkeypatch, capsys):
    monkeypatch.setattr(live, "monotonic", lambda: 0.0)
    with _connect(paired_client, "audience") as audience, _connect(paired_client) as headset:
        headset.send_json(_diag(detail="Ready 1.0_ms:/-"))
        headset.send_json(_diag(t=86_400_000, event="memory"))
        for frame_id in range(4):
            headset.send_json(_frame(frame_id))
            detections = headset.receive_json()
            assert (detections["type"], detections.get("frame_id")) == ("detections", frame_id)
            assert audience.receive_json() == detections
            assert audience.receive_json()["frame_id"] == frame_id

    assert [line for line in capsys.readouterr().out.splitlines() if line.startswith("page diag:")] == [
        "page diag: page=ab12cd34 t=42 event=camera_start detail=Ready 1.0_ms:/-",
        "page diag: page=ab12cd34 t=86400000 event=memory detail=",
    ]


@pytest.mark.parametrize(
    "fields",
    [
        {"event": "unknown_event"},
        {"detail": "x" * 61},
        {"detail": "line\nbreak"},
        {"detail": "tab\tcharacter"},
        {"detail": 123},
        {"t": "42"},
        {"t": 42.0},
        {"t": True},
        {"t": -1},
        {"t": 86_400_001},
        {"page": "abc1234"},
        {"page": "abc123456"},
        {"page": "AB12cd34"},
        {"page": 12345678},
        {"jpeg_b64": JPEG},
    ],
)
def test_security_upload_checks_invalid_page_diag_is_silent(paired_client, fields, capsys):
    with _connect(paired_client) as headset:
        headset.send_json(_diag(**fields))
        headset.send_json(_frame())
        reply = headset.receive_json()
        assert (reply["type"], reply.get("frame_id")) == ("detections", 1042)

    assert "page diag:" not in capsys.readouterr().out


def test_reliable_demo_twice_page_diag_limits_each_connection(paired_client, monkeypatch, capsys):
    now = [0.5]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])

    def burst(headset, count):
        for _ in range(count):
            headset.send_json(_diag())
        headset.send_json(_frame())
        assert headset.receive_json()["type"] == "detections"
        return [line for line in capsys.readouterr().out.splitlines() if line.startswith("page diag:")]

    line = "page diag: page=ab12cd34 t=42 event=camera_start detail="
    with _connect(paired_client) as headset:
        assert burst(headset, 25) == [line] * 20 + ["page diag: dropped 1"]
        now[0] = 1.0
        assert burst(headset, 2) == []
        now[0] = 5.5
        assert burst(headset, 21) == [line] * 20 + ["page diag: dropped 7"]

    with _connect(paired_client) as headset:
        assert burst(headset, 1) == [line]


def test_reliable_demo_twice_headset_socket_logs_lifetime_and_peer_code(paired_client, monkeypatch, capsys):
    now = [100.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    client, token = paired_client

    async def run():
        async with Socket(client.app, token, "glasses") as headset:
            assert capsys.readouterr().out.splitlines() == ["headset socket: open"]
            now[0] = 102.5
            headset.incoming.put_nowait({"type": "websocket.disconnect", "code": 1001, "reason": token})
            await asyncio.wait_for(headset.task, 3)

    asyncio.run(run())
    assert capsys.readouterr().out.splitlines() == ["headset socket: closed code=1001 after=2.50s"]


def test_reliable_demo_twice_headset_socket_logs_server_close_code(paired_client, monkeypatch, capsys):
    now = [100.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    monkeypatch.setattr(live, "WRITE_TIMEOUT", 0.01)
    client, token = paired_client

    async def run():
        headset = Socket(client.app, token, "glasses")
        send = headset.outgoing.put

        async def slow_send(message):
            if message["type"] == "websocket.send":
                now[0] = 105.0
                await asyncio.Event().wait()
            await send(message)

        monkeypatch.setattr(headset.outgoing, "put", slow_send)
        async with headset:
            headset.frame(1, JPEG)
            closing = await asyncio.wait_for(headset.outgoing.get(), 3)
            assert (closing["type"], closing["code"]) == ("websocket.close", 1011)
            await asyncio.wait_for(headset.task, 3)

    asyncio.run(run())
    assert capsys.readouterr().out.splitlines() == [
        "headset socket: open",
        "headset socket: closed code=1011 after=5.00s",
    ]


def test_privacy_stays_on_laptop_page_diag_omits_pairing_token(paired_client, capsys, caplog):
    _, token = paired_client
    with _connect(paired_client) as headset:
        headset.send_json(_diag(detail=f"value {token}"))
        headset.send_json(_frame())
        assert headset.receive_json()["type"] == "detections"

    output = capsys.readouterr().out
    assert token not in output + caplog.text
    assert "page diag: page=ab12cd34 t=42 event=camera_start detail=value [redacted]" in output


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
        for frame_id in range(8):
            now[0] = frame_id * 0.125
            headset.send_json(_frame(frame_id))
            detections = headset.receive_json()
            assert detections["frame_id"] == frame_id
            assert audience.receive_json() == detections
            assert audience.receive_json()["frame_id"] == frame_id

        now[0] = 0.92
        headset.send_json(_frame(8))
        assert headset.receive_json()["code"] == "VALIDATION_ERROR"

        now[0] = 1.0
        headset.send_json(_frame(9))
        assert headset.receive_json()["frame_id"] == 9
        assert audience.receive_json()["frame_id"] == 9
        assert audience.receive_json()["frame_id"] == 9


def test_security_upload_checks_eight_frames_a_second_survive_network_jitter(paired_client, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(live, "monotonic", lambda: now[0])
    with _connect(paired_client) as headset:
        for frame_id in range(24):
            now[0] = 10 + frame_id * 0.125 + (0.02 if frame_id % 3 == 0 else -0.02)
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


def test_reliable_demo_twice_audience_receives_heartbeat_when_idle(paired_client, monkeypatch):
    monkeypatch.setattr(live, "AUDIENCE_HEARTBEAT_SECONDS", 0.02)
    client, token = paired_client

    async def run():
        async with Socket(client.app, token, "audience") as audience:
            beat = await asyncio.wait_for(audience.receive(), 1.0)
            assert beat["type"] == "heartbeat"
            assert isinstance(beat["t"], int) and beat["t"] > 0

    asyncio.run(run())


def test_screen_audience_mirror_rtc_signaling_routes_stamps_viewer_id_and_skips_json_preview(paired_client):
    client, token = paired_client

    async def run():
        async with Socket(client.app, token, "glasses") as headset:
            headset.incoming.put_nowait(
                {"type": "websocket.receive", "text": '{"type":"hello","device":"phone","mode":"headset"}'}
            )
            async with Socket(client.app, token, "audience") as audience:
                # Audience tries to spoof viewer_id; server must replace it with its own ID.
                audience.incoming.put_nowait(
                    {
                        "type": "websocket.receive",
                        "text": '{"type":"rtc","action":"request","viewer_id":"evil"}',
                    }
                )
                req = await headset.receive()
                assert req["type"] == "rtc" and req["action"] == "request"
                viewer_id = req["viewer_id"]
                assert viewer_id and viewer_id != "evil"

                # Headset sends offer -> routed to this audience viewer.
                offer_json = json.dumps(
                    {"type": "rtc", "action": "offer", "viewer_id": viewer_id, "sdp": "v=0\r\n"}
                )
                headset.incoming.put_nowait({"type": "websocket.receive", "text": offer_json})
                offer = await audience.receive()
                assert offer == {"type": "rtc", "action": "offer", "sdp": "v=0\r\n"}

                # Audience sends answer and marks WebRTC connected.
                audience.incoming.put_nowait(
                    {
                        "type": "websocket.receive",
                        "text": '{"type":"rtc","action":"answer","sdp":"v=0\\r\\n"}',
                    }
                )
                answer = await headset.receive()
                assert answer == {"type": "rtc", "action": "answer", "viewer_id": viewer_id, "sdp": "v=0\r\n"}

                audience.incoming.put_nowait(
                    {"type": "websocket.receive", "text": '{"type":"rtc","action":"connected"}'}
                )
                await asyncio.sleep(0.02)

                # Once RTC is connected, audience receives detections without redundant JSON frame_preview.
                headset.frame(1, JPEG)
                det = await headset.receive()
                assert det["type"] == "detections"
                assert await audience.receive() == det
                with pytest.raises(asyncio.TimeoutError):
                    await asyncio.wait_for(audience.outgoing.get(), 0.05)

            # Audience closed -> headset receives close for that viewer_id.
            closed = await headset.receive()
            assert closed == {"type": "rtc", "action": "close", "viewer_id": viewer_id}

    asyncio.run(run())


def test_security_upload_checks_rtc_rejects_oversized_sdp_and_disallowed_actions(paired_client):
    client, token = paired_client

    async def run():
        async with (
            Socket(client.app, token, "glasses") as headset,
            Socket(client.app, token, "audience") as audience,
        ):
            # Oversized SDP (>32768 chars) and disallowed audience action ("offer") are ignored safely.
            audience.incoming.put_nowait(
                {"type": "websocket.receive", "text": '{"type":"rtc","action":"offer","sdp":"v=0"}'}
            )
            audience.incoming.put_nowait(
                {
                    "type": "websocket.receive",
                    "text": '{"type":"rtc","action":"answer","sdp":"' + ("x" * 33000) + '"}',
                }
            )
            audience.incoming.put_nowait(
                {"type": "websocket.receive", "text": '{"type":"rtc","action":"request"}'}
            )
            req = await headset.receive()
            assert req["action"] == "request"

    asyncio.run(run())


def test_screen_audience_mirror_binary_preview_relays_only_to_fallback_viewers(paired_client):
    client, token = paired_client
    raw_jpeg = b"\xff\xd8\xff\xe0binary preview frame\xff\xd9"

    async def run():
        async with (
            Socket(client.app, token, "glasses") as headset,
            Socket(client.app, token, "audience") as legacy_audience,
            Socket(client.app, token, "audience") as fallback_audience,
        ):
            fallback_audience.incoming.put_nowait(
                {"type": "websocket.receive", "text": '{"type":"rtc","action":"fallback"}'}
            )
            fb = await headset.receive()
            assert fb["type"] == "rtc" and fb["action"] == "fallback"

            # Invalid (non-JPEG) binary payload is ignored.
            headset.incoming.put_nowait({"type": "websocket.receive", "bytes": b"not-a-jpeg"})
            # Valid JPEG binary preview goes immediately to fallback viewer only.
            headset.incoming.put_nowait({"type": "websocket.receive", "bytes": raw_jpeg})
            packet = await asyncio.wait_for(fallback_audience.outgoing.get(), 1.0)
            assert packet["type"] == "websocket.send" and packet.get("bytes") == raw_jpeg

            # Legacy audience gets no binary bytes; normal frame sends JSON preview to legacy only.
            headset.frame(7, JPEG)
            det = await headset.receive()
            assert det["frame_id"] == 7
            assert await legacy_audience.receive() == det
            assert await legacy_audience.receive() == {
                "type": "frame_preview",
                "frame_id": 7,
                "jpeg_b64": JPEG,
            }
            assert await fallback_audience.receive() == det
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(fallback_audience.outgoing.get(), 0.05)

    asyncio.run(run())


def test_reliable_demo_twice_uvicorn_disables_ws_per_message_deflate():
    from pathlib import Path

    source = (Path(__file__).resolve().parents[2] / "src/zen_glasses/api/__main__.py").read_text(
        encoding="utf-8"
    )
    assert "ws_per_message_deflate=False" in source
