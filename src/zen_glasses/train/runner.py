"""Step 2: fine-tune the model so photos of the same physical object end up close together.

Usage:
    uv run python -m zen_glasses.train

Saves to runs/<run_name>/:
    metadata.json      config, seed, software versions and crop fingerprints
    best.pt            trained weights (best validation score)
    log.csv            loss and validation accuracy per epoch
    snapshots.npz      embeddings of validation images after every epoch (for the animation)
    gallery_ours.npz   remembered embeddings of all train+val crops, from the trained model
    gallery_frozen.npz same, from the frozen backbone (baseline A, used by the app)
"""

from __future__ import annotations

import argparse
import csv
import random
import time
from pathlib import Path

import numpy as np
import torch

from zen_glasses.common import (
    ConfigError,
    embed_images,
    gallery_sessions,
    list_crops,
    load_config,
    load_image,
    object_scores,
    pick_device,
    set_seed,
    train_transform,
)
from zen_glasses.data.sampler import pk_batches
from zen_glasses.evaluate.metrics import recall_at_k
from zen_glasses.models.backbones import build_backbone
from zen_glasses.models.embedding import EmbeddingModel, load_trained
from zen_glasses.models.losses import batch_hard_triplet_loss
from zen_glasses.train.frozen import run_frozen_knn, run_linear_probe
from zen_glasses.train.records import write_run_metadata

MAX_SNAPSHOT_IMAGES = 400


class _NoCropsError(ValueError):
    """The training or validation split is empty."""


def evaluate_split(embed_fn, train_crops, val_crops, object_ids, size, device):
    g = embed_images(embed_fn, [c.path for c in train_crops], size, device)
    q = embed_images(embed_fn, [c.path for c in val_crops], size, device)
    scores = object_scores(q, g, [c.object_id for c in train_crops], object_ids)
    true_idx = np.array([object_ids.index(c.object_id) for c in val_crops])
    return recall_at_k(scores, true_idx, 1), scores, true_idx


def train(cfg: dict, run_dir: Path | None = None) -> Path:
    """Train from a loaded config and return the run folder."""
    run_dir = Path(cfg["run_dir"]) if run_dir is None else run_dir
    method = cfg.get("method", "fine_tune")
    if method in ("frozen_knn", "linear_probe"):
        run_dir.mkdir(parents=True, exist_ok=True)
        run = run_frozen_knn if method == "frozen_knn" else run_linear_probe
        return run(cfg, run_dir)

    tcfg, size = cfg["training"], cfg["image_size"]
    backbone = cfg["backbone"]
    model_cfg = cfg["model"]
    set_seed(tcfg["seed"])
    rng = random.Random(tcfg["seed"])  # noqa: S311 - Reproducible crop sampling.
    device = pick_device()
    run_dir.mkdir(parents=True, exist_ok=True)
    splits = {name: list_crops(cfg, cfg["splits"][name]) for name in ("train", "val", "test")}
    write_run_metadata(
        run_dir, cfg, device, {name: [c.path for c in crops] for name, crops in splits.items()}
    )
    train_crops, val_crops = splits["train"], splits["val"]
    if not train_crops or not val_crops:
        raise _NoCropsError("No crops found. Run zen_glasses.data.crop first and check the splits")
    object_ids = sorted({c.object_id for c in train_crops})
    print(
        f"Device: {device} | train crops: {len(train_crops)} | val crops: {len(val_crops)} "
        f"| objects: {len(object_ids)}"
    )

    model = EmbeddingModel(image_size=size, **model_cfg, **backbone).to(device)
    optimizer = torch.optim.AdamW(
        [
            {"params": model.head.parameters(), "lr": tcfg["lr"]["head"]},
            {
                "params": [p for p in model.backbone.parameters() if p.requires_grad],
                "lr": tcfg["lr"]["backbone"],
            },
        ],
        weight_decay=tcfg["weight_decay"],
    )
    tf = train_transform(size)

    # Fixed set of validation images to film the "watch it learn" animation.
    snap = rng.sample(val_crops, min(MAX_SNAPSHOT_IMAGES, len(val_crops)))
    snapshots = {"labels": np.array([c.object_id for c in snap])}

    def snapshot(epoch):
        model.eval()
        snapshots[f"epoch_{epoch:03d}"] = embed_images(model, [c.path for c in snap], size, device)

    log_rows, best_r1, best_epoch = [], -1.0, 0
    model.eval()
    r1, _, _ = evaluate_split(model, train_crops, val_crops, object_ids, size, device)
    snapshot(0)
    log_rows.append({"epoch": 0, "loss": "", "val_recall_at_1": round(r1, 4)})
    print(f"epoch  0 | before training      | val Recall@1 {r1:.3f}")

    for epoch in range(1, tcfg["epochs"] + 1):
        model.train()
        t0, losses = time.time(), []
        for batch in pk_batches(
            train_crops, tcfg["batch"]["p"], tcfg["batch"]["k"], tcfg["batches_per_epoch"], rng
        ):
            x = torch.stack([tf(load_image(c.path)) for c in batch]).to(device)
            y = torch.tensor([object_ids.index(c.object_id) for c in batch], device=device)
            loss = batch_hard_triplet_loss(model(x), y, tcfg["margin"])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            losses.append(loss.item())

        model.eval()
        r1, _, _ = evaluate_split(model, train_crops, val_crops, object_ids, size, device)
        snapshot(epoch)
        mean_loss = float(np.mean(losses))
        log_rows.append({"epoch": epoch, "loss": round(mean_loss, 4), "val_recall_at_1": round(r1, 4)})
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
                    "image_size": size,
                    "object_ids": object_ids,
                    "epoch": epoch,
                    "threshold": 0.5,
                },
                run_dir / "best.pt",
            )
        print(
            f"epoch {epoch:2d} | loss {mean_loss:.4f} | {time.time() - t0:4.0f}s | "
            f"val Recall@1 {r1:.3f}{flag}"
        )

    with open(run_dir / "log.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["epoch", "loss", "val_recall_at_1"])
        w.writeheader()
        w.writerows(log_rows)
    np.savez_compressed(run_dir / "snapshots.npz", **snapshots)

    # Reload the best model, pick a "not sure" threshold, and build the memory galleries.
    best, ckpt = load_trained(run_dir, device)
    _, scores, true_idx = evaluate_split(best, train_crops, val_crops, object_ids, size, device)
    correct = scores.argmax(1) == true_idx
    best_scores = scores.max(1)
    # Answer only when the score is at least as high as 95% of correct validation answers would be.
    threshold = float(np.percentile(best_scores[correct], 5)) if correct.any() else 0.5
    ckpt["threshold"] = threshold
    torch.save(ckpt, run_dir / "best.pt")

    memory = list_crops(cfg, gallery_sessions(cfg))
    paths, labels = [c.path for c in memory], np.array([c.object_id for c in memory])
    np.savez_compressed(
        run_dir / "gallery_ours.npz", emb=embed_images(best, paths, size, device), labels=labels
    )
    if not backbone["pretrained"]:
        set_seed(tcfg["seed"])
    frozen = build_backbone(image_size=size, **backbone).to(device).eval()
    np.savez_compressed(
        run_dir / "gallery_frozen.npz", emb=embed_images(frozen, paths, size, device), labels=labels
    )

    print(f"\nBest epoch {best_epoch} (val Recall@1 {best_r1:.3f}). 'Not sure' threshold: {threshold:.3f}")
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
