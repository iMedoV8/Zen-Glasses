import pytest
import torch

from zen_glasses.models.backbones import build_backbone, set_trainable
from zen_glasses.train.param_groups import backbone_param_groups


def _stand_in(unfreeze="all"):
    torch.manual_seed(0)
    backbone = build_backbone("stand_in", False, 32)
    set_trainable(backbone, unfreeze)
    return backbone


def _lr_of(groups, parameter):
    for group in groups:
        if any(p is parameter for p in group["params"]):
            return group["lr"]
    raise AssertionError("parameter not in any group")


def test_llrd_gives_each_depth_its_rate():
    backbone = _stand_in()
    n = len(backbone.blocks)
    groups = backbone_param_groups(backbone, base_lr=1e-4, decay=0.8)

    assert _lr_of(groups, backbone.patch_embed.proj.weight) == pytest.approx(1e-4 * 0.8**n)
    assert _lr_of(groups, backbone.cls_token) == pytest.approx(1e-4 * 0.8**n)
    for i, block in enumerate(backbone.blocks):
        weight = next(block.parameters())
        assert _lr_of(groups, weight) == pytest.approx(1e-4 * 0.8 ** (n - 1 - i))
    assert _lr_of(groups, backbone.norm.weight) == pytest.approx(1e-4)


def test_llrd_includes_every_trainable_parameter_once():
    backbone = _stand_in()
    groups = backbone_param_groups(backbone, base_lr=1e-4, decay=0.8)
    grouped = [p for group in groups for p in group["params"]]
    trainable = [p for p in backbone.parameters() if p.requires_grad]
    assert len(grouped) == len(trainable)
    assert {id(p) for p in grouped} == {id(p) for p in trainable}


def test_llrd_leaves_out_frozen_weights():
    backbone = _stand_in(unfreeze=2)
    groups = backbone_param_groups(backbone, base_lr=1e-4, decay=0.8)
    grouped = {id(p) for group in groups for p in group["params"]}
    assert id(backbone.blocks[0].attn.qkv.weight) not in grouped
    assert id(backbone.blocks[-1].attn.qkv.weight) in grouped
    assert all(group["params"] for group in groups)


def test_no_decay_gives_one_group_at_the_base_rate():
    backbone = _stand_in(unfreeze=2)
    groups = backbone_param_groups(backbone, base_lr=1e-5, decay=None)
    assert len(groups) == 1
    assert groups[0]["lr"] == 1e-5
    assert len(groups[0]["params"]) == sum(1 for p in backbone.parameters() if p.requires_grad)
