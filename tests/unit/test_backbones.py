import socket

import pytest
import torch
from torch import nn

from zen_glasses.models.backbones import build_backbone, set_trainable
from zen_glasses.models.embedding import EmbeddingModel, ProjectionHead, load_trained
from zen_glasses.models.lora import LoRALinear, apply_lora
from zen_glasses.train.param_groups import backbone_param_groups


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def reject_connection(*args, **kwargs):
        raise AssertionError("Model tests must run without a network connection.")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)


@pytest.mark.parametrize(("name", "features"), [("resnet18", 512), ("stand_in", 192), ("dinov3_small", 384)])
def test_backbones_build_without_network(name, features):
    assert build_backbone(name, False, 64).num_features == features


def test_unknown_backbone_lists_the_supported_names():
    with pytest.raises(ValueError) as error:
        build_backbone("unknown", False, 64)
    for name in ("resnet18", "dinov2_small", "stand_in"):
        assert name in str(error.value)


def test_dinov3_uses_cls_token():
    vit = build_backbone("dinov3_small", False, 64).eval()
    assert vit.global_pool == "token"
    with torch.inference_mode():
        assert vit(torch.zeros(2, 3, 64, 64)).shape == (2, 384)


def test_dinov3_training_styles():
    vit = build_backbone("dinov3_small", False, 64)
    set_trainable(vit, 2)
    expected = set(vit.blocks[-2:].parameters()) | set(vit.norm.parameters())
    assert {parameter for parameter in vit.parameters() if parameter.requires_grad} == expected

    set_trainable(vit, "all")
    groups = backbone_param_groups(vit, 1.0, 0.9)
    lowest = min(groups, key=lambda group: group["lr"])
    lowest_ids = {id(parameter) for parameter in lowest["params"]}
    for name in ("cls_token", "reg_token", "patch_embed.proj.weight"):
        assert id(vit.get_parameter(name)) in lowest_ids

    lora_vit = build_backbone("dinov3_small", False, 64)
    assert apply_lora(lora_vit, 4, 8.0) == 12
    assert all(isinstance(block.attn.qkv, LoRALinear) for block in lora_vit.blocks)


def test_stand_in_refuses_pretrained_weights():
    with pytest.raises(ValueError, match="stand_in.*pretrained"):
        build_backbone("stand_in", True, 64)


def test_only_last_two_vit_blocks_and_final_norm_are_trainable():
    vit = build_backbone("stand_in", False, 64)
    set_trainable(vit, 2)
    expected = set(vit.blocks[-2:].parameters()) | set(vit.norm.parameters())
    assert {parameter for parameter in vit.parameters() if parameter.requires_grad} == expected

    set_trainable(vit, 0)
    assert not any(parameter.requires_grad for parameter in vit.parameters())


def test_resnet_can_train_all_parameters_but_has_no_transformer_blocks():
    resnet = build_backbone("resnet18", False, 64)
    set_trainable(resnet, 0)
    set_trainable(resnet, "all")
    assert all(parameter.requires_grad for parameter in resnet.parameters())
    with pytest.raises(ValueError, match="0.*all"):
        set_trainable(resnet, 2)


def test_projection_head_has_the_documented_layers_and_output_size():
    head = ProjectionHead(192, 128)
    layers = [type(layer) for layer in head.modules() if layer is not head]
    assert layers == [nn.Linear, nn.BatchNorm1d, nn.ReLU, nn.Linear]
    assert head(torch.zeros(2, 192)).shape == (2, 128)


def test_resnet_embeddings_have_unit_length():
    model = EmbeddingModel(name="resnet18", pretrained=False, image_size=64, unfreeze_blocks="all").eval()
    with torch.inference_mode():
        embeddings = model(torch.ones(2, 3, 64, 64))
    assert embeddings.shape == (2, 128)
    torch.testing.assert_close(embeddings.norm(dim=1), torch.ones(2))


def test_load_trained_rebuilds_checkpoint_without_pretrained_download(tmp_path):
    model = EmbeddingModel(name="resnet18", pretrained=False, image_size=64, unfreeze_blocks="all").eval()
    checkpoint = {
        "state_dict": model.state_dict(),
        "backbone_name": "resnet18",
        "pretrained": True,
        "unfreeze_blocks": "all",
        "embed_dim": 128,
        "image_size": 64,
        "object_ids": ["bottle"],
        "epoch": 1,
        "threshold": 0.5,
    }
    torch.save(checkpoint, tmp_path / "best.pt")

    loaded, saved = load_trained(tmp_path, "cpu")

    inputs = torch.ones(2, 3, 64, 64)
    with torch.inference_mode():
        torch.testing.assert_close(loaded(inputs), model(inputs))
    assert saved["pretrained"] is True


def test_load_trained_explains_that_old_checkpoints_need_retraining(tmp_path):
    torch.save({"state_dict": {}}, tmp_path / "best.pt")
    with pytest.raises(ValueError, match="task 001.*train"):
        load_trained(tmp_path, "cpu")
