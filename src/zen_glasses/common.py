"""Shared helpers: config, data listing, image transforms, embedding and ranking."""

from __future__ import annotations

import os
import random
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import numpy as np
import torch
import yaml
from PIL import Image
from torchvision import transforms

from zen_glasses.models.backbones import BACKBONES, PATCH_SIZES, short_name

ROOT = Path(__file__).resolve().parents[2]
# Open and edit pictures. Work given to these threads must not use random numbers.
PICTURE_THREADS = ThreadPoolExecutor(min(8, max(2, os.cpu_count() or 2)), "pictures")
IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".avi"}
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)


# ---------- config ----------


class ConfigError(ValueError):
    """A setting in the config is missing or unsupported."""


_LOSS_PARAMS = {
    "contrastive": ("pos_margin", "neg_margin"),
    "triplet": ("margin",),
    "multi_similarity": ("alpha", "beta", "base", "epsilon"),
    "arcface": ("margin", "scale"),
    "supcon": ("temperature",),
}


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
        "backbone",
        optional=(
            "objects",
            "model",
            "training",
            "frames_per_second",
            "rung",
            "method",
            "probe",
            "eval_protocol",
            "label_rule",
            "search",
            "extra_val",
            "selection",
            "init_from",
        ),
    )
    method = cfg.get("method", "fine_tune")
    if method not in ("fine_tune", "frozen_knn", "linear_probe"):
        raise ConfigError("method: expected fine_tune, frozen_knn or linear_probe")
    if "eval_protocol" in cfg and cfg["eval_protocol"] not in ("gallery", "leave_one_out"):
        raise ConfigError("eval_protocol: expected gallery or leave_one_out")

    splits = cfg["splits"]
    if method == "fine_tune":
        _check_keys(splits, "train", "val", "test", section="splits", optional=("gallery",))
    else:
        _check_keys(splits, "train", "val", section="splits", optional=("test", "gallery"))
    for name, split in splits.items():
        if isinstance(split, str) and split.strip():
            continue
        if not isinstance(split, list) or any(not isinstance(s, str) or not s for s in split):
            raise ConfigError(f"splits.{name}: expected a file path or a list of sessions")
    for name in ("train", "gallery", "val"):
        if name in splits and "test" in splits and _is_test_split(splits[name], splits["test"]):
            raise ConfigError(f"train-tune-on-validation: splits.{name} may not be a test split")
    if "label_rule" in cfg or any(isinstance(split, str) for split in splits.values()):
        if cfg.get("label_rule") not in LABEL_RULES:
            raise ConfigError(f"label_rule: expected {' or '.join(LABEL_RULES)} for split files")
    _refuse_test_only_lists(splits, "splits")
    # Session data may leave out the item list: then every item folder is an item (rung 8).
    if "objects" in cfg and not isinstance(cfg["objects"], list):
        raise ConfigError("objects: expected a list of items")
    if "init_from" in cfg and (not isinstance(cfg["init_from"], str) or not cfg["init_from"].strip()):
        raise ConfigError("init_from: expected a path to a run folder or a best.pt file")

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
    short = short_name(backbone["name"])
    patch = PATCH_SIZES.get(short)
    if patch and (type(cfg["image_size"]) is not int or cfg["image_size"] % patch):
        raise ConfigError(f"image_size: must be a multiple of {patch} for {short}")

    if method == "fine_tune":
        _check_fine_tune(cfg)
    elif method == "linear_probe":
        _check_probe(cfg)
    if "search" in cfg:
        _check_search(cfg["search"], splits.get("test"))
    if "extra_val" in cfg:
        _check_extra_val(cfg["extra_val"], splits.get("test"))
    if cfg.get("selection", "val") not in ("val", "mean"):
        raise ConfigError("selection: expected val or mean")
    if cfg.get("selection") == "mean" and "extra_val" not in cfg:
        raise ConfigError("selection: mean needs an extra_val set")


# Split-file label rules: SOP product IDs, or CORe50 object folders (Decision 24).
LABEL_RULES = ("sop_product", "core50_object")
# PODS is a final test only (Decision 24): no training, search, choice or validation may read it.
TEST_ONLY_LIST_DIRS = ("splits/pods_v1",)


def _refuse_test_only_lists(splits, section) -> None:
    for name, split in splits.items():
        if isinstance(split, str) and any(
            Path(split).as_posix().startswith(prefix) or f"/{prefix}/" in Path(split).as_posix()
            for prefix in TEST_ONLY_LIST_DIRS
        ):
            raise ConfigError(f"{section}.{name}: PODS lists are a final test only and cannot be used here")


def _is_test_split(split, test) -> bool:
    """A split file named test.txt, or sessions that overlap the test sessions."""
    if isinstance(split, str):
        return Path(split).name == "test.txt" or split == test
    return isinstance(test, list) and bool(set(split) & set(test))


def _check_extra_val(extra, main_test) -> None:
    """A second validation set (rung 7: our session s3). It may never be a test split."""
    section = "extra_val"
    _check_keys(
        extra, "name", "data_dir", "splits", section=section, optional=("eval_protocol", "label_rule")
    )
    if not isinstance(extra["name"], str) or not extra["name"]:
        raise ConfigError(f"{section}.name: expected a short name")
    splits = extra["splits"]
    _check_keys(splits, "val", section=f"{section}.splits", optional=("train", "test"))
    for name, split in splits.items():
        ok = (isinstance(split, str) and split.strip()) or (
            isinstance(split, list) and split and all(isinstance(s, str) and s for s in split)
        )
        if not ok:
            raise ConfigError(f"{section}.splits.{name}: expected a file path or a list of sessions")
    for name in ("train", "val"):
        if name in splits and (
            _is_test_split(splits[name], splits.get("test")) or _is_test_split(splits[name], main_test)
        ):
            raise ConfigError(f"train-tune-on-validation: extra_val.splits.{name} may not be a test split")
    _refuse_test_only_lists(splits, f"{section}.splits")
    if extra.get("eval_protocol", "gallery") not in ("gallery", "leave_one_out"):
        raise ConfigError(f"{section}.eval_protocol: expected gallery or leave_one_out")
    if (
        any(isinstance(split, str) for split in splits.values())
        and extra.get("label_rule") not in LABEL_RULES
    ):
        raise ConfigError(f"{section}.label_rule: expected {' or '.join(LABEL_RULES)} for split files")


def _check_search(search, test_split=None) -> None:
    _check_keys(
        search,
        "trials",
        "epochs",
        "seed",
        "split",
        "space",
        section="search",
        optional=("subset", "loso_sessions"),
    )
    if "loso_sessions" in search:
        sessions = search["loso_sessions"]
        if (
            not isinstance(sessions, list)
            or len(sessions) < 2
            or not all(isinstance(s, str) and s for s in sessions)
        ):
            raise ConfigError("search.loso_sessions: expected a list of at least two session names")
        if isinstance(test_split, list) and set(sessions) & set(test_split):
            raise ConfigError("train-tune-on-validation: search.loso_sessions may not include a test session")
    trials = search["trials"]
    if type(trials) is not int or not 1 <= trials <= 20:
        raise ConfigError("search.trials: expected an integer from 1 to 20")
    _check_int(search["epochs"], "search.epochs", 1)
    seed = search["seed"]
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ConfigError("search.seed: expected an integer from 0 to 4294967295")
    subset = search.get("subset", 0.3)
    _check_number(subset, "search.subset")
    if subset > 1:
        raise ConfigError("search.subset: expected a fraction no greater than 1")
    if search["split"] != "val":
        raise ConfigError("train-tune-on-validation: search.split must be val")

    space = search["space"]
    if not isinstance(space, dict) or not space:
        raise ConfigError("search.space: expected a non-empty map of dotted settings")
    for name, entry in space.items():
        if not isinstance(name, str) or not all(name.split(".")):
            raise ConfigError("search.space: expected dotted setting keys")
        if "augment" in name:
            raise ConfigError(
                f"search.space.{name}: augmentation settings are fixed before a run, not searched"
            )
        _check_search_entry(entry, f"search.space.{name}")


def _check_search_entry(entry, section) -> None:
    kind = entry.get("type") if isinstance(entry, dict) else None
    if kind == "choice":
        _check_keys(entry, "type", "values", section=section)
        if not isinstance(entry["values"], list) or not entry["values"]:
            raise ConfigError(f"{section}.values: expected a non-empty list")
        return
    if kind not in ("log_float", "float", "int"):
        raise ConfigError(f"{section}.type: expected log_float, float, int or choice")

    _check_keys(entry, "type", "low", "high", section=section)
    low, high = entry["low"], entry["high"]
    for key, value in (("low", low), ("high", high)):
        if kind == "int" and type(value) is not int:
            raise ConfigError(f"{section}.{key}: expected an integer")
        if type(value) not in (int, float) or (type(value) is float and not isfinite(value)):
            raise ConfigError(f"{section}.{key}: expected a finite number")
    if low >= high:
        raise ConfigError(f"{section}: low must be less than high")
    if kind == "log_float" and low <= 0:
        raise ConfigError(f"{section}.low: log_float requires a positive bound")


def _check_probe(cfg: dict) -> None:
    if "probe" not in cfg:
        raise ConfigError("probe: required for linear_probe")
    probe = cfg["probe"]
    _check_keys(probe, "epochs", "lr", "weight_decay", "batch_size", "seed", section="probe")
    _check_int(probe["epochs"], "probe.epochs", 1)
    _check_int(probe["batch_size"], "probe.batch_size", 1)
    _check_number(probe["lr"], "probe.lr")
    _check_number(probe["weight_decay"], "probe.weight_decay", allow_zero=True)
    if type(probe["seed"]) is not int:
        raise ConfigError("probe.seed: expected an integer")


def _check_fine_tune(cfg: dict) -> None:
    for key in ("model", "training"):
        if key not in cfg:
            raise ConfigError(f"{key}: required for fine_tune")
    model = cfg["model"]
    _check_keys(model, "unfreeze_blocks", "embed_dim", section="model", optional=("lora",))
    blocks = model["unfreeze_blocks"]
    if "lora" in model:
        _check_lora(model["lora"], blocks, cfg["backbone"]["name"])
    if blocks != "all":
        if cfg["backbone"]["name"] == "resnet18" and (type(blocks) is not int or blocks != 0):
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
        optional=(
            "augment",
            "augment_params",
            "patience",
            "schedule",
            "mixed_precision",
            "loss_params",
            "llrd",
        ),
    )
    decay = training.get("llrd")
    if decay is not None and (type(decay) not in (int, float) or not 0.5 <= decay <= 1.0):
        raise ConfigError("training.llrd: expected null or a number from 0.5 to 1.0")
    loss = training["loss"]
    if not isinstance(loss, str) or loss not in _LOSS_PARAMS:
        raise ConfigError(f"training.loss: expected one of {', '.join(_LOSS_PARAMS)}")
    _check_keys(training.get("loss_params", {}), section="training.loss_params", optional=_LOSS_PARAMS[loss])
    if loss == "triplet":
        if training["miner"] not in ("random", "batch_hard"):
            raise ConfigError("training.miner: expected random or batch_hard")
    elif training["miner"] != "none":
        raise ConfigError("training.miner: expected none for losses other than triplet")
    _check_augment(training.get("augment", "standard"))
    if "augment_params" in training:
        if training.get("augment") != "head_camera":
            raise ConfigError("training.augment_params: only used with augment: head_camera")
        _check_augment_params(training["augment_params"])
    if "schedule" in training:
        _check_schedule(training["schedule"])
    if training.get("mixed_precision", "none") not in ("none", "bf16"):
        raise ConfigError("training.mixed_precision: expected none or bf16")

    batch, lr = training["batch"], training["lr"]
    _check_keys(batch, "p", "k", section="training.batch")
    lr_keys = ("head", "backbone", "loss") if loss == "arcface" else ("head", "backbone")
    _check_keys(lr, *lr_keys, section="training.lr")
    _check_int(batch["p"], "training.batch.p", 2)
    _check_int(batch["k"], "training.batch.k", 1)
    for key in ("batches_per_epoch", "patience"):
        if training.get(key) is not None:
            _check_int(training[key], f"training.{key}", 1)
    _check_int(training["epochs"], "training.epochs", 1)
    if type(training["seed"]) is not int:
        raise ConfigError("training.seed: expected an integer")
    _check_number(training["margin"], "training.margin")
    for key in lr_keys:
        _check_number(lr[key], f"training.lr.{key}")
    _check_number(training["weight_decay"], "training.weight_decay", allow_zero=True)


def _check_lora(lora, unfreeze_blocks, backbone_name) -> None:
    """LoRA keeps the backbone frozen and needs transformer blocks."""
    _check_keys(lora, "rank", "alpha", section="model.lora")
    _check_int(lora["rank"], "model.lora.rank", 1)
    _check_number(lora["alpha"], "model.lora.alpha")
    if unfreeze_blocks != 0:
        raise ConfigError("model.lora: needs model.unfreeze_blocks: 0 (LoRA keeps the backbone frozen)")
    if backbone_name in ("resnet18", BACKBONES["resnet18"]):
        raise ConfigError("model.lora: resnet18 has no attention blocks to wrap")


def _check_schedule(schedule) -> None:
    section = "training.schedule"
    kind = schedule.get("kind") if isinstance(schedule, dict) else None
    if kind == "cosine":
        _check_keys(schedule, "kind", "warmup_epochs", section=section)
        _check_int(schedule["warmup_epochs"], f"{section}.warmup_epochs", 0)
    else:
        _check_keys(schedule, "kind", section=section)
        if kind != "constant":
            raise ConfigError(f"{section}.kind: expected constant or cosine")


def load_config(path: str | Path = "configs/prototype.yaml") -> dict:
    path = Path(path)
    if not path.is_absolute():
        path = ROOT / path
    cfg = yaml.safe_load(path.read_text())
    check_config(cfg)
    cfg["data_dir"] = str((ROOT / cfg["data_dir"]).resolve())
    cfg["run_dir"] = str(ROOT / "runs" / cfg["run_name"])
    cfg["objects_by_id"] = {o["id"]: o for o in cfg.get("objects", [])}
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
    """All saved crops for the given sessions: data/crops/<session>/<object_id>/*.jpg

    With an item list, only those items are used. Without one (an empty list), every item
    folder is an item.
    """
    crops_dir = Path(cfg["data_dir"]) / "crops"
    known = cfg["objects_by_id"]
    out = []
    for session in sessions:
        for obj_dir in sorted((crops_dir / session).glob("*")):
            if not obj_dir.is_dir() or (known and obj_dir.name not in known):
                continue
            for p in sorted(obj_dir.iterdir()):
                if p.suffix.lower() in IMAGE_EXTS:
                    out.append(Crop(p, obj_dir.name, session))
    return out


def list_split(cfg: dict, name: str) -> list[Crop]:
    """List the pictures for a split defined by sessions or a text file."""
    split = cfg["splits"][name]
    if isinstance(split, str):
        from zen_glasses.data.splits import read_split_file

        return read_split_file(ROOT / split, Path(cfg["data_dir"]), cfg["label_rule"])
    return list_crops(cfg, split)


def extra_val_config(cfg: dict) -> dict | None:
    """The settings for the second validation set, shaped like a normal config, or None."""
    extra = cfg.get("extra_val")
    if not extra:
        return None
    return {
        **cfg,
        "data_dir": str((ROOT / extra["data_dir"]).resolve()),
        "splits": extra["splits"],
        "eval_protocol": extra.get("eval_protocol", "gallery"),
        "label_rule": extra.get("label_rule"),
        "objects_by_id": {},
        "_extra": True,
    }


def gallery_sessions(cfg: dict) -> list[str]:
    """Sessions the system is allowed to 'remember' (everything except test)."""
    return cfg["splits"]["train"] + cfg["splits"]["val"]


# ---------- transforms ----------


_AUGMENT_PARAMS = {
    "crop_scale": "range",
    "crop_ratio": "range",
    "blur_kernel": "int_range",
    "blur_p": "probability",
    "gamma": "range",
    "brightness_drop": "fraction",
    "low_light_p": "probability",
    "rotation": "number",
    "rotation_p": "probability",
    "jpeg_quality": "int_range",
    "jpeg_p": "probability",
    "noise_sigma": "number",
    "noise_p": "probability",
    # Rung 7 (Decision 24): background swap and lamp colour cast.
    "background_p": "probability",
    "background_border": "fraction",
    "background_white": "byte",
    "backgrounds": "backgrounds",
    "lamp_p": "probability",
    "lamp_kelvin": "kelvin",
}


def _check_augment(kind: str) -> None:
    if kind not in ("standard", "head_camera"):
        raise ConfigError("training.augment: expected standard or head_camera")


def _check_augment_params(params) -> None:
    """Check head-camera ranges (docs/training-and-data.md section 2.4 gives the defaults)."""
    section = "training.augment_params"
    _check_keys(params, section=section, optional=tuple(_AUGMENT_PARAMS))
    for key, value in params.items():
        kind, name = _AUGMENT_PARAMS[key], f"{section}.{key}"
        if kind in ("range", "int_range"):
            allowed = (int,) if kind == "int_range" else (int, float)
            if (
                not isinstance(value, list)
                or len(value) != 2
                or not all(type(v) in allowed for v in value)
                or value[0] > value[1]
                or value[0] < 0
            ):
                raise ConfigError(f"{name}: expected [low, high] with 0 <= low <= high")
        elif kind in ("probability", "fraction"):
            if type(value) not in (int, float) or not 0 <= value <= 1:
                raise ConfigError(f"{name}: expected a number from 0 to 1")
        elif kind == "byte":
            if type(value) is not int or not 0 <= value <= 255:
                raise ConfigError(f"{name}: expected an integer from 0 to 255")
        elif kind == "kelvin":
            if (
                not isinstance(value, list)
                or len(value) != 2
                or not all(type(v) in (int, float) for v in value)
                or not 2000 <= value[0] <= value[1] <= 40000
            ):
                raise ConfigError(f"{name}: expected [low, high] kelvin with 2000 <= low <= high <= 40000")
        elif kind == "backgrounds":
            _check_keys(value, "data_dir", "list", section=name)
            if not all(isinstance(value[key], str) and value[key].strip() for key in ("data_dir", "list")):
                raise ConfigError(f"{name}: expected data_dir and list as paths")
        else:
            _check_number(value, name, allow_zero=True)


def train_transform(size: int, kind: str = "standard", params: dict | None = None):
    """Make the training transform: standard, or head-camera for rung 7."""
    _check_augment(kind)
    if kind == "head_camera":
        from zen_glasses.train.augment import head_camera_transform

        return head_camera_transform(size, params or {})
    return transforms.Compose(
        [
            transforms.RandomResizedCrop(size, scale=(0.6, 1.0)),
            transforms.RandomHorizontalFlip(),
            transforms.ColorJitter(0.2, 0.2, 0.2),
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

    def prepare(image):
        return tf(load_image(image) if isinstance(image, (str, Path)) else image)

    chunks = []
    for i in range(0, len(images), batch_size):
        # These edits are not random, so threads cannot change them.
        x = torch.stack(list(PICTURE_THREADS.map(prepare, images[i : i + batch_size]))).to(device)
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
    return best_object_scores(query @ gallery.T, gallery_labels, object_ids)


def best_object_scores(similarities, gallery_labels, object_ids) -> np.ndarray:
    """Keep the best gallery picture score for each object."""
    labels = np.array(gallery_labels)
    scores = np.full((len(similarities), len(object_ids)), -1.0, dtype=np.float32)
    for j, oid in enumerate(object_ids):
        mask = labels == oid
        if mask.any():
            scores[:, j] = similarities[:, mask].max(axis=1)
    return scores
