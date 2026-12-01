import numpy as np
import pytest


def test_video_last_seen_picks_four_pictures_a_second():
    from zen_glasses.video.search import sample_frames

    frame = np.zeros((1, 1, 3), dtype=np.uint8)
    frames = ((i / 30, frame) for i in range(120 * 30))
    chosen = list(sample_frames(frames, duration=120, frame_rate=30))

    assert len(chosen) == 480
    assert [time for time, _ in chosen] == [(15 * slot + 1) // 2 / 30 for slot in range(480)]
    assert all(picture is frame for _, picture in chosen)


def test_video_last_seen_keeps_the_first_picture_at_slot_edges():
    from zen_glasses.video.search import sample_frames

    times = (0, 0.25 - 1e-6, 0.25, 0.25 + 1e-6, 0.5 - 1e-12, 0.5, 0.75, 119.75)
    frame = np.broadcast_to(np.zeros(3, dtype=np.uint8), (3000, 4000, 3))
    chosen = sample_frames(((time, frame) for time in times), duration=120, frame_rate=30)

    assert [time for time, _ in chosen] == [0, 0.25, 0.5 - 1e-12, 0.75, 119.75]


@pytest.mark.parametrize("frame_count", [0, 13, 59, 60, 90])
def test_video_last_seen_checks_for_an_early_ending(frame_count):
    from zen_glasses.video.search import sample_frames

    frame = np.zeros((1, 1, 3), dtype=np.uint8)
    frames = ((i / 30, frame) for i in range(frame_count))
    chosen = sample_frames(frames, duration=3, frame_rate=30)

    if frame_count < 60:
        with pytest.raises(ValueError, match="ended early"):
            list(chosen)
    else:
        assert len(list(chosen)) == frame_count * 4 // 30


@pytest.mark.parametrize(("frame_rate", "frame_count"), [(30, 3_601), (1, 121)])
def test_video_last_seen_rejects_extra_frames_with_a_declared_two_minute_duration(frame_rate, frame_count):
    from zen_glasses.video.search import sample_frames

    frame = np.zeros((1, 1, 3), dtype=np.uint8)
    frames = ((i / frame_rate, frame) for i in range(frame_count))

    with pytest.raises(ValueError, match="time limit"):
        list(sample_frames(frames, duration=120, frame_rate=frame_rate))


@pytest.mark.parametrize("late_time", [120, 120.001, 120.25])
def test_video_last_seen_rejects_late_pictures_even_in_the_same_slot(late_time):
    from zen_glasses.video.search import sample_frames

    frame = np.zeros((1, 1, 3), dtype=np.uint8)
    # The slot tolerance puts this valid frame in the same slot as 120 and 120.001.
    last_valid_time = 120 - 1e-12
    frames = [(last_valid_time, frame), (late_time, frame)]
    chosen = sample_frames(frames, duration=120, frame_rate=30)

    assert next(chosen)[0] == last_valid_time
    with pytest.raises(ValueError, match="time limit"):
        list(chosen)


@pytest.mark.parametrize("large_frame_time", [0.125, 0.25])
def test_video_last_seen_rejects_large_pictures_even_in_the_same_slot(large_frame_time):
    from zen_glasses.video.search import sample_frames

    frame = np.zeros((1, 1, 3), dtype=np.uint8)
    large_frame = np.broadcast_to(np.zeros(3, dtype=np.uint8), (3001, 4000, 3))
    frames = [(0, frame), (large_frame_time, large_frame)]

    with pytest.raises(ValueError, match="pixel limit"):
        list(sample_frames(frames, duration=1, frame_rate=30))


class FakePipeline:
    def __init__(self, candidates):
        from zen_glasses.perception.tracker import Tracker

        self.candidates = iter(candidates)
        self.tracker = Tracker()
        self.received = []

    def process(self, frame, *, arrived_at):
        from zen_glasses.perception.pipeline import FrameResult, ItemDetection

        self.received.append((arrived_at, frame))
        boxes = [(0.05, 0.1, 0.3, 0.6), (0.24, 0.1, 0.49, 0.6), (0.6, 0.1, 0.9, 0.6)]
        tracks = self.tracker.update(boxes, next(self.candidates), arrived_at=arrived_at)
        items = [
            ItemDetection(
                track_id,
                entity_id,
                None if entity_id is None else f"item-{entity_id}",
                0.9,
                box,
                self.tracker.confirmed_since(track_id),
            )
            for box, (track_id, entity_id) in zip(boxes, tracks, strict=True)
        ]
        return FrameResult(items, "fake", "us")


@pytest.mark.parametrize(
    ("shape", "picture_shape"),
    [
        ((400, 800, 3), (320, 640, 3)),
        ((800, 400, 3), (640, 320, 3)),
        ((320, 640, 3), (320, 640, 3)),
        ((8, 10, 3), (8, 10, 3)),
    ],
)
def test_mine_name_only_if_sure_video_uses_confirmed_items(shape, picture_shape):
    from zen_glasses.video.search import recognize_frames

    pipeline = FakePipeline([(11, 10, None)] * 3 + [(None, 10, None)] + [(11, None, None)] * 3)
    frame = np.zeros(shape, dtype=np.uint8)

    def chosen_frames():
        for index in range(7):
            frame[:] = (index, 40, 80)
            yield index / 4, frame

    results = list(recognize_frames(chosen_frames(), pipeline))

    assert [time for time, _ in pipeline.received] == [index / 4 for index in range(7)]
    assert all(picture is frame for _, picture in pipeline.received)
    assert [seen.video_time for seen in results] == [0.5, 0.75, 1.5]
    assert all(isinstance(seen.items, tuple) for seen in results)
    assert [tuple(item.entity_id for item in seen.items) for seen in results] == [(11, 10), (10,), (11,)]
    assert [tuple(item.confirmed_since for item in seen.items) for seen in results] == [(0, 0), (0,), (1,)]
    for seen in results:
        assert seen.picture.shape == picture_shape
        assert not np.shares_memory(seen.picture, frame)
        assert np.all(seen.picture == (int(seen.video_time * 4), 40, 80))


def test_faces_strangers_unknown_video_keeps_no_unmatched_picture(monkeypatch):
    from zen_glasses.video import search
    from zen_glasses.video.search import recognize_frames

    def fail_on_copy(_frame):
        pytest.fail("A picture without a confirmed item was copied.")

    monkeypatch.setattr(search, "_copy_picture", fail_on_copy)
    frame = np.zeros((2, 2, 3), dtype=np.uint8)
    pipeline = FakePipeline([(None, None, None)] * 3)
    chosen = ((index / 4, frame) for index in range(3))

    assert list(recognize_frames(chosen, pipeline)) == []
    assert [time for time, _ in pipeline.received] == [0, 0.25, 0.5]
