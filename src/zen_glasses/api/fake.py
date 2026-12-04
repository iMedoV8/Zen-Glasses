"""Fake item detections for building the screens. No model runs here."""

from zen_glasses.api.messages import DetectionItem, Detections

FAKE = True


def fake_detections(frame_id: int) -> Detections:
    offset = (frame_id % 5) / 20
    return Detections(
        frame_id=frame_id,
        latency_ms=0,
        items=[
            DetectionItem(
                track_id=1,
                entity_id=1,
                label="Example item",
                type="item",
                kind="bottle",
                confidence=0.93,
                state="confirmed",
                box=[0.55 + offset, 0.55, 0.75 + offset, 0.88],
            ),
            DetectionItem(
                track_id=2,
                entity_id=None,
                label=None,
                type="item",
                kind="bottle",
                confidence=0.41,
                state="unsure",
                box=[0.20, 0.55, 0.29, 0.88],
            ),
            DetectionItem(
                track_id=3,
                entity_id=None,
                label=None,
                type="item",
                kind="cup",
                confidence=0.8,
                state="everyday",
                box=[0.35, 0.55, 0.45, 0.75],
            ),
        ],
    )
