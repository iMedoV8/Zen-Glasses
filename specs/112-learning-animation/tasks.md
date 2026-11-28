---

description: "Task list for task 112: the watch-it-learn animation for the final model"
---

# Tasks: The "watch it learn" animation for the final model

**Input**: [plan.md](plan.md) (design decisions 1–5), [spec.md](spec.md)

**Tests**: MANDATORY and first; each is seen to FAIL before its code. Existing test functions are not edited.

- [x] T001 [P] `tests/unit/test_separation.py` (decision 3's table).
- [x] T002 [P] `tests/pipeline/test_animation_outputs.py`.

Run them; see them FAIL.

- [x] T003 `train/animation.py` (decisions 1–4).
- [x] T004 `app/app.py` "Watch it learn" tab (decision 5).
- [x] T005 `docs/README.md`: the animation command and its outputs. Run `make format`, `make check`, `make smoke` (wall time), `make security`; by hand, `make smoke` then the animation on `configs/fake.yaml`. Report exact results. Do not commit.
