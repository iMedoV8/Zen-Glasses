# Tasks: Presentation deck

Tests come before the code they check; each is shown failing first. Order follows the cut order: if time runs out, the last tasks get the flat version.

- [x] T001 Six-style sampler, published privately for the team lead to choose (`presentation/sampler/index.html`).
- [x] T002 The team lead picks a style; record it at the top of spec.md.
- [x] T003 *(Codex)* Tests, then `presentation/tools/export_numbers.py`: every value comes from a `results/*.csv` row; missing rungs are "not yet measured"; the same input gives the same bytes.
- [x] T004 *(Codex)* Tests, then `presentation/tools/export_fingerprints.py` with a tiny stand-in model: no test-split file is opened, one map is fitted over all states, it is seeded and deterministic. Then one real run on the laptop.
- [x] T005 Engine: the stage, beats, keys (S N O F R B M), presenter window, notes, overview, reduced motion, vendored libraries and fonts, `content/slides.js` with all 17 slides and their notes.
- [x] T006 Set piece 1: the four-bottles opener (slide 1).
- [x] T007 Set piece 2: Watch it learn from `fingerprints.json` (slide 5).
- [x] T008 Set piece 3: the ladder and the moved-item check from `numbers.json` (slides 6, 7 and 14).
- [x] T009 Re-enactments for slides 8–13, each labelled "replay", with the TA as an avatar; the L key, lens dive and fallback.
- [x] T010 Set piece 4: glasses assemble (slide 2) and the privacy flow (slide 15); slides 3, 4, 16 and 17.
- [x] T011 Print view and `presentation/tools/make_pdf.sh` → 17-page PDF; `presentation/README.md`; `.gitignore` for `media/` and `out/`; `docs/demo-and-report.md` updated (§1, rehearsal checklist).
- [x] T014 Polish round (team lead, 10 Dec): open on the title with a 3-D headset; plain titles instead of glass cards; glass only on real content; the replay label as plain text; nine-bottle photo for "Which one is mine?" and the close; a new privacy animation; Evaluation with measured numbers only (validation, labelled); Watch it learn in 3-D; the ladder keeps its flat bars (the team lead preferred them to 3-D bars).
- [x] T015 Three ladder slides (team lead, 11 Dec): rungs 0–2, 3–5 and 6–8 on one template (`slides/rungs.js`); tests first, then `presentation/tools/make_rung_tables.py` → `results/rung5_losses.csv` and `results/rung6_styles.csv`, exported with the rung 0 and 3 curves; the moved-item slide folded into rungs 6–8; the ladder comes first as the overview (team lead's choice); speakers split about 5 minutes each; act 3 reordered (evaluation, honesty, privacy, close).
- [ ] T012 Checks: Chrome and Safari, 1280×720 and 1920×1080, reduced motion, bright room, live and fallback, second laptop; screenshots of every slide.
- [ ] T013 Gate: `make check`, `make smoke`, `make security`, `node --check` on the deck scripts. Then the PR.
