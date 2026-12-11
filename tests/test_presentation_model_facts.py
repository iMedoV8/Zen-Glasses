"""The deck's architecture slide reads its numbers from the model code, never typed by hand."""

import importlib.util
import json
from pathlib import Path

from zen_glasses.models.embedding import EmbeddingModel

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "presentation/tools/model_facts.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("model_facts", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def count(module, trainable=False):
    return sum(p.numel() for p in module.parameters() if p.requires_grad or not trainable)


def test_presentation_model_facts_match_the_code():
    facts = load_tool().facts()
    model = EmbeddingModel(
        name="dinov3_small", pretrained=False, image_size=224, embed_dim=128, unfreeze_blocks=2
    )
    vit = model.backbone
    assert facts["vit"]["timm_name"] == "vit_small_patch16_dinov3.lvd1689m"
    assert facts["vit"]["patch"] == 16 and facts["vit"]["grid"] == 14 and facts["vit"]["patches"] == 196
    assert facts["vit"]["prefix_tokens"] == vit.num_prefix_tokens == 5
    assert facts["vit"]["registers"] == 4
    assert facts["vit"]["dim"] == 384 and facts["vit"]["depth"] == len(vit.blocks) == 12
    assert facts["vit"]["heads"] == vit.blocks[0].attn.num_heads
    assert facts["vit"]["mlp_hidden"] == vit.blocks[0].mlp.fc1.out_features
    assert facts["params"]["backbone"] == count(vit)
    assert facts["params"]["head"] == count(model.head)
    assert facts["params"]["trainable_last2"] == count(model, trainable=True)
    assert facts["embed_dim"] == 128
    resnet = EmbeddingModel(
        name="resnet18", pretrained=False, image_size=224, embed_dim=128, unfreeze_blocks="all"
    )
    assert facts["resnet18"]["params"] == count(resnet)
    assert facts["resnet18"]["features"] == resnet.backbone.num_features


def test_presentation_model_facts_file_is_current():
    raw = (ROOT / "presentation/data/model.js").read_text(encoding="utf-8")
    prefix = "window.ZEN_MODEL = "
    assert raw.startswith(prefix) and raw.endswith(";\n")
    assert json.loads(raw[len(prefix) : -2]) == load_tool().facts()
