"""Write the rung 5 losses and rung 6 styles tables from the saved score files.

Run with: uv run python presentation/tools/make_rung_tables.py

Reads (outside the repository, never committed):
  ~/.zen-glasses/results/zen-rung5-b*-train/runs/rung5_*_tuned/{scores,metadata}.json
  ~/.zen-glasses/eval/eval-rung6/rung6_*/{moved_item,metadata,blend}.json
Writes results/rung5_losses.csv and results/rung6_styles.csv. All scores are validation scores:
no test set is used.
"""

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOME = Path.home() / ".zen-glasses"
FIELDS = [
    "rung",
    "version",
    "kind",
    "val_recall_at_1",
    "moved_recall_at_1",
    "best_epoch",
    "seed",
    "run",
    "commit",
    "trained_by",
    "note",
]
LOSSES = {
    "contrastive": "contrastive",
    "triplet": "triplet",
    "multi_similarity": "multi-similarity",
    "arcface": "ArcFace",
    "supcon": "SupCon",
}
STYLES = {
    "last2": ("last 2 blocks", "last 2 blocks + head"),
    "last2_llrd": ("last 2 + LLRD", "last 2 blocks + head"),
    "full": ("full", "all blocks + head"),
    "full_llrd": ("full + LLRD", "all blocks + head"),
    "lora_r4": ("LoRA r4", "LoRA add-ons + head"),
    "lora_r4_llrd": ("LoRA r4 + LLRD", "LoRA add-ons + head"),
    "lora_r8": ("LoRA r8", "LoRA add-ons + head"),
    "lora_r8_llrd": ("LoRA r8 + LLRD", "LoRA add-ons + head"),
    "lora_r16": ("LoRA r16", "LoRA add-ons + head"),
    "lora_r16_llrd": ("LoRA r16 + LLRD", "LoRA add-ons + head"),
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rung5_rows(results):
    rows = []
    for key, name in LOSSES.items():
        (run_dir,) = results.glob(f"zen-rung5-b*-train/runs/rung5_{key}_tuned")
        scores, meta = load(run_dir / "scores.json"), load(run_dir / "metadata.json")
        rows.append(
            {
                "rung": 5,
                "version": name,
                "kind": "loss",
                "val_recall_at_1": scores["recall_at_1"],
                "moved_recall_at_1": "",
                "best_epoch": scores["best_epoch"],
                "seed": meta["seed"],
                "run": run_dir.name,
                "commit": meta["git_commit"][:7],
                "trained_by": "pretrained backbone; last 2 blocks + head trained by us",
                "note": "one full run (seed 0) with the loss's tuned settings; SOP validation; "
                "best epoch chosen on SOP validation; the winner's 3-seed mean is in "
                "ladder_validation.csv",
            }
        )
    return rows


def rung6_rows(evals):
    rows = []
    for run_dir in sorted(evals.glob("rung6_*")):
        name = run_dir.name.removeprefix("rung6_")
        style, _, rest = name.partition("_tuned")
        seed = int(rest.split("-seed")[1].split("_")[0]) if "-seed" in rest else 0
        moved = load(run_dir / "moved_item.json")
        label, trained = STYLES[style]
        blend = moved.get("blend")
        if blend:
            kind, version = "blend", f"{label}, blend a = {blend['alpha']}"
            trained_by = f"pretrained backbone; {trained} trained by us, blended with pretrained"
            commit, best_epoch = blend["commit"][:7], ""
            note = (
                f"seed {seed} model's backbone mixed {blend['alpha']:.2f} trained / "
                f"{1 - blend['alpha']:.2f} original DINOv3 weights; no extra training"
            )
        else:
            kind, version = "style", label
            trained_by = f"pretrained backbone; {trained} trained by us"
            commit = load(run_dir / "metadata.json")["git_commit"][:7]
            best_epoch = load(run_dir / "scores.json")["best_epoch"]
            note = f"one full run (seed {seed}); best epoch chosen on SOP validation"
        rows.append(
            {
                "rung": 6,
                "version": version,
                "kind": kind,
                "val_recall_at_1": round(moved["sop_val_recall_at_1"], 6),
                "moved_recall_at_1": round(moved["recall_at_1"], 6),
                "best_epoch": best_epoch,
                "seed": seed,
                "run": run_dir.name,
                "commit": commit,
                "trained_by": trained_by,
                "note": note + "; SOP validation score recomputed on the laptop; moved = CORe50 moved-item "
                "check (validation sessions, no test session)",
            }
        )
    return rows


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--results-in", type=Path, default=HOME / "results")
    parser.add_argument("--evals-in", type=Path, default=HOME / "eval/eval-rung6")
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    args = parser.parse_args(argv)
    write(args.out / "rung5_losses.csv", rung5_rows(args.results_in))
    write(args.out / "rung6_styles.csv", rung6_rows(args.evals_in))


if __name__ == "__main__":
    main()
