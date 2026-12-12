"""The WebSocket message shapes in docs/system.md section 3.2."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

ErrorCode = Literal[
    "VALIDATION_ERROR", "NOT_PAIRED", "FILE_TOO_LARGE", "UNSUPPORTED_MEDIA", "MODEL_NOT_READY", "BUSY"
]
UnitFloat = Annotated[float, Field(ge=0, le=1)]


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Hello(Message):
    type: Literal["hello"]
    device: str = Field(min_length=1)
    mode: Literal["headset"]


class Frame(Message):
    type: Literal["frame"]
    frame_id: int
    ts: int
    jpeg_b64: str


class Tap(Message):
    type: Literal["tap"]
    track_id: int


class Diag(Message):
    type: Literal["diag"]
    page: str = Field(min_length=8, max_length=8, pattern=r"^[a-z0-9]{8}$")
    t: int = Field(ge=0, le=86_400_000)
    event: Literal[
        "page_start",
        "page_hidden",
        "page_visible",
        "socket_open",
        "socket_close",
        "camera_start",
        "camera_ended",
        "camera_muted",
        "camera_unmuted",
        "camera_restart",
        "camera_failed",
        "video_pause",
        "video_stalled",
        "video_frozen",
        "video_play_failed",
        "mic_start",
        "mic_ended",
        "mic_muted",
        "mic_unmuted",
        "audio_context",
        "speech_start",
        "speech_end",
        "teaching_status",
        "voice_state",
        "js_error",
        "promise_rejection",
        "memory",
    ]
    detail: str = Field(max_length=60, pattern=r"^[A-Za-z0-9 ._:/-]*$")


class RtcSignal(Message):
    type: Literal["rtc"] = "rtc"
    action: Literal["request", "offer", "answer", "candidate", "connected", "fallback", "close", "reset"]
    viewer_id: str | None = Field(default=None, max_length=16, pattern=r"^[a-z0-9]+$")
    sdp: str | None = Field(default=None, max_length=32768)
    candidate: str | None = Field(default=None, max_length=2048)
    sdp_mid: str | None = Field(default=None, max_length=64)
    sdp_mline_index: int | None = Field(default=None, ge=0, le=16)


HEADSET_MESSAGE = TypeAdapter(Annotated[Hello | Frame | Tap | Diag | RtcSignal, Field(discriminator="type")])


class AudioHello(Message):
    type: Literal["hello"]
    rate: int = Field(ge=16000, le=16000)
    format: Literal["pcm16le"]
    frame_ms: int = Field(ge=20, le=20)


class AudioControl(Message):
    type: Literal["talk", "speaking", "quiet"]


class DetectionItem(Message):
    track_id: int
    entity_id: int | None
    label: str | None
    type: Literal["item", "person"]
    confidence: UnitFloat
    state: Literal["confirmed", "unsure", "unknown", "everyday"]
    box: list[UnitFloat] = Field(min_length=4, max_length=4)
    kind: str | None = Field(default=None, max_length=60)


class Detections(Message):
    type: Literal["detections"] = "detections"
    frame_id: int
    latency_ms: int
    items: list[DetectionItem]


class Trigger(Message):
    id: int
    name: str


class Reminder(Message):
    type: Literal["reminder"] = "reminder"
    reminder_id: int
    text: str
    trigger: Trigger
    speak: bool


class Enrolment(Message):
    type: Literal["enrolment"] = "enrolment"
    id: str
    status: str
    message: str
    version: int = Field(ge=1)
    collected: int = Field(ge=0)
    wanted: int = Field(ge=1)
    entity_id: int | None = None
    hint: Literal["too_small", "blurry", "same_view", "lost", "two_items", "preparing"] | None = None
    speak: bool | None = None


class Evidence(Message):
    snapshot_url: str


class Assistant(Message):
    type: Literal["assistant"] = "assistant"
    reply: str
    speak: bool
    confirm: bool | None = None
    heard: str | None = None
    evidence: list[Evidence] | None = None
    source: Literal["cloud_language", "cloud_vision"] | None = None
    trained_by: Literal["pretrained"] | None = None


VoiceState = Literal["listening", "thinking", "idle", "restarting", "unavailable"]


class Voice(Message):
    type: Literal["voice"] = "voice"
    state: VoiceState


class Cloud(Message):
    type: Literal["cloud"] = "cloud"
    state: Literal["sending", "idle", "unavailable"]
    jpeg_b64: str | None = None  # Only the audience's copy can carry the ask picture.


class Heartbeat(Message):
    type: Literal["heartbeat"] = "heartbeat"
    t: int


class LiveError(Message):
    type: Literal["error"] = "error"
    code: ErrorCode
    message: str
    frame_id: int | None = None
    retry_ms: int | None = Field(default=None, ge=1)


class FramePreview(Message):
    type: Literal["frame_preview"] = "frame_preview"
    frame_id: int
    jpeg_b64: str


class Log(Message):
    type: Literal["log"] = "log"
    ts: str
    line: str


class ObjectModel(Message):
    name: str
    trained_by: Literal["us", "pretrained"]


class Metrics(Message):
    type: Literal["metrics"] = "metrics"
    fps: float
    latency_ms_p50: int
    object_model: ObjectModel


BRAIN_MESSAGE = TypeAdapter(
    Annotated[
        Detections
        | Reminder
        | Enrolment
        | Assistant
        | Cloud
        | Heartbeat
        | LiveError
        | FramePreview
        | Log
        | Metrics
        | RtcSignal,
        Field(discriminator="type"),
    ]
)
