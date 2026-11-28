import socket

import pytest
import torch

from zen_glasses.models.backbones import build_backbone
from zen_glasses.models.embedding import EmbeddingModel
from zen_glasses.models.lora import LoRALinear, apply_lora


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def reject_connection(*args, **kwargs):
        raise AssertionError("Tests must not use the network.")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)


def _stand_in():
    torch.manual_seed(0)
    return build_backbone("stand_in", False, 32)


def test_lora_starts_as_the_unchanged_model():
    backbone = _stand_in().eval()
    images = torch.randn(2, 3, 32, 32)
    with torch.no_grad():
        before = backbone(images)
    apply_lora(backbone, rank=4, alpha=8)
    with torch.no_grad():
        after = backbone.eval()(images)
    torch.testing.assert_close(after, before)


def test_lora_trains_only_its_matrices():
    backbone = _stand_in()
    wrapped = apply_lora(backbone, rank=4, alpha=8)
    assert wrapped == len(backbone.blocks)
    trainable = [name for name, p in backbone.named_parameters() if p.requires_grad]
    assert trainable
    assert all(name.endswith((".lora_a", ".lora_b")) for name in trainable)
    assert all(isinstance(block.attn.qkv, LoRALinear) for block in backbone.blocks)


@pytest.mark.parametrize("rank", [4, 8, 16])
def test_lora_trainable_count_grows_with_rank(rank):
    backbone = _stand_in()
    qkv = backbone.blocks[0].attn.qkv
    expected = len(backbone.blocks) * rank * (qkv.in_features + qkv.out_features)
    apply_lora(backbone, rank=rank, alpha=2 * rank)
    assert sum(p.numel() for p in backbone.parameters() if p.requires_grad) == expected


def test_lora_refuses_a_backbone_without_blocks():
    with pytest.raises(ValueError, match="transformer blocks"):
        apply_lora(build_backbone("resnet18", False, 32), rank=4, alpha=8)


def test_embedding_model_with_lora_trains_lora_and_head_only():
    model = EmbeddingModel(
        name="stand_in",
        pretrained=False,
        image_size=32,
        embed_dim=16,
        unfreeze_blocks=0,
        lora={"rank": 4, "alpha": 8},
    )
    names = [name for name, p in model.named_parameters() if p.requires_grad]
    assert any(name.startswith("head.") for name in names)
    backbone_names = [name for name in names if name.startswith("backbone.")]
    assert backbone_names and all(name.endswith((".lora_a", ".lora_b")) for name in backbone_names)
