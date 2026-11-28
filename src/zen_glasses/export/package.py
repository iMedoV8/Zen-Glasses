"""Save a frozen backbone and the manifest needed to reload it."""

import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from safetensors.torch import save_file

from zen_glasses.common import ROOT
from zen_glasses.models.backbones import BACKBONES, build_backbone
from zen_glasses.models.package import weights_sha256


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
) -> None:
    """Write a package whose kind names the backbone to rebuild."""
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
        }
        manifest_path = Path(stage) / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        weights.replace(folder / weights.name)
        manifest_path.replace(folder / manifest_path.name)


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
    name = "dinov2-frozen" if BACKBONES.get(kind, kind) == BACKBONES["dinov2_small"] else f"{kind}-frozen"
    folder = ROOT / "artifacts" / "dinov2-frozen" if out is None else Path(out)
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(metadata["seed"])
        model = build_backbone(image_size=size, **backbone)
    write_package(
        folder,
        name=name,
        kind=kind,
        trained_by="pretrained" if backbone["pretrained"] else "random",
        model_state=model.state_dict(),
        dim=model.num_features,
        threshold=scores["threshold"],
        threshold_rule="p5_correct_val",
        source_run=run_dir,
        image_size=size,
    )
    return folder
