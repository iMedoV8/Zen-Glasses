import cv2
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


def write_clip(path, codec):
    writer = cv2.VideoWriter(str(path), cv2.CAP_FFMPEG, cv2.VideoWriter_fourcc(*codec), 8, (32, 24))
    assert writer.isOpened()
    try:
        for index in range(8):
            writer.write(np.full((24, 32, 3), index * 20, dtype=np.uint8))
    finally:
        writer.release()


@pytest.mark.parametrize("suffix", ["mp4", "mov"])
def test_security_upload_checks_checks_video_details(tmp_path, suffix):
    from zen_glasses.video.search import open_video

    clip = tmp_path / f"synthetic.{suffix}"
    write_clip(clip, "mp4v")
    with open_video(clip) as frames:
        chosen = list(frames)

    assert [time for time, _ in chosen] == [0, 0.25, 0.5, 0.75]
    assert all(frame.shape == (24, 32, 3) for _, frame in chosen)


@pytest.mark.parametrize("renamed_avi", [False, True])
def test_privacy_stays_on_laptop_decoder_prints_no_path(tmp_path, capfd, renamed_avi):
    from zen_glasses.video.search import open_video

    clip = tmp_path / "private-test-path.mp4"
    if renamed_avi:
        avi = clip.with_suffix(".avi")
        write_clip(avi, "MJPG")
        avi.rename(clip)
    else:
        clip.write_bytes(b"\x00\x00\x00\x18ftypisom")

    capfd.readouterr()
    with pytest.raises(ValueError) as error, open_video(clip) as frames:
        list(frames)
    captured = capfd.readouterr()
    assert clip.name not in str(error.value)
    assert clip.name not in captured.out + captured.err


class FakeCapture:
    def __init__(self, fps=4, frame_count=4, actual_count=4, width=1, height=1):
        self.fps = fps
        self.frame_count = frame_count
        self.actual_count = actual_count
        self.width = width
        self.height = height
        self.frame = np.zeros((1, 1, 3), dtype=np.uint8)
        self.properties = []
        self.reads = 0
        self.grabs = 0
        self.released = False

    def isOpened(self):
        return True

    def get(self, prop):
        self.properties.append(prop)
        return {
            cv2.CAP_PROP_FRAME_WIDTH: self.width,
            cv2.CAP_PROP_FRAME_HEIGHT: self.height,
            cv2.CAP_PROP_FPS: self.fps,
            cv2.CAP_PROP_FRAME_COUNT: self.frame_count,
        }[prop]

    def read(self):
        self.reads += 1
        return self.reads <= self.actual_count, self.frame

    def grab(self):
        self.grabs += 1
        return self.reads < self.actual_count

    def release(self):
        self.released = True


@pytest.mark.parametrize("exit_early", [False, True])
def test_security_upload_checks_reads_and_checks_one_ffmpeg_capture(tmp_path, monkeypatch, exit_early):
    import os

    from zen_glasses.video.search import open_video

    capture = FakeCapture()
    opened = []
    path = tmp_path / "clip.mp4"

    def open_capture(filename, backend):
        assert os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] == "input_format;mov|protocol_whitelist;file"
        opened.append((filename, backend))
        return capture

    monkeypatch.setattr(cv2, "VideoCapture", open_capture)
    with open_video(path) as frames:
        assert next(frames) == (0, capture.frame)
        if not exit_early:
            assert [time for time, _ in frames] == [0.25, 0.5, 0.75]
        assert not capture.released

    assert opened == [(str(path), cv2.CAP_FFMPEG)]
    assert capture.properties == [
        cv2.CAP_PROP_FRAME_WIDTH,
        cv2.CAP_PROP_FRAME_HEIGHT,
        cv2.CAP_PROP_FPS,
        cv2.CAP_PROP_FRAME_COUNT,
    ]
    assert capture.reads == (1 if exit_early else 5)
    assert capture.released


@pytest.mark.parametrize("dimension", ["width", "height"])
@pytest.mark.parametrize("size", [0, -1, 0.5, float("nan"), float("inf"), -float("inf")])
def test_security_upload_checks_rejects_invalid_declared_dimensions(tmp_path, monkeypatch, dimension, size):
    from zen_glasses.video.search import open_video

    capture = FakeCapture(**{dimension: size})
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_args: capture)
    path = tmp_path / "private-test-path.mp4"
    with pytest.raises(ValueError, match="Invalid video dimensions") as error, open_video(path) as frames:
        list(frames)

    assert capture.reads == capture.grabs == 0
    assert capture.released
    assert path.name not in str(error.value)


@pytest.mark.parametrize("height", [3000, 3001])
def test_security_upload_checks_checks_declared_pixel_limit_before_reading(tmp_path, monkeypatch, height):
    from zen_glasses.video.search import open_video

    capture = FakeCapture(width=4000, height=height)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_args: capture)
    path = tmp_path / "private-test-path.mp4"
    if height == 3000:
        with open_video(path) as frames:
            assert len(list(frames)) == 4
        assert capture.reads == 5
    else:
        with pytest.raises(ValueError, match="pixel limit") as error, open_video(path) as frames:
            list(frames)
        assert capture.reads == 0
        assert path.name not in str(error.value)
    assert capture.grabs == 0
    assert capture.released


def test_security_upload_checks_rejects_oversized_decoded_frame_after_valid_metadata(tmp_path, monkeypatch):
    from zen_glasses.video.search import open_video

    capture = FakeCapture(fps=8)
    oversized = np.broadcast_to(np.zeros(3, dtype=np.uint8), (3001, 4000, 3))
    read = capture.read

    def read_frame():
        ok, frame = read()
        return ok, oversized if capture.reads == 2 else frame

    monkeypatch.setattr(capture, "read", read_frame)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_args: capture)
    with open_video(tmp_path / "clip.mp4") as frames:
        assert next(frames)[0] == 0
        with pytest.raises(ValueError, match="pixel limit"):
            next(frames)
    assert capture.reads == 2 and capture.grabs == 0
    assert capture.released


@pytest.mark.parametrize(
    ("fps", "frame_count"),
    [
        (float("nan"), 4),
        (float("inf"), 4),
        (-float("inf"), 4),
        (0, 4),
        (-1, 4),
        (0.5, 4),
        (241, 4),
        (4, float("nan")),
        (4, float("inf")),
        (4, -float("inf")),
        (4, 0),
        (4, -1),
        (4, 481),
    ],
)
def test_security_upload_checks_rejects_bad_metadata_before_reading(tmp_path, monkeypatch, fps, frame_count):
    from zen_glasses.video.search import open_video

    capture = FakeCapture(fps=fps, frame_count=frame_count)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_args: capture)
    with pytest.raises(ValueError, match="frame rate|duration"), open_video(tmp_path / "clip.mp4") as frames:
        list(frames)

    assert capture.reads == capture.grabs == 0
    assert capture.released


@pytest.mark.parametrize("bad_time", [float("nan"), float("inf"), -float("inf"), -0.01, 0.01, 0.125])
def test_security_upload_checks_rejects_invalid_times_in_skipped_frames(bad_time):
    from zen_glasses.video.search import sample_frames

    frame = np.zeros((1, 1, 3), dtype=np.uint8)
    frames = [(0.125, frame), (bad_time, frame)]
    with pytest.raises(ValueError, match="Invalid frame time"):
        list(sample_frames(frames, duration=0.25, frame_rate=4))


def test_security_upload_checks_limits_frames_even_in_skipped_slots():
    from zen_glasses.video.search import sample_frames

    frame = np.zeros((1, 1, 3), dtype=np.uint8)
    frames = ((index / 100_000, frame) for index in range(28_801))
    with pytest.raises(ValueError, match="frame count limit"):
        list(sample_frames(frames, duration=1, frame_rate=240))


@pytest.mark.parametrize("actual_count", [0, 28_800, 28_801])
def test_security_upload_checks_closes_capture_at_frame_limit(tmp_path, monkeypatch, actual_count):
    from zen_glasses.video.search import open_video

    capture = FakeCapture(fps=240, frame_count=28_800, actual_count=actual_count)
    monkeypatch.setattr(cv2, "VideoCapture", lambda *_args: capture)
    with open_video(tmp_path / "clip.mp4") as frames:
        if actual_count == 28_800:
            assert len(list(frames)) == 480
        else:
            with pytest.raises(ValueError, match="ended early|frame count limit"):
                list(frames)

    assert capture.reads == max(1, min(actual_count, 28_800))
    assert capture.grabs == int(actual_count >= 28_800)
    assert capture.released
