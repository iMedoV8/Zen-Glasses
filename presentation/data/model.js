window.ZEN_MODEL = {
  "embed_dim": 128,
  "head": [
    {
      "in": 384,
      "layer": "Linear",
      "out": 384
    },
    {
      "features": 384,
      "layer": "BatchNorm1d"
    },
    {
      "layer": "ReLU"
    },
    {
      "in": 384,
      "layer": "Linear",
      "out": 128
    }
  ],
  "image_size": 224,
  "params": {
    "backbone": 21586944,
    "head": 197888,
    "trainable_last2": 3746816
  },
  "resnet18": {
    "features": 512,
    "params": 11505856
  },
  "vit": {
    "depth": 12,
    "dim": 384,
    "grid": 14,
    "heads": 6,
    "layer_scale": true,
    "mlp_hidden": 1536,
    "patch": 16,
    "patches": 196,
    "pool": "token",
    "positions": "RotaryEmbeddingDinoV3",
    "prefix_tokens": 5,
    "registers": 4,
    "timm_name": "vit_small_patch16_dinov3.lvd1689m"
  }
};
