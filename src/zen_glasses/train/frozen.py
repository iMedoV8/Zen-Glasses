"""Score a frozen backbone or train a linear probe on its fingerprints."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile

import numpy as np
import torch
from torch import nn

from zen_glasses import common
from zen_glasses.evaluate.metrics import p5_correct_val, recall_at_k, recall_at_k_leave_one_out
from zen_glasses.models.backbones import build_backbone
from zen_glasses.train.records import FROZEN_BACKBONE_SEED, write_run_metadata

KS = (1, 5)


def _fingerprints(model, cfg, device, paths, crops, cache_file, cache_settings):
    labels = np.array([crop.object_id for crop in crops])
    if cache_file.is_file():
        try:
            with np.load(cache_file, allow_pickle=False) as cached:
                if cached["settings"].item() == cache_settings:
                    return cached["emb"], cached["labels"]
        except (BadZipFile, OSError, ValueError, KeyError):
            pass  # Rebuild an incomplete cache from the original pictures.

    emb = common.embed_images(model, paths, cfg["image_size"], device)
    with NamedTemporaryFile(dir=cache_file.parent, suffix=".npz", delete=False) as temporary:
        temp_path = Path(temporary.name)
        try:
            np.savez(
                temporary, emb=emb, labels=labels, paths=[str(p) for p in paths], settings=cache_settings
            )
            temporary.close()
            temp_path.replace(cache_file)
        finally:
            temp_path.unlink(missing_ok=True)
    return emb, labels


def _run_fingerprints(cfg, run_dir, *, need_train):
    used = ("train", "val") if need_train else ("val",)
    crops = {name: common.list_split(cfg, name) for name in used}
    for name in used:
        if not crops[name]:
            raise ValueError(f"No {name} crops found. Check splits.{name}.")

    paths = {name: [crop.path for crop in entries] for name, entries in crops.items()}
    for name, source in cfg["splits"].items():
        if name not in paths and isinstance(source, list):
            paths[name] = [crop.path for crop in common.list_split(cfg, name)]

    device = common.pick_device()
    metadata = write_run_metadata(run_dir, cfg, device, paths)
    backbone = cfg["backbone"]
    torch.manual_seed(FROZEN_BACKBONE_SEED)
    model = build_backbone(image_size=cfg["image_size"], **backbone).to(device).eval()
    cache = run_dir / "cache"
    cache.mkdir(exist_ok=True)
    fingerprints = {}
    for name in used:
        fingerprint = metadata["splits"][name]["sha256"]
        cache_file = cache / f"{name}-{backbone['name']}-{fingerprint[:12]}.npz"
        settings = json.dumps(
            [cfg["data_dir"], backbone["pretrained"], cfg["image_size"], metadata["versions"], fingerprint],
            sort_keys=True,
        )
        fingerprints[name] = _fingerprints(model, cfg, device, paths[name], crops[name], cache_file, settings)
    return fingerprints, device


def _protocol(cfg):
    return cfg.get("eval_protocol", "leave_one_out" if isinstance(cfg["splits"]["val"], str) else "gallery")


def _gallery_scores(scores, labels, object_ids):
    index = {label: i for i, label in enumerate(object_ids)}
    true_idx = np.array([index.get(label, -1) for label in labels])
    return {
        **{f"recall_at_{k}": recall_at_k(scores, true_idx, k) for k in KS},
        "queries": len(labels),
        "dropped": 0,
    }, true_idx


def _save_scores(run_dir, cfg, protocol, scores):
    source = "pretrained" if cfg["backbone"]["pretrained"] else "stand-in (random weights)"
    scores.update(protocol=protocol, backbone=source)
    (run_dir / "scores.json").write_text(json.dumps(scores, indent=2) + "\n")
    print(f"Validation | {cfg['method']} | {source} | {protocol}")
    print("Recall@1  Recall@5  Queries  Dropped")
    print(
        f"{scores['recall_at_1']:8.3f}  {scores['recall_at_5']:8.3f}  "
        f"{scores['queries']:7d}  {scores['dropped']:7d}"
    )
    if "caveat" in scores:
        print(scores["caveat"])
    return run_dir


def run_frozen_knn(cfg, run_dir):
    """Compare frozen fingerprints using the selected validation protocol."""
    protocol = _protocol(cfg)
    fingerprints, _ = _run_fingerprints(cfg, run_dir, need_train=protocol == "gallery")
    val, labels = fingerprints["val"]
    if protocol == "leave_one_out":
        scores = recall_at_k_leave_one_out(val, labels, KS, calibrate=True)
    else:
        train, train_labels = fingerprints["train"]
        object_ids = sorted(set(train_labels))
        ranking = common.object_scores(val, train, train_labels, object_ids)
        scores, true_idx = _gallery_scores(ranking, labels, object_ids)
        scores["threshold"] = p5_correct_val(ranking.max(1), ranking.argmax(1) == true_idx)
    return _save_scores(run_dir, cfg, protocol, scores)


def _fit_probe(train, labels, settings, device):
    torch.manual_seed(settings["seed"])
    object_ids, indexes = np.unique(labels, return_inverse=True)
    features = torch.from_numpy(train).to(device)
    targets = torch.from_numpy(indexes).to(device)
    probe = nn.Linear(features.shape[1], len(object_ids)).to(device)
    optimizer = torch.optim.AdamW(
        probe.parameters(), lr=settings["lr"], weight_decay=settings["weight_decay"]
    )
    for _ in range(settings["epochs"]):
        indices = torch.randperm(len(features), device=device)
        for batch in indices.split(settings["batch_size"]):
            loss = nn.functional.cross_entropy(probe(features[batch]), targets[batch])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
    return probe, object_ids


def run_linear_probe(cfg, run_dir):
    """Rank known items or compare normalized probe scores for unseen items."""
    protocol = _protocol(cfg)
    fingerprints, device = _run_fingerprints(cfg, run_dir, need_train=True)
    train, train_labels = fingerprints["train"]
    probe, object_ids = _fit_probe(train, train_labels, cfg["probe"], device)
    val, labels = fingerprints["val"]
    with torch.inference_mode():
        logits = probe(torch.from_numpy(val).to(device))
        if protocol == "leave_one_out":
            emb = nn.functional.normalize(logits, dim=1).cpu().numpy()
            scores = recall_at_k_leave_one_out(emb, labels, KS)
            scores["caveat"] = "probe knows training products only; fingerprints are probe scores"
        else:
            scores, _ = _gallery_scores(logits.cpu().numpy(), labels, object_ids)
    return _save_scores(run_dir, cfg, protocol, scores)
