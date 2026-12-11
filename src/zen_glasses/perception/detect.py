"""Open-vocabulary object detector (YOLO-World): finds boxes for things described in plain English.
This model is pretrained and NOT trained by us; it only cuts objects out of frames."""

from __future__ import annotations

import os
from pathlib import Path
from threading import Lock
from typing import TYPE_CHECKING

import cv2
import numpy as np
from PIL import Image

from zen_glasses.common import ROOT
from zen_glasses.models.package import weights_sha256

if TYPE_CHECKING:
    from torch import Tensor

DETECTOR_WEIGHTS = ROOT / "weights" / "yolov8s-worldv2.pt"


DETECTOR_SHA256 = "9b2c17ab6124a913e9b3a5c170617920d91b0f01111a8479da69f00e2cf27792"
DETECTOR_URL = "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8s-worldv2.pt"
CLIP_SHA256 = "40d365715913c9da98579312b702a82c18be219cc2a73407c4526f58eba950af"
CLIP_URL = f"https://openaipublic.azureedge.net/clip/models/{CLIP_SHA256}/ViT-B-32.pt"
_LOAD_LOCK = Lock()
_ULTRALYTICS_VERSION = "8.4.220"


def _verify(path: Path, expected: str, url: str) -> None:
    instructions = f"Get the official weights from {url} and save them to {path}."
    if not path.is_file():
        raise FileNotFoundError(f"{path.name} is missing. {instructions}")
    if weights_sha256(path) != expected:
        raise ValueError(f"{path.name} checksum mismatch. {instructions}")


class _WorldWords:
    """Prompt adapter for the retained and inference models in Ultralytics 8.4.220."""

    def __init__(self, world, clip, path: Path):
        self.world = world
        self._encoder, _ = clip.load(str(path), device="cpu")
        self._tokenize = clip.tokenize
        self._vectors: dict[str, Tensor] = {}
        self._cache_lock = Lock()
        self._encode_lock = Lock()
        # Even an empty detector needs a placeholder class.
        self._vectors.update(self.encode_missing(["object"]))

    @staticmethod
    def classes(prompts: list[str]) -> list[str]:
        return prompts or ["object"]

    def encode_missing(self, prompts: list[str]) -> dict[str, Tensor]:
        import torch

        prepared = {}
        with self._encode_lock:
            with self._cache_lock:
                missing = [word for word in self.classes(prompts) if word not in self._vectors]
            for start in range(0, len(missing), 80):
                batch = missing[start : start + 80]
                # CLIP stays on CPU. It never takes the frame lock or uses the detector's device.
                with torch.no_grad():
                    vectors = self._encoder.encode_text(self._tokenize(batch, truncate=True)).float()
                    norms = vectors.norm(dim=-1, keepdim=True)
                    if (
                        vectors.shape != (len(batch), 512)
                        or not torch.isfinite(vectors).all()
                        or (norms == 0).any()
                    ):
                        raise ValueError("The text encoder returned invalid features.")
                    vectors = vectors / norms
                prepared.update(zip(batch, vectors, strict=True))
        return prepared

    def install(self, prompts: list[str], prepared: dict[str, Tensor] | None = None) -> bool:
        import torch

        classes = self.classes(prompts)
        with self._cache_lock:
            if prepared is not None:
                self._vectors.update(prepared)
            if any(word not in self._vectors for word in classes):
                return False
            vectors = [self._vectors[word] for word in classes]
        features = torch.stack(vectors).unsqueeze(0)
        names = dict(enumerate(classes))
        retained = self.world.model
        copies = [retained]
        predictor = self.world.predictor
        if predictor is not None:
            # BasePredictor.setup_model deep-copies WorldModel. AutoBackend delegates to
            # its PyTorchBackend, which holds the copy and the names used for results.
            auto = predictor.model
            if auto.format != "pt":
                raise RuntimeError("YOLO-World needs the PyTorch backend.")
            copies.append(auto.backend.model)
            auto.backend.names = names
        for model in copies:
            # WorldModel.predict casts txt_feats to the input device and dtype.
            model.names = names
            model.txt_feats = features
            model.model[-1].nc = len(classes)
        return True


class Detector:
    def __init__(self, prompts: list[str]):
        weights = DETECTOR_WEIGHTS.absolute()
        _verify(weights, DETECTOR_SHA256, DETECTOR_URL)

        with _LOAD_LOCK:
            os.environ["YOLO_AUTOINSTALL"] = "false"
            os.environ["YOLO_OFFLINE"] = "true"
            from ultralytics import YOLOWorld, __version__, utils
            from ultralytics.utils import checks, downloads

            if __version__ != _ULTRALYTICS_VERSION:
                raise RuntimeError(f"YOLO-World needs Ultralytics {_ULTRALYTICS_VERSION}.")
            # These settings may have been read by an earlier import.
            utils.AUTOINSTALL = checks.AUTOINSTALL = False
            utils.ONLINE = checks.ONLINE = False
            clip_path = (utils.WEIGHTS_DIR / "clip" / "ViT-B-32.pt").absolute()
            _verify(clip_path, CLIP_SHA256, CLIP_URL)
            from clip import clip as clip_library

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
            self._words = _WorldWords(self.model, clip_library, clip_path)

        self.prompts: list[str] | None = None
        self.set_prompts(prompts)

    def prepare_prompts(self, prompts: list[str]) -> dict[str, Tensor]:
        return self._words.encode_missing(sorted(set(prompts)))

    def install_prompts(self, prompts: list[str], prepared: dict[str, Tensor] | None = None) -> bool:
        """Install cached words only. The caller serializes this with predict()."""
        prompts = sorted(set(prompts))
        if prompts != self.prompts:
            if not self._words.install(prompts, prepared):
                return False
            self.prompts = prompts
        return True

    def set_prompts(self, prompts: list[str]) -> None:
        """Prepare words before use at startup or for a separate video detector."""
        if not self.install_prompts(prompts):
            self.install_prompts(prompts, self.prepare_prompts(prompts))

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


_LETTERBOX_BGR = (104, 116, 124)  # ImageNet mean in BGR -> 0.0 after model normalization.


def square_crop(
    frame_bgr: np.ndarray, box=None, margin: float = 0.05, out_size: int | None = 256
) -> Image.Image:
    """Cut around `box` (or frame centre), letterbox-pad to square without neighbor bleed, return RGB PIL."""
    h, w = frame_bgr.shape[:2]
    if box is None:
        side = min(h, w)
        cx, cy = w / 2, h / 2
        half = side / 2
        ix1, iy1 = int(max(0, cx - half)), int(max(0, cy - half))
        ix2, iy2 = int(min(w, cx + half)), int(min(h, cy + half))
    else:
        x1, y1, x2, y2 = box
        mx = (x2 - x1) * margin
        my = (y2 - y1) * margin
        ix1, iy1 = int(max(0, x1 - mx)), int(max(0, y1 - my))
        ix2, iy2 = int(min(w, x2 + mx)), int(min(h, y2 + my))
        if ix2 <= ix1:
            ix2 = min(w, ix1 + 1)
            ix1 = max(0, ix2 - 1)
        if iy2 <= iy1:
            iy2 = min(h, iy1 + 1)
            iy1 = max(0, iy2 - 1)
    crop = frame_bgr[iy1:iy2, ix1:ix2]
    if out_size is None:
        # Unpadded tight crop for teaching sharpness checks (flat padding would dilute Laplacian variance).
        return Image.fromarray(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB))
    ch, cw = crop.shape[:2]
    if ch != cw:
        side = max(ch, cw)
        canvas = np.full((side, side, 3), _LETTERBOX_BGR, dtype=crop.dtype)
        y0, x0 = (side - ch) // 2, (side - cw) // 2
        canvas[y0 : y0 + ch, x0 : x0 + cw] = crop
        crop = canvas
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
