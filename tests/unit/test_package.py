import hashlib
import json
import socket

import numpy as np
import pytest

from zen_glasses.export.package import export_frozen, write_package
from zen_glasses.models import package
from zen_glasses.models.backbones import build_backbone
from zen_glasses.models.embedder import Embedder, TorchEmbedder


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def reject_connection(*args, **kwargs):
        raise AssertionError("Package tests must run without the network")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)


@pytest.fixture
def frozen_package(tmp_path):
    model = build_backbone("stand_in", pretrained=False, image_size=32)
    folder = tmp_path / "package"
    write_package(
        folder,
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
    return folder, model


def test_package_round_trip(frozen_package):
    folder, model = frozen_package
    embedder, manifest = package.load_package(folder, "cpu")

    assert manifest == json.loads((folder / "manifest.json").read_text())
    assert manifest["name"] == "test-frozen"
    assert manifest["kind"] == "stand_in"
    assert manifest["trained_by"] == "pretrained"
    assert manifest["dim"] == model.num_features
    assert manifest["threshold"] == 0.75
    assert manifest["threshold_rule"] == "p5_correct_val"
    assert manifest["weights"] == "model.safetensors"
    assert (
        manifest["weights_sha256"] == hashlib.sha256((folder / manifest["weights"]).read_bytes()).hexdigest()
    )
    assert manifest["source_run"] == "runs/test"
    assert manifest["created_at"]

    assert isinstance(embedder, Embedder)
    assert embedder.name == manifest["name"]
    assert embedder.dim == model.num_features
    crops = list(np.random.default_rng(0).integers(0, 256, size=(2, 30, 40, 3), dtype=np.uint8))
    fingerprints = embedder.embed(crops)
    assert fingerprints.shape == (2, model.num_features)
    np.testing.assert_allclose(np.linalg.norm(fingerprints, axis=1), 1, atol=1e-6)
    original = TorchEmbedder(model, name="test-frozen", dim=model.num_features, image_size=32, device="cpu")
    np.testing.assert_allclose(fingerprints, original.embed(crops), atol=1e-6)


def test_security_upload_checks_package_checksum(frozen_package, monkeypatch):
    folder, _ = frozen_package
    weights = folder / "model.safetensors"
    contents = bytearray(weights.read_bytes())
    contents[-1] ^= 1
    weights.write_bytes(contents)

    def reject_load(*args, **kwargs):
        raise AssertionError("Verify the checksum before loading weights")

    monkeypatch.setattr(package, "load_file", reject_load)
    with pytest.raises(ValueError, match="checksum"):
        package.load_package(folder, "cpu")


@pytest.mark.parametrize("absolute", [False, True])
def test_package_refuses_a_weights_path_outside_the_folder(frozen_package, absolute):
    folder, _ = frozen_package
    outside = folder.parent / "outside.safetensors"
    (folder / "model.safetensors").rename(outside)
    manifest_path = folder / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["weights"] = str(outside) if absolute else "../outside.safetensors"
    manifest_path.write_text(json.dumps(manifest))

    with pytest.raises(ValueError, match="weights.*inside"):
        package.load_package(folder, "cpu")


def test_export_refuses_a_run_without_validation_scores(tmp_path):
    cfg = {"method": "frozen_knn", "run_dir": str(tmp_path)}
    out = tmp_path / "package"

    with pytest.raises(ValueError, match=r"scores\.json"):
        export_frozen(cfg, out=out)
    assert not out.exists()
