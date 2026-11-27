"""Step 1: turn raw recordings into labeled object crops.

Input:  data/raw/<session>/<object_id>/<any videos or photos>
        (record ONE object per folder, so every frame is automatically labeled)
Output: data/crops/<session>/<object_id>/<clip>_<n>.jpg

Usage:
    uv run python -m zen_glasses.data.crop                 # detect the object in each frame
    uv run python -m zen_glasses.data.crop --no-detect  # take the centre square
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import cv2

from zen_glasses.common import IMAGE_EXTS, VIDEO_EXTS, load_config
from zen_glasses.perception.detect import Detector, iter_video_frames, square_crop


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/prototype.yaml")
    ap.add_argument("--no-detect", action="store_true", help="use centre crop instead of the detector")
    ap.add_argument("--min-conf", type=float, default=0.05)
    args = ap.parse_args()

    cfg = load_config(args.config)
    raw = Path(cfg["data_dir"]) / "raw"
    out_root = Path(cfg["data_dir"]) / "crops"
    detector = None if args.no_detect else Detector([o["prompt"] for o in cfg["objects"]])

    saved, missed = Counter(), Counter()
    for session_dir in sorted(p for p in raw.iterdir() if p.is_dir()):
        for obj_dir in sorted(p for p in session_dir.iterdir() if p.is_dir()):
            obj = cfg["objects_by_id"].get(obj_dir.name)
            if obj is None:
                print(f"  skipping unknown object folder {obj_dir} (add it to {args.config})")
                continue
            out_dir = out_root / session_dir.name / obj_dir.name
            out_dir.mkdir(parents=True, exist_ok=True)
            key = f"{session_dir.name}/{obj_dir.name}"

            for src in sorted(obj_dir.iterdir()):
                ext = src.suffix.lower()
                if ext in VIDEO_EXTS:
                    frames = iter_video_frames(src, cfg["frames_per_second"])
                elif ext in IMAGE_EXTS:
                    frames = [(0.0, cv2.imread(str(src)))]
                else:
                    continue
                for n, (_, frame) in enumerate(frames):
                    box = None
                    if detector is not None:
                        # Only accept boxes for this object's own prompt; take the most confident one.
                        dets = [
                            d for d in detector.detect(frame, args.min_conf) if d["prompt"] == obj["prompt"]
                        ]
                        if not dets:
                            missed[key] += 1
                            continue
                        box = dets[0]["box"]
                    square_crop(frame, box).save(out_dir / f"{src.stem}_{n:04d}.jpg", quality=92)
                    saved[key] += 1

    print("\nCrops saved per session/object:")
    for key in sorted(saved | missed):
        note = f"   ({missed[key]} frames with no detection)" if missed[key] else ""
        print(f"  {key:35s} {saved[key]:5d}{note}")


if __name__ == "__main__":
    main()
