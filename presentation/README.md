# The Zen Glasses talk: the presentation deck

> **In short.** An animated deck for the technical talk with the TA on Saturday 12 December 2026 (22 slides, about 26 minutes, three speakers). It opens offline from this folder (no internet, no server), plays its own demo replays, and shows only numbers that exist in `results/`. Press **L** on a demo slide to dive into the live app instead.

## Open it

Double-click `index.html` (Chrome is the tested browser), then press **F** for fullscreen. Or serve the folder with `python3 -m http.server 8767 --directory presentation` and open `http://localhost:8767`.

| Key | What it does |
|---|---|
| → · Space · Enter · click right | Next beat; at the end of a slide, the next slide |
| ← · click left | Previous slide (shown finished) |
| **S** | Presenter window: notes, timer, whose turn, next slide (allow pop-ups) |
| **N** | Notes drawer for this slide |
| **O** | Overview of all 22 slides; click one to jump |
| **F** | Fullscreen |
| **R** | Replay this slide |
| **L** | Live: dive into the lens and show `/audience` (demo slide 19 only) |
| **B** | Bright room: more contrast for a washed-out projector |
| **M** | Sound on or off (off at start) |
| Esc | Close the notes, the overview or live mode |

## The public copy

The public copy is at <https://zen-glasses-deck.vercel.app>. Merging to `main` does **not** change it (`vercel.json` turns that off), because pictures in `media/` are not in git and a copy made from git loses them.

To update it after a merge, the team lead runs `make upload-deck` in the main folder. It uploads the deck on `main` plus the people photo (slide 19), and checks that the photo loads. It never uploads the rung 7 pictures, so slide 15 shows its drawn stand-in online.

## Live mode and its fallback

`config.js` holds the live address (`https://localhost:8443/audience`; it must be on this laptop). Start the brain first (`make brain`). If it does not answer within 4 seconds, the deck plays `media/<slide id>.mp4` if that recording exists, otherwise the slide's replay, and says so quietly. In live mode a **Back to deck** button stays in the corner: a click inside the live page takes the keyboard away from the deck, so use the button (or click the deck) to get **L** back. The deck cannot see an error page inside the live view; if one shows, press **L** or the button.

**Recordings instead of replays:** put a screen recording of the real app in `presentation/media/<slide id>.mp4` and add the id to `recordings` in `config.js`; that slide then plays the recording, labelled "Recording of the real app (not live)". The demo slide id is `day` (`mine`, Which one is mine?, is archived). `media/` is not in git: recordings may show faces or voices.

## Where things are

| Path | What |
|---|---|
| `index.html`, `deck.css`, `deck.js` | The page, the look ("Through the Glass": plain titles over the Glass light background, glass only on photos, charts and answer cards), the engine |
| `three/` | The 3-D layer (Three.js): `stage.js` (soft light and dust behind every slide, the dive between acts, the quality step-down), `headset.js` (the title slide), `learn.js` (Watch it learn). Without WebGL, or with `index.html?nogl`, every slide keeps its 2-D drawing |
| `content/slides.js` | The 22 slides in order: titles, speakers, minutes, notes. Archived slides (now: What leaves the laptop, Which one is mine?, Meet the TA, Teach a new item, Where are my keys?, Forget and Ask about what I see; Meet the TA to Forget are merged into slide 19, A day with the glasses) sit in `ZEN_ARCHIVED` at the end of the file; move an entry back into `ZEN_SLIDES` to restore it |
| `slides/act1.js`, `tech.js`, `rungs.js`, `act2.js`, `act3.js` | Each slide's picture and animation (`tech.js`: data and splits, the model, the recipe and how settings are chosen; `rungs.js`: one slide per rung) |
| `tools/make_rung_tables.py` | Writes `results/rung5_losses.csv` and `results/rung6_styles.csv` from the saved score files in `~/.zen-glasses` |
| `data/numbers.js` | Made by `tools/export_numbers.py` from `results/*.csv`, the rung configs in `configs/` and the split lists in `splits/` |
| `data/model.js` | Made by `tools/model_facts.py` from the model code (patch size, blocks, heads, parameter counts; no weights downloaded) |
| `data/fingerprints.js` | Made by `tools/export_fingerprints.py` (CORe50 validation sessions only) |
| `vendor/` | GSAP 3.12.5, Three.js r159 (`three-r159.min.js`, MIT, from the npm package `three@0.159.0`, sha512 checked; the last classic build, which loads from `file://`) and the two fonts (Instrument Sans and JetBrains Mono, SIL Open Font License) |
| `bg/glass.jpg` | The background, designed in pen.dev |
| `photos/` | Real stock photos for the headset views (sources and licence in `photos/SOURCES.md`) |
| `media/photos/people.jpg` | The photo with people (slide 19). **Not in git**: copy `media/` to the second laptop; without it that slide shows drawn avatars |
| `media/photos/rung7/` | Four real rung 7 training pictures (slide 15). **Not in git** (SOP pictures are never shared publicly); without them the slide shows a drawn stand-in |
| `sampler/` | The style sampler the team lead chose from (kept as a record) |

## Refresh the numbers

When new rows land in `results/` (rungs 7 and 8, the moved-item check, final test scores):

```bash
uv run python presentation/tools/export_numbers.py
uv run python presentation/tools/model_facts.py
```

Only measured numbers are shown: a set with no number is left out, and the Evaluation slide shows validation scores (labelled so) until the test sets are opened. Nothing in the deck is typed in by hand. When a rung 7 or 8 winner exists, add it to Watch it learn:

```bash
uv run python presentation/tools/export_fingerprints.py --rung7 <path to its best.pt>
```

## PDF backup

```bash
presentation/tools/make_pdf.sh
```

This writes `presentation/out/deck.pdf` (22 pages, each slide's final frame, with the 3-D layer drawn as stills; not in git). The print view is `index.html?print`; `index.html?print&pages=6-9` prints only those slides, for screenshots in chunks.

## Before the talk

- Run through twice from the deck alone, Wi-Fi off, on the demo laptop.
- Try **L** once with the brain running and once with it stopped.
- Check **B** in the room, and the PDF on the second laptop.
