import pytest
import torch

from zen_glasses.train.schedule import make_scheduler


@pytest.fixture
def optimizer():
    return torch.optim.AdamW(
        [
            {"params": [torch.nn.Parameter(torch.zeros(1))], "lr": 1e-3},
            {"params": [torch.nn.Parameter(torch.zeros(1))], "lr": 1e-5},
        ]
    )


def test_cosine_schedule_warms_up_and_decays_for_both_groups(optimizer):
    scheduler = make_scheduler(optimizer, {"kind": "cosine", "warmup_epochs": 1}, 10, 5)
    expected = {0: (1e-4, 1e-6), 5: (5.5e-4, 5.5e-6), 10: (1e-3, 1e-5), 30: (5e-4, 5e-6)}

    for step in range(50):
        head, backbone = (group["lr"] for group in optimizer.param_groups)
        assert head / backbone == pytest.approx(100)
        if step in expected:
            assert (head, backbone) == pytest.approx(expected[step])
        optimizer.step()
        scheduler.step()

    assert [group["lr"] for group in optimizer.param_groups] == [0.0, 0.0]


def test_constant_schedule_preserves_both_rates(optimizer):
    scheduler = make_scheduler(optimizer, {"kind": "constant"}, 10, 5)

    for _ in range(50):
        assert [group["lr"] for group in optimizer.param_groups] == [1e-3, 1e-5]
        optimizer.step()
        scheduler.step()

    assert [group["lr"] for group in optimizer.param_groups] == [1e-3, 1e-5]


def test_cosine_schedule_without_warmup_starts_at_full_rate(optimizer):
    make_scheduler(optimizer, {"kind": "cosine", "warmup_epochs": 0}, 10, 5)

    assert [group["lr"] for group in optimizer.param_groups] == [1e-3, 1e-5]


def test_end_of_warmup_reaches_the_exact_base_rates(optimizer):
    scheduler = make_scheduler(optimizer, {"kind": "cosine", "warmup_epochs": 1}, 9, 5)

    for _ in range(9):
        optimizer.step()
        scheduler.step()

    assert [group["lr"] for group in optimizer.param_groups] == [1e-3, 1e-5]
