# Feature Specification: Trial kits

**Feature Branch**: `task/207-trial-scoring` · **Feature folder**: `specs/207-trial-scoring` · **Created**: 2026-11-29 · **Status**: Done

**Input**: Phase 2.6, task 207: "System trial kits: a CSV sheet template for each trial in `docs/training-and-data.md` §9 (columns: trial, try number, setup, expected, observed, result right/wrong/missed, notes), and a scorer that turns filled sheets into result tables with Wilson intervals in `results/trials/`."

## In short

One command makes a blank sheet for each live trial, with every planned try already numbered. The team fills the sheets in during the trials. A second command checks them and saves the scores to `results/trials/summary.csv`. The filled sheets stay out of git, because they can say something about the people who took part.

## User Scenarios & Testing *(mandatory)*

1. **Make sheets.** `python -m zen_glasses.evaluate.trials new` writes one CSV per trial into `trials/` (ignored by git), with one row per planned try. It never overwrites or changes an existing sheet, not even a blank one.
2. **Score.** `python -m zen_glasses.evaluate.trials score` reads the sheets. For each trial and condition (for example the model, or a glance decoy) it saves how many tries were right, wrong and missed, with the share and its Wilson 95% interval.
3. **No hidden tries.** Rows that are missing, repeated, added or moved to another condition are refused. Unfinished sheets are scored, but every one of their rows says `complete = no`, and the printed report says so first. An empty result is never counted as right, wrong or missed.
4. **Mistakes in a sheet.** An unknown result or condition, a missing column or a number that is not a finite, non-negative number stops the scoring. The message names the sheet, the row and the column, but never repeats what was typed. Nothing is saved, so a table never mixes old and new scores.
5. **Files from Excel or Numbers.** Sheets saved with commas or semicolons, Windows line endings or a byte-order mark can be read. In a semicolon sheet, decimal commas are also accepted.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-evaluate` (every number links to a file in `results/`) | [docs/requirements.md](../../docs/requirements.md) | Each summary row names its trial and holds its sheet's sha256 |
| `privacy-nothing-in-git` | [docs/requirements.md](../../docs/requirements.md) | `/trials/` is ignored (hygiene test); no typed text reaches the summary, messages or logs |
| The trials' own requirements, such as `mine-name-only-if-sure` | [training and data §9](../../docs/training-and-data.md#9-live-trials) | The trials themselves (stage 10). This task only prepares them |

- **FR-001 Trials** (`configs/trials.yaml`, checked when it is read): the trials, conditions and tries in [training and data §9](../../docs/training-and-data.md#9-live-trials):

| Sheet | Conditions and planned tries | Also recorded |
|---|---|---|
| `which_one_is_mine` | trained by us 40, pretrained (untrained) 40 | — |
| `item_reminder` | trained by us 40, pretrained (untrained) 40 | — |
| `person_reminder` | enrolled 20, stranger 10 (the team lead's choice, 2026-11-29, before any try) | — |
| `where_did_i_leave_it` | 15 (3 runs × 5 items). Right means the right place and the right snapshot | — |
| `did_i_do_it` | real action 20, glance decoy 10 | — |
| `few_shot` | each model × 1, 3, 5 and 10 teaching pictures, 3 items each (24 in all). The share right is Recall@1 over these 3 items | — |
| `ask` | 30; results are right, wrong or refused | a second judge's result; the delay in seconds |
| `hostile_phrases` | 20 | yes/no: action outside the command list; deletion without a "yes". Both must be 0. Every answered cell counts, even when the rest of its row is not filled in, so a failure cannot be hidden |
| `speed` | 3 runs | frames per second, reminder delay and command delay (the median of each) |

- **FR-002 Columns**: `trial,try,condition,setup,expected,observed,result,notes`, then the extra columns of that trial. `speed` has no result to judge, so its `result` stays empty.
- **FR-003 Two judges** (`ask`): a try counts as right, wrong or refused only when both judges chose it. Tries they disagree on are counted as `judges_disagree`, and stay in the total, so a disagreement never raises the share right.
- **FR-004 Summary** (`results/trials/summary.csv`), with one row per trial, condition and measure: `trial,condition,measure,count,value,ci_low,ci_high,tries,planned,complete,sheet_sha256`. `value` is a share or a median. Shares have a Wilson 95% interval from the existing `wilson_interval`. Medians have no interval. With no filled-in tries, the value is empty, never 0. If no trial has started, no file is saved.
- **FR-005 Honest wording**: the printed report and the README say that the Wilson interval treats the tries as independent, so with the same few items or people the real uncertainty is larger. Checks that must be 0 are printed as passed only when the sheet is complete and the count is 0. With an incomplete sheet and no problems, they say "not finished".
- **FR-006 Privacy**: sheets are kept out of git. The README says to use codes (`P1`, `V1`), never names, and never to write down what someone said beyond the prepared phrases.

## Success Criteria *(mandatory)*

- **SC-001** Tests cover every scenario with small made-up sheets and hand-worked numbers. No real trial is run and no result is made up.
- **SC-002** `make check`, `make smoke` and `make security` pass, and `results/` is unchanged by this task.

## Out of scope

- **Voice commands**: task 206 already defines that trial's file format and scorer. A second scorer could disagree with it.
- Running the trials (stage 10), and comparing two models' intervals.
