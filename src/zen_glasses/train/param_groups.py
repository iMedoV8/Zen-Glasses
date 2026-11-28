"""Layer-wise learning-rate decay (LLRD): early blocks learn more slowly than later ones.

With decay ``d`` and ``n`` blocks, block ``i`` (counting from 0) gets ``lr * d ** (n - 1 - i)``.
The patch embedding and position tokens sit below block 0 and get ``lr * d ** n``. The final
norm and anything else on top keep ``lr``. Without decay, all weights share ``lr``.
"""

from torch import nn

_EMBEDDING_PREFIXES = ("patch_embed.", "cls_token", "pos_embed", "reg_token")


def _depth(name: str, n_blocks: int) -> int:
    """0 for the embeddings, i + 1 for block i, n + 1 for everything on top."""
    if name.startswith(_EMBEDDING_PREFIXES):
        return 0
    if name.startswith("blocks."):
        return int(name.split(".")[1]) + 1
    return n_blocks + 1


def backbone_param_groups(backbone: nn.Module, base_lr: float, decay: float | None) -> list[dict]:
    """Optimiser groups for the trainable backbone weights."""
    trainable = [(name, p) for name, p in backbone.named_parameters() if p.requires_grad]
    if decay is None:
        return [{"params": [p for _, p in trainable], "lr": base_lr}]

    n_blocks = len(backbone.blocks)
    by_depth: dict[int, list] = {}
    for name, parameter in trainable:
        by_depth.setdefault(_depth(name, n_blocks), []).append(parameter)
    return [
        {"params": params, "lr": base_lr * decay ** max(n_blocks - depth, 0)}
        for depth, params in sorted(by_depth.items())
    ]
