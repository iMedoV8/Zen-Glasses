"""Export 3-D maps of CORe50 validation fingerprints for the offline deck.

Run with: uv run python presentation/tools/export_fingerprints.py
"""

import argparse
import json
import random
from pathlib import Path

import numpy as np
import torch
from sklearn.decomposition import PCA

from zen_glasses import common
from zen_glasses.data.core50 import DATA_DIR, SPLIT_DIR
from zen_glasses.data.splits import read_split_file
from zen_glasses.export.blend import original_backbone
from zen_glasses.models.backbones import build_backbone, short_name
from zen_glasses.models.embedding import load_trained
from zen_glasses.train.animation import normalize, separation_table

SEED = 0
CATEGORY = "cans"  # https://vlomonaco.github.io/core50/index.html#download
OBJECTS = tuple(f"o{number}" for number in range(21, 26))
PER_OBJECT = 57
RUNG6 = Path.home() / ".zen-glasses/eval/eval-rung6/rung6_last2_tuned_wise050/best.pt"


def select_pictures(split_dir, data_dir, per_object):
    """Sample each object from the recorded check session without reading other split lists."""
    sessions_file = split_dir / "sessions.json"
    check_file = split_dir / "check.txt"
    for path in (sessions_file, check_file):
        if path.is_symlink() or path.stat().st_nlink != 1:
            raise ValueError(f"The CORe50 validation manifest may not be linked: {path}")
    sessions = set(json.loads(sessions_file.read_text(encoding="utf-8"))["check"])
    paths_by_object = {object_id: set() for object_id in OBJECTS}
    for crop in read_split_file(check_file, data_dir, "core50_object"):
        if crop.session not in sessions:
            raise ValueError(f"CORe50 session {crop.session} is outside the recorded check sessions.")
        if crop.object_id in paths_by_object:
            paths_by_object[crop.object_id].add(crop.path)

    rng = random.Random(SEED)  # noqa: S311 - Fixed sample for the presentation.
    pictures = []
    for object_id, paths in paths_by_object.items():
        if len(paths) < per_object:
            raise ValueError(f"Expected {per_object} check pictures for {object_id}, found {len(paths)}.")
        pictures.extend((object_id, path) for path in rng.sample(sorted(paths), per_object))
    return pictures


def fit_map(embeddings):
    """Fit and scale one map, then split the coordinates back into model states."""
    stacked = np.concatenate(embeddings)
    layout = PCA(n_components=3, random_state=SEED).fit_transform(stacked)
    return np.split(normalize(layout), len(embeddings))


def align_to_reference(layout, reference):
    """Match the first map's orientation and size without stretching individual axes."""
    centered = layout - layout.mean(axis=0)
    target = reference - reference.mean(axis=0)
    size, target_size = np.linalg.norm(centered), np.linalg.norm(target)
    if size == 0 or target_size == 0:
        return centered  # A cloud with no spread cannot define an orientation or scale.
    # Orthogonal Procrustes uses corresponding pictures to choose a rotation or reflection.
    left, _, right = np.linalg.svd(centered.T @ target)
    return (centered @ (left @ right)) * (target_size / size)


def fit_aligned_maps(embeddings):
    """Fit a PCA to each state's unit vectors, then align their maps to the first state."""
    reference, *rest = [PCA(n_components=3, random_state=SEED).fit_transform(state) for state in embeddings]
    layouts = [reference, *(align_to_reference(layout, reference) for layout in rest)]
    return np.split(normalize(np.concatenate(layouts)), len(layouts))


def load_run_model(key, path, device, *, blend=None):
    """Load the full recognition model with the same checkpoint loader as evaluation."""
    path = path / "best.pt" if path.is_dir() else path
    if path.name != "best.pt" or not path.is_file():
        raise FileNotFoundError(f"{key}: expected a saved best.pt checkpoint at {path}")
    metadata = json.loads((path.parent / "metadata.json").read_text(encoding="utf-8"))
    model, checkpoint = load_trained(path.parent, device)
    image_size = checkpoint["image_size"]
    if image_size != metadata["config"]["image_size"]:
        raise ValueError(f"{key}: checkpoint picture size differs from the run record.")
    if short_name(checkpoint["backbone_name"]) != "dinov3_small":
        raise ValueError(f"{key}: the shared map requires a DINOv3-small backbone.")
    if blend is not None and (
        blend != metadata.get("blend") or blend["alpha"] != checkpoint.get("blend_alpha")
    ):
        raise ValueError(f"{key}: blend.json differs from the saved run record or checkpoint.")
    return model, image_size


def load_states(device, rung_paths):
    """Load the original local DINOv3 backbone and each available trained model in order."""
    blend_file = RUNG6.with_name("blend.json")
    blend = json.loads(blend_file.read_text(encoding="utf-8"))
    config = common.load_config("configs/rung1.yaml")
    name, image_size = config["backbone"]["name"], config["image_size"]
    weights, _ = original_backbone(name, image_size, expected_sha256=blend["original_weights"])
    backbone = build_backbone(name, pretrained=False, image_size=image_size)
    backbone.load_state_dict(weights)
    yield "pretrained", "Pretrained DINOv3-small", "pretrained", backbone.to(device).eval(), image_size

    for rung, path in ((6, RUNG6), *rung_paths):
        key = f"rung{rung}"
        model, size = load_run_model(key, path, device, blend=blend if rung == 6 else None)
        yield key, f"Rung {rung} winner", "trained by us", model, size


def export_fingerprints(
    out,
    device,
    *,
    split_dir=SPLIT_DIR,
    data_dir=DATA_DIR,
    per_object=PER_OBJECT,
    model_loader=load_states,
    rung_paths=(),
    fingerprint="used",
):
    pictures = select_pictures(split_dir, data_dir, per_object)
    labels, paths = zip(*pictures, strict=True)
    states, embeddings = [], []
    for key, label, trained_by, model, image_size in model_loader(device, rung_paths):
        if fingerprint == "backbone" and key != "pretrained":
            model = model.backbone
        # The moved-item check uses the supplied CORe50 crops and this same resize and normalization.
        embeddings.append(common.embed_images(model, list(paths), image_size, device))
        states.append({"key": key, "label": label, "trained_by": trained_by})

    snapshots = {f"epoch_{index}": embedding for index, embedding in enumerate(embeddings)}
    separation = separation_table(snapshots, labels, dict.fromkeys(OBJECTS, CATEGORY))
    for state, score in zip(states, separation, strict=True):
        state["separation"] = round(score["gap"], 6)

    if fingerprint == "backbone":
        layouts = fit_map(embeddings)
        fingerprint_label = f"backbone output ({embeddings[0].shape[1]} numbers), before the projection head"
        map_label = "one 3-D map fitted over all models together"
    else:
        layouts = fit_aligned_maps(embeddings)
        fingerprint_label = (
            "the fingerprint each model uses for recognition (pretrained: 384 numbers; trained: 128 numbers)"
        )
        map_label = "3-D per model, rigidly aligned (Procrustes) to the pretrained map"

    groups = [{"object": obj, "role": "lookalike" if index else "yours"} for index, obj in enumerate(OBJECTS)]
    coordinates = np.concatenate(layouts, axis=1).astype(float).round(3).tolist()
    points = [[OBJECTS.index(obj), *point] for obj, point in zip(labels, coordinates, strict=True)]
    data = {
        "category": CATEGORY,
        "split": "core50_v1/check (validation sessions)",
        "seed": SEED,
        "fingerprint": fingerprint_label,
        "map": map_label,
        "groups": groups,
        "states": states,
        "points": points,
    }
    payload = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"window.ZEN_FINGERPRINTS = {payload};\n", encoding="utf-8", newline="\n")
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, default=common.ROOT / "presentation/data/fingerprints.js")
    parser.add_argument("--device", default="mps" if torch.backends.mps.is_available() else "cpu")
    parser.add_argument("--fingerprint", choices=("used", "backbone"), default="used")
    parser.add_argument("--rung7", type=Path, help="Path to the rung 7 winner's best.pt or run folder")
    parser.add_argument("--rung8", type=Path, help="Path to the rung 8 winner's best.pt or run folder")
    args = parser.parse_args(argv)
    rung_paths = [(rung, path.expanduser()) for rung, path in ((7, args.rung7), (8, args.rung8)) if path]
    try:
        data = export_fingerprints(args.out, args.device, rung_paths=rung_paths, fingerprint=args.fingerprint)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Fingerprint export failed: {error}\n")
    for state in data["states"]:
        print(f"{state['label']}: separation {state['separation']:.6f}")
    print(f"Wrote {len(data['points'])} points to {args.out} ({args.out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
