"""WiSE-FT weight blending for rung 6 (Decision 24): new = (1 - a) x original + a x trained."""

import json
import socket

import pytest
import torch

from zen_glasses.models.embedding import EmbeddingModel, load_trained
from zen_glasses.models.lora import LoRALinear


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def reject_connection(*args, **kwargs):
        raise AssertionError("Tests must not use the network.")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)


def _fake_run(tmp_path, *, lora=None):
    torch.manual_seed(5)
    model = EmbeddingModel(
        name="stand_in", pretrained=False, image_size=32, embed_dim=8, unfreeze_blocks=2, lora=lora
    )
    with torch.no_grad():
        for parameter in model.parameters():
            parameter.add_(torch.randn_like(parameter) * 0.1)
    run = tmp_path / "rung6_full"
    run.mkdir()
    torch.save(
        {
            "state_dict": model.state_dict(),
            "backbone_name": "stand_in",
            "pretrained": False,
            "embed_dim": 8,
            "unfreeze_blocks": 2,
            "lora": lora,
            "image_size": 32,
            "object_ids": ["a", "b"],
            "epoch": 3,
        },
        run / "best.pt",
    )
    model_cfg = {"unfreeze_blocks": 2, "embed_dim": 8, **({"lora": lora} if lora else {})}
    config = {
        "run_name": "rung6_full",
        "backbone": {"name": "stand_in", "pretrained": False},
        "model": model_cfg,
    }
    (run / "metadata.json").write_text(json.dumps({"config": config, "commit": "c" * 40}))
    (run / "scores.json").write_text(json.dumps({"recall_at_1": 0.5}))
    return run, model.eval()


def _original():
    from zen_glasses.export.blend import original_backbone

    state, identity = original_backbone("stand_in", 32)
    assert identity == "stand_in"
    return state


@pytest.mark.parametrize("alpha", [0.0, 0.5, 1.0])
def test_train_ladder_blend_mixes_only_the_backbone(tmp_path, alpha):
    from zen_glasses.export.blend import blend_run

    run, trained = _fake_run(tmp_path)
    out = blend_run(run, alpha)
    assert out.name == f"rung6_full_wise{round(alpha * 100):03d}"
    blended, checkpoint = load_trained(out, "cpu")
    original = _original()
    for name, tensor in blended.backbone.state_dict().items():
        if tensor.is_floating_point():
            expected = (1 - alpha) * original[name] + alpha * trained.backbone.state_dict()[name]
            torch.testing.assert_close(tensor, expected)
    for name, tensor in blended.head.state_dict().items():
        assert torch.equal(tensor, trained.head.state_dict()[name])
    record = json.loads((out / "blend.json").read_text())
    assert record["alpha"] == alpha and record["original_weights"] == "stand_in"
    assert record["source_run"] == "rung6_full" and len(record["source_best_sha256"]) == 64
    assert "blended with pretrained DINOv3" in record["trained_by"]
    assert not (out / "scores.json").exists()
    assert json.loads((out / "source_metadata.json").read_text())["commit"] == "c" * 40
    with pytest.raises(FileExistsError):
        blend_run(run, alpha)


def test_train_ladder_lora_is_merged_before_blending(tmp_path):
    from zen_glasses.export.blend import blend_run
    from zen_glasses.models.lora import merge_lora

    run, trained = _fake_run(tmp_path, lora={"rank": 4, "alpha": 8})
    images = torch.randn(3, 3, 32, 32)
    with torch.no_grad():
        before = trained(images)
        merge_lora(trained.backbone)
        assert not any(isinstance(m, LoRALinear) for m in trained.backbone.modules())
        torch.testing.assert_close(trained(images), before, atol=1e-5, rtol=1e-5)

    out = blend_run(run, 1.0)
    blended, checkpoint = load_trained(out, "cpu")
    assert checkpoint["lora"] is None
    assert "lora" not in json.loads((out / "metadata.json").read_text())["config"]["model"]
    with torch.no_grad():
        torch.testing.assert_close(blended(images), before, atol=1e-5, rtol=1e-5)


def test_train_ladder_blend_refuses_alpha_outside_zero_to_one(tmp_path):
    from zen_glasses.export.blend import blend_run

    run, _ = _fake_run(tmp_path)
    with pytest.raises(ValueError, match="alpha"):
        blend_run(run, 1.5)
