from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient

from zen_glasses.api import __main__ as brain
from zen_glasses.api import startup
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore


@pytest.fixture
def configured_data(tmp_path, monkeypatch):
    for name, setting in (("cert.pem", "ZEN_SSL_CERTFILE"), ("key.pem", "ZEN_SSL_KEYFILE")):
        path = tmp_path / name
        path.touch()
        monkeypatch.setenv(setting, str(path))
    data = tmp_path / "brain-memory"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ZEN_DATA_DIR", str(data))
    return data


@pytest.mark.parametrize("mode", ["real", "fake"])
def test_reliable_demo_twice_memory_startup_opens_only_in_real_mode(configured_data, monkeypatch, mode):
    monkeypatch.setenv("ZEN_DETECTIONS", mode)

    def no_models(
        *,
        everyday_kinds,
        everyday_min_confidence,
        trained_object_threshold,
        match_top_k,
        match_margin,
    ):
        assert mode == "real"
        assert "cup" in everyday_kinds
        assert everyday_min_confidence == 0.3
        assert trained_object_threshold == 0.78
        assert match_top_k == 3
        assert match_margin == 0.05

    def run(app, **_):
        with TestClient(app, client=("127.0.0.1", 50000)) as client:
            response = client.get("/api/health")
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            assert response.json()["database"] == ("ready" if mode == "real" else "not_loaded")
            assert (configured_data / "zen.db").is_file() == (mode == "real")
        assert app.state.memory_store is None

    monkeypatch.setattr(startup, "load_recognition", no_models)
    monkeypatch.setattr(uvicorn, "run", run)
    brain.main()
    assert not Path("data").exists()
    if mode == "real":
        with MemoryStore(configured_data):  # Shutdown has released the lock.
            assert (configured_data / "zen.db").is_file()
    else:
        assert not configured_data.exists()


def test_reliable_demo_twice_memory_startup_stops_on_a_damaged_database(configured_data, monkeypatch, capsys):
    monkeypatch.setenv("ZEN_DETECTIONS", "real")
    configured_data.mkdir()
    database = configured_data / "zen.db"
    original = b"invalid sqlite content"
    database.write_bytes(original)

    def unexpected(*args, **kwargs):
        pytest.fail("Started the brain despite a damaged memory database")

    monkeypatch.setattr(startup, "load_recognition", unexpected)
    monkeypatch.setattr(uvicorn, "run", unexpected)
    with pytest.raises(SystemExit, match="memory database is damaged"):
        brain.main()
    assert database.read_bytes() == original
    assert capsys.readouterr().out == ""


def test_reliable_demo_twice_memory_startup_settings_support_default_and_override(
    configured_data, monkeypatch
):
    assert load_settings().data_dir == str(configured_data)
    monkeypatch.delenv("ZEN_DATA_DIR")
    assert load_settings().data_dir == "data"


def test_reliable_demo_twice_health_and_memory_routes_recognize_a_closed_store(tmp_path):
    from test_memory import make_client

    with MemoryStore(tmp_path) as store:
        client, auth = make_client(store)
        assert client.get("/api/health").json()["database"] == "ready"
    assert client.get("/api/health").json()["database"] == "not_loaded"
    assert client.get("/api/sightings", headers=auth).status_code == 503
