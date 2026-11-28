---

description: "Task list for task 105: rung 4, batch-hard mining"
---

# Tasks: Rung 4, batch-hard mining

**Input**: [plan.md](plan.md) (design decisions 1–3), [spec.md](spec.md)

**Tests**: MANDATORY and first; each is seen to FAIL before its code. Existing test functions are not edited.

- [x] T001 [P] `tests/unit/test_hardest_pairs.py`: build 2-D unit vectors at known angles (for example anchors at 0°, same-label pictures at 10° and 40°, other-label pictures at 25° and 90°), so the hardest positive (40°) and hardest negative (25°) are known by hand. Assert `hardest_pairs` returns those indices for each anchor. A label that appears once is skipped. An all-same-label batch makes `batch_hard_triplet_loss` return 0 without error, and `backward()` works.
- [x] T002 [P] `tests/unit/test_rung_configs.py`: `rung4.yaml` vs `rung3.yaml`, and `fake_rung4.yaml` vs `fake_rung3.yaml`, differ only in `rung`, `run_name`, `training.miner` (plan decision 3).

Run both; see them FAIL.

- [x] T003 `src/zen_glasses/models/losses.py`: `hardest_pairs` and the rewritten `batch_hard_triplet_loss` (plan decisions 1–2). `tests/unit/test_triplet_loss.py` passes unchanged.
- [x] T004 [P] `configs/rung4.yaml`, `configs/fake_rung4.yaml` (spec FR-002).
- [x] T005 `docs/README.md`: one line for rung 4. Run `make format`, `make check`, `make smoke` (wall time), `make security`, and by hand `make smoke` then `train --config configs/fake_rung4.yaml`. Report exact results. Do not commit.
