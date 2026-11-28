"""Learning rates and mixed precision for fine-tuning."""

from contextlib import nullcontext
from math import cos, pi

import torch
from torch.optim.lr_scheduler import LambdaLR


def make_scheduler(optimizer, schedule_cfg, batches_per_epoch, epochs) -> LambdaLR:
    """Scale both learning rates together after each batch."""
    if schedule_cfg["kind"] == "constant":
        return LambdaLR(optimizer, lambda _: 1.0)

    warmup_steps = schedule_cfg["warmup_epochs"] * batches_per_epoch
    total_steps = epochs * batches_per_epoch

    def factor(step):
        if warmup_steps and step <= warmup_steps:
            return 0.1 + 0.9 * (step / warmup_steps)
        if step >= total_steps:
            return 0.0
        progress = (step - warmup_steps) / (total_steps - warmup_steps)
        return 0.5 * (1 + cos(pi * progress))

    return LambdaLR(optimizer, factor)


def autocast_context(device: torch.device, mode: str):
    """Return the precision context and whether requested bf16 was skipped."""
    if mode == "bf16" and device.type == "cuda" and torch.cuda.is_bf16_supported(including_emulation=False):
        return torch.autocast("cuda", dtype=torch.bfloat16), False
    return nullcontext(), mode == "bf16"
