# Implementation Plan: Presentation deck

**Branch**: `task/410-presentation` | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

## In short

```text
results/*.csv ──export_numbers.py──▶ presentation/data/numbers.js ─┐
CORe50 validation + model states ──export_fingerprints.py──▶ fingerprints.js ───┤
content/slides.js (text, notes, speaker)  ─────────────────────────────────────┼─▶ index.html + deck.js + slides/act1-3.js
vendor/ (GSAP, fonts)          ─────────────────────────────────────────────────┘      (opens offline)
                                                       index.html?print ──headless Chrome──▶ out/deck.pdf
```

## The slides (about 15 minutes)

| # | Slide | Speaker | Animation |
|---|---|---|---|
| 1 | Zen Glasses | screens | A 3-D headset: the phone drops into the VR box, the lenses light up (2-D drawing without WebGL) |
| 2 | What it does | screens | The features light up in a ring as named |
| 3 | Data | data | SOP, CORe50, PODS and backgrounds flow into splits; no product crosses |
| 4 | Watch it learn | data | Real fingerprints in 3-D separate, state by state |
| 5 | The ladder (overview) | data | Rungs 0–8 together; honest dips; the next three slides explain them |
| 6 | Rungs 0–2 · Where to start | data | Model strip (grey pretrained, pink trained by us); three rung columns, bars grow from the rung before; rung 0 learning curve, the DINOv3 vs DINOv2 check, why the probe drops |
| 7 | Rungs 3–5 · Teach it to compare | lead | Same template; rung 3 learning curve, a drawn hardest-pair diagram, the five losses (`results/rung5_losses.csv`) |
| 8 | Rungs 6–8 · Make it work in a real room | lead | Catalogue and moved-item bars per rung; the 10 styles and blends (`results/rung6_styles.csv`); real rung 7 training pictures (git-ignored, drawn stand-in otherwise); CORe50 sessions for rung 8 ("training now") |
| 9–14 | Demo: mine, TA + reminder (lead); teach, keys (data); ask, forget (screens) | as listed | Re-enactments labelled "replay"; L goes live |
| 15 | Evaluation | data | Trained by us vs pretrained, measured numbers only; validation scores, labelled |
| 16 | Honesty | lead | Trained by us, pretrained, and cloud; where it fails |
| 17 | What leaves the laptop | screens | The stream circles inside the laptop; four allowed things cross on their own routes |
| 18 | Close | screens | The bottles with yours outlined; "It knows your things"; team |

## Decisions

- **One folder that opens offline**, no build server. `presentation/index.html` loads `deck.css`, `deck.js`, `content/slides.js`, `slides/act1.js`–`act3.js` and `data/*.js` with plain script tags, so `file://` works (a page opened from a file cannot fetch JSON, so the exports write small `.js` files). GSAP runs the beat timelines. The 3-D layer uses Three.js r159 (the last classic build, which loads from `file://`), added in the polish round on 10 Dec at the team lead's request: one canvas behind the slides (light, dust, the dive between acts), the title headset and Watch it learn. Every 3-D piece has a 2-D fallback (`?nogl` or no WebGL), and print draws it as stills.
- **The engine copies the robot car deck's proven parts** (`RobotCar/presentation/build_web.py`): the 1600×900 stage scaled to fit, the presenter window over `BroadcastChannel`, the notes drawer, the overview, replay, and reduced-motion support.
- **Live mode**: the address comes from `presentation/config.js` (it must be a localhost address), loaded in a frame inside the lens, with a Back to deck button. The deck falls back after 4 seconds, or on a connection error, to `media/<slide>.mp4` if present, otherwise to the re-enactment. Recordings listed in `config.js` replace their re-enactment by default (Decision 4).
- **Numbers**: `export_numbers.py` reads only `results/*.csv` and writes `data/numbers.js`, each value with its source file and row. The deck has no number written in by hand.
- **Fingerprints**: `export_fingerprints.py` embeds 57 seeded CORe50 validation-session pictures of each of the five cans (objects o21–o25; `check.txt` only, and every picture's session is checked against the validation list; `test.txt` and `teach.txt` are never opened). States: pretrained DINOv3-small, the rung 6 winner (`~/.zen-glasses/eval/eval-rung6/rung6_last2_tuned_wise050/best.pt`), and rung 7 and 8 winners when given. By default each model's own recognition fingerprint is used (pretrained 384 numbers, trained 128 numbers); each gets its own 3-D map, rigidly aligned (Procrustes: rotate, reflect, one scale) to the pretrained map, so shapes change only because the model changed. `--fingerprint backbone` instead fits one map over the 384-number backbone outputs of all states (the rule in `src/zen_glasses/train/animation.py`). The slide shows each state's separation number, whatever it is.
- **Style**: chosen by the team lead on 10 Dec from the sampler: "Vision Mix" (80% Vision Clear, 20% Mission Control) over the "Glass light" background designed in pen.dev (`presentation/sampler/mix.html`, `presentation/bg/glass.jpg`). Its tokens became `deck.css`. The sampler stays as a record.
- **Sound**: short tones made by WebAudio; there are no audio files.

## Constitution Check

- Tests first for both export scripts (fake CSVs, a tiny stand-in model, no downloads). `node --check` runs on every deck script.
- Privacy: no faces or voices. The TA is a drawn avatar, and `presentation/media/` is git-ignored. "Cloud on request" is what slide 15 explains. Faces, forget and the cloud code do not change.
- Experiments: validation data only for the map, and no test-set read. Every number comes from `results/`. "Pretrained" vs "trained by us" is on every chart.
- Speed targets: none. The deck is not the live view.
- New dependencies: GSAP 3.12.5 (standard no-charge licence), saved in `vendor/` from the official npm package. Fonts: Instrument Sans and JetBrains Mono (SIL Open Font License, from the Fontsource npm packages), saved in `vendor/fonts/` with their licences. No Python dependency is added.
