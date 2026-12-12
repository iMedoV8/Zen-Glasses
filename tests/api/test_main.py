import asyncio
import json
import logging
import os
import socket
import ssl
import subprocess
from base64 import b64encode
from threading import Event, Thread
from time import monotonic, sleep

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


def test_screen_reconnect_frozen_headset_is_closed_without_a_tls_goodbye(cert_paths, monkeypatch):
    """A frozen phone never answers the TLS goodbye. Python waits 30 seconds for it."""
    from zen_glasses.api import __main__ as brain

    certificate, key = cert_paths
    make_certificate = "openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost".split()
    subprocess.run(
        [*make_certificate, "-keyout", str(key), "-out", str(certificate)], check=True, capture_output=True
    )
    monkeypatch.setenv("ZEN_DETECTIONS", "fake")
    started = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **options: started.append(options))
    brain.main()
    (options,) = started
    disconnected = Event()

    async def app(scope, receive, send):
        assert (await receive())["type"] == "websocket.connect"
        await send({"type": "websocket.accept"})
        while (await receive())["type"] != "websocket.disconnect":
            pass
        disconnected.set()

    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=0,
        ssl_certfile=str(certificate),
        ssl_keyfile=str(key),
        ws=options.get("ws", "auto"),
        ws_ping_interval=0.1,
        ws_ping_timeout=0.1,
        lifespan="off",
        log_config=None,
    )
    server = uvicorn.Server(config)
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = monotonic() + 5
        while not server.started and monotonic() < deadline:
            sleep(0.01)
        assert server.started
        address = server.servers[0].sockets[0].getsockname()
        context = ssl.create_default_context(cafile=str(certificate))
        context.check_hostname = False
        with (
            socket.create_connection(address, timeout=5) as plain,
            context.wrap_socket(plain) as headset,
        ):
            headset.sendall(
                b"GET / HTTP/1.1\r\nHost: localhost\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                b"Sec-WebSocket-Key: " + b64encode(os.urandom(16)) + b"\r\nSec-WebSocket-Version: 13\r\n\r\n"
            )
            assert headset.recv(4096).startswith(b"HTTP/1.1 101")
            # From here, the headset is frozen: it reads and sends nothing, but its socket stays open.
            assert disconnected.wait(5)
    finally:
        server.should_exit = server.force_exit = True
        thread.join(5)
    assert not thread.is_alive()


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
        assert issubclass(brain.BrainWebSocket, AutoWebSocketsProtocol)
        protocol = brain.BrainWebSocket(config, ServerState(), {})
        protocol.scope = {
            "client": ("192.168.1.20", 50000),
            "path": "/ws/glasses",
            "query_string": f"token={token}".encode(),
        }
        await protocol.send({"type": "websocket.http.response.start", "status": 403})

    def run(app, **options):
        assert options == {
            "host": "127.0.0.1",
            "port": 8443,
            "ssl_certfile": str(cert_paths[0]),
            "ssl_keyfile": str(cert_paths[1]),
            "access_log": False,
            "log_level": "info",
            "proxy_headers": False,
            "ws": brain.BrainWebSocket,
            "ws_ping_interval": 2.0,
            "ws_ping_timeout": 2.0,
            "ws_per_message_deflate": False,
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
