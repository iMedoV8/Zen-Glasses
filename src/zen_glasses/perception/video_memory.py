"""The 'memory' part: index a video into sightings, then answer "where did I last see X?".

A sighting = (time in video, which object, how sure, the frame and box).
Only matches above the trained "not sure" threshold count as sightings.

Usage (command line):
    uv run python -m zen_glasses.perception.video_memory path/to/walkthrough.mp4 calculator
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from zen_glasses.common import embed_images, load_config, object_scores, pick_device
from zen_glasses.memory.last_seen import last_seen
from zen_glasses.models.embedding import load_trained
from zen_glasses.perception.detect import Detector, iter_video_frames, square_crop


class Memory:
    def __init__(self, cfg: dict, device=None):
        if not cfg.get("objects_by_id"):
            raise ValueError(
                "Video indexing needs the config's objects list: the detector uses each item's prompt."
            )
        self.cfg = cfg
        self.device = device or pick_device()
        self.model, ckpt = load_trained(cfg["run_dir"], self.device)
        self.image_size = ckpt["image_size"]
        self.object_ids = ckpt["object_ids"]
        self.threshold = ckpt.get("threshold", 0.5)
        g = np.load(Path(cfg["run_dir"]) / "gallery_ours.npz")
        self.gallery, self.gallery_labels = g["emb"], list(g["labels"])
        self.detector = None

    def identify(self, crops) -> list[dict]:
        """For each crop (PIL image): best object, its score, and whether we're confident."""
        if not crops:
            return []
        emb = embed_images(self.model, crops, self.image_size, self.device)
        scores = object_scores(emb, self.gallery, self.gallery_labels, self.object_ids)
        out = []
        for row in scores:
            order = np.argsort(-row)
            out.append(
                {
                    "object_id": self.object_ids[order[0]],
                    "score": float(row[order[0]]),
                    "runner_up": self.object_ids[order[1]] if len(order) > 1 else None,
                    "confident": bool(row[order[0]] >= self.threshold),
                    "all_scores": {self.object_ids[i]: float(row[i]) for i in order},
                }
            )
        return out

    def find_in_frame(self, frame_bgr, det_conf: float = 0.1) -> list[dict]:
        if self.detector is None:
            self.detector = Detector([self.cfg["objects_by_id"][o]["prompt"] for o in self.object_ids])
        dets = self.detector.detect(frame_bgr, det_conf)
        crops = [square_crop(frame_bgr, d["box"]) for d in dets]
        return [{**d, **r, "crop": c} for d, c, r in zip(dets, crops, self.identify(crops), strict=False)]

    def index_video(self, path, fps: float = 2.0, progress=None) -> list[dict]:
        sightings = []
        frames = list(iter_video_frames(path, fps))
        for i, (t, frame) in enumerate(frames):
            for hit in self.find_in_frame(frame):
                if hit["confident"]:
                    sightings.append({"time": t, "frame": frame, **hit})
            if progress:
                progress((i + 1) / len(frames))
        return sightings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("object_id")
    ap.add_argument("--config", default="configs/prototype.yaml")
    args = ap.parse_args()
    cfg = load_config(args.config)
    mem = Memory(cfg)
    hit = last_seen(mem.index_video(args.video), args.object_id)
    if hit is None:
        print(f"Not confidently found: {args.object_id} was never clearly seen in this video.")
    else:
        m, s = divmod(hit["time"], 60)
        print(f"Last seen at {int(m):02d}:{s:04.1f} (score {hit['score']:.2f}).")


if __name__ == "__main__":
    main()
