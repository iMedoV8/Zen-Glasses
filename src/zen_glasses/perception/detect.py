"""Open-vocabulary object detector (YOLO-World): finds boxes for things described in plain English.
This model is pretrained and NOT trained by us; it only cuts objects out of frames."""

from __future__ import annotations

import os
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
from PIL import Image

from zen_glasses.common import ROOT
from zen_glasses.models.package import weights_sha256

DETECTOR_WEIGHTS = ROOT / "weights" / "yolov8s-worldv2.pt"


DETECTOR_SHA256 = "9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792"
DETECTOR_URL = "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8s-worldv2.pt"
CLIP_SHA256 = "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"
CLIP_URL = f"https://openaipublic.azureedge.net/clip/models/{CLIP_SHA256}/ViT-B-32.pt"
_LOAD_LOCK = Lock()


def _verify(path: Path, expected: str, url: str) -> None:
    instructions = f"Get the official weights from {url} and save them to {path}."
    if not path.is_file():
        raise FileNotFoundError(f"{path.name} is missing. {instructions}")
    if weights_sha256(path) != expected:
        raise ValueError(f"{path.name} checksum mismatch. {instructions}")


class Detector:
    def __init__(self, prompts: list[str]):
        weights = DETECTOR_WEIGHTS.absolute()
        _verify(weights, DETECTOR_SHA256, DETECTOR_URL)

        with _LOAD_LOCK:
            os.environ["YOLO_AUTOINSTALL"] = "false"
            os.environ["YOLO_OFFLINE"] = "true"
            from ultralytics import YOLOWorld, utils
            from ultralytics.utils import checks, downloads

            # These settings may have been read by an earlier import.
            utils.AUTOINSTALL = checks.AUTOINSTALL = False
            utils.ONLINE = checks.ONLINE = False
            # Ultralytics' CLIP wrapper explicitly uses WEIGHTS_DIR / "clip".
            self._clip_path = (utils.WEIGHTS_DIR / "clip" / "ViT-B-32.pt").absolute()
            _verify(self._clip_path, CLIP_SHA256, CLIP_URL)
            from clip import clip as clip_library

            self._clip_library = clip_library

            def local_detector(path, *args, **kwargs):
                if Path(path).absolute() != weights:
                    raise ValueError("Only the verified detector file may be loaded.")
                return str(weights)

            # If the file disappears, opening it must fail locally.
            download_asset = downloads.attempt_download_asset
            downloads.attempt_download_asset = local_detector
            try:
                self.model = YOLOWorld(str(weights))
            finally:
                downloads.attempt_download_asset = download_asset

        self.prompts: list[str] = []
        self._classes: list[str] | None = None
        self.set_prompts(prompts)

    def set_prompts(self, prompts: list[str]) -> None:
        prompts = sorted(set(prompts))
        # The model needs a class even when no words are enabled for detection.
        classes = prompts or ["object"]
        if classes != self._classes:
            with _LOAD_LOCK:
                _verify(self._clip_path, CLIP_SHA256, CLIP_URL)

                def local_clip(url: str, root: str) -> str:
                    if url != CLIP_URL or Path(root).absolute() != self._clip_path.parent:
                        raise ValueError("Only the verified CLIP file may be loaded.")
                    return str(self._clip_path)

                # CLIP's normal loader downloads on a missing file or checksum mismatch.
                download_clip = self._clip_library._download
                self._clip_library._download = local_clip
                try:
                    self._classes = None
                    self.model.set_classes(classes)
                finally:
                    self._clip_library._download = download_clip
            self._classes = classes
        self.prompts = prompts

    def detect(self, frame_bgr: np.ndarray, conf: float = 0.1) -> list[dict]:
        """Returns a list of {box: (x1,y1,x2,y2), conf, prompt}, best first."""
        if not self.prompts:
            return []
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
