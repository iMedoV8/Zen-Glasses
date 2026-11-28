"""Save a 4 x 4 grid of head-camera versions of one object crop, for the report.

Usage:
    uv run python -m zen_glasses.train.augment_grid --config configs/rung7.yaml \\
        --image datasets/zen_lookalikes/crops/s1/<item>/0001.jpg --out results/augmentation_grid.png

The crop must be inside the config's data_dir (our object dataset), so no face or other
picture can end up in the tracked results folder by mistake.
"""

import argparse
from pathlib import Path

import torch
from torchvision.utils import save_image

from zen_glasses.common import MEAN, STD, load_config, load_image, set_seed
from zen_glasses.train.augment import head_camera_transform


def main(argv: list[str] | None = None) -> Path:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", default="results/augmentation_grid.png")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    image_path = Path(args.image).resolve()
    if not image_path.is_relative_to(Path(cfg["data_dir"]).resolve()):
        raise SystemExit(f"--image must be an object crop inside data_dir ({cfg['data_dir']}).")

    transform = head_camera_transform(cfg["image_size"], cfg["training"].get("augment_params", {}))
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
