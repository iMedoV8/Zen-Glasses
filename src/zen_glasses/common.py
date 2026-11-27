"""Shared helpers: config, data listing, image transforms, embedding and ranking."""

from __future__ import annotations

import os
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
import yaml
from PIL import Image
from torchvision import transforms

ROOT = Path(__file__).resolve().parents[2]
IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi"}
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


# ---------- config ----------


def load_config(path: str | Path = "configs/prototype.yaml") -> dict:
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    cfg = yaml.safe_load(path.read_text())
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
