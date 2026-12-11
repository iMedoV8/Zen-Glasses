"""Read the brain settings without importing training or the web server."""

import os
import re
from ipaddress import IPv6Address, ip_address, ip_network
from pathlib import Path
from typing import Annotated, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

# Other parts of the project read these; they are not brain settings.
NOT_SETTINGS = {"ZEN_DEVICE", "ZEN_CLOUD_API_KEY", "GEMINI_API_KEY"}
APP_CONFIG = Path(__file__).resolve().parents[2] / "configs" / "app.yaml"
GROQ_COMMAND_MODEL = "openai/gpt-oss-120b"
GROQ_VISION_MODEL = "qwen/qwen3.8-27b"
GEMINI_COMMAND_MODEL = "gemini-3.5-flash-lite"
GEMINI_VISION_MODEL = "gemini-3.5-flash-lite"
LOCAL_NETWORKS = tuple(
    ip_network(network)
    for network in (
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "169.254.0.0/16",
        "fc00::/7",
        "fe80::/10",
    )
)


def is_lan_address(host: str) -> bool:
    try:
        address = ip_address(host)
    except ValueError:
        return False
    if isinstance(address, IPv6Address) and address.scope_id is not None:
        return False
    return any(address in network for network in LOCAL_NETWORKS)


def is_local_hostname(hostname: str) -> bool:
    return (
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.local", hostname, re.IGNORECASE | re.ASCII)
        is not None
    )


EverydayKind = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[\p{L} -]+$")]


class BrainSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, frozen=True)

    host: str = Field(min_length=1, pattern=r"^[a-zA-Z0-9.:%_-]+$")
    port: int = Field(ge=1, le=65535)
    ssl_certfile: str = Field(min_length=1)
    ssl_keyfile: str = Field(min_length=1)
    max_frame_bytes: int = Field(ge=1, le=2 * 1024 * 1024)
    max_frames_per_second: int = Field(ge=1, le=15)
    max_headsets: int = Field(ge=1, le=1)
    max_audience: int = Field(ge=1, le=3)
    detections: Literal["real", "fake"] = "real"
    data_dir: str = Field(default="data", min_length=1)
    face_threshold: float = Field(default=0.363, gt=0, le=1, allow_inf_nan=False)
    cloud_enabled: bool = True
    video_search: bool = False
    cloud_command_model_groq: str = Field(default=GROQ_COMMAND_MODEL, min_length=1)
    cloud_vision_model_groq: str = Field(default=GROQ_VISION_MODEL, min_length=1)
    cloud_command_model_gemini: str = Field(default=GEMINI_COMMAND_MODEL, min_length=1)
    cloud_vision_model_gemini: str = Field(default=GEMINI_VISION_MODEL, min_length=1)
    connect_address: str | None = None
    connect_hostname: str | None = None

    @field_validator("connect_address")
    @classmethod
    def connect_address_on_lan(cls, value: str | None) -> str | None:
        if not value:
            return None
        if not is_lan_address(value):
            raise ValueError("use a local-network IP address without a port")
        return value

    @field_validator("connect_hostname")
    @classmethod
    def connect_hostname_on_lan(cls, value: str | None) -> str | None:
        if not value:
            return None
        if not is_local_hostname(value):
            raise ValueError("use a local hostname ending in .local without a port")
        return value

    voice_stack: Literal["local", "clips"] = "local"
    voice_output: Literal["phone", "laptop"] = "phone"
    voice_parakeet_dir: str = Field(default="artifacts/parakeet-tdt-0.6b-v2", min_length=1)
    voice_qwen_dir: str = Field(default="artifacts/qwen3-4b-instruct-2507-4bit", min_length=1)
    voice_vad_path: str = Field(default="artifacts/silero-vad/silero_vad.onnx", min_length=1)
    voice_whisper_dir: str = Field(default="artifacts/whisper-small", min_length=1)
    everyday_kinds: tuple[EverydayKind, ...] = Field(default=(), max_length=30)
    everyday_min_confidence: float = Field(default=0.3, gt=0, le=1, allow_inf_nan=False)
    trained_object_threshold: float | None = Field(default=None, gt=0, le=1, allow_inf_nan=False)
    match_top_k: int = Field(default=3, ge=1, le=50)
    match_margin: float = Field(default=0.05, ge=0, lt=1, allow_inf_nan=False)

    @field_validator("everyday_kinds", mode="before")
    @classmethod
    def normalize_everyday_kinds(cls, kinds: object) -> object:
        if isinstance(kinds, (list, tuple)):
            return tuple(kind.strip().lower() if isinstance(kind, str) else kind for kind in kinds)
        return kinds

    @field_validator("everyday_kinds")
    @classmethod
    def unique_everyday_kinds(cls, kinds: tuple[str, ...]) -> tuple[str, ...]:
        if len(kinds) != len(set(kinds)):
            raise ValueError("everyday kinds must be unique")
        return kinds

    @field_validator("host")
    @classmethod
    def host_without_port(cls, host: str) -> str:
        if ":" in host:
            try:
                IPv6Address(host)
            except ValueError:
                raise ValueError("use a hostname or IP address without a port") from None
        return host


def load_settings(path: Path = APP_CONFIG) -> BrainSettings:
    """Load YAML and apply ZEN_<SETTING> overrides before validating."""
    try:
        values = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError(f"{path}: {exc}") from exc
    if not isinstance(values, dict):
        raise ValueError(f"{path}: expected a mapping of settings")

    overrides = {}
    for name, value in os.environ.items():
        if not name.startswith("ZEN_") or name in NOT_SETTINGS:
            continue
        field = name.removeprefix("ZEN_").lower()
        if name != f"ZEN_{field.upper()}" or field not in BrainSettings.model_fields:
            raise ValueError(f"{name}: unknown brain setting")
        annotation = BrainSettings.model_fields[field].annotation
        optional_types = set(get_args(annotation))
        if annotation is int:
            try:
                value = int(value)
            except ValueError:
                raise ValueError(f"{name}: expected an integer") from None
        elif annotation is float:
            try:
                value = float(value)
            except ValueError:
                raise ValueError(f"{name}: expected a number") from None
        elif optional_types == {float, type(None)}:
            if not value.strip():
                value = None
            else:
                try:
                    value = float(value)
                except ValueError:
                    raise ValueError(f"{name}: expected a number") from None
        elif annotation is bool:
            word = value.casefold()
            if word not in {"true", "false", "1", "0"}:
                raise ValueError(f"{name}: expected true or false")
            value = word in {"true", "1"}
        overrides[field] = value

    try:
        return BrainSettings.model_validate(values | overrides)
    except ValidationError as exc:
        problems = []
        for error in exc.errors(include_input=False):
            field = str(error["loc"][0])
            name = f"ZEN_{field.upper()}" if field in overrides else field
            problems.append(f"{name}: {error['msg']}")
        raise ValueError(f"{path}: " + ", ".join(problems)) from None
