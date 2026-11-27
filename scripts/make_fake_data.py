"""Make fake 'recordings' of drawn lookalike objects, to test the whole pipeline before real data exists.

Each object is a simple drawing; lookalikes differ only in small details (a sticker, a stripe, a dot).
Each session gets its own background and lighting, like recording in a different room.

Usage:
    uv run python scripts/make_fake_data.py
    uv run python -m zen_glasses.data.crop --config configs/fake.yaml --no-detect
    uv run python -m zen_glasses.train --config configs/fake.yaml
"""

from __future__ import annotations

import argparse
import random
import shutil
from pathlib import Path

import cv2
import numpy as np

from zen_glasses.common import ROOT

DEFAULT_OUT = ROOT / "data_fake" / "raw"
SIZE, FPS, SECONDS, CLIPS = 320, 10, 3, 3
SESSIONS = {  # background colour (BGR), brightness
    "s1": ((200, 190, 180), 1.0),
    "s2": ((120, 140, 110), 0.85),
    "s3": ((90, 90, 140), 1.1),
    "s4": ((60, 60, 60), 0.75),
}


def bottle(img, sticker, cap):
    cv2.rectangle(img, (130, 90), (190, 250), (180, 120, 40), -1)
    cv2.rectangle(img, (145, 65), (175, 90), cap, -1)
    sx, sy, shape = sticker
    if shape == "circle":
        cv2.circle(img, (sx, sy), 10, (40, 40, 220), -1)
    elif shape == "square":
        cv2.rectangle(img, (sx - 9, sy - 9), (sx + 9, sy + 9), (40, 40, 220), -1)
    else:
        cv2.line(img, (132, sy), (188, sy), (40, 40, 220), 6)


def charger(img, dot):
    cv2.rectangle(img, (120, 120), (200, 200), (235, 235, 235), -1)
    cv2.rectangle(img, (140, 95), (150, 120), (160, 160, 160), -1)
    cv2.rectangle(img, (170, 95), (180, 120), (160, 160, 160), -1)
    cv2.circle(img, dot, 6, (30, 30, 30), -1)


def calculator(img):
    cv2.rectangle(img, (115, 80), (205, 240), (50, 50, 50), -1)
    cv2.rectangle(img, (125, 90), (195, 120), (150, 200, 150), -1)
    for r in range(4):
        for c in range(3):
            cv2.rectangle(
                img, (128 + c * 23, 130 + r * 26), (145 + c * 23, 150 + r * 26), (200, 200, 200), -1
            )


def keys(img):
    cv2.circle(img, (140, 140), 25, (40, 200, 230), 6)
    cv2.line(img, (160, 160), (215, 215), (40, 200, 230), 10)
    cv2.line(img, (200, 200), (190, 215), (40, 200, 230), 8)


DRAW = {
    "bottle_ahmed": lambda im: bottle(im, (160, 150, "circle"), (30, 30, 30)),
    "bottle_sara": lambda im: bottle(im, (160, 200, "circle"), (30, 30, 30)),
    "bottle_omar": lambda im: bottle(im, (160, 150, "square"), (30, 30, 30)),
    "bottle_lina": lambda im: bottle(im, (160, 170, "stripe"), (60, 60, 60)),
    "charger_1": lambda im: charger(im, (160, 160)),
    "charger_2": lambda im: charger(im, (135, 185)),
    "charger_3": lambda im: charger(im, (185, 135)),
    "calculator": calculator,
    "keys": keys,
}


def render(obj_id, bg, bright, rng):
    img = np.zeros((SIZE, SIZE, 3), np.uint8)
    img[:] = bg
    noise = rng.normal(0, 12, img.shape)
    obj = np.zeros_like(img)
    DRAW[obj_id](obj)
    mask = obj.sum(2) > 0
    angle, scale = rng.uniform(-35, 35), rng.uniform(0.85, 1.15)
    tx, ty = rng.uniform(-18, 18, 2)
    M = cv2.getRotationMatrix2D((SIZE / 2, SIZE / 2), angle, scale)
    M[:, 2] += (tx, ty)
    obj = cv2.warpAffine(obj, M, (SIZE, SIZE))
    mask = cv2.warpAffine(mask.astype(np.uint8), M, (SIZE, SIZE)) > 0
    img[mask] = obj[mask]
    img = np.clip((img + noise) * bright * rng.uniform(0.9, 1.1), 0, 255).astype(np.uint8)
    return cv2.GaussianBlur(img, (3, 3), rng.uniform(0.1, 1.2))


def main():
    parser = argparse.ArgumentParser(description="Make fake recordings and a walk-through video.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--clips", type=int, default=CLIPS)
    args = parser.parse_args()
    if args.clips < 1:
        parser.error("--clips must be at least 1")

    out = args.out.absolute()
    if out == DEFAULT_OUT:
        shutil.rmtree(out.parent, ignore_errors=True)
    rng = np.random.default_rng(0)
    random.seed(0)
    for session, (bg, bright) in SESSIONS.items():
        for obj_id in DRAW:
            d = out / session / obj_id
            d.mkdir(parents=True, exist_ok=True)
            for clip in range(args.clips):
                vw = cv2.VideoWriter(
                    str(d / f"clip{clip}.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (SIZE, SIZE)
                )
                for _ in range(FPS * SECONDS):
                    vw.write(render(obj_id, bg, bright, rng))
                vw.release()
    # A "walk-through" video for the last-seen demo: objects appear one after another.
    walk = out.parent / "walkthrough.mp4"
    vw = cv2.VideoWriter(str(walk), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (SIZE, SIZE))
    for obj_id in ["keys", "bottle_sara", "calculator", "bottle_ahmed"]:
        for _ in range(FPS * 2):
            vw.write(render(obj_id, SESSIONS["s4"][0], SESSIONS["s4"][1], rng))
    vw.release()

    print(f"Fake recordings in {out}, walk-through video {walk}.")


if __name__ == "__main__":
    main()
