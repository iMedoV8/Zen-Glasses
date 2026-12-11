"""Choose a cutoff from labelled camera close-ups."""

import argparse
import json
import os
from collections import Counter
from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import yaml
from PIL import Image

from zen_glasses.common import pick_device
from zen_glasses.evaluate.threshold import pick_threshold
from zen_glasses.perception.fingerprints import read_fingerprint
from zen_glasses.perception.gallery import Gallery
from zen_glasses.perception.matcher import ModelSlot, ObjectMatcher
from zen_glasses.perception.teaching import decode_closeup, make_fingerprint
from zen_glasses.train.records import git_commit

PICTURE_SUFFIXES = {".jpg", ".jpeg", ".png"}
MAX_PICTURE_BYTES = 2 * 1024 * 1024
MAX_PICTURE_SIDE = 1024
UNTAUGHT = "untaught"
Entry = tuple[str, str, Path]
Sample = tuple[float, str | None, str]


def _plain_name(name: str) -> bool:
    return bool(name) and Path(name).name == name and name not in {".", ".."}


def _places(places) -> tuple[str, ...]:
    places = (places,) if isinstance(places, str) else tuple(places)
    if not places or any(not _plain_name(place) for place in places):
        raise ValueError("Expected plain names for the picture places.")
    if len(set(places)) != len(places):
        raise ValueError("Use a different folder for each picture place.")
    return places


def _directories(root: Path, folder: Path) -> list[Path]:
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError(f"Expected a plain folder at {folder.relative_to(root)}.")
    return sorted(folder.iterdir())


def _picture_paths(root: Path, folder: Path, suffixes=PICTURE_SUFFIXES) -> list[Path]:
    paths = []
    for path in _directories(root, folder):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected a plain file at {path.relative_to(root)}.")
        if path.suffix.lower() in suffixes:
            paths.append(path)
    return paths


def read_labelled_folder(root, places, *, teach_place: str = "teach") -> list[Entry]:
    """List pictures in the requested places using the label folders from teaching."""
    root, places = Path(root), _places(places)
    if not _plain_name(teach_place):
        raise ValueError("Expected a plain name for the teaching place.")
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Expected a plain picture folder at {root}.")
    taught = set()
    for folder in _directories(root, root / teach_place):
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError(f"Expected a plain folder at {folder.relative_to(root)}.")
        taught.add(folder.name)
    if UNTAUGHT in taught:
        raise ValueError(f"Untaught pictures are not allowed in {teach_place}/{UNTAUGHT}.")

    entries = []
    for place in sorted(places):
        for folder in _directories(root, root / place):
            label = folder.name
            if label not in taught and label != UNTAUGHT:
                raise ValueError(f"Unknown item folder {folder.relative_to(root)}.")
            entries.extend((place, label, path) for path in _picture_paths(root, folder))
    return entries


def _picture_bytes(root: Path, path: Path) -> bytes:
    relative = path.relative_to(root)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a plain file at {relative}.")
    try:
        with path.open("rb") as file:
            data = file.read(MAX_PICTURE_BYTES + 1)
    except OSError as error:
        raise ValueError(f"Could not read picture {relative}.") from error
    if len(data) > MAX_PICTURE_BYTES:
        raise ValueError(f"Picture {relative} is over 2 MB.")
    return data


def read_picture(root: Path, path: Path) -> np.ndarray:
    data = _picture_bytes(root, path)
    relative = path.relative_to(root)
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as picture:
            if max(picture.size) > MAX_PICTURE_SIDE:
                raise ValueError(f"Picture {relative} has a side over 1024 pixels.")
            if picture.format == "PNG":
                return np.asarray(picture.convert("RGB"))
        return decode_closeup(data)
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError(f"Expected a readable JPEG or PNG at {relative}.") from error


def folder_hash(root, entries: list[Entry]) -> str:
    root = Path(root)
    digest = sha256()
    for path in sorted({path for _, _, path in entries}):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        data = _picture_bytes(root, path)
        # Lengths keep file names and contents unambiguous.
        for part in (relative, data):
            digest.update(len(part).to_bytes(8, "big"))
            digest.update(part)
    return digest.hexdigest()


def score(
    models: dict[str, ObjectMatcher], root, gallery_places, query_place, *, entries: list[Entry] | None = None
) -> dict[str, list[Sample]]:
    root = Path(root)
    gallery_places = _places(gallery_places)
    if query_place in gallery_places:
        raise ValueError("Use a separate place for query pictures.")
    if entries is None:
        entries = read_labelled_folder(root, (*gallery_places, query_place))

    def fingerprint(model, path):
        dim = model.gallery.dim
        return read_fingerprint(make_fingerprint(model, read_picture(root, path)), dim)

    results = {}
    for key, model in models.items():
        views = {}
        for place, label, path in entries:
            if place in gallery_places and label != UNTAUGHT:
                views.setdefault(label, []).append(fingerprint(model, path))
        labels = list(views)
        gallery = Gallery(model.gallery.dim)
        for entity_id, vectors in enumerate(views.values()):
            gallery.add(entity_id, np.stack(vectors))
        samples = []
        for place, label, path in entries:
            if place == query_place:
                entity_id, similarity = gallery.best_match(fingerprint(model, path))
                guess = labels[entity_id] if entity_id is not None else None
                samples.append((similarity, guess, label))
        results[key] = samples
    return results


def calibration_samples(models, root, config):
    places = _places(config["cutoff_places"])
    roles = config.get("places", {})
    expected = (roles.get("teach", "teach"), roles.get("calibrate", "calibrate"))
    if places != expected or {"find", roles.get("find", "find")}.intersection(places):
        raise ValueError("Cutoff places must be teach and calibrate. Keep find separate.")
    entries = read_labelled_folder(root, places, teach_place=places[0])
    return entries, score(models, root, places[:1], places[1], entries=entries)


def choose(samples: list[Sample], min_taught: int, min_untaught: int) -> tuple[float, list[dict]]:
    untaught = sum(label == UNTAUGHT for _, _, label in samples)
    if len(samples) - untaught < min_taught:
        raise ValueError(f"Need at least {min_taught} taught pictures to choose a camera cutoff.")
    if untaught < min_untaught:
        raise ValueError(f"Need at least {min_untaught} untaught pictures to choose a camera cutoff.")
    return pick_threshold(
        [similarity for similarity, _, _ in samples],
        [label != UNTAUGHT and guess == label for _, guess, label in samples],
    )


def cutoff_shares(samples: list[Sample], cutoff: float) -> tuple[float | None, float | None]:
    named = [
        (guess, label) for similarity, guess, label in samples if guess is not None and similarity >= cutoff
    ]
    taught = sum(label != UNTAUGHT for _, _, label in samples)
    right = sum(label != UNTAUGHT and guess == label for guess, label in named)
    return (
        right / len(named) if named else None,
        sum(label != UNTAUGHT for _, label in named) / taught if taught else None,
    )


def load_matcher(folder: Path, device) -> tuple[ObjectMatcher, dict]:
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    slots: dict[str, ModelSlot] = {"us": "trained", "pretrained": "untrained"}
    if manifest.get("trained_by") not in slots:
        raise ValueError("The package must say whether it was trained by us or pretrained.")
    return ObjectMatcher.load(folder, slots[manifest["trained_by"]], device), manifest


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _replace_manifest(folder: Path, manifest: dict) -> None:
    with NamedTemporaryFile(dir=folder, prefix=".manifest-", delete=False) as file:
        temporary = Path(file.name)
    try:
        save_json(temporary, manifest)
        os.replace(temporary, folder / "manifest.json")
    finally:
        temporary.unlink(missing_ok=True)


def _reset(folder: Path) -> None:
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if "package_threshold" not in manifest:
        raise ValueError("There is no package_threshold to restore.")
    manifest["threshold"] = manifest["package_threshold"]
    manifest["threshold_rule"] = "max_f1_precision_0.95"
    manifest.pop("threshold_source", None)
    _replace_manifest(folder, manifest)
    print(f"Restored the package cutoff to {manifest['threshold']:.4f}.")


def _run(args) -> None:
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    model, manifest = load_matcher(args.package, pick_device())
    name = manifest["name"]
    if not _plain_name(name):
        raise ValueError("Expected a plain package name.")

    entries, by_model = calibration_samples({name: model}, args.pictures, config)
    samples = by_model[name]
    cutoff, table = choose(samples, config["min_taught_pictures"], config["min_untaught_pictures"])
    precision, coverage = cutoff_shares(samples, cutoff)
    today = date.today()
    result_path = args.results / f"camera_cutoff_{name}_{today:%Y%m%d}.json"
    result = {
        "package": name,
        "trained_by": manifest["trained_by"],
        "weights_sha256": manifest["weights_sha256"],
        "package_threshold": manifest.get("package_threshold", manifest["threshold"]),
        "cutoff": cutoff,
        "precision": precision,
        "coverage": coverage,
        "counts": dict(Counter(label for _, _, label in samples)),
        "table": table,
        "folder_hash": folder_hash(args.pictures, entries),
        "config": str(args.config),
        "commit": git_commit(),
    }
    args.results.mkdir(parents=True, exist_ok=True)
    save_json(result_path, result)

    if args.write:
        manifest.setdefault("package_threshold", manifest["threshold"])
        manifest.update(
            threshold=cutoff,
            threshold_rule="camera_max_f1_precision_0.95",
            threshold_source={
                "folder_hash": result["folder_hash"],
                "counts": result["counts"],
                "date": today.isoformat(),
                "commit": result["commit"],
                "results_file": result_path.name,
            },
        )
        _replace_manifest(args.package, manifest)

    print(f"Camera cutoff {cutoff:.4f}. Names right {precision:.1%}. Taught pictures named {coverage:.1%}.")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument(
        "--pictures", type=Path, help="Labelled pictures folder. Required unless using --reset."
    )
    parser.add_argument("--results", type=Path, default=Path("results"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--reset", action="store_true")
    args = parser.parse_args(argv)
    if not args.reset and args.pictures is None:
        parser.error("--pictures is required unless you use --reset")
    try:
        if args.reset:
            _reset(args.package)
        else:
            _run(args)
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
