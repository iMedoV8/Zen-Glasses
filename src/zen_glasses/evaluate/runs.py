"""Rebuild models and reproduce validation from the run's own record."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch

from zen_glasses import common
from zen_glasses.evaluate.retrieval import Retrieval, gallery, leave_one_out
from zen_glasses.models.embedding import load_trained
from zen_glasses.train import frozen, records

VALIDATION_TOLERANCE = 0.005


def test_source(cfg):
    """Older SOP baselines recorded only train/val. Their test is the adjacent list."""
    splits = cfg["splits"]
    val = splits["val"]
    if "test" in splits:
        return splits["test"]
    if isinstance(val, str) and Path(val).name == "val.txt" and cfg.get("label_rule") == "sop_product":
        return str(Path(val).with_name("test.txt"))
    return None


def _same_file(left, right):
    if left == right:
        return True
    try:
        return left.samefile(right)
    except FileNotFoundError:
        return False


def is_test_list(source, test=None):
    """Recognize test lists by name, resolved location or file identity."""
    if common._is_test_split(source, test):
        return True
    path = (common.ROOT / source).resolve()
    known = [common.ROOT / "splits/sop_v1/test.txt", path.with_name("test.txt")]
    if isinstance(test, str):
        known.append(common.ROOT / test)
    return common._is_test_split(str(path), test) or any(
        _same_file(path, candidate.resolve()) for candidate in known
    )


def is_test_source(cfg, source):
    """Recognize a test list or session by its identity without reading its contents."""
    test = test_source(cfg)
    if isinstance(source, str):
        return is_test_list(source, test)
    if common._is_test_split(source, test):
        return True
    base = Path(cfg["data_dir"]) / "crops"
    known = ["s4", "headset", *(test if isinstance(test, list) else [])]
    protected = {(base / session).resolve() for session in known}
    return any((base / session).resolve() in protected for session in source)


def require_validation_inputs(cfg, *names):
    for name in names:
        source = cfg["splits"][name]
        if is_test_source(cfg, source):
            raise ValueError(f"{name} refers to a test split. Validation needs separate data.")
        _check_sessions(source)


def _check_sessions(source):
    if isinstance(source, list) and any(Path(name).parts != (name,) or name == ".." for name in source):
        raise ValueError("Split sessions must be plain folder names.")


def resolved_sessions(source, data_dir):
    _check_sessions(source)
    base = (Path(data_dir) / "crops").resolve()
    paths = [(base / session).resolve() for session in source]
    if any(path.parent != base for path in paths):
        raise ValueError("Split sessions must stay inside the crop folder.")
    return [path.name for path in paths]


def check_crops(crops, cfg, *, protect_test=True):
    root = Path(cfg["data_dir"])
    crops_root = root / "crops"
    for crop in crops:
        session = crops_root / crop.session
        resolved = crop.path.resolve()
        if not resolved.is_relative_to(root) or (
            crop.path.is_relative_to(session) and not resolved.is_relative_to(session.resolve())
        ):
            raise ValueError("A crop points outside its dataset or session.")
        if protect_test and resolved != crop.path:
            raise ValueError("Validation and gallery cannot open symlinked crops.")
        # A hard link may hide a test picture inside a validation or gallery folder.
        if protect_test and crop.path.stat().st_nlink != 1:
            raise ValueError("Validation and gallery cannot open hard-linked crops.")


def _ensure_disjoint(queries, memory):
    def identities(crops):
        stats = (crop.path.stat() for crop in crops)
        return {(stat.st_dev, stat.st_ino) for stat in stats}

    if not identities(queries).isdisjoint(identities(memory)):
        raise ValueError("The gallery contains query pictures.")


def _file_hash(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _weights_hash(*models):
    digest = hashlib.sha256()
    for index, model in enumerate(models):
        for name, tensor in sorted(model.state_dict().items()):
            info = [index, name, str(tensor.dtype), list(tensor.shape)]
            digest.update((json.dumps(info) + "\n").encode())
            data = tensor.detach().cpu().contiguous().reshape(-1).view(torch.uint8).numpy()
            digest.update(data)
    return digest.hexdigest()


@dataclass
class ScoredSplit:
    name: str
    sha256: str
    crops: list[common.Crop]
    retrieval: Retrieval
    protocol: str
    commit: str | None = None
    root: Path | None = None  # where the pictures are, when not under the run's own data folder


class RecordedRun:
    def __init__(self, run, *, data_dir=None):
        self.path = Path(run).resolve()
        self.metadata = json.loads((self.path / "metadata.json").read_text(encoding="utf-8"))
        self.recorded_config = self.metadata["config"]
        recorded_data_dir = str((common.ROOT / self.recorded_config["data_dir"]).resolve())
        self.cfg = {
            **self.recorded_config,
            "data_dir": recorded_data_dir if data_dir is None else str(Path(data_dir).resolve()),
            "run_dir": str(self.path),
            "objects_by_id": {obj["id"]: obj for obj in self.recorded_config.get("objects", [])},
        }
        self.extra_cfg = common.extra_val_config(self.cfg)
        if self.extra_cfg is not None and self.extra_cfg["data_dir"] == recorded_data_dir:
            self.extra_cfg["data_dir"] = self.cfg["data_dir"]
        self.method = self.cfg.get("method", "fine_tune")
        self.device = common.pick_device()
        self.versions = records.software_versions()
        self.model = None
        self.probe = None
        self.weights_sha256 = None
        self._validation_passed = False

    def split_name(self, source):
        if isinstance(source, str):
            path = (common.ROOT / source).resolve()
            return f"{path.parent.name}/{path.stem}"
        # A local --data-dir override must never create a new test-set identity.
        data_name = Path(self.recorded_config["data_dir"]).name
        sessions = resolved_sessions(source, self.cfg["data_dir"])
        return f"{data_name}/{'+'.join(sorted(set(sessions)))}"

    def test_name(self):
        """Name the test split without opening it."""
        source = test_source(self.cfg)
        if not source:
            raise ValueError("The run has no test split.")
        return self.split_name(source)

    def _load_split(self, cfg, name, *, expected=None, protect_test=False):
        source = cfg["splits"][name]
        _check_sessions(source)
        sha256 = _file_hash((common.ROOT / source).resolve()) if isinstance(source, str) else None
        if sha256 is not None and expected is not None and sha256 != expected:
            raise ValueError(f"{name} split sha256 differs from the run record.")
        try:
            crops = common.list_split(cfg, name)
        except (OSError, ValueError):
            if name != "test":
                raise
            raise ValueError("Could not read the recorded test split.") from None
        if not crops:
            raise ValueError(f"No {name} crops found.")
        check_crops(crops, cfg, protect_test=protect_test)
        if sha256 is None:
            sha256 = records.split_fingerprint([crop.path for crop in crops], Path(cfg["data_dir"]))
            if expected is not None and sha256 != expected:
                raise ValueError(f"{name} crop fingerprint (sha256) differs from the run record.")
        return crops, sha256

    def _expected_hash(self, name):
        return self.metadata.get("splits", {}).get(name, {}).get("sha256")

    def _load_model(self):
        if self.method == "fine_tune":
            self.model, checkpoint = load_trained(self.path, self.device)
            if checkpoint["image_size"] != self.cfg["image_size"]:
                raise ValueError("Checkpoint picture size differs from the run record.")
            self.weights_sha256 = _file_hash(self.path / "best.pt")
        else:
            self.model = frozen.frozen_backbone(self.cfg, self.device)

    def _embed(self, crops, cfg):
        return common.embed_images(self.model, [crop.path for crop in crops], cfg["image_size"], self.device)

    def _validation_embeddings(self, crops, name, fingerprint):
        if self.method != "fine_tune" and self._expected_hash(name) == fingerprint:
            path, settings = frozen.fingerprint_cache(self.cfg, self.path, name, fingerprint, self.versions)
            cached = frozen.read_cached_fingerprints(path, settings)
            if cached is not None and np.array_equal(cached[1], [crop.object_id for crop in crops]):
                return cached[0]
        return self._embed(crops, self.cfg)

    def _logits(self, embeddings, protocol):
        with torch.inference_mode():
            logits = self.probe(torch.from_numpy(embeddings).to(self.device))
            if protocol == "leave_one_out":
                logits = torch.nn.functional.normalize(logits, dim=1)
            return logits.cpu().numpy()

    def _extra_validation(self, protect_test):
        extra = self.extra_cfg
        names = ["val"]
        if frozen.validation_protocol(extra) == "gallery":
            names.append("train")
        require_validation_inputs(extra, *names)
        if any(is_test_source(self.cfg, extra["splits"][name]) for name in names):
            raise ValueError("Extra validation refers to a test split.")
        crops = {name: self._load_split(extra, name, protect_test=protect_test)[0] for name in names}
        if "train" in crops:
            _ensure_disjoint(crops["val"], crops["train"])
        return frozen.score_validation(lambda name: self._embed(crops[name], extra), extra, crops)

    def reproduce_validation(self):
        cfg = self.cfg
        protocol = frozen.validation_protocol(cfg)
        need_train = protocol == "gallery" or self.method == "linear_probe"
        names = ("val", "train") if need_train else ("val",)
        # Rung 8 keeps its gallery (the teaching pictures) apart from its training pictures.
        gallery_name = "gallery" if need_train and "gallery" in cfg["splits"] else "train"
        if gallery_name == "gallery":
            names = ("val", "gallery", "train") if self.method == "linear_probe" else ("val", "gallery")
        require_validation_inputs(cfg, *names)
        crops, hashes = {}, {}
        for name in names:
            crops[name], hashes[name] = self._load_split(
                cfg, name, expected=self._expected_hash(name), protect_test=True
            )
        if need_train:
            _ensure_disjoint(crops["val"], crops[gallery_name])

        saved = json.loads((self.path / "scores.json").read_text(encoding="utf-8"))
        self._load_model()
        embeddings = {name: self._validation_embeddings(crops[name], name, hashes[name]) for name in names}
        classes = None
        if self.method == "linear_probe":
            labels = [crop.object_id for crop in crops["train"]]
            self.probe, self.probe_classes = frozen.fit_probe(
                embeddings["train"], labels, cfg["probe"], self.device
            )
            embeddings["val"] = self._logits(embeddings["val"], protocol)
            if protocol == "gallery":
                classes = self.probe_classes
        if self.method != "fine_tune":
            self.weights_sha256 = (
                _weights_hash(self.model, self.probe) if self.probe else _weights_hash(self.model)
            )

        reproduced = frozen.score_validation(embeddings.__getitem__, cfg, crops, probe_classes=classes)
        self._compare(saved, reproduced["recall_at_1"], "recall_at_1")
        if "recall_at_5" in saved:
            self._compare(saved, reproduced["recall_at_5"], "recall_at_5")
        if "extra_val_after" in saved:
            extra = self._extra_validation(True)
            self._compare(saved, extra["recall_at_1"], "extra_val_after")

        result = self._retrieve(
            protocol, crops["val"], embeddings["val"], crops.get(gallery_name), embeddings.get(gallery_name)
        )
        self._validation_passed = True
        return ScoredSplit(
            self.split_name(cfg["splits"]["val"]), hashes["val"], crops["val"], result, protocol
        )

    def _score_test(self, source):
        """Called by the final guard only after it has synced the use record."""
        if not self._validation_passed:
            raise ValueError("Reproduce validation before scoring.")
        cfg = {**self.cfg, "splits": {**self.cfg["splits"], "test": source}}
        queries, sha256 = self._load_split(cfg, "test", expected=self._expected_hash("test"))
        protocol = frozen.validation_protocol(cfg)
        memory, memory_embeddings = None, None
        if protocol == "gallery" and "gallery" in cfg["splits"]:
            require_validation_inputs(cfg, "gallery", "val")
            memory = common.list_split(cfg, "gallery")
            check_crops(memory, cfg)
            _ensure_disjoint(queries, memory)
            if not memory:
                raise ValueError("No test gallery crops found.")
            memory_embeddings = self._embed(memory, cfg) if self.probe is None else None
        elif protocol == "gallery":
            require_validation_inputs(cfg, "train", "val")
            sessions = common.gallery_sessions(cfg)
            _check_sessions(sessions)
            memory = common.list_crops(cfg, sessions)
            check_crops(memory, cfg)
            _ensure_disjoint(queries, memory)
            if not memory:
                raise ValueError("No test gallery crops found.")
            memory_embeddings = self._embed(memory, cfg) if self.probe is None else None
        embeddings = self._embed(queries, cfg)
        if self.probe is not None:
            embeddings = self._logits(embeddings, protocol)
        result = self._retrieve(protocol, queries, embeddings, memory, memory_embeddings)
        return ScoredSplit(self.split_name(source), sha256, queries, result, protocol)

    @staticmethod
    def _compare(saved, value, key):
        if not abs(value - saved[key]) <= VALIDATION_TOLERANCE:
            raise ValueError(f"Could not reproduce validation {key} ({value:.4f}, saved {saved[key]:.4f}).")

    def _retrieve(self, protocol, queries, embeddings, memory=None, memory_embeddings=None):
        groups = {label: obj["group"] for label, obj in self.cfg["objects_by_id"].items() if obj.get("group")}
        labels = [crop.object_id for crop in queries]
        if protocol == "leave_one_out":
            return leave_one_out(embeddings, labels, groups=groups)
        memory_labels = [crop.object_id for crop in memory]
        logits = None
        if self.probe is not None:
            indexes = {label: i for i, label in enumerate(self.probe_classes)}
            logits = np.full((len(queries), len(set(memory_labels))), -np.inf, dtype=embeddings.dtype)
            for column, label in enumerate(sorted(set(memory_labels))):
                if label in indexes:
                    logits[:, column] = embeddings[:, indexes[label]]
        return gallery(
            embeddings, labels, memory_embeddings, memory_labels, groups=groups, item_logits=logits
        )
