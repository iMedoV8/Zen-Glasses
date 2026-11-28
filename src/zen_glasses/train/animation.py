"""Step 4: "Watch it learn" (train-learning-animation): how the model sees the validation photos,
epoch by epoch. Each dot is one photo; each colour is one physical object.

For runs whose items have lookalike groups (four bottles, three chargers), it draws one panel per
group: before training a group's items are mixed together, after training each item has its
own cluster. Each group's 2-D map is fitted once over all epochs together, so the dots move
because the model learned, not because the map changed. It also writes `separation.csv`: per
epoch and group, how similar pictures of the same item are versus pictures of different items.

Usage:
    uv run python -m zen_glasses.train.animation --config configs/fake.yaml [--group bottles]

Writes, in the run folder: watch_it_learn.gif, watch_it_learn.mp4 (when ffmpeg is installed),
watch_it_learn_figure.png (first and last epoch side by side) and separation.csv. Runs without
groups (for example SOP) fall back to one map of all items.
"""

from __future__ import annotations

import argparse
import csv
import shutil
from itertools import combinations
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.animation import FFMpegWriter, FuncAnimation, PillowWriter
from sklearn.decomposition import PCA
from sklearn.manifold import TSNE

from zen_glasses.common import load_config

TWEEN_FRAMES = 6  # smooth in-between frames from one epoch to the next
HOLD_FRAMES = 12  # hold the final picture


def normalize(xy: np.ndarray) -> np.ndarray:
    xy = xy - xy.mean(0)
    return xy / (np.abs(xy).max() + 1e-9)


def _epoch_keys(snapshots) -> list[str]:
    return sorted(key for key in snapshots if key.startswith("epoch_"))


def _unit(points: np.ndarray) -> np.ndarray:
    return points / (np.linalg.norm(points, axis=1, keepdims=True) + 1e-12)


def separation_table(snapshots, labels, groups: dict[str, str]) -> list[dict]:
    """Per epoch and lookalike group: mean cosine similarity within items and between items."""
    labels = np.asarray(labels)
    order = list(dict.fromkeys(groups[label] for label in labels if label in groups))
    rows = []
    for key in _epoch_keys(snapshots):
        points = _unit(np.asarray(snapshots[key], dtype=float))
        for group in order:
            rows_in_group = [i for i, label in enumerate(labels) if groups.get(label) == group]
            if len({labels[i] for i in rows_in_group}) < 2:
                continue  # one item: nothing to tell apart
            within, between = [], []
            for i, j in combinations(rows_in_group, 2):
                (within if labels[i] == labels[j] else between).append(float(points[i] @ points[j]))
            w = float(np.mean(within)) if within else float("nan")
            b = float(np.mean(between))
            rows.append(
                {
                    "epoch": int(key.split("_")[1]),
                    "group": group,
                    "within_item": w,
                    "between_item": b,
                    "gap": w - b,
                }
            )
    return rows


def _stable_layout(per_epoch: list[np.ndarray]) -> list[np.ndarray]:
    """Fit one 2-D map on all epochs' points together, then split it back per epoch."""
    stacked = np.concatenate(per_epoch)
    if len(stacked) < 10:
        flat = PCA(n_components=2, random_state=0).fit_transform(stacked)
    else:
        perplexity = max(2, min(30, (len(stacked) - 1) // 3))
        flat = TSNE(n_components=2, perplexity=perplexity, init="pca", random_state=0).fit_transform(stacked)
    flat = normalize(flat)
    return np.split(flat, len(per_epoch))


def layouts_per_epoch(snapshots) -> list[np.ndarray]:
    """All-items map per epoch (fallback). Each epoch starts from the previous map."""
    keys = _epoch_keys(snapshots)
    n = len(snapshots["labels"])
    perplexity = max(2, min(30, (n - 1) // 3))
    layouts, prev = [], "pca"
    for k in keys:
        xy = TSNE(
            n_components=2,
            perplexity=perplexity,
            init=prev,
            random_state=0,
            max_iter=500 if isinstance(prev, str) else 250,
        ).fit_transform(snapshots[k])
        xy = normalize(xy)
        layouts.append(xy)
        prev = xy / xy[:, 0].std() * 1e-4  # same tiny scale sklearn uses for its own init
    return layouts


def _frames(n_epochs: int) -> list[tuple[int, float]]:
    frames = [(e, t) for e in range(n_epochs - 1) for t in np.linspace(0, 1, TWEEN_FRAMES, endpoint=False)]
    return frames + [(n_epochs - 1, 0.0)] * HOLD_FRAMES


def _save_movie(fig, draw, frames, run_dir: Path) -> tuple[Path, Path | None]:
    anim = FuncAnimation(fig, draw, frames=frames, blit=False)
    gif = run_dir / "watch_it_learn.gif"
    anim.save(gif, writer=PillowWriter(fps=12))
    mp4 = None
    if shutil.which("ffmpeg"):
        mp4 = run_dir / "watch_it_learn.mp4"
        anim.save(mp4, writer=FFMpegWriter(fps=12))
    return gif, mp4


def _animate_groups(objects, groups, labels, snapshots, log, run_dir):
    keys = _epoch_keys(snapshots)
    color_index = {}
    panels = []
    for group in groups:
        items = [o for o in objects if o.get("group", o["id"]) == group and o["id"] in set(labels)]
        mask = np.isin(labels, [o["id"] for o in items])
        layouts = _stable_layout([np.asarray(snapshots[k])[mask] for k in keys])
        for i, o in enumerate(items):
            color_index[o["id"]] = i
        panels.append((group, items, labels[mask], layouts))

    cmap = plt.get_cmap("tab10")
    fig, axes = plt.subplots(1, len(panels), figsize=(5 * len(panels), 5.4), squeeze=False)
    fig.patch.set_facecolor("white")
    scatters, titles = [], []
    for ax, (group, items, _panel_labels, _layouts) in zip(axes[0], panels, strict=True):
        group_scatters = {}
        for o in items:
            colour = cmap(color_index[o["id"]] % 10)
            group_scatters[o["id"]] = ax.scatter(
                [], [], s=34, color=colour, label=o.get("name", o["id"]), edgecolors="white", linewidths=0.4
            )
        scatters.append(group_scatters)
        ax.set_xlim(-1.1, 1.1)
        ax.set_ylim(-1.1, 1.1)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.legend(loc="upper left", bbox_to_anchor=(0, -0.02), ncol=2, fontsize=8, frameon=False)
        titles.append(ax.set_title(group, pad=8))
    suptitle = fig.suptitle("")
    fig.tight_layout()

    def draw(frame):
        e, t = frame
        for (_group, _items, panel_labels, layouts), group_scatters in zip(panels, scatters, strict=True):
            nxt = layouts[min(e + 1, len(layouts) - 1)]
            xy = (1 - t) * layouts[e] + t * nxt
            for oid, sc in group_scatters.items():
                sc.set_offsets(xy[panel_labels == oid])
        acc = log["val_recall_at_1"].iloc[min(e, len(log) - 1)]
        suptitle.set_text(f"How the model sees our lookalikes — epoch {e}   (validation Recall@1 {acc:.0%})")
        return [s for group in scatters for s in group.values()] + [suptitle]

    gif, mp4 = _save_movie(fig, draw, _frames(len(keys)), run_dir)
    plt.close(fig)

    figure = run_dir / "watch_it_learn_figure.png"
    fig2, axes2 = plt.subplots(len(panels), 2, figsize=(9, 4.2 * len(panels)), squeeze=False)
    for row, (group, items, panel_labels, layouts) in enumerate(panels):
        for col, e in enumerate((0, len(keys) - 1)):
            ax = axes2[row][col]
            for o in items:
                pts = layouts[e][panel_labels == o["id"]]
                ax.scatter(
                    pts[:, 0],
                    pts[:, 1],
                    s=30,
                    color=cmap(color_index[o["id"]] % 10),
                    label=o.get("name", o["id"]),
                )
            ax.set_title(f"{group}: {'before training' if col == 0 else f'after epoch {e}'}")
            ax.set_xticks([])
            ax.set_yticks([])
        axes2[row][1].legend(fontsize=8, frameon=False, loc="best")
    fig2.tight_layout()
    fig2.savefig(figure, dpi=150)
    plt.close(fig2)
    return gif, mp4, figure


def _animate_all(objects, labels, snapshots, log, run_dir):
    """The prototype's single map of all items (used when there are no lookalike groups)."""
    layouts = layouts_per_epoch(snapshots)
    present = [o for o in objects if o["id"] in set(labels)] or [
        {"id": label, "name": label} for label in dict.fromkeys(labels)
    ]
    cmap = plt.get_cmap("tab10" if len(present) <= 10 else "tab20")
    fig, ax = plt.subplots(figsize=(7, 6))
    fig.patch.set_facecolor("white")
    scatters = {}
    for i, o in enumerate(present):
        scatters[o["id"]] = ax.scatter(
            [],
            [],
            s=28,
            color=cmap(i % cmap.N),
            label=o.get("name", o["id"]),
            edgecolors="white",
            linewidths=0.4,
        )
    ax.set_xlim(-1.1, 1.1)
    ax.set_ylim(-1.1, 1.1)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.02), ncol=3, fontsize=8, frameon=False)
    title = ax.set_title("", pad=10)
    fig.tight_layout()

    def draw(frame):
        e, t = frame
        xy = (1 - t) * layouts[e] + t * layouts[min(e + 1, len(layouts) - 1)]
        for oid, sc in scatters.items():
            sc.set_offsets(xy[labels == oid])
        acc = log["val_recall_at_1"].iloc[min(e, len(log) - 1)]
        title.set_text(f"How the model sees the photos — epoch {e}   (accuracy {acc:.0%})")
        return [*scatters.values(), title]

    gif, mp4 = _save_movie(fig, draw, _frames(len(layouts)), run_dir)
    draw((len(layouts) - 1, 0.0))
    figure = run_dir / "watch_it_learn_figure.png"
    fig.savefig(figure, dpi=150)
    plt.close(fig)
    return gif, mp4, figure


def make_animation(cfg: dict, run_dir: Path, group: str | None = None) -> dict:
    """Make the animation, figure and separation table for one run. Returns their paths."""
    matplotlib.use("Agg")
    run_dir = Path(run_dir)
    snapshots = np.load(run_dir / "snapshots.npz")
    labels = snapshots["labels"]
    log = pd.read_csv(run_dir / "log.csv")
    objects = cfg.get("objects") or []
    group_of = {o["id"]: o.get("group", o["id"]) for o in objects}

    present = set(labels)
    groups = [
        g
        for g in dict.fromkeys(group_of[label] for label in labels if label in group_of)
        if len({o["id"] for o in objects if group_of[o["id"]] == g and o["id"] in present}) >= 2
    ]
    if group is not None:
        if group not in groups:
            raise ValueError(
                f"No lookalike group named {group!r}. Groups in this run: {', '.join(groups) or 'none'}"
            )
        groups = [group]

    rows = separation_table(snapshots, labels, {k: v for k, v in group_of.items() if v in groups})
    separation = run_dir / "separation.csv"
    with separation.open("w", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=["epoch", "group", "within_item", "between_item", "gap"])
        writer.writeheader()
        writer.writerows(rows)

    if groups:
        gif, mp4, figure = _animate_groups(objects, groups, labels, snapshots, log, run_dir)
    else:
        print("No lookalike groups with two or more items: drawing all items on one map.")
        gif, mp4, figure = _animate_all(objects, labels, snapshots, log, run_dir)
    if mp4 is None:
        print("ffmpeg is not installed, so the MP4 was skipped (the GIF has the same frames).")
    return {"gif": gif, "mp4": mp4, "figure": figure, "separation": separation, "groups": groups}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/prototype.yaml")
    ap.add_argument("--group", help="draw only this lookalike group")
    args = ap.parse_args()
    cfg = load_config(args.config)
    outputs = make_animation(cfg, Path(cfg["run_dir"]), group=args.group)
    print(f"Saved {outputs['gif']}")


if __name__ == "__main__":
    main()
