import numpy as np

from zen_glasses.api import live
from zen_glasses.api.messages import Frame
from zen_glasses.perception.pipeline import FrameResult


def test_remind_fire_worker_passes_the_picture_arrival_time(monkeypatch):
    picture = np.zeros((8, 8, 3), dtype=np.uint8)
    monkeypatch.setattr(live, "decode_frame", lambda *_: picture)
    calls = []

    class Pipeline:
        def process(self, frame, *, arrived_at):
            assert frame is picture
            calls.append(arrived_at)
            return FrameResult([], "fake", "us")

    message = Frame(type="frame", frame_id=1, ts=999, jpeg_b64="")
    live._FrameWorker(Pipeline()).process(message, 4096, 42.0, False, None)
    assert calls == [42.0]
