from ipaddress import IPv4Address

import pytest

from zen_glasses.config import load_settings


def test_mine_find_objects_loads_everyday_settings_from_app_yaml():
    settings = load_settings()
    assert settings.everyday_kinds == tuple(
        "bottle, cup, phone, laptop, keyboard, computer mouse, keys, wallet, book, backpack, "
        "glasses, headphones, remote control, pen, watch, scissors, chair, plant".split(", ")
    )
    assert settings.everyday_min_confidence == 0.3


def test_mine_find_objects_normalizes_everyday_kinds(tmp_path):
    import yaml

    from zen_glasses.config import APP_CONFIG

    values = yaml.safe_load(APP_CONFIG.read_text(encoding="utf-8"))
    values["everyday_kinds"] = ["  CUP ", "Remote-Control"]
    config = tmp_path / "app.yaml"
    config.write_text(yaml.safe_dump(values), encoding="utf-8")
    assert load_settings(config).everyday_kinds == ("cup", "remote-control")


@pytest.mark.parametrize(
    "kinds",
    [["cup;rm"], [""], ["a" * 41], ["cup", " CUP "], ["a" * n for n in range(1, 32)], [3]],
    ids=["punctuation", "empty", "too-long", "duplicate", "too-many", "non-string"],
)
def test_mine_find_objects_rejects_invalid_everyday_kinds(tmp_path, kinds):
    import yaml

    from zen_glasses.config import APP_CONFIG

    values = yaml.safe_load(APP_CONFIG.read_text(encoding="utf-8"))
    values["everyday_kinds"] = kinds
    config = tmp_path / "app.yaml"
    config.write_text(yaml.safe_dump(values), encoding="utf-8")
    with pytest.raises(ValueError, match=r"everyday_kinds: (?!Extra inputs)"):
        load_settings(config)


@pytest.mark.parametrize("value", [0, 1.01, "0.3", True], ids=["zero", "above-one", "string", "bool"])
def test_mine_find_objects_rejects_invalid_everyday_confidence(tmp_path, value):
    import yaml

    from zen_glasses.config import APP_CONFIG

    values = yaml.safe_load(APP_CONFIG.read_text(encoding="utf-8"))
    values["everyday_min_confidence"] = value
    config = tmp_path / "app.yaml"
    config.write_text(yaml.safe_dump(values), encoding="utf-8")
    with pytest.raises(ValueError, match=r"everyday_min_confidence: (?!Extra inputs)"):
        load_settings(config)


def test_reliable_demo_twice_app_yaml_loads():
    settings = load_settings()
    assert IPv4Address(settings.host).is_unspecified
    assert settings.port == 8443
    assert settings.ssl_certfile == "certs/brain.pem"
    assert settings.ssl_keyfile == "certs/brain-key.pem"
    assert settings.max_frame_bytes == 2 * 1024 * 1024
    assert settings.max_frames_per_second == 8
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


def test_faces_name_if_sure_default_cutoff(monkeypatch):
    from zen_glasses.config import APP_CONFIG, BrainSettings

    monkeypatch.delenv("ZEN_FACE_THRESHOLD", raising=False)
    assert BrainSettings.model_fields["face_threshold"].default == 0.363
    assert "face_threshold: 0.363" in APP_CONFIG.read_text(encoding="utf-8")
    assert load_settings().face_threshold == 0.363


@pytest.mark.parametrize("value", ["true", '"0.363"', ".nan", ".inf", "-.inf", "0", "-0.1", "1.01"])
def test_faces_name_if_sure_validates_yaml_cutoff(tmp_path, monkeypatch, value):
    from zen_glasses.config import APP_CONFIG

    monkeypatch.delenv("ZEN_FACE_THRESHOLD", raising=False)
    config = tmp_path / "app.yaml"
    contents = APP_CONFIG.read_text(encoding="utf-8").splitlines()
    contents = [line for line in contents if not line.startswith("face_threshold:")]
    config.write_text("\n".join([*contents, f"face_threshold: {value}"]), encoding="utf-8")
    with pytest.raises(ValueError, match="face_threshold"):
        load_settings(config)


@pytest.mark.parametrize(("value", "expected"), [("0.45", 0.45), ("1", 1.0)])
def test_faces_name_if_sure_overrides_cutoff_from_environment(monkeypatch, value, expected):
    monkeypatch.setenv("ZEN_FACE_THRESHOLD", value)
    assert load_settings().face_threshold == expected


@pytest.mark.parametrize("value", ["true", "nan", "inf", "0", "1.1"])
def test_faces_name_if_sure_rejects_invalid_environment_cutoff(monkeypatch, value):
    monkeypatch.setenv("ZEN_FACE_THRESHOLD", value)
    with pytest.raises(ValueError, match="ZEN_FACE_THRESHOLD"):
        load_settings()


def test_ask_cloud_switch_on_by_default(monkeypatch):
    monkeypatch.delenv("ZEN_CLOUD_ENABLED", raising=False)
    assert load_settings().cloud_enabled is True


@pytest.mark.parametrize(("value", "expected"), [("true", True), ("FALSE", False), ("1", True), ("0", False)])
def test_ask_cloud_switch_reads_environment(monkeypatch, value, expected):
    monkeypatch.setenv("ZEN_CLOUD_ENABLED", value)
    assert load_settings().cloud_enabled is expected


def test_ask_cloud_switch_rejects_bad_environment_value(monkeypatch):
    monkeypatch.setenv("ZEN_CLOUD_ENABLED", "sometimes")
    with pytest.raises(ValueError, match="ZEN_CLOUD_ENABLED: expected true or false"):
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


def test_voice_speech_to_text_settings_validate_the_stack_and_model_paths(monkeypatch):
    from zen_glasses.config import load_settings

    monkeypatch.delenv("ZEN_VOICE_STACK", raising=False)
    settings = load_settings()
    assert settings.voice_stack == "local"
    assert settings.voice_parakeet_dir == "artifacts/parakeet-tdt-0.6b-v2"
    assert settings.voice_qwen_dir == "artifacts/qwen3-4b-instruct-2507-4bit"
    assert settings.voice_vad_path == "artifacts/silero-vad/silero_vad.onnx"
    assert settings.voice_whisper_dir == "artifacts/whisper-small"
    monkeypatch.setenv("ZEN_VOICE_STACK", "clips")
    assert load_settings().voice_stack == "clips"
    monkeypatch.setenv("ZEN_VOICE_STACK", "cloud")
    with pytest.raises(ValueError, match="ZEN_VOICE_STACK"):
        load_settings()
    monkeypatch.setenv("ZEN_VOICE_STACK", "local")
    monkeypatch.setenv("ZEN_VOICE_VAD_PATH", "   ")
    with pytest.raises(ValueError, match="ZEN_VOICE_VAD_PATH"):
        load_settings()


def test_screen_connect_page_accepts_local_hostname(monkeypatch):
    monkeypatch.setenv("ZEN_CONNECT_HOSTNAME", "demo-mac.local")
    assert load_settings().connect_hostname == "demo-mac.local"


@pytest.mark.parametrize("hostname", ["example.com", "demo.local:8443", "my.mac.local", "demo.local/pair"])
def test_screen_connect_page_rejects_nonlocal_hostname(monkeypatch, hostname):
    monkeypatch.setenv("ZEN_CONNECT_HOSTNAME", hostname)
    with pytest.raises(ValueError, match="ZEN_CONNECT_HOSTNAME: .*local hostname"):
        load_settings()


def test_privacy_no_video_stored_video_search_setting_defaults_off(monkeypatch):
    from zen_glasses.config import APP_CONFIG, BrainSettings

    monkeypatch.delenv("ZEN_VIDEO_SEARCH", raising=False)
    assert BrainSettings.model_fields["video_search"].default is False
    assert "video_search: false" in APP_CONFIG.read_text(encoding="utf-8")
    assert load_settings().video_search is False
    monkeypatch.setenv("ZEN_VIDEO_SEARCH", "true")
    assert load_settings().video_search is True
    monkeypatch.setenv("ZEN_VIDEO_SEARCH", "maybe")
    with pytest.raises(ValueError, match="ZEN_VIDEO_SEARCH: expected true or false"):
        load_settings()


def test_mine_name_only_if_sure_recognition_defaults_from_app_yaml(monkeypatch):
    from zen_glasses.config import BrainSettings

    for name in ("ZEN_TRAINED_OBJECT_THRESHOLD", "ZEN_MATCH_TOP_K", "ZEN_MATCH_MARGIN"):
        monkeypatch.delenv(name, raising=False)
    assert BrainSettings.model_fields["trained_object_threshold"].default is None
    assert BrainSettings.model_fields["match_top_k"].default == 3
    assert BrainSettings.model_fields["match_margin"].default == 0.05
    settings = load_settings()
    assert settings.trained_object_threshold == 0.78
    assert settings.match_top_k == 3
    assert settings.match_margin == 0.05


def test_mine_name_only_if_sure_recognition_environment_overrides(monkeypatch):
    monkeypatch.setenv("ZEN_TRAINED_OBJECT_THRESHOLD", "0.82")
    monkeypatch.setenv("ZEN_MATCH_TOP_K", "5")
    monkeypatch.setenv("ZEN_MATCH_MARGIN", "0.08")
    settings = load_settings()
    assert settings.trained_object_threshold == 0.82
    assert settings.match_top_k == 5
    assert settings.match_margin == 0.08

    monkeypatch.setenv("ZEN_TRAINED_OBJECT_THRESHOLD", "")
    monkeypatch.setenv("ZEN_MATCH_MARGIN", "0")
    settings = load_settings()
    assert settings.trained_object_threshold is None
    assert settings.match_margin == 0.0


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("trained_object_threshold", "0"),
        ("trained_object_threshold", "1.01"),
        ("trained_object_threshold", '"0.78"'),
        ("trained_object_threshold", "true"),
        ("trained_object_threshold", ".nan"),
        ("match_top_k", "0"),
        ("match_top_k", "51"),
        ("match_top_k", "true"),
        ("match_margin", "-0.01"),
        ("match_margin", "1"),
        ("match_margin", "true"),
        ("match_margin", ".nan"),
    ],
)
def test_mine_name_only_if_sure_rejects_invalid_yaml_recognition_settings(
    tmp_path, monkeypatch, field, value
):
    from zen_glasses.config import APP_CONFIG

    for name in ("ZEN_TRAINED_OBJECT_THRESHOLD", "ZEN_MATCH_TOP_K", "ZEN_MATCH_MARGIN"):
        monkeypatch.delenv(name, raising=False)
    config = tmp_path / "app.yaml"
    lines = [
        line
        for line in APP_CONFIG.read_text(encoding="utf-8").splitlines()
        if not line.startswith(f"{field}:")
    ]
    config.write_text("\n".join([*lines, f"{field}: {value}"]), encoding="utf-8")
    with pytest.raises(ValueError, match=rf"{field}: (?!Extra inputs)"):
        load_settings(config)


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("ZEN_TRAINED_OBJECT_THRESHOLD", "0"),
        ("ZEN_TRAINED_OBJECT_THRESHOLD", "1.1"),
        ("ZEN_TRAINED_OBJECT_THRESHOLD", "nan"),
        ("ZEN_TRAINED_OBJECT_THRESHOLD", "abc"),
        ("ZEN_MATCH_TOP_K", "0"),
        ("ZEN_MATCH_TOP_K", "abc"),
        ("ZEN_MATCH_MARGIN", "-0.1"),
        ("ZEN_MATCH_MARGIN", "1"),
        ("ZEN_MATCH_MARGIN", "abc"),
    ],
)
def test_mine_name_only_if_sure_rejects_invalid_env_recognition_settings(monkeypatch, setting, value):
    monkeypatch.setenv(setting, value)
    with pytest.raises(ValueError, match=rf"{setting}: (?!unknown brain setting)"):
        load_settings()


def test_voice_push_to_talk_voice_output_setting_defaults_and_overrides(tmp_path, monkeypatch):
    from zen_glasses.config import APP_CONFIG, BrainSettings

    monkeypatch.delenv("ZEN_VOICE_OUTPUT", raising=False)
    assert BrainSettings.model_fields["voice_output"].default == "phone"
    assert load_settings().voice_output == "phone"

    monkeypatch.setenv("ZEN_VOICE_OUTPUT", "laptop")
    assert load_settings().voice_output == "laptop"

    monkeypatch.setenv("ZEN_VOICE_OUTPUT", "bluetooth")
    with pytest.raises(ValueError, match=r"ZEN_VOICE_OUTPUT: (?!unknown brain setting)"):
        load_settings()

    monkeypatch.delenv("ZEN_VOICE_OUTPUT", raising=False)
    config = tmp_path / "app.yaml"
    lines = [
        line
        for line in APP_CONFIG.read_text(encoding="utf-8").splitlines()
        if not line.startswith("voice_output:")
    ]
    config.write_text("\n".join([*lines, "voice_output: bluetooth"]), encoding="utf-8")
    with pytest.raises(ValueError, match=r"voice_output: (?!Extra inputs)"):
        load_settings(config)


def test_speed_4_fps_max_frames_per_second_accepts_up_to_15_and_rejects_out_of_range(monkeypatch):
    monkeypatch.setenv("ZEN_MAX_FRAMES_PER_SECOND", "4")
    assert load_settings().max_frames_per_second == 4
    monkeypatch.setenv("ZEN_MAX_FRAMES_PER_SECOND", "15")
    assert load_settings().max_frames_per_second == 15
    for bad in ("0", "16"):
        monkeypatch.setenv("ZEN_MAX_FRAMES_PER_SECOND", bad)
        with pytest.raises(ValueError, match=r"ZEN_MAX_FRAMES_PER_SECOND:"):
            load_settings()
