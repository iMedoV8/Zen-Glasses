"""Step 4: "Watch it learn" — an animated map of how the model sees the validation photos,
epoch by epoch. Each dot is one photo; each colour is one physical object. Before training,
lookalike objects are mixed together; after training each object forms its own cluster.

Usage:
    uv run python -m zen_glasses.train.animation

Writes runs/<run_name>/watch_it_learn.gif and a final still frame (watch_it_learn_final.png).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.animation import FuncAnimation, PillowWriter
from sklearn.manifold import TSNE

from zen_glasses.common import load_config

TWEEN_FRAMES = 6  # smooth in-between frames from one epoch to the next


def normalize(xy: np.ndarray) -> np.ndarray:
    xy = xy - xy.mean(0)
    return xy / (np.abs(xy).max() + 1e-9)


def layouts_per_epoch(snapshots) -> list[np.ndarray]:
    """2D map per epoch. Each epoch starts from the previous map, so dots move smoothly."""
    keys = sorted(k for k in snapshots.files if k.startswith("epoch_"))
    n = len(snapshots["labels"])
    perplexity = max(5, min(30, (n - 1) // 3))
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


def main():
    matplotlib.use("Agg")
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="configs/prototype.yaml")
    args = ap.parse_args()
    cfg = load_config(args.config)
    run_dir = Path(cfg["run_dir"])

    snaps = np.load(run_dir / "snapshots.npz")
    labels = snaps["labels"]
    log = pd.read_csv(run_dir / "log.csv")
    layouts = layouts_per_epoch(snaps)

    objects = [o for o in cfg["objects"] if o["id"] in set(labels)]
    cmap = plt.get_cmap("tab10" if len(objects) <= 10 else "tab20")
    color = {o["id"]: cmap(i) for i, o in enumerate(objects)}
    markers = {g: m for g, m in zip(dict.fromkeys(o["group"] for o in objects), "osD^vP*Xph", strict=False)}

    fig, (ax, ax_curve) = plt.subplots(1, 2, figsize=(12, 6), gridspec_kw={"width_ratios": [2, 1]})
    fig.patch.set_facecolor("white")
    scatters = {}
    for o in objects:
        scatters[o["id"]] = ax.scatter(
            [],
            [],
            s=28,
            color=color[o["id"]],
            marker=markers[o["group"]],
            label=o["name"],
            edgecolors="white",
            linewidths=0.4,
        )
    ax.set_xlim(-1.1, 1.1)
    ax.set_ylim(-1.1, 1.1)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.02), ncol=3, fontsize=8, frameon=False)
    title = ax.set_title("How the model sees the photos — epoch 0", pad=10)

    ax_curve.plot(log["epoch"], log["val_recall_at_1"], color="#999", lw=1)
    (curve,) = ax_curve.plot([], [], color="#1f77b4", lw=2.5)
    (dot,) = ax_curve.plot([], [], "o", color="#1f77b4")
    ax_curve.set_xlabel("epoch")
    ax_curve.set_ylabel("validation accuracy (Recall@1)")
    ax_curve.set_ylim(0, 1.02)
    ax_curve.grid(alpha=0.3)
    fig.tight_layout()

    frames = []
    for e in range(len(layouts) - 1):
        for t in np.linspace(0, 1, TWEEN_FRAMES, endpoint=False):
            frames.append((e, t))
    frames += [(len(layouts) - 1, 0.0)] * 12  # hold the final picture

    def draw(frame):
        e, t = frame
        nxt = layouts[min(e + 1, len(layouts) - 1)]
        xy = (1 - t) * layouts[e] + t * nxt
        for oid, sc in scatters.items():
            sc.set_offsets(xy[labels == oid])
        acc = log["val_recall_at_1"].iloc[e]
        title.set_text(f"How the model sees the photos — epoch {e}   (accuracy {acc:.0%})")
        curve.set_data(log["epoch"][: e + 1], log["val_recall_at_1"][: e + 1])
        dot.set_data([log["epoch"].iloc[e]], [acc])
        return list(scatters.values()) + [title, curve, dot]

    anim = FuncAnimation(fig, draw, frames=frames, blit=False)
    anim.save(run_dir / "watch_it_learn.gif", writer=PillowWriter(fps=12))
    draw(frames[-1])
    fig.savefig(run_dir / "watch_it_learn_final.png", dpi=150)
    draw((0, 0.0))
    fig.savefig(run_dir / "watch_it_learn_start.png", dpi=150)
    print(f"Saved {run_dir / 'watch_it_learn.gif'}")


if __name__ == "__main__":
    main()
