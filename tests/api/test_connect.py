import socket
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings

STATUS = "/api/connect/status"
QR = "/api/connect/qr.png"


def connect_client(*, client="127.0.0.1", host_header="localhost:8443", pipeline=None, **overrides):
    settings = load_settings().model_copy(
        update={"detections": "fake", "port": 8443, "connect_address": "192.168.1.20"} | overrides
    )
    pairing = Pairing()
    app = create_app(settings, pairing, pipeline=pipeline)
    return TestClient(
        app,
        base_url="https://localhost:8443",
        client=(client, 50000),
        headers={"Host": host_header},
        follow_redirects=False,
    ), pairing


@pytest.mark.parametrize("client", ["127.0.0.1", "::1", "::ffff:127.0.0.1"])
@pytest.mark.parametrize("host", ["localhost:8443", "127.0.0.1:8443", "[::1]:8443"])
def test_screen_connect_page_is_available_on_the_laptop(client, host):
    browser, pairing = connect_client(client=client, host_header=host)
    page = browser.get("/")
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert 'id="qr"' in page.text and "/home/home.js" in page.text
    assert page.headers["cache-control"] == "no-store"

    status = browser.get(STATUS)
    assert status.status_code == 200
    assert status.headers["cache-control"] == "no-store"
    assert status.json() == {
        "code": pairing.code,
        "code_number": pairing.code_number,
        "locked": False,
        "phone_connected": False,
        "address": "192.168.1.20",
        "port": 8443,
        "checks": [
            {"name": "Brain", "ready": True},
            {"name": "OURS model", "ready": False},
            {"name": "Detector", "ready": False},
        ],
    }
    qr = browser.get(QR)
    assert qr.status_code == 200
    assert qr.headers["content-type"] == "image/png"
    assert qr.headers["cache-control"] == "no-store"
    assert qr.content.startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.parametrize(
    ("client", "host"),
    [
        ("192.168.1.30", "localhost:8443"),
        ("192.168.1.30", "192.168.1.20:8443"),
        ("127.0.0.1", "evil.example:8443"),
        ("::1", "192.168.1.20:8443"),
        ("127.0.0.1", "localhost"),
        ("127.0.0.1", "LOCALHOST:8443"),
        ("127.0.0.1", "localhost:8000"),
    ],
)
def test_security_pairing_code_requires_loopback_and_exact_host(client, host):
    browser, pairing = connect_client(client=client, host_header=host)
    page = browser.get("/")
    assert page.status_code == 307
    assert page.headers["location"] == "/pair"
    assert pairing.code not in page.text
    for path in (STATUS, QR):
        response = browser.get(path)
        assert response.status_code == 404
        assert pairing.code not in response.text
        assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("client", "headers"),
    [("192.0.2.1", {}), ("127.0.0.1", {"Origin": "https://other.test"})],
)
def test_security_pairing_code_connect_still_checks_the_connection(client, headers):
    laptop, _ = connect_client()
    assert laptop.get(STATUS).status_code == 200
    browser, pairing = connect_client(client=client)
    response = browser.get(STATUS, headers=headers)
    assert response.status_code == 403
    assert pairing.code not in response.text
    for path in ("/", QR):
        assert browser.get(path, headers=headers).status_code == 403


@pytest.mark.parametrize("path,expected", [("/", 307), (STATUS, 404), (QR, 404)])
def test_security_pairing_code_rejects_two_host_headers(path, expected):
    browser, _ = connect_client()
    response = browser.get(path, headers=[("Host", "localhost:8443"), ("Host", "evil.example:8443")])
    assert response.status_code == expected


@pytest.mark.parametrize(
    ("address", "url_host"), [("192.168.1.20", "192.168.1.20"), ("fd00::1", "[fd00::1]")]
)
def test_screen_connect_page_qr_decodes_and_changes_after_rotation(address, url_host):
    browser, pairing = connect_client(connect_address=address)

    def read_qr(number):
        response = browser.get(QR, params={"n": number})
        assert response.status_code == 200
        image = cv2.imdecode(np.frombuffer(response.content, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        return cv2.QRCodeDetector().detectAndDecode(image)[0]

    initial = browser.get(STATUS).json()
    assert initial["address"] == address
    prefix = f"https://{url_host}:8443/pair#code="
    assert read_qr(initial["code_number"]) == prefix + initial["code"]

    wrong = f"{(int(pairing.code) + 1) % 1_000_000:06d}"
    for _ in range(5):
        assert browser.post("/api/pair", json={"code": wrong}).status_code == 401
    rotated = browser.get(STATUS).json()
    assert rotated["locked"] is True
    assert rotated["code_number"] == initial["code_number"] + 1
    assert rotated["code"] != initial["code"]
    assert read_qr(rotated["code_number"]) == prefix + rotated["code"]


@pytest.mark.parametrize(
    ("setting", "host", "found", "expected"),
    [
        ("10.0.0.5", "192.168.1.20", "192.168.1.30", "10.0.0.5"),
        (None, "192.168.1.20", "192.168.1.30", "192.168.1.20"),
        (None, None, "192.168.1.30", "192.168.1.30"),
        (None, "127.0.0.1", "192.168.1.30", "192.168.1.30"),
        (None, None, "8.8.8.8", None),
        (None, None, None, None),
    ],
)
def test_screen_connect_page_address_selection(monkeypatch, setting, host, found, expected):
    attempts = []

    def connect(sock, destination):
        assert sock.type == socket.SOCK_DGRAM
        attempts.append(destination[0])
        if found is None:
            raise OSError("no route")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "getsockname", lambda _sock: (found, 50000))
    bind_settings = {"host": host} if host is not None else {}
    browser, _ = connect_client(connect_address=setting, **bind_settings)
    response = browser.get(STATUS)
    assert response.status_code == 200
    assert response.json()["address"] == expected
    assert attempts == (["10.255.255.255"] if setting is None and host != "192.168.1.20" else [])
    assert browser.get(QR).status_code == (404 if expected is None else 200)


@pytest.mark.parametrize(
    ("mode", "slots", "detector", "ready"),
    [
        ("real", {"trained": object()}, None, [True, True, False]),
        ("real", {"untrained": object()}, object(), [True, False, True]),
        ("fake", {"trained": object()}, object(), [True, False, False]),
    ],
)
def test_screen_connect_page_reports_only_ready_components(mode, slots, detector, ready):
    pipeline = SimpleNamespace(models=slots, detector=detector)
    browser, _ = connect_client(pipeline=pipeline, detections=mode)
    response = browser.get(STATUS)
    assert response.status_code == 200
    assert response.json()["checks"] == [
        {"name": name, "ready": active}
        for name, active in zip(("Brain", "OURS model", "Detector"), ready, strict=True)
    ]


def test_screen_connect_page_reports_accepted_headsets():
    browser, pairing = connect_client()
    with browser:
        assert browser.get(STATUS).json()["phone_connected"] is False
        token = browser.post("/api/pair", json={"code": pairing.code}).json()["token"]
        with browser.websocket_connect(
            f"/ws/glasses?token={token}", headers={"Origin": "https://localhost:8443"}
        ) as headset:
            headset.send_json({"type": "test"})
            assert headset.receive_json()["type"] == "error"
            assert browser.get(STATUS).json()["phone_connected"] is True
        assert browser.get(STATUS).json()["phone_connected"] is False


def test_screen_connect_page_qr_decodes_local_hostname():
    hostname = "demo-mac.local"
    browser, pairing = connect_client(connect_address=None, connect_hostname=hostname)
    qr = browser.get(QR)

    assert browser.get(STATUS).json()["address"] == hostname
    assert qr.status_code == 200
    image = cv2.imdecode(np.frombuffer(qr.content, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
    assert (
        cv2.QRCodeDetector().detectAndDecode(image)[0] == f"https://{hostname}:8443/pair#code={pairing.code}"
    )

    phone, _ = connect_client(client="172.20.10.1", host_header=f"{hostname}:8443", connect_hostname=hostname)
    assert phone.get(STATUS).status_code == 404
    assert phone.get(QR).status_code == 404
