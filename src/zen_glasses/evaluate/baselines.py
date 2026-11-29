"""Compare our trained model with two frozen-backbone baselines.

Scores use validation. See the saved-run command for guarded final evaluation.
Both CSV files go into the run folder.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from zen_glasses.common import (
    ROOT,
    embed_images,
    list_crops,
    load_config,
    object_scores,
    pick_device,
    set_seed,
)
from zen_glasses.evaluate.metrics import recall_at_k
from zen_glasses.evaluate.runs import check_crops, is_test_list, require_validation_inputs
from zen_glasses.models.backbones import build_backbone
from zen_glasses.models.embedding import load_trained


def summarize(method, scores, true_idx, lookalike_mask, threshold=None):
    pred = scores.argmax(1)
    row = {
        "method": method,
        "recall_at_1": recall_at_k(scores, true_idx, 1),
        "recall_at_5": recall_at_k(scores, true_idx, min(5, scores.shape[1])),
        "lookalike_recall_at_1": float(np.mean(pred[lookalike_mask] == true_idx[lookalike_mask]))
        if lookalike_mask.any()
        else float("nan"),
    }
    if threshold is not None:
        answered = scores.max(1) >= threshold
        row["answered_share"] = float(answered.mean())
        row["accuracy_when_answered"] = (
            float(np.mean(pred[answered] == true_idx[answered])) if answered.any() else float("nan")
        )
    return row


def evaluate_config(config):
    if is_test_list(str(config)):
        raise ValueError("The config path refers to a test split.")
    cfg = load_config(config)
    require_validation_inputs(cfg, "train", "val")
    split = "val"
    size, device = cfg["image_size"], pick_device()
    backbone = cfg["backbone"]
    backbone_label = "pretrained" if backbone["pretrained"] else "stand-in (random weights)"
    sessions = cfg["splits"]["train"]
    memory = list_crops(cfg, sessions)
    queries = list_crops(cfg, cfg["splits"][split])
    check_crops(memory, cfg)
    check_crops(queries, cfg)
    if not queries:
        raise SystemExit(f"No {split} crops found. Check splits.{split} in {config}.")

    model, ckpt = load_trained(cfg["run_dir"], device)
    object_ids = ckpt["object_ids"]
    queries = [c for c in queries if c.object_id in object_ids]
    true_idx = np.array([object_ids.index(c.object_id) for c in queries])
    group_size = Counter(cfg["objects_by_id"][o]["group"] for o in object_ids)
    lookalike = np.array([group_size[cfg["objects_by_id"][c.object_id]["group"]] > 1 for c in queries])
    mem_labels = [c.object_id for c in memory]
    print(f"Gallery crops: {len(memory)} | {split} crops: {len(queries)} | lookalike: {lookalike.sum()}")

    # Baseline A: no training.
    if not backbone["pretrained"]:
        set_seed(cfg["training"]["seed"])
    frozen = build_backbone(image_size=size, **backbone).to(device).eval()
    g_frozen = embed_images(frozen, [c.path for c in memory], size, device)
    q_frozen = embed_images(frozen, [c.path for c in queries], size, device)
    scores_a = object_scores(q_frozen, g_frozen, mem_labels, object_ids)

    # Baseline B: logistic regression on frozen features.
    clf = LogisticRegression(max_iter=2000, C=1.0)
    clf.fit(g_frozen, [object_ids.index(label) for label in mem_labels])
    scores_b = np.full((len(queries), len(object_ids)), 0.0, dtype=np.float32)
    scores_b[:, clf.classes_] = clf.predict_proba(q_frozen)

    # Ours.
    g_ours = embed_images(model, [c.path for c in memory], ckpt["image_size"], device)
    q_ours = embed_images(model, [c.path for c in queries], ckpt["image_size"], device)
    scores_c = object_scores(q_ours, g_ours, mem_labels, object_ids)

    rows = [
        summarize(f"A: {backbone_label}, no training", scores_a, true_idx, lookalike),
        summarize(f"B: {backbone_label} + logistic regression", scores_b, true_idx, lookalike),
        summarize("Ours: fine-tuned (triplet loss)", scores_c, true_idx, lookalike, ckpt.get("threshold")),
    ]
    out = Path(cfg["run_dir"])
    summary = pd.DataFrame(rows).assign(split=split, backbone=backbone_label)
    summary.to_csv(out / "summary.csv", index=False)

    per_query = []
    for name, s in [("A", scores_a), ("B", scores_b), ("Ours", scores_c)]:
        for c, t, row in zip(queries, true_idx, s, strict=False):
            per_query.append(
                {
                    "method": name,
                    "split": split,
                    "backbone": backbone_label,
                    "image": str(c.path.relative_to(ROOT)),
                    "session": c.session,
                    "true_object": c.object_id,
                    "group": cfg["objects_by_id"][c.object_id]["group"],
                    "predicted_object": object_ids[int(row.argmax())],
                    "score": float(row.max()),
                    "correct": bool(row.argmax() == t),
                }
            )
    pd.DataFrame(per_query).to_csv(out / "per_query.csv", index=False)

    pd.set_option("display.width", 200)
    print(f"\nResults on the {split} split:\n")
    print(summary.round(3).to_string(index=False))
    mistakes = pd.DataFrame(per_query).query("method == 'Ours' and not correct")
    if len(mistakes):
        print("\nMost common mistakes of our model (true -> predicted):")
        print(
            mistakes.groupby(["true_object", "predicted_object"])
            .size()
            .sort_values(ascending=False)
            .head(8)
            .to_string()
        )
    print(f"\nSaved {out / 'summary.csv'} and {out / 'per_query.csv'}")
