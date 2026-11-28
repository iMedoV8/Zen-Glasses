"""Shared helpers: config, data listing, image transforms, embedding and ranking."""

from __future__ import annotations

import os
import random
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import numpy as np
import torch
import yaml
from PIL import Image
from torchvision import transforms

from zen_glasses.models.backbones import BACKBONES

ROOT = Path(__file__).resolve().parents[2]
IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi"}
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


# ---------- config ----------


class ConfigError(ValueError):
    """A setting in the config is missing or unsupported."""


def _check_keys(settings, *required, section="", optional=()):
    prefix = f"{section}." if section else ""
    allowed = required + optional
    if not isinstance(settings, dict):
        raise ConfigError(f"{section or 'config'}: expected a mapping with keys {', '.join(required)}")
    for key in settings:
        if key not in allowed:
            raise ConfigError(f"{prefix}{key}: unknown key. Allowed keys: {', '.join(allowed)}")
    for key in required:
        if key not in settings:
            raise ConfigError(f"{prefix}{key}: required key")


def _check_int(value, key, minimum):
    if type(value) is not int or value < minimum:
        raise ConfigError(f"{key}: expected an integer >= {minimum}")


def _check_number(value, key, *, allow_zero=False):
    if (
        type(value) not in (int, float)
        or (type(value) is float and not isfinite(value))
        or value < 0
        or (value == 0 and not allow_zero)
    ):
        bound = ">= 0" if allow_zero else "> 0"
        raise ConfigError(f"{key}: expected a finite number {bound}")


def check_config(cfg: dict) -> None:
    """Check the YAML settings before deriving paths and lookups from them."""
    _check_keys(
        cfg,
        "data_dir",
        "run_name",
        "splits",
        "image_size",
        "objects",
        "backbone",
        "model",
        "training",
        optional=("frames_per_second", "rung"),
    )
    _check_keys(cfg["splits"], "train", "val", "test", section="splits")
    rung = cfg.get("rung")
    if rung is not None and (type(rung) is not int or not 0 <= rung <= 8):
        raise ConfigError("rung: expected null or an integer from 0 to 8")

    backbone = cfg["backbone"]
    _check_keys(backbone, "name", "pretrained", section="backbone")
    names = tuple(dict.fromkeys((*BACKBONES, *BACKBONES.values())))
    if backbone["name"] not in names:
        raise ConfigError(f"backbone.name: expected one of {', '.join(names)}")
    if type(backbone["pretrained"]) is not bool:
        raise ConfigError("backbone.pretrained: expected true or false")
    if backbone["name"] in ("stand_in", BACKBONES["stand_in"]) and backbone["pretrained"]:
        raise ConfigError("backbone.pretrained: stand_in requires false")

    model = cfg["model"]
    _check_keys(model, "unfreeze_blocks", "embed_dim", section="model")
    blocks = model["unfreeze_blocks"]
    if blocks != "all":
        if backbone["name"] == "resnet18" and (type(blocks) is not int or blocks != 0):
            raise ConfigError('model.unfreeze_blocks: resnet18 accepts 0 or "all"')
        if type(blocks) is not int or blocks < 0:
            raise ConfigError('model.unfreeze_blocks: expected an integer >= 0 or "all"')
    _check_int(model["embed_dim"], "model.embed_dim", 1)

    training = cfg["training"]
    _check_keys(
        training,
        "loss",
        "margin",
        "miner",
        "batch",
        "batches_per_epoch",
        "epochs",
        "lr",
        "weight_decay",
        "seed",
        section="training",
    )
    if training["loss"] in ("contrastive", "multi_similarity", "arcface", "supcon"):
        raise ConfigError(f"training.loss: {training['loss']} is not built yet (task 107). Use triplet.")
    if training["loss"] != "triplet":
        raise ConfigError("training.loss: expected triplet")
    if training["miner"] == "random":
        raise ConfigError("training.miner: random is not built yet (task 103). Use batch_hard.")
    if training["miner"] != "batch_hard":
        raise ConfigError("training.miner: expected batch_hard")

    batch, lr = training["batch"], training["lr"]
    _check_keys(batch, "p", "k", section="training.batch")
    _check_keys(lr, "head", "backbone", section="training.lr")
    _check_int(batch["p"], "training.batch.p", 2)
    _check_int(batch["k"], "training.batch.k", 1)
    _check_int(training["batches_per_epoch"], "training.batches_per_epoch", 1)
    _check_int(training["epochs"], "training.epochs", 1)
    if type(training["seed"]) is not int:
        raise ConfigError("training.seed: expected an integer")
    _check_number(training["margin"], "training.margin")
    _check_number(lr["head"], "training.lr.head")
    _check_number(lr["backbone"], "training.lr.backbone")
    _check_number(training["weight_decay"], "training.weight_decay", allow_zero=True)


def load_config(path: str | Path = "configs/prototype.yaml") -> dict:
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    cfg = yaml.safe_load(path.read_text())
    check_config(cfg)
    cfg["data_dir"] = str((ROOT / cfg["data_dir"]).resolve())
    cfg["run_dir"] = str(ROOT / "runs" / cfg["run_name"])
    cfg["objects_by_id"] = {o["id"]: o for o in cfg["objects"]}
    return cfg


def pick_device() -> torch.device:
    device = os.environ.get("ZEN_DEVICE")
    if device is not None:
        if device not in {"cpu", "mps", "cuda"}:
            raise ValueError("ZEN_DEVICE must be cpu, mps or cuda.")
        return torch.device(device)
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


# ---------- data ----------


@dataclass
class Crop:
    path: Path
    object_id: str
    session: str


def list_crops(cfg: dict, sessions: list[str]) -> list[Crop]:
    """All saved crops for the given sessions: data/crops/<session>/<object_id>/*.jpg"""
    crops_dir = Path(cfg["data_dir"]) / "crops"
    known = cfg["objects_by_id"]
    out = []
    for session in sessions:
        for obj_dir in sorted((crops_dir / session).glob("*")):
            if obj_dir.name not in known:
                continue
            for p in sorted(obj_dir.iterdir()):
                if p.suffix.lower() in IMAGE_EXTS:
                    out.append(Crop(p, obj_dir.name, session))
    return out


def gallery_sessions(cfg: dict) -> list[str]:
    """Sessions the system is allowed to 'remember' (everything except test)."""
    return cfg["splits"]["train"] + cfg["splits"]["val"]


# ---------- transforms ----------


def train_transform(size: int):
    return transforms.Compose(
        [
            transforms.RandomResizedCrop(size, scale=(0.6, 1.0), ratio=(0.8, 1.25)),
            transforms.RandomHorizontalFlip(),
            transforms.RandomApply([transforms.ColorJitter(0.4, 0.4, 0.3, 0.03)], p=0.8),
            transforms.RandomGrayscale(p=0.05),
            transforms.ToTensor(),
            transforms.Normalize(MEAN, STD),
        ]
    )


def eval_transform(size: int):
    return transforms.Compose(
        [
            transforms.Resize((size, size)),
            transforms.ToTensor(),
            transforms.Normalize(MEAN, STD),
        ]
    )


def load_image(path: Path) -> Image.Image:
    return Image.open(path).convert("RGB")


# ---------- embedding + ranking ----------


@torch.no_grad()
def embed_images(fn, images: list, size: int, device, batch_size: int = 64) -> np.ndarray:
    """Run `fn` (images tensor -> embeddings) over PIL images or paths. Returns L2-normalized numpy."""
    tf = eval_transform(size)
    chunks = []
    for i in range(0, len(images), batch_size):
        batch = [load_image(x) if isinstance(x, (str, Path)) else x for x in images[i : i + batch_size]]
        x = torch.stack([tf(im) for im in batch]).to(device)
        e = torch.nn.functional.normalize(fn(x), dim=1)
        chunks.append(e.cpu().numpy())
    if not chunks:
        return np.zeros((0, 1), dtype=np.float32)
    return np.concatenate(chunks).astype(np.float32)


def object_scores(
    query: np.ndarray, gallery: np.ndarray, gallery_labels: list[str], object_ids: list[str]
) -> np.ndarray:
    """Score of each object for each query = best cosine similarity to any of that object's gallery images.
    Returns array [num_queries, num_objects]."""
    sims = query @ gallery.T
    labels = np.array(gallery_labels)
    scores = np.full((len(query), len(object_ids)), -1.0, dtype=np.float32)
    for j, oid in enumerate(object_ids):
        mask = labels == oid
        if mask.any():
            scores[:, j] = sims[:, mask].max(axis=1)
    return scores
