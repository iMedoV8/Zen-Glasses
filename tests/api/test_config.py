from ipaddress import IPv4Address

import pytest

from zen_glasses.config import load_settings


def test_reliable_demo_twice_app_yaml_loads():
    settings = load_settings()
    assert IPv4Address(settings.host).is_unspecified
    assert settings.port == 8000
    assert settings.ssl_certfile == "certs/brain.pem"
    assert settings.ssl_keyfile == "certs/brain-key.pem"
    assert settings.max_frame_bytes == 2 * 1024 * 1024
    assert settings.max_frames_per_second == 4
    assert settings.max_headsets == 1
    assert settings.max_audience == 3


def test_reliable_demo_twice_environment_overrides_yaml(monkeypatch):
    monkeypatch.setenv("ZEN_PORT", "8443")
    monkeypatch.setenv("ZEN_SSL_CERTFILE", "demo/brain.pem")
    settings = load_settings()
    assert settings.port == 8443
    assert settings.ssl_certfile == "demo/brain.pem"


def test_reliable_demo_twice_other_zen_variables_do_not_stop_the_brain(monkeypatch):
    # Training reads ZEN_DEVICE. The cloud key (docs/implementation-plan.md, Phase 3.1) is not a setting.
    monkeypatch.setenv("ZEN_DEVICE", "cpu")
    monkeypatch.setenv("ZEN_CLOUD_API_KEY", "example")
    assert "example" not in repr(load_settings())


@pytest.mark.parametrize(("contents", "setting"), [("typo: 4", "typo"), ("port: true", "port")])
def test_reliable_demo_twice_invalid_yaml_names_setting(tmp_path, contents, setting):
    config = tmp_path / "app.yaml"
    config.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match=setting):
        load_settings(config)


@pytest.mark.parametrize(
    ("setting", "value"),
    [("ZEN_PORT", "wrong"), ("ZEN_PORRT", "8443"), ("ZEN_HOST", "localhost:8000")],
)
def test_reliable_demo_twice_invalid_environment_names_setting(monkeypatch, setting, value):
    monkeypatch.setenv(setting, value)
    with pytest.raises(ValueError, match=setting):
        load_settings()


def test_reliable_demo_twice_detections_default_real_with_explicit_fake_override(monkeypatch):
    monkeypatch.delenv("ZEN_DETECTIONS", raising=False)
    assert load_settings().detections == "real"
    monkeypatch.setenv("ZEN_DETECTIONS", "fake")
    assert load_settings().detections == "fake"
    monkeypatch.setenv("ZEN_DETECTIONS", "typo")
    with pytest.raises(ValueError, match="ZEN_DETECTIONS"):
        load_settings()


def test_screen_connect_page_address_is_optional(monkeypatch):
    monkeypatch.delenv("ZEN_CONNECT_ADDRESS", raising=False)
    assert load_settings().connect_address is None


@pytest.mark.parametrize("address", ["192.168.1.20", "fd00::1"])
def test_screen_connect_page_accepts_local_address(monkeypatch, address):
    monkeypatch.setenv("ZEN_CONNECT_ADDRESS", address)
    assert load_settings().connect_address == address


@pytest.mark.parametrize("address", ["8.8.8.8", "laptop.local", "192.168.1.20:8000", "127.0.0.1"])
def test_screen_connect_page_rejects_non_lan_address(monkeypatch, address):
    monkeypatch.setenv("ZEN_CONNECT_ADDRESS", address)
    with pytest.raises(ValueError, match="ZEN_CONNECT_ADDRESS: .*local-network IP address"):
        load_settings()
