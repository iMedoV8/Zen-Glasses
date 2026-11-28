"""Build the supported image backbones and choose which parts to train."""

from typing import Literal

from torch import nn

BACKBONES = {
    "resnet18": "resnet18",
    "dinov2_small": "vit_small_patch14_dinov2.lvd142m",
    "dinov3_small": "vit_small_patch16_dinov3.lvd1689m",
    "stand_in": "vit_tiny_patch16_224",
}

# Pixels per side of one picture square; the picture size must be a multiple of it.
PATCH_SIZES = {"dinov2_small": 14, "dinov3_small": 16, "stand_in": 16}


def short_name(name: str) -> str:
    """The short name for a short or timm backbone name (unknown names come back unchanged)."""
    return next((short for short, timm_name in BACKBONES.items() if name in (short, timm_name)), name)


def build_backbone(name: str, pretrained: bool, image_size: int) -> nn.Module:
    """Build a backbone without its classifier, using a short or timm name."""
    timm_name = BACKBONES.get(name, name)
    if timm_name not in BACKBONES.values():
        raise ValueError(f"Unknown backbone {name!r}. Choose from {', '.join(BACKBONES)}.")
    if timm_name == BACKBONES["stand_in"] and pretrained:
        raise ValueError("stand_in requires pretrained=False.")

    import timm

    options = {} if timm_name == BACKBONES["resnet18"] else {"img_size": image_size}
    if timm_name == BACKBONES["dinov3_small"]:
        options["global_pool"] = (
            "token"  # the CLS token, as for DINOv2 (timm's DINOv3 default is the average)
        )
    return timm.create_model(timm_name, pretrained=pretrained, num_classes=0, **options)


def set_trainable(backbone: nn.Module, unfreeze_blocks: int | Literal["all"]) -> None:
    """Train all parameters, or just the last ViT blocks and final norm."""
    if unfreeze_blocks == "all":
        backbone.requires_grad_(True)
        return
    if type(unfreeze_blocks) is not int or unfreeze_blocks < 0:
        raise ValueError('unfreeze_blocks must be an integer >= 0 or "all".')
    if unfreeze_blocks and not hasattr(backbone, "blocks"):
        raise ValueError('This backbone has no transformer blocks. Use 0 or "all".')

    backbone.requires_grad_(False)
    if unfreeze_blocks:
        backbone.blocks[-unfreeze_blocks:].requires_grad_(True)
        backbone.norm.requires_grad_(True)
