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


def read_cached_fingerprints(cache_file, cache_settings):
    if cache_file.is_file():
        try:
            with np.load(cache_file, allow_pickle=False) as cached:
                if cached["settings"].item() == cache_settings:
                    return cached["emb"], cached["labels"]
        except (BadZipFile, OSError, ValueError, KeyError):
            pass  # Rebuild an incomplete cache from the original pictures.
    return None


def fingerprint_cache(cfg, run_dir, name, fingerprint, versions):
    backbone = cfg["backbone"]
    path = run_dir / "cache" / f"{name}-{backbone['name']}-{fingerprint[:12]}.npz"
    settings = json.dumps(
        [cfg["data_dir"], backbone["pretrained"], cfg["image_size"], versions, fingerprint],
        sort_keys=True,
    )
    return path, settings


def _fingerprints(model, cfg, device, paths, crops, cache_file, cache_settings):
    stored = read_cached_fingerprints(cache_file, cache_settings)
    if stored is not None:
        return stored
    labels = np.array([crop.object_id for crop in crops])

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
    if need_train and "gallery" in cfg["splits"]:
        used = ("train", "gallery", "val")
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
    model = frozen_backbone(cfg, device)
    cache = run_dir / "cache"
    cache.mkdir(exist_ok=True)
    fingerprints = {}
    for name in used:
        fingerprint = metadata["splits"][name]["sha256"]
        cache_file, settings = fingerprint_cache(cfg, run_dir, name, fingerprint, metadata["versions"])
        fingerprints[name] = _fingerprints(model, cfg, device, paths[name], crops[name], cache_file, settings)
    return fingerprints, crops, device


def frozen_backbone(cfg, device):
    torch.manual_seed(FROZEN_BACKBONE_SEED)
    return build_backbone(image_size=cfg["image_size"], **cfg["backbone"]).to(device).eval()


def validation_protocol(cfg):
    """Use gallery scoring by default for session splits."""
    return cfg.get("eval_protocol", "leave_one_out" if isinstance(cfg["splits"]["val"], str) else "gallery")


def gallery_name(crops_by_split) -> str:
    """The split that holds the gallery: splits.gallery when given (rung 8), else train."""
    return "gallery" if "gallery" in crops_by_split else "train"


def _gallery_scores(ranking, labels, object_ids, *, calibrate):
    index = {label: i for i, label in enumerate(object_ids)}
    true_idx = np.array([index.get(label, -1) for label in labels])
    scores = {
        **{f"recall_at_{k}": recall_at_k(ranking, true_idx, k) for k in KS},
        "queries": len(labels),
        "dropped": 0,
    }
    if calibrate:
        scores["threshold"] = p5_correct_val(ranking.max(1), ranking.argmax(1) == true_idx)
    return scores


def score_validation(embed_fn, cfg, crops_by_split, *, calibrate=False, probe_classes=None) -> dict:
    """Score validation with fingerprints from embed_fn(split_name), or probe logits."""
    val = embed_fn("val")
    labels = [crop.object_id for crop in crops_by_split["val"]]
    if validation_protocol(cfg) == "leave_one_out":
        return recall_at_k_leave_one_out(val, labels, KS, calibrate=calibrate)
    if probe_classes is not None:
        return _gallery_scores(val, labels, probe_classes, calibrate=calibrate)

    name = gallery_name(crops_by_split)
    train_labels = [crop.object_id for crop in crops_by_split[name]]
    object_ids = sorted(set(train_labels))
    ranking = common.object_scores(val, embed_fn(name), train_labels, object_ids)
    return _gallery_scores(ranking, labels, object_ids, calibrate=calibrate)


def validation_guesses(embed_fn, cfg, crops_by_split) -> tuple[np.ndarray, np.ndarray]:
    """Each validation picture's best score and whether that best guess is right.

    Leave-one-out: the most similar other picture (pictures whose product has no other
    picture are left out, as in the Recall@K score). Gallery: the best item score.
    """
    val = embed_fn("val")
    labels = np.asarray([crop.object_id for crop in crops_by_split["val"]])
    if validation_protocol(cfg) == "leave_one_out":
        _, groups, counts = np.unique(labels, return_inverse=True, return_counts=True)
        queries = np.flatnonzero(counts[groups] > 1)
        best, correct = [], []
        for start in range(0, len(queries), 256):
            rows = queries[start : start + 256]
            similarities = val[rows] @ val.T
            similarities[np.arange(len(rows)), rows] = -np.inf
            nearest = similarities.argmax(axis=1)
            best.extend(similarities[np.arange(len(rows)), nearest])
            correct.extend(labels[nearest] == labels[rows])
        return np.asarray(best, dtype=float), np.asarray(correct, dtype=bool)

    name = gallery_name(crops_by_split)
    train_labels = [crop.object_id for crop in crops_by_split[name]]
    object_ids = sorted(set(train_labels))
    ranking = common.object_scores(val, embed_fn(name), train_labels, object_ids)
    index = {label: i for i, label in enumerate(object_ids)}
    true_idx = np.array([index.get(label, -1) for label in labels])
    return ranking.max(axis=1).astype(float), ranking.argmax(axis=1) == true_idx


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
    protocol = validation_protocol(cfg)
    fingerprints, crops, _ = _run_fingerprints(cfg, run_dir, need_train=protocol == "gallery")
    scores = score_validation(lambda name: fingerprints[name][0], cfg, crops, calibrate=True)
    return _save_scores(run_dir, cfg, protocol, scores)


def fit_probe(train, labels, settings, device):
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
    protocol = validation_protocol(cfg)
    fingerprints, crops, device = _run_fingerprints(cfg, run_dir, need_train=True)
    train, train_labels = fingerprints["train"]
    probe, object_ids = fit_probe(train, train_labels, cfg["probe"], device)
    val, _ = fingerprints["val"]
    with torch.inference_mode():
        logits = probe(torch.from_numpy(val).to(device))
    if protocol == "leave_one_out":
        emb = nn.functional.normalize(logits, dim=1).cpu().numpy()
        scores = score_validation(lambda _: emb, cfg, crops)
        scores["caveat"] = "probe knows training products only; fingerprints are probe scores"
    else:
        scores = score_validation(lambda _: logits.cpu().numpy(), cfg, crops, probe_classes=object_ids)
    return _save_scores(run_dir, cfg, protocol, scores)
