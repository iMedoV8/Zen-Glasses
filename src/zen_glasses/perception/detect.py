"""Open-vocabulary object detector (YOLO-World): finds boxes for things described in plain English.
This model is pretrained and NOT trained by us; it only cuts objects out of frames."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image

from zen_glasses.common import ROOT

DETECTOR_WEIGHTS = ROOT / "weights" / "yolov8s-worldv2.pt"


class Detector:
    def __init__(self, prompts: list[str]):
        from ultralytics import YOLOWorld  # imported here so other scripts start fast

        self.prompts = sorted(set(prompts))
        self.model = YOLOWorld(str(DETECTOR_WEIGHTS))
        self.model.set_classes(self.prompts)

    def detect(self, frame_bgr: np.ndarray, conf: float = 0.1) -> list[dict]:
        """Returns a list of {box: (x1,y1,x2,y2), conf, prompt}, best first."""
        r = self.model.predict(frame_bgr, conf=conf, verbose=False)[0]
        out = []
        for box, c, k in zip(
            r.boxes.xyxy.cpu().numpy(), r.boxes.conf.cpu().numpy(), r.boxes.cls.cpu().numpy(), strict=False
        ):
            out.append(
                {"box": tuple(float(v) for v in box), "conf": float(c), "prompt": self.prompts[int(k)]}
            )
        return sorted(out, key=lambda d: -d["conf"])


def square_crop(frame_bgr: np.ndarray, box=None, margin: float = 0.15, out_size: int = 256) -> Image.Image:
    """Cut a square around `box` (or the frame centre if box is None), resize, return as RGB PIL image."""
    h, w = frame_bgr.shape[:2]
    if box is None:
        side = min(h, w)
        cx, cy = w / 2, h / 2
    else:
        x1, y1, x2, y2 = box
        side = max(x2 - x1, y2 - y1) * (1 + 2 * margin)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
    half = side / 2
    x1, y1 = int(max(0, cx - half)), int(max(0, cy - half))
    x2, y2 = int(min(w, cx + half)), int(min(h, cy + half))
    crop = frame_bgr[y1:y2, x1:x2]
    crop = cv2.resize(crop, (out_size, out_size), interpolation=cv2.INTER_AREA)
    return Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))


def iter_video_frames(path, fps: float):
    """Yield (timestamp_seconds, frame_bgr) sampled at roughly `fps` frames per second."""
    cap = cv2.VideoCapture(str(path))
    native = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step = max(1, round(native / fps))
    i = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if i % step == 0:
            yield i / native, frame
        i += 1
    cap.release()
