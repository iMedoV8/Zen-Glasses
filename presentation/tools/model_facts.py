"""Read the architecture numbers for the deck from the model code (no weights are downloaded).

Run with: uv run python presentation/tools/model_facts.py
"""

import json
from pathlib import Path

from zen_glasses.models.backbones import BACKBONES, PATCH_SIZES
from zen_glasses.models.embedding import EmbeddingModel

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "presentation/data/model.js"
IMAGE_SIZE, EMBED_DIM = 224, 128


def count(module, trainable=False):
    return sum(p.numel() for p in module.parameters() if p.requires_grad or not trainable)


def describe(layer):
    """One head layer as the slide shows it, e.g. {"layer": "Linear", "in": 384, "out": 128}."""
    entry = {"layer": type(layer).__name__}
    if hasattr(layer, "in_features"):
        entry.update({"in": layer.in_features, "out": layer.out_features})
    elif hasattr(layer, "num_features"):
        entry["features"] = layer.num_features
    return entry


def facts():
    model = EmbeddingModel(
        name="dinov3_small", pretrained=False, image_size=IMAGE_SIZE, embed_dim=EMBED_DIM, unfreeze_blocks=2
    )
    vit, block = model.backbone, model.backbone.blocks[0]
    grid = IMAGE_SIZE // PATCH_SIZES["dinov3_small"]
    resnet = EmbeddingModel(
        name="resnet18", pretrained=False, image_size=IMAGE_SIZE, embed_dim=EMBED_DIM, unfreeze_blocks="all"
    )
    return {
        "image_size": IMAGE_SIZE,
        "embed_dim": EMBED_DIM,
        "vit": {
            "timm_name": BACKBONES["dinov3_small"],
            "patch": PATCH_SIZES["dinov3_small"],
            "grid": grid,
            "patches": grid * grid,
            "prefix_tokens": vit.num_prefix_tokens,
            "registers": vit.num_prefix_tokens - 1,
            "dim": vit.embed_dim,
            "depth": len(vit.blocks),
            "heads": block.attn.num_heads,
            "mlp_hidden": block.mlp.fc1.out_features,
            "positions": type(vit.rope).__name__ if getattr(vit, "rope", None) is not None else "learned",
            "layer_scale": getattr(block, "gamma_1", None) is not None,
            "pool": vit.global_pool,
        },
        "head": [describe(layer) for layer in model.head],
        "params": {
            "backbone": count(vit),
            "head": count(model.head),
            "trainable_last2": count(model, trainable=True),
        },
        "resnet18": {"params": count(resnet), "features": resnet.backbone.num_features},
    }


def main():
    text = json.dumps(facts(), indent=2, sort_keys=True)
    OUT.write_text(f"window.ZEN_MODEL = {text};\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
