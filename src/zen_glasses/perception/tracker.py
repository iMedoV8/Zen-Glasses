"""Follow boxes across frames and confirm only steady names."""

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import count
from math import isfinite
from time import monotonic

Box = tuple[float, float, float, float]

MIN_OVERLAP = 0.3
MAX_MISSED_FRAMES = 3
STEADY_FRAMES = 3


def visible_box(box: Box, width: int, height: int) -> Box | None:
    if len(box) != 4 or not all(isfinite(value) for value in box):
        return None
    x1, y1, x2, y2 = box
    clipped = max(0, x1), max(0, y1), min(width, x2), min(height, y2)
    return clipped if clipped[0] < clipped[2] and clipped[1] < clipped[3] else None


def iou(a: Box, b: Box) -> float:
    """Intersection over union: 1 for identical boxes, 0 for disjoint boxes."""
    width = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    height = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    intersection = width * height
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - intersection
    return intersection / union if union > 0 else 0.0


@dataclass
class Track:
    box: Box
    missed: int = 0
    candidate: int | None = None
    streak: int = 0
    started_at: float | None = None

    def clear_name(self) -> None:
        self.candidate = None
        self.streak = 0
        self.started_at = None


class Tracker:
    def __init__(self, track_ids: Iterator[int] | None = None):
        self._tracks: dict[int, Track] = {}
        self._track_ids = track_ids if track_ids is not None else count(1)

    def reset(self) -> None:
        self._tracks.clear()

    def clear_names(self) -> None:
        for track in self._tracks.values():
            track.clear_name()

    def forget(self, entity_id: int | None) -> None:
        if entity_id is None:
            self.reset()
            return
        for track in self._tracks.values():
            if track.candidate == entity_id:
                track.clear_name()

    def confirmed_since(self, track_id: int) -> float | None:
        track = self._tracks.get(track_id)
        if track is not None and track.streak >= STEADY_FRAMES:
            return track.started_at
        return None

    def update(
        self, boxes: list[Box], candidates: list[int | None], *, arrived_at: float | None = None
    ) -> list[tuple[int, int | None]]:
        if arrived_at is None:
            arrived_at = monotonic()
        overlaps = []
        for track_id, track in self._tracks.items():
            for index, box in enumerate(boxes):
                overlap = iou(track.box, box)
                if overlap >= MIN_OVERLAP:
                    overlaps.append((-overlap, track_id, index))

        assigned = {}
        seen = set()
        for _, track_id, index in sorted(overlaps):
            if track_id not in seen and index not in assigned:
                assigned[index] = track_id
                seen.add(track_id)

        for track_id in self._tracks.keys() - seen:
            track = self._tracks[track_id]
            track.missed += 1
            track.clear_name()
            if track.missed > MAX_MISSED_FRAMES:
                del self._tracks[track_id]

        results = []
        for index, (box, candidate) in enumerate(zip(boxes, candidates, strict=True)):
            track_id = assigned.get(index)
            if track_id is None:
                track_id = next(self._track_ids)
                self._tracks[track_id] = Track(box)
            track = self._tracks[track_id]
            track.box = box
            track.missed = 0
            if candidate is None:
                track.clear_name()
            else:
                track.streak = track.streak + 1 if candidate == track.candidate else 1
                if track.streak == 1:
                    track.started_at = arrived_at
                track.candidate = candidate
            confirmed = candidate if track.streak >= STEADY_FRAMES else None
            results.append((track_id, confirmed))
        return results
