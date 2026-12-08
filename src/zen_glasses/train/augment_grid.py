"""Save a 4 x 4 grid of head-camera versions of one object picture, for the report.

Usage:
    uv run python -m zen_glasses.train.augment_grid --config configs/rung7.yaml \\
        --image datasets/sop/<a product photo> --out results/augmentation_grid.png

With --only-new, every picture gets just the two steps of Decision 24 (background swap and lamp
colour cast, both always on), so the team lead can look at the swapped pictures once before the
rung 7 run. The picture must be inside the config's data_dir, so no face or other picture can
end up in the tracked results folder by mistake.
"""

import argparse
from pathlib import Path

import torch
from torchvision.transforms import v2
from torchvision.utils import save_image

from zen_glasses.common import MEAN, STD, load_config, load_image, set_seed
from zen_glasses.train.augment import (
    NEW_STEP_DEFAULTS,
    Backgrounds,
    BackgroundSwap,
    LampCast,
    head_camera_transform,
)


def new_steps_transform(size: int, params: dict) -> v2.Compose:
    """Only the background swap and lamp colour cast, each always applied."""
    p = {**NEW_STEP_DEFAULTS, **params}
    if not p["backgrounds"]:
        raise SystemExit("--only-new needs training.augment_params.backgrounds in the config.")
    swap = BackgroundSwap(Backgrounds(**p["backgrounds"]), 1.0, p["background_border"], p["background_white"])
    return v2.Compose(
        [
            swap,
            v2.Resize((size, size)),
            LampCast(p["lamp_kelvin"], 1.0),
            v2.PILToTensor(),
            v2.ToDtype(torch.float32, scale=True),
            v2.Normalize(MEAN, STD),
        ]
    )


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", default="results/augmentation_grid.png")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--only-new", action="store_true", help="only the background swap and lamp colours")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    image_path = Path(args.image).resolve()
    if not image_path.is_relative_to(Path(cfg["data_dir"]).resolve()):
        raise SystemExit(f"--image must be an object crop inside data_dir ({cfg['data_dir']}).")

    params = cfg["training"].get("augment_params", {})
    build = new_steps_transform if args.only_new else head_camera_transform
    transform = build(cfg["image_size"], params)
    set_seed(args.seed)
    picture = load_image(image_path)
    batch = torch.stack([transform(picture) for _ in range(16)])
    mean, std = torch.tensor(MEAN).view(1, 3, 1, 1), torch.tensor(STD).view(1, 3, 1, 1)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    save_image((batch * std + mean).clamp(0, 1), out, nrow=4)
    print(f"Saved {out}")
    return out


if __name__ == "__main__":
    main()
