from contextlib import nullcontext

import pytest
import torch

from zen_glasses.train.schedule import autocast_context


@pytest.mark.parametrize(("mode", "skipped"), [("bf16", True), ("none", False)])
def test_cpu_autocast_returns_noop_and_reports_skipped_bf16(mode, skipped):
    context, bf16_skipped = autocast_context(torch.device("cpu"), mode)

    assert isinstance(context, nullcontext)
    assert bf16_skipped is skipped
