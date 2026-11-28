# Implementation Plan: The "watch it learn" animation for the final model

**Branch**: `task/112-learning-animation` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

Rework `train/animation.py`: group-aware panels, one 2-D layout shared by all epochs, GIF + MP4 (through matplotlib's ffmpeg writer when ffmpeg is installed) + a before/after figure, and a separation table. The lab app shows the outputs.

## Technical Context

Python 3.12; matplotlib, scikit-learn (t-SNE), numpy (present); ffmpeg optional (found with `shutil.which`). No new dependency. Tests on CPU, offline.

## Constitution Check

I–VI pass. The animation shows fingerprints, not pictures; the separation number makes the claim measurable.

## Privacy and security: rules touched

None: only fingerprints of object crops are plotted; no picture is embedded.

## Experiment integrity

The animation uses validation snapshots only (as today). The separation numbers are descriptive and are not used for choosing settings.

## Performance: targets touched

None.

## Design decisions

1. **Layout**: stack all epochs' snapshot fingerprints, then fit one t-SNE (`random_state=0`, perplexity at most `(n − 1) / 3`) or PCA when there are fewer than 10 points. Split the result back per epoch, so the movement shows learning rather than t-SNE's randomness. Normalise per group for drawing.
2. **Groups**: from `objects[*].group` in the config; items without a group are their own group. `--group` picks one.
3. **Outputs**: `PillowWriter` for the GIF; `FFMpegWriter` for the MP4 when `shutil.which("ffmpeg")`. The figure has first and last epoch side by side per group. `separation.csv` has `epoch, group, within_item, between_item, gap`.
4. **Fallback**: no groups → today's all-items animation (kept as a function).
5. **Lab app**: show the MP4 with `st.video` if present, else the GIF with `st.image`, and the figure below.

## Test levels used

- Unit: `test_separation.py` (hand-made 2-item groups with known cosine similarities give the expected within, between and gap values; a single-item group is skipped).
- Pipeline: `test_animation_outputs.py` (fake run → GIF, figure, `separation.csv`; MP4 only when ffmpeg exists, checked conditionally; `--group` limits panels; no-group fallback runs).

## Project Structure

```text
src/zen_glasses/train/animation.py
app/app.py                       # Watch it learn tab
tests/unit/test_separation.py; tests/pipeline/test_animation_outputs.py
```
