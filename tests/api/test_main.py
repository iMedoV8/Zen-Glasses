import asyncio
import json
import logging
from base64 import b64encode

import pytest
import uvicorn
from fastapi.testclient import TestClient
from uvicorn.protocols.websockets.auto import AutoWebSocketsProtocol
from uvicorn.server import ServerState


@pytest.fixture
def cert_paths(tmp_path, monkeypatch):
    certificate = tmp_path / "brain.pem"
    key = tmp_path / "brain-key.pem"
    monkeypatch.setenv("ZEN_SSL_CERTFILE", str(certificate))
    monkeypatch.setenv("ZEN_SSL_KEYFILE", str(key))
    return certificate, key


@pytest.mark.parametrize("missing", [0, 1, 2])
def test_security_pairing_code_missing_tls_files_stop_startup(cert_paths, missing, monkeypatch, capsys):
    from zen_glasses.api import __main__ as brain

    for index, path in enumerate(cert_paths):
        if index != missing and missing != 2:
            path.touch()

    def unexpected_start(*args, **kwargs):
        pytest.fail("Started despite missing TLS files")

    monkeypatch.setattr(uvicorn, "run", unexpected_start)
    with pytest.raises(SystemExit, match="Starting the brain"):
        brain.main()
    assert capsys.readouterr().out == ""


def test_screen_reconnect_finds_dead_connections_quickly(cert_paths, monkeypatch):
    from zen_glasses.api import __main__ as brain

    monkeypatch.setenv("ZEN_HOST", "127.0.0.1")
    monkeypatch.setenv("ZEN_DETECTIONS", "fake")
    for path in cert_paths:
        path.touch()
    started = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: started.append(options))
    brain.main()
    (options,) = started
    assert options.get("ws_ping_interval") == 2.0
    assert options.get("ws_ping_timeout") == 2.0


def test_privacy_stays_on_laptop_logs_exclude_pairing_and_picture_data(
    cert_paths, monkeypatch, capsys, caplog
):
    from zen_glasses.api import __main__ as brain

    monkeypatch.setenv("ZEN_HOST", "127.0.0.1")
    monkeypatch.setenv("ZEN_DETECTIONS", "fake")
    for path in cert_paths:
        path.touch()
    caplog.set_level(logging.INFO)
    jpeg = b64encode(b"\xff\xd8\xffsynthetic log test").decode()
    private_values = [jpeg]

    async def rejected_upgrade(app, token):
        # Use Uvicorn's real logging path without opening a network socket.
        config = uvicorn.Config(app, log_config=None, access_log=False)
        protocol = AutoWebSocketsProtocol(config, ServerState(), {})
        protocol.scope = {
            "client": ("192.168.1.20", 50000),
            "path": "/ws/glasses",
            "query_string": f"token={token}".encode(),
        }
        await protocol.send({"type": "websocket.http.response.start", "status": 403})

    def run(app, **options):
        assert options == {
            "host": "127.0.0.1",
            "port": 8000,
            "ssl_certfile": str(cert_paths[0]),
            "ssl_keyfile": str(cert_paths[1]),
            "access_log": False,
            "log_level": "info",
            "proxy_headers": False,
            "ws_ping_interval": 2.0,
            "ws_ping_timeout": 2.0,
        }
        code = capsys.readouterr().out.split()[-1]
        tried = f"{(int(code) + 1) % 1_000_000:06d}"
        client = TestClient(app, client=("192.168.1.20", 50000))
        assert client.post("/api/pair", json={"code": tried}).status_code == 401
        token = client.post("/api/pair", json={"code": code}).json()["token"]
        private_values.extend((code, tried, token))
        with client.websocket_connect(
            f"/ws/glasses?token={token}", headers={"Origin": "https://testserver"}
        ) as ws:
            ws.send_json({"type": "frame", "frame_id": 1, "ts": 1794048000123, "jpeg_b64": jpeg})
            assert ws.receive_json()["type"] == "detections"
            ws.send_text(json.dumps({"type": "bad", "jpeg_b64": jpeg}))
            assert ws.receive_json()["code"] == "VALIDATION_ERROR"

        asyncio.run(rejected_upgrade(app, token))

    monkeypatch.setattr(uvicorn, "run", run)
    brain.main()
    assert 'WebSocket /ws/glasses" 403' in caplog.text
    for value in private_values:
        assert value not in caplog.text, "A log contains private data"
