# Python interfaces: Shared model parts

> **In short.** The functions later tasks build on. Names and shapes here are a contract.

```python
# models/embedder.py
class Embedder(Protocol):
    name: str
    dim: int
    def embed(self, crops: list[np.ndarray]) -> np.ndarray: ...   # crops: RGB uint8 (H, W, 3); returns (n, dim) float32, rows of length 1

class TorchEmbedder:                                               # implements Embedder
    def __init__(self, model: nn.Module, *, name: str, dim: int, image_size: int, device) -> None: ...

# models/backbones.py
BACKBONES: dict[str, str]                                          # short name -> timm name
def build_backbone(name: str, pretrained: bool, image_size: int) -> nn.Module: ...   # no classifier; .num_features
def set_trainable(backbone: nn.Module, unfreeze_blocks: int | Literal["all"]) -> None: ...

# models/embedding.py
class ProjectionHead(nn.Module): ...                               # Linear -> BN -> ReLU -> Linear(embed_dim)
class EmbeddingModel(nn.Module):                                   # forward -> L2-normalised (n, embed_dim)
    def __init__(self, *, name, pretrained, image_size, embed_dim=128, unfreeze_blocks=2): ...
def load_backbone(name, pretrained, image_size) -> nn.Module: ...  # kept for task 001 callers; = build_backbone
def load_trained(run_dir, device) -> tuple[EmbeddingModel, dict]: ...

# common.py
class ConfigError(ValueError): ...
def check_config(cfg: dict) -> None: ...                           # called by load_config

# train/records.py
def split_fingerprint(paths: list[Path], root: Path) -> str: ...
def write_run_metadata(run_dir: Path, cfg: dict, device, splits: dict[str, list[Path]]) -> dict: ...

# train/runner.py
def train(cfg: dict, run_dir: Path | None = None) -> Path: ...    # returns the run folder; main() calls it
```

Command (unchanged): `uv run python -m zen_glasses.train --config configs/<file>.yaml`.
