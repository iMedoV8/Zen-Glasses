import re

import pytest
from fastapi.testclient import TestClient

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings


@pytest.fixture
def pairing_client():
    codes = []
    pairing = Pairing(announce=codes.append)
    client = TestClient(create_app(load_settings(), pairing), client=("192.168.1.20", 50000))
    return client, codes


@pytest.fixture
def now(monkeypatch):
    """A clock the test moves by hand."""
    now = [1000.0]
    monkeypatch.setattr("zen_glasses.api.pairing.monotonic", lambda: now[0])
    return now


def test_reliable_demo_twice_health_without_token(pairing_client):
    client, _ = pairing_client
    response = client.get("/api/health")
    assert response.status_code == 200
    health = response.json()
    assert set(health) == {"status", "models", "database", "detections", "speech"}
    assert health["status"] == "ok"
    assert health["models"] and set(health["models"].values()) == {"not_loaded"}
    assert health["database"] == "not_loaded"
    assert health["speech"] == "not_loaded"


def test_security_pairing_code_right_code_issues_a_token(pairing_client):
    client, codes = pairing_client
    assert len(codes) == 1
    assert re.fullmatch(r"[0-9]{6}", codes[0])
    response = client.post("/api/pair", json={"code": codes[0]})
    assert response.status_code == 200
    token = response.json()["token"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
    assert client.get("/openapi.json", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_security_pairing_code_number_follows_replacements(now):
    announced = []
    pairing = Pairing(announce=announced.append)
    original = pairing.code
    number = pairing.code_number
    assert original == announced[0]
    wrong = f"{(int(original) + 1) % 1_000_000:06d}"
    for _ in range(4):
        assert pairing.pair(wrong) is None
    assert not pairing.is_locked()
    assert (pairing.code, pairing.code_number) == (original, number)

    assert pairing.pair(wrong) is None
    assert pairing.is_locked()
    assert pairing.code == announced[-1] != original
    assert pairing.code_number == number + 1
    now[0] += 59
    assert pairing.pair(pairing.code) is None
    assert pairing.code_number == number + 1
    now[0] += 1
    assert pairing.pair(pairing.code) is not None


@pytest.mark.parametrize("authorization", [None, "Bearer wrong", "Basic wrong"])
def test_security_pairing_code_protected_route_refuses_unpaired(pairing_client, authorization):
    client, _ = pairing_client
    headers = {"Authorization": authorization} if authorization else {}
    response = client.get("/openapi.json", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_PAIRED"


def test_security_pairing_code_restart_forgets_tokens(pairing_client):
    client, codes = pairing_client
    token = client.post("/api/pair", json={"code": codes[0]}).json()["token"]
    restarted = TestClient(create_app(load_settings()), client=("192.168.1.20", 50000))
    response = restarted.get("/openapi.json", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "NOT_PAIRED"


def test_security_pairing_code_five_consecutive_wrong_tries_rotate_the_code(now, pairing_client):
    client, codes = pairing_client
    old_code = codes[0]
    wrong_code = f"{(int(old_code) + 1) % 1_000_000:06d}"
    for attempts in (4, 5):
        for _ in range(attempts):
            response = client.post("/api/pair", json={"code": wrong_code})
            assert response.status_code == 401
            assert set(response.json()) == {"error"}
            assert response.json()["error"]["code"] == "NOT_PAIRED"
        if attempts == 4:
            assert codes == [old_code]
            token = client.post("/api/pair", json={"code": old_code}).json()["token"]

    assert len(codes) == 2 and codes[1] != old_code
    now[0] += 60
    assert client.post("/api/pair", json={"code": old_code}).status_code == 401
    assert client.post("/api/pair", json={"code": codes[1]}).status_code == 200
    assert client.get("/openapi.json", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_security_pairing_code_guessing_is_slowed_down(now, pairing_client):
    client, codes = pairing_client
    wrong_code = f"{(int(codes[0]) + 1) % 1_000_000:06d}"
    for _ in range(5):
        client.post("/api/pair", json={"code": wrong_code})

    # For 60 seconds even the right code is refused, and guessing does not use up new codes.
    for seconds in (0, 30, 59):
        now[0] = 1000.0 + seconds
        for _ in range(10):
            response = client.post("/api/pair", json={"code": codes[-1]})
            assert response.status_code == 401
            assert response.json()["error"]["code"] == "NOT_PAIRED"
            assert "Wait" in response.json()["error"]["message"]
    assert len(codes) == 2

    now[0] = 1060.0
    assert client.post("/api/pair", json={"code": codes[1]}).status_code == 200


@pytest.mark.parametrize("body", [{}, {"code": 123456}, {"code": "short"}, {"code": "１２３４５６"}])
def test_security_pairing_code_validation_uses_error_shape(pairing_client, body):
    client, _ = pairing_client
    response = client.post("/api/pair", json=body)
    assert response.status_code == 422
    assert set(response.json()) == {"error"}
    assert set(response.json()["error"]) == {"code", "message"}
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_security_pairing_code_http_error_uses_error_shape(pairing_client):
    client, codes = pairing_client
    token = client.post("/api/pair", json={"code": codes[0]}).json()["token"]
    response = client.get("/no-such-route", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 404
    assert set(response.json()) == {"error"}
    assert set(response.json()["error"]) == {"code", "message"}
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_security_pairing_code_wrong_code_has_no_retry_after(now, pairing_client):
    client, codes = pairing_client
    wrong_code = f"{(int(codes[0]) + 1) % 1_000_000:06d}"
    for _ in range(4):
        response = client.post("/api/pair", json={"code": wrong_code})
        assert response.status_code == 401
        assert response.json() == {"error": {"code": "NOT_PAIRED", "message": "Wrong pairing code."}}
        assert "retry-after" not in response.headers


@pytest.mark.parametrize("seconds", [None, 0, 30, 59], ids=["fifth", "immediately", "middle", "end"])
def test_security_pairing_code_lockout_sends_retry_after(now, pairing_client, seconds):
    client, codes = pairing_client
    wrong_code = f"{(int(codes[0]) + 1) % 1_000_000:06d}"
    for _ in range(5):
        response = client.post("/api/pair", json={"code": wrong_code})
    if seconds is not None:
        now[0] += seconds
        response = client.post("/api/pair", json={"code": codes[-1]})

    assert response.status_code == 401
    assert response.json() == {
        "error": {
            "code": "NOT_PAIRED",
            "message": "Too many wrong codes. Wait 60 seconds, then use the new code on the laptop.",
        }
    }
    assert response.headers.get("retry-after") == "60"
