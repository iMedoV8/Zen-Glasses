# Plan: The technical version of the deck

## How it is built

| Part | Where |
|---|---|
| Model facts | `presentation/tools/model_facts.py` builds the model with `pretrained=False` and writes `presentation/data/model.js` |
| Configs, splits, run details | `presentation/tools/export_numbers.py` adds `recipes` (the config each rung's number came from), `configs`, `splits` (pictures, products, sessions, objects; the room-photo counts) and `runs` (config, commit, device per score) to `data/numbers.js` |
| Technical slides | `presentation/slides/tech.js`: `splits`, `arch`, `recipe` (with the how-we-choose strip) |
| Rung slides | `presentation/slides/rungs.js`: one template (`rungPage`), nine slides `rung0` … `rung8`; the proofs of the old grouped slides are reused |
| Ladder | `presentation/slides/act1.js`: `ladderMap` (greyed out) and `ladder` (the recap) |
| Order, speakers, notes | `presentation/content/slides.js` |
| Print in chunks | `index.html?print&pages=6-9` (29 slides are taller than Chrome's one-screenshot limit) |

## Rules touched

- **Privacy:** none new. The rung 7 kettle pictures stay git-ignored and off the public copy.
- **Experiments:** validation numbers only; test sets are never opened. Single runs and 3-seed means are labelled; rung 7's missing folds are said in the notes.
- **Speed targets:** none (the deck is not the app).
