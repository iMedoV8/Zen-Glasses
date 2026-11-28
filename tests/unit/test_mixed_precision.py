from contextlib import nullcontext
from unittest.mock import Mock

import pytest
import torch

from zen_glasses.train.schedule import autocast_context


@pytest.mark.parametrize("native_bf16", [False, True])
def test_train_ladder_uses_bf16_only_with_native_cuda_support(monkeypatch, native_bf16):
    # Both GPUs can emulate bf16. Only one can run it natively.
    supports_bf16 = Mock(side_effect=lambda *, including_emulation=True: including_emulation or native_bf16)
    monkeypatch.setattr(torch.cuda, "is_bf16_supported", supports_bf16)
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)

    context, skipped = autocast_context(torch.device("cuda"), "bf16")

    assert isinstance(context, torch.autocast if native_bf16 else nullcontext)
    assert skipped is (not native_bf16)
    supports_bf16.assert_any_call(including_emulation=False)


def test_train_ladder_skips_bf16_on_cpu(monkeypatch):
    supports_bf16 = Mock()
    monkeypatch.setattr(torch.cuda, "is_bf16_supported", supports_bf16)

    context, skipped = autocast_context(torch.device("cpu"), "bf16")

    assert isinstance(context, nullcontext)
    assert skipped is True
    supports_bf16.assert_not_called()
