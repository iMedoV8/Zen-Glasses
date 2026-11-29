import pytest
from fastapi.testclient import TestClient
from starlette.testclient import WebSocketDenialResponse

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings

ORIGIN = "https://testserver"


def _client(host):
    codes = []
    app = create_app(load_settings(), Pairing(announce=codes.append))
    return TestClient(app, client=(host, 50000)), codes[0]


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "::1", "10.0.1.2", "172.31.1.2", "169.254.1.2", "fc00::2", "fe80::2"]
)
def test_security_pairing_code_accepts_local_networks(host):
    client, code = _client(host)
    assert client.post("/api/pair", json={"code": code}, headers={"Origin": ORIGIN}).status_code == 200


def test_security_pairing_code_rejects_cross_origin_http():
    client, code = _client("192.168.1.20")
    response = client.post("/api/pair", json={"code": code}, headers={"Origin": "https://other.test"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_PAIRED"

    response = client.get("/api/health", headers={"Host": "testserver:8000", "Origin": ORIGIN})
    assert response.status_code == 403
    assert client.get(
        "/api/health", headers={"Host": "testserver:8000", "Origin": f"{ORIGIN}:8000"}
    ).is_success


@pytest.mark.parametrize("host", ["8.8.8.8", "100.64.1.2", "192.0.2.1", "172.32.1.2", "2001:4860::1"])
def test_security_pairing_code_rejects_nonlocal_http(host):
    client, _ = _client(host)
    response = client.get("/api/health", headers={"X-Forwarded-For": "127.0.0.1"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "NOT_PAIRED"


@pytest.mark.parametrize("path", ["/ws/glasses", "/ws/audience"])
def test_security_pairing_code_checks_websocket_origin_address_and_token(path):
    client, code = _client("192.168.1.20")
    token = client.post("/api/pair", json={"code": code}).json()["token"]

    with client.websocket_connect(f"{path}?token={token}", headers={"Origin": ORIGIN}):
        pass

    public_client = TestClient(client.app, client=("8.8.8.8", 50000))
    with pytest.raises(WebSocketDenialResponse) as denied:
        with public_client.websocket_connect(f"{path}?token={token}", headers={"Origin": ORIGIN}):
            pytest.fail("Accepted a public address")
    assert denied.value.status_code == 403
    assert denied.value.json()["error"]["code"] == "NOT_PAIRED"

    for query, headers, status in (
        (f"?token={token}", {"Origin": "https://other.test"}, 403),
        (f"?token={token}", {}, 403),
        ("", {"Origin": ORIGIN}, 401),
        ("?token=wrong", {"Origin": ORIGIN}, 401),
    ):
        with pytest.raises(WebSocketDenialResponse) as denied:
            with client.websocket_connect(f"{path}{query}", headers=headers):
                pytest.fail("Accepted an unpaired socket")
        assert denied.value.status_code == status
        assert denied.value.json()["error"]["code"] == "NOT_PAIRED"
