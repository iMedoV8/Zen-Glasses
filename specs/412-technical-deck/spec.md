# Feature Specification: The technical version of the deck

**Feature Branch**: `task/412-technical-deck` · **Feature folder**: `specs/412-technical-deck` · **Created**: 2026-12-11 · **Status**: Built, waiting for review

**Input**: "Change the structure of the presentation. Add the story of the training with technical details: we will discuss it with the TA, in depth. A slide for each rung, and a slide that explains the whole architecture of our model, AdamW and all the techniques we used, while keeping the slides that explain our features."

**The team lead's decisions, 2026-12-11** (from the planning interview, before any code):
1. No fixed length: it is a discussion with the TA.
2. Story first: opening, then the training story, then the six demos, then evaluation, where it fails, privacy and the close.
3. Four technical slides: data and splits, model architecture, training recipe, tuning and validation (tuning later folded into the recipe, decision 10).
4. One slide per rung, 0 to 8, on one template; the three "three rungs per slide" slides go.
5. The ladder chart appears twice: a greyed-out map before rung 0 and the full recap after rung 8.
6. The simple "The data" slide stays; the dense data slide follows it.
7. "Watch it learn" moves to after rung 8.
8. Speakers: even thirds by minutes, in back-to-back blocks.
9. After the first stills: **simpler**. Same facts, plain words, **no maths equations**. Name the techniques (triplet loss, batch-hard mining, LLRD, LoRA, WiSE-FT) in plain sentences.
10. The tuning slide is removed; its facts (search, folds, seeds, test opened once) move into the training recipe slide as one strip. The rung 1 slide and the ladder recap change speaker to keep the thirds even.
11. The ladder recap is slide 17, right after rung 8; Watch it learn follows it.
12. "Ask about what I see" is archived (12 Dec): out of the talk, kept in `ZEN_ARCHIVED` so it can come back.

## In short

The deck grows from 18 to 27 slides (about 29 minutes). The training story now runs data and splits → the model → the recipe and how settings are chosen → one slide per rung → the ladder recap → Watch it learn. Every number on the new slides is read from a file: `results/`, the rung configs in `configs/`, the split lists in `splits/`, or the model code. Nothing is typed in by hand.

## Requirements

- **FR-001** 27 slides in the order above; text, speakers and notes in `presentation/content/slides.js`.
- **FR-002** Each rung slide shows: what changed from the rung before (read from the two configs), the score with its change and, where computed, its 95% interval, one proof, the idea in plain words (no equations), the key settings, and where the run came from (config, device, seeds).
- **FR-003** The architecture slide reads its numbers (patch size, tokens, blocks, heads, widths, parameter counts) from the model code, without downloading weights.
- **FR-004** Pretrained vs trained by us is shown on every rung slide (the model strip and the "trained by" readout).
- **FR-005** Only validation numbers; no test set is opened. Single runs and 3-seed means are labelled.

## Success criteria

- **SC-001** All 27 slides play forward and back with no console errors.
- **SC-002** The PDF has 27 pages.
- **SC-003** The tests in `tests/test_presentation_numbers.py` and `tests/test_presentation_model_facts.py` pass: every exported config value, split size and model fact matches its source.
