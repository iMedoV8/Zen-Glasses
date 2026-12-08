"""Save a frozen backbone and the manifest needed to reload it."""

import csv
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
from safetensors.torch import save_file

from zen_glasses.common import ROOT, embed_images, list_split, pick_device
from zen_glasses.evaluate.threshold import pick_threshold
from zen_glasses.models.backbones import build_backbone, short_name
from zen_glasses.models.embedding import load_trained
from zen_glasses.models.package import weights_sha256
from zen_glasses.train.frozen import validation_guesses, validation_protocol


def write_package(
    folder: Path,
    *,
    name: str,
    kind: str,
    trained_by: str,
    model_state: dict[str, torch.Tensor],
    dim: int,
    threshold: float,
    threshold_rule: str,
    source_run: str | Path,
    image_size: int = 224,
    extra: dict | None = None,
) -> None:
    """Write model.safetensors and manifest.json. `extra` adds fields to the manifest."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as stage:
        weights = Path(stage) / "model.safetensors"
        tensors = {key: value.detach().cpu().contiguous() for key, value in model_state.items()}
        save_file(tensors, weights)
        manifest = {
            "name": name,
            "kind": kind,
            "trained_by": trained_by,
            "dim": dim,
            "image_size": image_size,
            "threshold": threshold,
            "threshold_rule": threshold_rule,
            "weights": weights.name,
            "weights_sha256": weights_sha256(weights),
            "source_run": str(source_run),
            "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            **(extra or {}),
        }
        manifest_path = Path(stage) / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        weights.replace(folder / weights.name)
        manifest_path.replace(folder / manifest_path.name)


def frozen_package_name(kind: str) -> str:
    """The untrained package's name: dinov3-frozen, dinov2-frozen, or <backbone>-frozen."""
    short = short_name(kind)
    return {"dinov2_small": "dinov2-frozen", "dinov3_small": "dinov3-frozen"}.get(short, f"{short}-frozen")


def export_frozen(cfg: dict, *, out: Path | None = None) -> Path:
    """Package a finished rung 1 run using its saved validation threshold."""
    if cfg.get("method") != "frozen_knn":
        raise ValueError("Export needs a frozen_knn (rung 1) config")
    run_dir = Path(cfg["run_dir"])
    scores_path = run_dir / "scores.json"
    if not scores_path.is_file():
        raise ValueError(f"No scores.json in {run_dir}. Run rung 1 before exporting.")
    scores = json.loads(scores_path.read_text(encoding="utf-8"))
    metadata = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))
    run_config = metadata["config"]
    if run_config.get("method") != "frozen_knn" or "threshold" not in scores:
        raise ValueError(f"No rung 1 validation threshold in {scores_path}")

    backbone = run_config["backbone"]
    kind, size = backbone["name"], run_config["image_size"]
    name = frozen_package_name(kind)
    folder = ROOT / "artifacts" / name if out is None else Path(out)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(metadata["seed"])
        model = build_backbone(image_size=size, **backbone)
    threshold, table = _validation_threshold(model, cfg, size)
    write_package(
        folder,
        name=name,
        kind=kind,
        trained_by="pretrained" if backbone["pretrained"] else "random",
        model_state=model.state_dict(),
        dim=model.num_features,
        threshold=threshold,
        threshold_rule=THRESHOLD_RULE,
        source_run=run_dir,
        image_size=size,
        extra={"validation": {key: scores[key] for key in ("recall_at_1", "recall_at_5") if key in scores}},
    )
    _write_table(folder, table)
    return folder


THRESHOLD_RULE = "max_f1_precision_0.95"
_NAME = re.compile(r"^[A-Za-z0-9_-]+$")


def _validation_threshold(model, cfg, size):
    """Pick the threshold on validation (train-threshold), with this model's fingerprints."""
    model = model.to(pick_device()).eval()
    splits = {name: list_split(cfg, name) for name in ("train", "gallery", "val") if name in cfg["splits"]}

    def embed(name):
        return embed_images(model, [crop.path for crop in splits[name]], size, pick_device())

    scores, correct = validation_guesses(embed, cfg, splits)
    return pick_threshold(scores, correct)


def _write_table(folder, rows):
    with (Path(folder) / "threshold_table.csv").open("w", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=["threshold", "precision", "coverage", "f1", "chosen"])
        writer.writeheader()
        writer.writerows(rows)


def export_trained(cfg: dict, *, name: str, baseline_run: str | Path, out: Path | None = None) -> Path:
    """Package a trained run (rung 8: zen-ft) for the brain, with threshold and item gallery.

    Refuses a model whose validation Recall@1 is below rung 1's on the same validation split.
    """
    if not _NAME.match(name or ""):
        raise ValueError("--name must be a plain folder name (letters, digits, - and _)")
    run_dir, baseline = Path(cfg["run_dir"]), Path(baseline_run)
    ours = json.loads((run_dir / "scores.json").read_text(encoding="utf-8"))
    theirs = json.loads((baseline / "scores.json").read_text(encoding="utf-8"))
    our_val = json.loads((run_dir / "metadata.json").read_text(encoding="utf-8"))["splits"]["val"]
    their_val = json.loads((baseline / "metadata.json").read_text(encoding="utf-8"))["splits"]["val"]
    if our_val.get("sha256") != their_val.get("sha256"):
        raise ValueError("The rung 1 baseline was scored on a different validation split.")
    if ours["recall_at_1"] < theirs["recall_at_1"]:
        raise ValueError(
            f"Validation Recall@1 {ours['recall_at_1']:.3f} is below rung 1's "
            f"{theirs['recall_at_1']:.3f}; not exporting."
        )

    model, ckpt = load_trained(run_dir, pick_device())
    size = ckpt["image_size"]
    threshold, table = _validation_threshold(model, cfg, size)
    folder = ROOT / "artifacts" / name if out is None else Path(out)
    gallery = None
    if validation_protocol(cfg) == "gallery":
        crops = list_split(cfg, "train") + list_split(cfg, "val")  # never test
        emb = embed_images(model, [crop.path for crop in crops], size, pick_device())
        gallery = {"emb": emb, "labels": np.array([crop.object_id for crop in crops])}
    write_package(
        folder,
        name=name,
        kind="embedding_model",
        trained_by="us",
        model_state=model.state_dict(),
        dim=ckpt["embed_dim"],
        threshold=threshold,
        threshold_rule=THRESHOLD_RULE,
        source_run=run_dir,
        image_size=size,
        extra={
            "backbone": ckpt["backbone_name"],
            "unfreeze_blocks": ckpt["unfreeze_blocks"],
            "lora": ckpt.get("lora"),
            "validation": {key: ours[key] for key in ("recall_at_1", "recall_at_5")},
            "gallery": "gallery.npz" if gallery else None,
        },
    )
    _write_table(folder, table)
    if gallery:
        np.savez_compressed(folder / "gallery.npz", **gallery)
    return folder
