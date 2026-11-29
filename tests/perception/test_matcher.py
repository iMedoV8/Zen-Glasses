import numpy as np
import pytest

from zen_glasses.export.package import write_package
from zen_glasses.models.backbones import build_backbone


@pytest.fixture
def package_folder(tmp_path):
    model = build_backbone("stand_in", pretrained=False, image_size=32)
    write_package(
        tmp_path / "package",
        name="test-frozen",
        kind="stand_in",
        trained_by="pretrained",
        model_state=model.state_dict(),
        dim=model.num_features,
        threshold=0.75,
        threshold_rule="p5_correct_val",
        source_run="runs/test",
        image_size=32,
    )
    return tmp_path / "package"


def test_mine_model_switch_reads_verified_package_without_dataset_gallery(package_folder):
    from zen_glasses.perception.matcher import ObjectMatcher

    (package_folder / "gallery.npz").write_bytes(b"must never be loaded")
    model = ObjectMatcher.load(package_folder, "untrained", "cpu")
    assert (model.name, model.trained_by, model.threshold, model.device) == (
        "test-frozen",
        "pretrained",
        0.75,
        "cpu",
    )
    fingerprints = model.embedder.embed([np.zeros((32, 32, 3), dtype=np.uint8)])
    assert model.gallery.best_match(fingerprints[0]) == (None, 0)


def test_mine_model_switch_refuses_wrong_slot(package_folder):
    from zen_glasses.perception.matcher import ObjectMatcher

    with pytest.raises(ValueError, match="trained_by"):
        ObjectMatcher.load(package_folder, "trained", "cpu")


def test_security_upload_checks_matcher_refuses_checksum_mismatch(package_folder):
    from zen_glasses.perception.matcher import ObjectMatcher

    (package_folder / "model.safetensors").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        ObjectMatcher.load(package_folder, "untrained", "cpu")


def test_mine_model_switch_retains_exported_cosine_threshold_precision(package_folder):
    from json import dumps, loads

    from zen_glasses.perception.matcher import ObjectMatcher

    manifest_path = package_folder / "manifest.json"
    manifest = loads(manifest_path.read_text())
    # Float32 dot products used during export can slightly exceed a mathematical cosine of one.
    manifest["threshold"] = 1.00000012
    manifest_path.write_text(dumps(manifest))
    assert ObjectMatcher.load(package_folder, "untrained", "cpu").threshold == 1.00000012


@pytest.mark.parametrize(
    "field,replacement",
    [
        ("weights_sha256", "b" * 64),
        ("kind", "other"),
        ("backbone", "other"),
        ("image_size", 256),
        ("dim", 512),
        ("lora", {"rank": 8, "alpha": 8}),
    ],
)
def test_mine_model_switch_key_tracks_fingerprint_settings(field, replacement):
    from zen_glasses.perception.matcher import model_key

    manifest = {
        "weights_sha256": "a" * 64,
        "kind": "embedding_model",
        "backbone": "resnet18",
        "image_size": 224,
        "dim": 32,
        "unfreeze_blocks": 2,
        "lora": {"rank": 4, "alpha": 8},
        "name": "zen-ft",
        "threshold": 0.65,
    }
    original = model_key(manifest)
    same = {**manifest, "name": "new name", "threshold": 0.9, "unfreeze_blocks": "all"}
    assert original == model_key(dict(reversed(list(same.items()))))
    assert original != model_key({**manifest, field: replacement})
    assert len(original) == 64


def test_mine_model_switch_loaded_matcher_exposes_verified_model_key(package_folder):
    from zen_glasses.perception.matcher import ObjectMatcher

    first = ObjectMatcher.load(package_folder, "untrained", "cpu")
    second = ObjectMatcher.load(package_folder, "untrained", "cpu")
    assert first.model_key and first.model_key == second.model_key
