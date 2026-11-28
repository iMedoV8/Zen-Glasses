# Implementation Plan: DINOv3-small as the main backbone

**Branch**: `task/113-dinov3-backbone` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

One new name in the backbone list, one new config check (picture size against patch size), the export names its package after the backbone, and the pretrained rung configs switch name. The documents change Decision 2. We know it works when the new tests pass offline and `make check` and `make smoke` stay green.

## Technical Context

**Language/Version**: Python 3.12, `uv` · **Dependencies**: timm 1.0.31 (already locked; has DINOv3) · **Testing**: pytest, network blocked, `pretrained: false` · **Constraints**: no weight download in tests; existing tests unchanged.

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| I. Documents are the source of truth | Decision 2 and every active document change in this pull request | Pass |
| II. Tests first | New backbone and config tests seen failing first | Pass |
| III. Honest experiments | Quick test "Backbone" still runs and both rows are reported; no numbers made here | Pass |
| IV. Privacy | No weights in git; hygiene case for `artifacts/dinov3-frozen/` | Pass |
| VI. Simple and plain | One dict entry and one size rule | Pass |

## Privacy and security: rules touched

| Rule (RULES.md section 2) | How this change touches it | Response | Test |
|---|---|---|---|
| Downloads and licences | New pretrained weights | Official timm copy of Meta's weights; licence read and summarised in [research.md](research.md) R4 | `test_dinov3_builds_without_network` |
| Nothing personal or secret in git | New package folder | `artifacts/` is ignored; hygiene case added | `test_repo_hygiene` |

**Second review needed**: no.

## Experiment integrity

| Question | Answer |
|---|---|
| Rungs changed | 1–8 now start from DINOv3-small; rung 0 unchanged |
| Splits | Unchanged |
| Leak risk | None added |
| Baseline to beat | Each rung still compares with the rung before on the same backbone; quick test "Backbone" reports DINOv2-small vs DINOv3-small on validation |

## Performance

Speed target "one rung trains in under 3 hours": DINOv3-small at 224 has 196 tokens against DINOv2-small's 256, so it should not be slower; measured in quick test "Training time".

## Project Structure

```text
src/zen_glasses/models/backbones.py   # + dinov3_small, CLS-token output, PATCH_SIZES
src/zen_glasses/common.py             # image_size must be a multiple of the patch size
src/zen_glasses/export/package.py     # package name and default folder from the backbone
src/zen_glasses/models/package.py     # docstring only
configs/rung1..rung8.yaml, configs/rung5/*.yaml, configs/rung6/*.yaml   # dinov3_small
tests/unit/test_backbones.py, tests/unit/test_config_check.py, tests/pipeline/test_zen_ft_export.py (new cases only)
tests/test_repo_hygiene.py            # one new case
docs/: design.md (Decision 2), training-and-data.md, README.md, system.md, requirements.md, implementation-plan.md; AGENTS.md (tech row)
```

## Who does what

Spec, plan, tasks and documents: orchestrator (Claude Code). Code and tests: Codex (`gpt-6.2-sol`, high). Review, gate, commit, PR: orchestrator.
