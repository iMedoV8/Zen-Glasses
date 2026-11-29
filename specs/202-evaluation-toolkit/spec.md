# Feature Specification: The evaluation toolkit

**Feature Branch**: `task/202-evaluation-toolkit` · **Feature folder**: `specs/202-evaluation-toolkit` · **Created**: 2026-11-29 · **Status**: Done

**Input**: Phase 2.3, task 202: "Evaluation toolkit in `src/zen_glasses/evaluate/` (`train-evaluate`): Recall@1, Recall@5, MAP@R, lookalike Recall@1 (gallery limited to the query's group), a 95% percentile bootstrap over queries (1,000 resamples), a paired bootstrap of the Recall@1 difference between two models, Wilson intervals for trial shares, and writing `results/ladder_summary.csv` […]. Tests check tiny examples worked out by hand. Command: `uv run python -m zen_glasses.evaluate --run runs/<run> --split val`. Scoring a test split needs an explicit `--final` flag and writes a log line saying the test set was used, by which run, and when (`train-tune-on-validation`)."

**Team lead's decision, 2026-11-29**: report **both** intervals. The one that redraws whole products (or items) is used for every conclusion. The one that redraws single pictures is shown next to it. This settles the difference between `training-and-data.md` §8 (pictures) and the quick test "Backbone" (products).

## In short

One command scores a finished run and saves its scores with two 95% intervals. With `--against`, it also says whether the run is better or worse than another one, or that there is no clear difference. The test set needs `--final`, targets committed to git first, and a setting that has not been scored on it before. Each use is written down **before** any scoring starts.

## User Scenarios & Testing *(mandatory)*

1. **Score.** `python -m zen_glasses.evaluate --run runs/rung1 --split val` prints and saves Recall@1, Recall@5 and MAP@R (and lookalike Recall@1 when the config has lookalike groups), each with both intervals. Recall@1 and Recall@5 match the run's own `scores.json`. Running it again replaces the run's validation rows instead of adding more.
2. **Compare.** `--against runs/rung1` reports the difference in Recall@1 on the same pictures, with both intervals. The product interval decides: above 0 "better", below 0 "worse", otherwise "no clear difference". It refuses runs that were not scored on the same split and the same pictures. It reads saved results and never scores the other run again.
3. **Protect the test set.** `--split test` without `--final` stops before any test picture or test list is opened. With `--final` it also stops, before any test picture is opened, when: git has uncommitted or untracked files; `results/targets.md` is missing, empty or not committed; the run's validation score cannot be reproduced; or this setting and seed were scored before. Otherwise it writes the use to `results/test_set_uses.csv`, makes sure it is on disk, and only then opens the test pictures. If it crashes after that, the use still counts.
4. **Changed files.** A split file whose sha256 is not the one the run recorded is refused.
5. **Old command.** `--config …` (the prototype's baselines) scores validation only. It can no longer read the test split.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-evaluate` (scores and intervals) | [docs/requirements.md](../../docs/requirements.md) | Hand-worked tests; the real rung 1 validation run |
| `train-tune-on-validation` | [docs/requirements.md](../../docs/requirements.md) | Tests of every refusal, the record written first, and a crash after it |
| `repeat-run-records` | [docs/requirements.md](../../docs/requirements.md) | Each evaluation saves its commit, versions, device, seed and file hashes |

- **FR-001 Scores** (`evaluate/retrieval.py`), one value per query. *Leave-one-out* (SOP): each picture searches all the others; products with one picture are left out and counted. *Gallery* (our data): the same rule as the existing validation score (an item scores its best example); a query whose item is not in the gallery counts as wrong. MAP@R follows Musgrave et al.: R is the number of other pictures of the same product (or the gallery's pictures of the item). Ties are broken as in the existing Recall@K code, so the numbers match. Large sets are scored in blocks.
- **FR-002 Lookalike Recall@1**: the gallery holds only the items of the query's lookalike group. Only queries from groups with at least 2 items count, and their number is reported. With no such groups, no score is written (never 0 or 1 by default).
- **FR-003 Intervals** (`evaluate/intervals.py`): 95% percentile bootstrap, 1,000 resamples, seed 0, recorded. *Products*: draw whole products or items with replacement, each with all of its queries, and take the mean over all drawn queries. *Pictures*: draw queries. The paired bootstrap uses the same draw for both models. With fewer than 2 products (or pictures) there is no interval: it is left empty, never made up. Wilson 95% interval for trial shares.
- **FR-004 Models** (`evaluate/runs.py`): rebuild a run from its saved `metadata.json`: fine-tuned (`best.pt`), frozen, and linear probe. The probe is fitted again with its saved settings, because its weights were not saved. The run folder's own files are never changed; everything goes into `runs/<run>/eval/<test set>/` (`scores.json`, `per_query.csv`). Before any result is written, validation Recall@1 must be within 0.005 of the run's `scores.json` (the ±0.5 points of `repeat-run-records`).
- **FR-005 Summary**: `results/ladder_summary.csv` gets new columns at the end, so existing readers keep working: `rung,test_set,metric,value,ci_low,ci_high,run,ci_low_pictures,ci_high_pictures,trained_by,products,queries`. `ci_low` and `ci_high` are the product interval. `trained_by` is `pretrained`, `us (from pretrained weights)` or `us (from random weights)`. `test_set` says exactly which split it is, for example `sop_v1/val`. A difference is its own row: metric `recall_at_1_difference`, run `<run> vs <other>`. Fake runs (fake data, stand-in models, or random weights that nobody trained) cannot write into the repository's `results/` folder; `--out` sets another folder. Rung 0 is real: we train it from random weights. When a run's validation score changes, its old comparisons are removed.
- **FR-006 Test uses**: one setting means the same config apart from its name, folders and seed. For each rung, one setting may be scored on each test set, once per seed (the final setting uses seeds 0, 1 and 2). Other seeds are refused. Rungs 5 and 6 report every variant, so each variant counts as its own setting there, up to the 5 losses and 10 variants we planned. Test rows in the summary are never replaced. Problems with saving are looked for **before** the use is recorded. `--final` cannot be combined with `--against`: saved test results are compared afterwards, without opening the test set. Fake runs can never use the record. The toolkit also has to start on Windows, because rung 3's weights are only on the Legion laptop.

## Success Criteria *(mandatory)*

- **SC-001** Tests cover every scenario, with hand-worked numbers. They use fake data only, and no test opens a real test split.
- **SC-002** On the real saved **validation** runs, the toolkit gives the scores already reported for rungs 1 and 2, and an interval close to the quick test "Backbone" (DINOv3-small minus DINOv2-small: +5.9 points, products, +5.0 to +6.8).
- **SC-003** `make check`, `make smoke` (which now also runs the toolkit on fake data) and `make security` pass.

## Out of scope

Scoring any real test set (task 210); results by condition, the few-shot curve, time per picture and trained weights (210); new training runs.
