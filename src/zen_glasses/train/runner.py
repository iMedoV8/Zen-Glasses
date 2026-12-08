"""Step 2: fine-tune the model so photos of the same physical object end up close together.

Usage:
    uv run python -m zen_glasses.train

Saves to runs/<run_name>/:
    metadata.json      config, seed, software versions and crop fingerprints
    best.pt            trained weights (best validation score)
    log.csv            loss, validation recall and head learning rate per epoch
    curves.png         training loss, validation Recall@1 and head learning rate
    snapshots.npz      embeddings of validation images after every epoch (for the animation)
    gallery_ours.npz   train and validation embeddings, for gallery runs only
    gallery_frozen.npz same, from the frozen backbone (baseline A)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, closing
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from zen_glasses.common import (
    ROOT,
    ConfigError,
    Crop,
    embed_images,
    extra_val_config,
    list_split,
    load_config,
    load_image,
    pick_device,
    set_seed,
    train_transform,
)
from zen_glasses.data.sampler import pk_batches
from zen_glasses.models.backbones import build_backbone
from zen_glasses.models.embedding import EmbeddingModel, load_trained
from zen_glasses.models.losses import make_loss
from zen_glasses.train.frozen import run_frozen_knn, run_linear_probe, score_validation, validation_protocol
from zen_glasses.train.loading import load_ahead, load_pictures
from zen_glasses.train.param_groups import backbone_param_groups
from zen_glasses.train.records import write_run_metadata
from zen_glasses.train.schedule import autocast_context, make_scheduler

MAX_SNAPSHOT_IMAGES = 400


class _NoCropsError(ValueError):
    """The training or validation split is empty."""


def should_stop(history: list[float], patience: int | None) -> bool:
    """Stop once the last patience epochs have failed to improve the best score."""
    return (
        patience is not None
        and len(history) > patience
        and max(history[-patience:]) <= max(history[:-patience])
    )


def _model_from_checkpoint(cfg, device):
    """Rung 8: start from an earlier run's best.pt. Its model must match this config."""
    path = Path(cfg["init_from"])
    path = path if path.is_absolute() else ROOT / path
    if path.is_dir():
        path = path / "best.pt"
    if path.name != "best.pt" or not path.is_file():
        raise ConfigError(f"init_from: expected a run folder or its best.pt, found nothing at {path}")
    model, ckpt = load_trained(path.parent, device)
    wanted = {
        "backbone_name": cfg["backbone"]["name"],
        "embed_dim": cfg["model"]["embed_dim"],
        "unfreeze_blocks": cfg["model"]["unfreeze_blocks"],
        "lora": cfg["model"].get("lora"),
        "image_size": cfg["image_size"],
    }
    for key, value in wanted.items():
        if ckpt.get(key) != value:
            raise ConfigError(
                f"init_from: the checkpoint's {key} is {ckpt.get(key)!r}, the config says {value!r}"
            )
    record = {"init_from": str(path), "init_from_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    return model.to(device), record


def _save_fine_tune_scores(run_dir, cfg, log_rows, best_epoch, best_score):
    """scores.json: the best epoch and, with an extra validation set, its score before and after.

    For rung 8 the extra set is SOP validation, so before/after shows any forgetting.
    """
    best_row = next((row for row in log_rows if row["epoch"] == best_epoch), log_rows[0])
    scores = {
        "best_epoch": best_epoch,
        "selection_score": best_score,
        "recall_at_1": best_row["val_recall_at_1"],
        "recall_at_5": best_row["val_recall_at_5"],
    }
    if "extra_val_recall_at_1" in log_rows[0]:
        scores.update(
            extra_val_name=cfg["extra_val"]["name"],
            extra_val_before=log_rows[0]["extra_val_recall_at_1"],
            extra_val_after=best_row["extra_val_recall_at_1"],
        )
    (Path(run_dir) / "scores.json").write_text(json.dumps(scores, indent=2) + "\n")


def _update_metadata(run_dir, **fields):
    """Add fields (model size, training time) to the run record written at the start."""
    path = Path(run_dir) / "metadata.json"
    record = json.loads(path.read_text())
    record.update(fields)
    path.write_text(json.dumps(record, indent=2) + "\n")


def _log_row(epoch, loss, scores, lr_head):
    return {
        "epoch": epoch,
        "loss": loss,
        "val_recall_at_1": round(scores["recall_at_1"], 4),
        "val_recall_at_5": round(scores["recall_at_5"], 4),
        "lr_head": lr_head,
        **(
            {"extra_val_recall_at_1": round(scores["extra_val_recall_at_1"], 4)}
            if "extra_val_recall_at_1" in scores
            else {}
        ),
    }


def _save_curves(run_dir, rows):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    figure = Figure(figsize=(12, 3), layout="constrained")
    FigureCanvasAgg(figure)
    loss, recall, learning_rate = figure.subplots(1, 3)
    epochs = [r["epoch"] for r in rows]
    loss.plot(epochs[1:], [r["loss"] for r in rows[1:]], marker="o")
    loss.set(xlabel="Epoch", ylabel="Training loss")
    recall.plot(epochs, [r["val_recall_at_1"] for r in rows], marker="o")
    recall.set(xlabel="Epoch", ylabel="Validation Recall@1", ylim=(0, 1.02))
    learning_rate.plot(epochs, [r["lr_head"] for r in rows], marker="o")
    learning_rate.set(xlabel="Epoch", ylabel="Head learning rate")
    figure.savefig(run_dir / "curves.png")


def new_training_model(cfg, device):
    return EmbeddingModel(image_size=cfg["image_size"], **cfg["model"], **cfg["backbone"]).to(device)


def training_rng(tcfg):
    """Seed the run and keep crop sampling separate from other random work."""
    set_seed(tcfg["seed"])
    rng = random.Random(tcfg["seed"])  # noqa: S311 - Reproducible crop sampling.
    return rng


def make_training_optimizer(cfg, model, device, num_classes):
    tcfg = cfg["training"]
    # Create ArcFace's class centres on the model's device before making the optimiser.
    with torch.device(device):
        loss_bundle = make_loss(cfg, num_classes, cfg["model"]["embed_dim"])
    # The head group stays first: log.csv records its learning rate as lr_head.
    groups = [
        {"params": model.head.parameters(), "lr": tcfg["lr"]["head"]},
        *backbone_param_groups(model.backbone, tcfg["lr"]["backbone"], tcfg.get("llrd")),
    ]
    if loss_bundle.params:
        groups.append({"params": loss_bundle.params, "lr": tcfg["lr"]["loss"]})
    optimizer = torch.optim.AdamW(groups, weight_decay=tcfg["weight_decay"])
    return loss_bundle, optimizer


@dataclass
class TrainingBatches:
    transform: Callable
    generator: torch.Generator
    views: int
    p: int
    k: int
    count: int
    scheduler: torch.optim.lr_scheduler.LambdaLR
    autocast: AbstractContextManager
    bf16_skipped: bool


def prepare_training_batches(cfg, device, optimizer, loss_bundle, train_count):
    """Set up the per-batch work after the model and optimizer are ready."""
    tcfg = cfg["training"]
    tf = train_transform(cfg["image_size"], tcfg.get("augment", "standard"), tcfg.get("augment_params"))
    generator = torch.Generator().manual_seed(tcfg["seed"])
    views = 2 if loss_bundle.two_views else 1

    p, k = tcfg["batch"]["p"], tcfg["batch"]["k"]
    batches = tcfg["batches_per_epoch"]
    if batches is None:
        batches = max(1, train_count // (p * k))
    scheduler = make_scheduler(optimizer, tcfg.get("schedule", {"kind": "constant"}), batches, tcfg["epochs"])
    autocast, bf16_skipped = autocast_context(device, tcfg.get("mixed_precision", "none"))
    return TrainingBatches(tf, generator, views, p, k, batches, scheduler, autocast, bf16_skipped)


def read_pictures(batch, batches):
    """Read each picture once and prepare its views. It does not use the GPU, so it can run ahead."""
    return load_pictures([c.path for c in batch], load_image, batches.transform, batches.views)


def to_device(pictures, batch, batches, object_index, device):
    """Move the pictures and their labels to the training device, from the main thread."""
    y = torch.tensor([object_index[c.object_id] for c in batch], device=device)
    if batches.views == 2:
        y = y.repeat_interleave(batches.views)
    return pictures.to(device), y


def load_training_batch(batch, batches, object_index, device):
    """Load one batch without loading the next one ahead, so the paid test can time it."""
    return to_device(read_pictures(batch, batches), batch, batches, object_index, device)


def training_step(x, y, model, loss_bundle, optimizer, batches):
    """Apply one optimizer and scheduler update with the selected precision."""
    with batches.autocast:
        loss = loss_bundle.fn(model(x), y, batches.generator)
    optimizer.zero_grad()
    loss.backward()
    optimizer.step()
    batches.scheduler.step()
    return loss


def train(
    cfg: dict,
    run_dir: Path | None = None,
    *,
    on_epoch: Callable[[int, float], bool] | None = None,
    crops_override: dict[str, list[Crop]] | None = None,
    record_test: bool = True,
) -> Path:
    """Train from a loaded config. A true callback result stops fine-tuning.

    With record_test=False, fine-tuning never opens the test split, not even for the run record.
    """
    run_dir = Path(cfg["run_dir"]) if run_dir is None else run_dir
    method = cfg.get("method", "fine_tune")
    if method in ("frozen_knn", "linear_probe"):
        run_dir.mkdir(parents=True, exist_ok=True)
        run = run_frozen_knn if method == "frozen_knn" else run_linear_probe
        return run(cfg, run_dir)

    tcfg, size = cfg["training"], cfg["image_size"]
    schedule_cfg = tcfg.get("schedule", {"kind": "constant"})
    precision = tcfg.get("mixed_precision", "none")
    backbone = cfg["backbone"]
    model_cfg = cfg["model"]
    rng = training_rng(tcfg)
    device = pick_device()
    run_dir.mkdir(parents=True, exist_ok=True)
    # Rung 8 scores validation against splits.gallery (the teaching pictures), not against train.
    listed = ("train", "val", "gallery") if "gallery" in cfg["splits"] else ("train", "val")
    splits = {name: list_split(cfg, name) for name in listed} if crops_override is None else crops_override
    split_paths = {name: [c.path for c in crops] for name, crops in splits.items()}
    if record_test and crops_override is None and isinstance(cfg["splits"]["test"], list):
        split_paths["test"] = [c.path for c in list_split(cfg, "test")]
    recorded_cfg = {**cfg, "training": {**tcfg, "schedule": schedule_cfg, "mixed_precision": precision}}
    write_run_metadata(
        run_dir,
        recorded_cfg,
        device,
        split_paths,
        fingerprint_crops=crops_override is not None,
        record_test=record_test,
    )
    train_crops, val_crops = splits["train"], splits["val"]
    if not train_crops or not val_crops:
        raise _NoCropsError("No crops found. Run zen_glasses.data.crop first and check the splits")
    object_ids = sorted({c.object_id for c in train_crops})
    object_index = {label: i for i, label in enumerate(object_ids)}
    print(
        f"Device: {device} | train crops: {len(train_crops)} | val crops: {len(val_crops)} "
        f"| objects: {len(object_ids)}"
    )

    if cfg.get("init_from"):
        model, init_record = _model_from_checkpoint(cfg, device)
        _update_metadata(run_dir, **init_record)
    else:
        model = new_training_model(cfg, device)
    loss_bundle, optimizer = make_training_optimizer(cfg, model, device, len(object_ids))
    sizes = {
        "trainable_params": sum(p.numel() for p in model.parameters() if p.requires_grad),
        "total_params": sum(p.numel() for p in model.parameters()),
    }
    _update_metadata(run_dir, **sizes)
    print(f"Trained weights: {sizes['trainable_params']:,} of {sizes['total_params']:,}")
    train_started = time.time()
    batches = prepare_training_batches(cfg, device, optimizer, loss_bundle, len(train_crops))
    _update_metadata(
        run_dir, precision_used="bf16" if precision == "bf16" and not batches.bf16_skipped else "float32"
    )
    if batches.bf16_skipped:
        print(f"bf16 was skipped on {device}. Training in float32.")

    # Fixed set of validation images to film the "watch it learn" animation.
    snap = rng.sample(val_crops, min(MAX_SNAPSHOT_IMAGES, len(val_crops)))
    snapshots = {"labels": np.array([c.object_id for c in snap])}

    def embed_split(name):
        return embed_images(model, split_paths[name], size, device)

    # A second validation set (rung 7: our session s3), scored next to the main one.
    extra_cfg = extra_val_config(cfg)
    extra_splits = {}
    if extra_cfg is not None:
        extra_splits = {
            name: list_split(extra_cfg, name) for name in ("train", "val") if name in extra_cfg["splits"]
        }
        if not extra_splits["val"]:
            raise _NoCropsError(f"No crops found for extra_val {cfg['extra_val']['name']}")

    def embed_extra(name):
        return embed_images(model, [c.path for c in extra_splits[name]], size, device)

    selection = cfg.get("selection", "val")
    best_label = "mean of val and extra_val Recall@1" if selection == "mean" else "val Recall@1"

    def validate():
        """Score validation; return the scores and the number used to choose the best epoch."""
        scores = score_validation(embed_split, cfg, splits)
        if extra_cfg is None:
            return scores, scores["recall_at_1"]
        extra = score_validation(embed_extra, extra_cfg, extra_splits)
        scores = {**scores, "extra_val_recall_at_1": extra["recall_at_1"]}
        chosen = scores["recall_at_1"]
        if selection == "mean":
            chosen = (scores["recall_at_1"] + extra["recall_at_1"]) / 2
        return scores, chosen

    def snapshot(epoch):
        snapshots[f"epoch_{epoch:03d}"] = embed_images(model, [c.path for c in snap], size, device)

    history, best_r1, best_epoch = [], -1.0, 0
    model.eval()
    scores, _ = validate()
    snapshot(0)
    log_rows = [_log_row(0, "", scores, optimizer.param_groups[0]["lr"])]
    print(f"epoch  0 | before training      | val Recall@1 {scores['recall_at_1']:.3f}")

    for epoch in range(1, tcfg["epochs"] + 1):
        model.train()
        t0, losses = time.time(), []
        picked = pk_batches(train_crops, batches.p, batches.k, batches.count, rng)
        # If a step fails, closing waits for the batch that is loading before the error goes on.
        with closing(load_ahead(picked, lambda batch: (batch, read_pictures(batch, batches)))) as loaded:
            for batch, pictures in loaded:
                x, y = to_device(pictures, batch, batches, object_index, device)
                loss = training_step(x, y, model, loss_bundle, optimizer, batches)
                losses.append(loss.item())

        epoch_seconds = time.time() - t0
        model.eval()
        scores, r1 = validate()
        history.append(r1)
        snapshot(epoch)
        mean_loss = float(np.mean(losses))
        log_rows.append(_log_row(epoch, round(mean_loss, 4), scores, optimizer.param_groups[0]["lr"]))
        log_rows[-1]["epoch_seconds"] = round(epoch_seconds, 3)
        flag = ""
        if r1 > best_r1:
            best_r1, best_epoch, flag = r1, epoch, "  <- best so far, saved"
            torch.save(
                {
                    "state_dict": model.state_dict(),
                    "backbone_name": backbone["name"],
                    "pretrained": backbone["pretrained"],
                    "embed_dim": model_cfg["embed_dim"],
                    "unfreeze_blocks": model_cfg["unfreeze_blocks"],
                    "lora": model_cfg.get("lora"),
                    "image_size": size,
                    "object_ids": object_ids,
                    "epoch": epoch,
                },
                run_dir / "best.pt",
            )
        extra_text = ""
        if "extra_val_recall_at_1" in scores:
            extra_text = f" | {cfg['extra_val']['name']} Recall@1 {scores['extra_val_recall_at_1']:.3f}"
            if selection == "mean":
                extra_text += f" | mean {r1:.3f}"
        print(
            f"epoch {epoch:2d} | loss {mean_loss:.4f} | {time.time() - t0:4.0f}s | "
            f"val Recall@1 {scores['recall_at_1']:.3f}{extra_text}{flag}"
        )
        stop_requested = on_epoch is not None and on_epoch(epoch, r1)
        if stop_requested or should_stop(history, tcfg.get("patience")):
            print(f"Early stopping after epoch {epoch}.")
            break

    _update_metadata(run_dir, train_seconds=round(time.time() - train_started, 3))
    log_rows[0]["epoch_seconds"] = ""
    if loss_bundle.two_views:
        log_rows[0]["views_per_batch"] = ""
        for row in log_rows[1:]:
            row["views_per_batch"] = batches.views * min(batches.p, len(object_ids)) * batches.k

    with open(run_dir / "log.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(log_rows[0]))
        w.writeheader()
        w.writerows(log_rows)
    _save_curves(run_dir, log_rows)
    _save_fine_tune_scores(run_dir, cfg, log_rows, best_epoch, best_r1)
    np.savez_compressed(run_dir / "snapshots.npz", **snapshots)

    if validation_protocol(cfg) != "gallery":
        print(f"\nBest epoch {best_epoch} ({best_label} {best_r1:.3f}).")
        print("Skipping the 'not sure' threshold and memory galleries for leave-one-out validation.")
        print(f"Saved model to {run_dir}")
        return run_dir

    # Reload the best model, pick a "not sure" threshold, and build the memory galleries.
    model, ckpt = load_trained(run_dir, device)
    threshold = score_validation(embed_split, cfg, splits, calibrate=True)["threshold"]
    ckpt["threshold"] = threshold
    torch.save(ckpt, run_dir / "best.pt")

    memory = train_crops + val_crops
    paths, labels = [c.path for c in memory], np.array([c.object_id for c in memory])
    np.savez_compressed(
        run_dir / "gallery_ours.npz", emb=embed_images(model, paths, size, device), labels=labels
    )
    if not backbone["pretrained"]:
        set_seed(tcfg["seed"])
    frozen = build_backbone(image_size=size, **backbone).to(device).eval()
    np.savez_compressed(
        run_dir / "gallery_frozen.npz", emb=embed_images(frozen, paths, size, device), labels=labels
    )

    print(f"\nBest epoch {best_epoch} ({best_label} {best_r1:.3f}). 'Not sure' threshold: {threshold:.3f}")
    print(f"Saved model and galleries to {run_dir}")
    return run_dir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/prototype.yaml")
    args = ap.parse_args()
    try:
        train(load_config(args.config))
    except ConfigError as error:
        raise SystemExit(str(error)) from None
    except _NoCropsError as error:
        raise SystemExit(f"{error} in {args.config}.") from None
