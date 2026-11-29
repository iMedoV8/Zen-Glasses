"""Follow boxes across frames and confirm only steady names."""

from dataclasses import dataclass

Box = tuple[float, float, float, float]

MIN_OVERLAP = 0.3
MAX_MISSED_FRAMES = 3
STEADY_FRAMES = 3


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


class Tracker:
    def __init__(self):
        self._tracks: dict[int, Track] = {}
        self._next_id = 1

    def reset(self) -> None:
        self._tracks.clear()

    def clear_names(self) -> None:
        for track in self._tracks.values():
            track.candidate = None
            track.streak = 0

    def update(self, boxes: list[Box], candidates: list[int | None]) -> list[tuple[int, int | None]]:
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
            track.candidate = None
            track.streak = 0
            if track.missed > MAX_MISSED_FRAMES:
                del self._tracks[track_id]

        results = []
        for index, (box, candidate) in enumerate(zip(boxes, candidates, strict=True)):
            track_id = assigned.get(index)
            if track_id is None:
                track_id = self._next_id
                self._next_id += 1
                self._tracks[track_id] = Track(box)
            track = self._tracks[track_id]
            track.box = box
            track.missed = 0
            if candidate is None:
                track.streak = 0
            else:
                track.streak = track.streak + 1 if candidate == track.candidate else 1
            track.candidate = candidate
            confirmed = candidate if track.streak >= STEADY_FRAMES else None
            results.append((track_id, confirmed))
        return results
