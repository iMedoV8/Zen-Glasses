"""Blend a trained backbone with the original DINOv3 weights (WiSE-FT, rung 6, Decision 24).

new backbone = (1 - a) x original + a x trained, for a in {0.25, 0.5, 0.75}; the trained head (the
small layers after the backbone) is kept as it is. A LoRA run is merged into its backbone first.
No training and no test data: each blend is then scored on validation with
``zen_glasses.evaluate.moved_item``, next to the unblended model (a = 1).

    uv run python -m zen_glasses.export.blend --run runs/<winner> --alphas 0.25 0.5 0.75

Each blend goes to ``runs/<winner>_wise<025|050|075>/``. The original weights come from the
local Hugging Face cache only (no download) and their SHA-256 is recorded.
"""

import argparse
import copy
import hashlib
import json
import os
import shutil
from contextlib import contextmanager
from pathlib import Path

import torch

from zen_glasses import common
from zen_glasses.models.backbones import build_backbone, short_name
from zen_glasses.models.embedding import load_trained
from zen_glasses.models.lora import merge_lora
from zen_glasses.train.records import FROZEN_BACKBONE_SEED, git_commit

TRAINED_BY = "us (blended with pretrained DINOv3)"


def _sha256(path: Path) -> str:
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


@contextmanager
def _offline():
    before = os.environ.get("HF_HUB_OFFLINE")
    os.environ["HF_HUB_OFFLINE"] = "1"
    try:
        yield
    finally:
        if before is None:
            os.environ.pop("HF_HUB_OFFLINE", None)
        else:
            os.environ["HF_HUB_OFFLINE"] = before


def original_backbone(name: str, image_size: int) -> tuple[dict, str]:
    """The backbone's original weights and what they are (their SHA-256, or "stand_in" in tests)."""
    if short_name(name) == "stand_in":
        torch.manual_seed(FROZEN_BACKBONE_SEED)
        return build_backbone(name, False, image_size).state_dict(), "stand_in"
    if short_name(name) != "dinov3_small":
        raise ValueError("Blending is set up for DINOv3-small only.")
    from zen_glasses.sagemaker.job import _weights_file

    with _offline():
        try:
            _, path = _weights_file(local_files_only=True)
            backbone = build_backbone(name, True, image_size)
        except Exception as error:  # noqa: BLE001 - Any failure means the cached weights are unusable.
            raise ValueError(f"The original DINOv3 weights are not in the local cache: {error}") from None
    return backbone.state_dict(), _sha256(path)


def blend_run(run: str | Path, alpha: float, out: Path | None = None) -> Path:
    """Write one blended model next to the run and return its folder."""
    if not 0 <= alpha <= 1:
        raise ValueError("alpha: expected a number from 0 to 1")
    run = Path(run).resolve()
    out = Path(out) if out is not None else run.with_name(f"{run.name}_wise{round(alpha * 100):03d}")
    if out.exists():
        raise FileExistsError(f"{out} exists; each blend gets a new folder")
    model, checkpoint = load_trained(run, "cpu")
    if checkpoint.get("lora"):
        merge_lora(model.backbone)
    trained = model.backbone.state_dict()
    original, identity = original_backbone(checkpoint["backbone_name"], checkpoint["image_size"])
    if set(original) != set(trained):
        raise ValueError("The trained backbone and the original weights have different tensors.")
    blended = {}
    for name, tensor in trained.items():
        if tensor.is_floating_point():
            mix = (1 - alpha) * original[name].float() + alpha * tensor.float()
            blended[name] = mix.to(tensor.dtype)
        else:
            blended[name] = tensor.clone()
    state = {f"backbone.{name}": tensor for name, tensor in blended.items()}
    state.update({f"head.{name}": tensor.clone() for name, tensor in model.head.state_dict().items()})

    metadata = json.loads((run / "metadata.json").read_text(encoding="utf-8"))
    config = copy.deepcopy(metadata["config"])
    config["model"].pop("lora", None)
    config["run_name"] = out.name
    out.mkdir(parents=True)
    torch.save({**checkpoint, "state_dict": state, "lora": None, "blend_alpha": alpha}, out / "best.pt")
    shutil.copyfile(run / "metadata.json", out / "source_metadata.json")
    record = {
        "source_run": run.name,
        "source_best_sha256": _sha256(run / "best.pt"),
        "alpha": alpha,
        "original_weights": identity,
        "trained_by": TRAINED_BY,
        "commit": git_commit(common.ROOT),
    }
    (out / "metadata.json").write_text(
        json.dumps({**metadata, "config": config, "blend": record}, indent=2) + "\n"
    )
    (out / "blend.json").write_text(json.dumps(record, indent=2) + "\n")
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--alphas", nargs="+", type=float, default=[0.25, 0.5, 0.75])
    args = parser.parse_args(argv)
    for alpha in args.alphas:
        print(f"a = {alpha}: {blend_run(args.run, alpha)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
