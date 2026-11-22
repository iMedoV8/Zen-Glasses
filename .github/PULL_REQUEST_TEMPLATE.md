<!-- One change per pull request. Read RULES.md §7 first. -->

## What changed

<!-- Two or three sentences, in your own words: the problem and what this does about it. -->

Spec: `specs/NNN-name/` <!-- or "none: small fix" -->

Fixes #

## How it was tested

<!-- The result of the local gate, and anything you checked by hand. -->

- [ ] `make check` passes
- [ ] `make security` passes

## Experiment (training or evaluation changes only)

<!-- Delete this section if no model was trained or evaluated. -->

- Ladder rung:
- Config and seeds: `configs/...`
- Splits used (and confirmation the test set was not used for tuning):
- Numbers before → after (Recall@1, Recall@5, MAP@R, with 95% CI):

## Not tested

<!-- Say plainly what you could not run or check. -->

## Rules and performance

- Privacy and security rules touched (`RULES.md` §3): <!-- or "none" -->
- Performance targets touched (`RULES.md` §5), with the number before and after: <!-- or "none" -->

## Screenshots

<!-- For a screen change: the headset view and the audience view. -->

## Reversible?

<!-- Can this be undone by reverting the commit? What could break? -->

## Coding agent

<!-- Did you use one? Which, and for how much of the change? You are responsible for every line. -->
