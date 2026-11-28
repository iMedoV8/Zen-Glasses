---

description: "Task list for task 107: rung 5, comparing five losses"
---

# Tasks: Rung 5, comparing five losses

**Input**: [plan.md](plan.md) (design decisions 1–5), [spec.md](spec.md). `pytorch-metric-learning` is already installed and locked by the orchestrator; do not edit `pyproject.toml` or `uv.lock`.

**Tests**: MANDATORY and first; each is seen to FAIL before its code. Existing test functions are not edited, with one allowed exception: if an existing parametrize row in `tests/unit/test_config_check.py` expects a loss that this task builds (for example `arcface`) to be refused as "not built yet", change only that row to an unknown loss name (for example `circle`), so a refusal is still tested. New config keys are optional where the plan says so, so inline test configs keep working.

## Phase 1: Tests first

- [x] T001 [P] `tests/unit/test_loss_factory.py` (plan decision 1).
- [x] T002 [P] `tests/unit/test_triplet_crosscheck.py` (plan decision 4).
- [x] T003 [P] `tests/unit/test_rung5_configs.py` (plan decision 5; spec US2 scenario 2).
- [x] T004 New config-check functions in `tests/unit/test_config_check.py`: five loss names accepted; `loss_params` keys checked per loss; `miner` must be `none` for non-triplet losses; `arcface` needs `lr.loss`.
- [x] T005 `tests/pipeline/test_rung5_fake.py`: a short fake run (CPU, stand-in, `image_size` 32, 1 epoch) for **each of the five losses** (parametrized), from `configs/fake_rung4.yaml` with overrides. In `test_loss_factory.py` also check that an ArcFace margin of 28.6 in the config reaches the library as `math.radians(28.6)`.

Run them; see them FAIL.

## Phase 2: Code

- [x] T006 `models/losses.py`: `LossBundle`, `make_loss` (decision 1).
- [x] T007 `common.py`: config-check additions (decisions 1–2, FR-002).
- [x] T008 `train/runner.py`: two views and the loss-parameter group (decision 3).
- [x] T009 [P] `configs/rung5/*.yaml` (decision 5).

## Phase 3: Polish

- [x] T010 `docs/README.md`: one line for rung 5. Run `make format`, `make check`, `make smoke` (wall time), `make security`; by hand, a short fake run with `loss: multi_similarity`. Report exact results. Do not commit.
