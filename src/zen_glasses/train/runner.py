"""Step 2: fine-tune the model so photos of the same physical object end up close together.

Usage:
    uv run python -m zen_glasses.train

Saves to runs/<run_name>/:
    best.pt            trained weights (best validation score)
    log.csv            loss and validation accuracy per epoch
    snapshots.npz      embeddings of validation images after every epoch (for the animation)
    gallery_ours.npz   remembered embeddings of all train+val crops, from the trained model
    gallery_frozen.npz same, from the frozen backbone (baseline A, used by the app)
"""

from __future__ import annotations

import argparse
import csv
import json
import platform
import random
import shutil
import subprocess
import time
from contextlib import suppress
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import numpy as np
import torch

from zen_glasses.common import (
    ROOT,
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
from zen_glasses.models.embedding import EmbeddingModel, load_backbone, load_trained
from zen_glasses.models.losses import batch_hard_triplet_loss

MAX_SNAPSHOT_IMAGES = 400


def evaluate_split(embed_fn, train_crops, val_crops, object_ids, size, device):
    g = embed_images(embed_fn, [c.path for c in train_crops], size, device)
    q = embed_images(embed_fn, [c.path for c in val_crops], size, device)
    scores = object_scores(q, g, [c.object_id for c in train_crops], object_ids)
    true_idx = np.array([object_ids.index(c.object_id) for c in val_crops])
    return recall_at_k(scores, true_idx, 1), scores, true_idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/prototype.yaml")
    args = ap.parse_args()

    started_at = datetime.now(UTC)
    cfg = load_config(args.config)
    tcfg, size = cfg["training"], cfg["image_size"]
    backbone = cfg["backbone"]
    set_seed(tcfg["seed"])
    rng = random.Random(tcfg["seed"])  # noqa: S311 - Reproducible crop sampling.
    device = pick_device()
    run_dir = Path(cfg["run_dir"])
    run_dir.mkdir(parents=True, exist_ok=True)
    commit = "unknown"
    if git := shutil.which("git"):
        with suppress(OSError, subprocess.CalledProcessError):
            commit = subprocess.run(  # noqa: S603 - Resolved Git executable and fixed arguments.
                [git, "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
            ).stdout.strip()
    metadata = {
        "config": cfg,
        "seed": tcfg["seed"],
        "git_commit": commit,
        "python_version": platform.python_version(),
        "torch_version": str(torch.__version__),
        "timm_version": version("timm"),
        "numpy_version": np.__version__,
        "device": str(device),
        "started_at": started_at.isoformat(),
    }
    (run_dir / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n")

    train_crops = list_crops(cfg, cfg["splits"]["train"])
    val_crops = list_crops(cfg, cfg["splits"]["val"])
    if not train_crops or not val_crops:
        raise SystemExit(
            f"No crops found. Run zen_glasses.data.crop first and check the splits in {args.config}."
        )
    object_ids = sorted({c.object_id for c in train_crops})
    print(
        f"Device: {device} | train crops: {len(train_crops)} | val crops: {len(val_crops)} "
        f"| objects: {len(object_ids)}"
    )

    model = EmbeddingModel(
        image_size=size, embed_dim=tcfg["embed_dim"], unfreeze_blocks=tcfg["unfreeze_blocks"], **backbone
    ).to(device)
    optimizer = torch.optim.AdamW(
        [
            {"params": model.head.parameters(), "lr": tcfg["learning_rate"]},
            {
                "params": [p for p in model.backbone.parameters() if p.requires_grad],
                "lr": tcfg["backbone_learning_rate"],
            },
        ],
        weight_decay=1e-4,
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
            train_crops, tcfg["objects_per_batch"], tcfg["images_per_object"], tcfg["batches_per_epoch"], rng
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
                    "embed_dim": tcfg["embed_dim"],
                    "unfreeze_blocks": tcfg["unfreeze_blocks"],
                    "image_size": size,
                    "object_ids": object_ids,
                    "epoch": epoch,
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
    best, ckpt = load_trained(str(run_dir), device, **backbone)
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
    frozen = load_backbone(image_size=size, **backbone).to(device).eval()
    np.savez_compressed(
        run_dir / "gallery_frozen.npz", emb=embed_images(frozen, paths, size, device), labels=labels
    )

    print(f"\nBest epoch {best_epoch} (val Recall@1 {best_r1:.3f}). 'Not sure' threshold: {threshold:.3f}")
    print(f"Saved model and galleries to {run_dir}")
