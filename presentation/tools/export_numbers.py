"""Export measured ladder scores for the offline deck.

Run with: uv run python presentation/tools/export_numbers.py
"""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SUMMARY_FIELDS = {"rung", "test_set", "metric", "value", "ci_low", "ci_high", "run", "trained_by", "queries"}
VALIDATION_METRICS = ("recall_at_1", "recall_at_5")
VALIDATION_FIELDS = {
    "rung",
    "val_split",
    "trained_by",
    "run",
    "queries",
    "note",
    *(f"val_{metric}" for metric in VALIDATION_METRICS),
}
BACKBONE_COMPARISON = re.compile(r"-(?:dinov[23]|resnet18)(?:[-_]|$)")
DETAIL_FIELDS = {
    "rung",
    "version",
    "kind",
    "val_recall_at_1",
    "moved_recall_at_1",
    "best_epoch",
    "run",
    "trained_by",
}
DETAIL_FILE = re.compile(r"rung(\d)_(?!log\.csv$)\w+\.csv$")
LOG_FILE = re.compile(r"rung(\d)_log\.csv$")
# The config each rung's slide quotes: the one its reported run used (the tuned one where a search ran).
RECIPES = {
    "0": "configs/rung0.yaml",
    "1": "configs/rung1.yaml",
    "2": "configs/rung2.yaml",
    "3": "configs/rung3.yaml",
    "4": "configs/rung4_tuned.yaml",
    "5": "configs/rung5/triplet_tuned.yaml",
    "6": "configs/rung6/last2_tuned.yaml",
    "7": "configs/rung7.yaml",
    "8": "configs/rung8.yaml",
}
# The other versions the rung 5 and 6 slides compare.
VERSION_CONFIGS = ("configs/rung5/*_tuned.yaml", "configs/rung6/*_tuned.yaml")
RUN_FIELDS = ("config", "commit", "device", "run")
SPLIT_FOLDERS = ("sop_v1", "core50_v1", "pods_v1", "backgrounds_v1")


def csv_rows(path, fields):
    """Yield rows with their CSV starting line only if the header has the required fields."""
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.reader(file)
        header = next(reader, [])
        if not fields.issubset(header):
            return
        line = reader.line_num + 1
        for values in reader:
            if values:
                yield line, dict(zip(header, values, strict=True))
            line = reader.line_num + 1


def validation_rows(path):
    """Turn each recorded validation metric into a score with no interval."""
    for line, row in csv_rows(path, VALIDATION_FIELDS):
        run, note = row["run"].casefold(), row["note"].casefold()
        if "dinov2" in run or "dinov2" in note or "comparison" in note:
            continue
        for metric in VALIDATION_METRICS:
            value = row[f"val_{metric}"].strip()
            if value:
                yield (
                    line,
                    {
                        **row,
                        "test_set": row["val_split"],
                        "metric": metric,
                        "value": value,
                        "ci_low": "",
                        "ci_high": "",
                    },
                )


def rounded(text):
    return round(float(text), 6) if text else None


def choose_row(rows, main_run, test_set, metric):
    for entry in rows:
        if entry[2]["run"] == main_run:
            return entry

    if metric.endswith("_difference"):
        # Keep the published differences for the exact main run in their separate table.
        for entry in rows:
            if entry[2]["run"].startswith(f"{main_run} vs "):
                return entry

    candidates = []
    for source, line, row in rows:
        run = row["run"]
        if run.startswith(main_run) and " vs " not in run and not BACKBONE_COMPARISON.search(run):
            candidates.append((source, line, row))
    if len(candidates) == 1:
        return candidates[0]
    if candidates:
        names = ", ".join(row["run"] for _, _, row in candidates)
        print(f"Warning: ambiguous {main_run} {test_set} {metric}: {names}", file=sys.stderr)
    return None


def add_entry(record, test_set, metric, selected, *, validation=False):
    source, line, row = selected
    entry = {
        **{field: rounded(row[field]) for field in ("value", "ci_low", "ci_high")},
        "queries": int(row["queries"]),
        "run": row["run"],
        "source": source,
        "row": line,
    }
    if validation:
        entry["note"] = row["note"]
    section = "differences" if metric.endswith("_difference") else "scores"
    record[section].setdefault(test_set, {})[metric] = entry
    if record["trained_by"] is None:
        record["trained_by"] = row["trained_by"] if validation else row["trained_by"].partition(" vs ")[0]
    record["measured"] = bool(record["scores"])


def collect_numbers(results):
    rungs = {
        str(number): {"measured": False, "trained_by": None, "scores": {}, "differences": {}}
        for number in range(9)
    }
    sources = []
    summary, validation = {}, {}
    for path in sorted(results.glob("*.csv")):
        source = f"results/{path.name}"
        sources.append(source)
        is_validation = path.name == "ladder_validation.csv"
        batch = validation_rows(path) if is_validation else csv_rows(path, SUMMARY_FIELDS)
        by_metric = validation if is_validation else summary
        for line, row in batch:
            try:
                rung = str(int(row["rung"]))
            except ValueError:
                rung = ""
            if rung not in rungs:
                print(f"Warning: {source}:{line}: skipping invalid rung {row['rung']!r}", file=sys.stderr)
                continue

            test_set, metric = row["test_set"], row["metric"]
            key = (rung, test_set, metric)
            if not is_validation and key in by_metric:
                print(f"Warning: {source}:{line}: duplicate rung{rung} {test_set} {metric}", file=sys.stderr)
            by_metric.setdefault(key, []).append((source, line, row))

    for (rung, test_set, metric), rows in summary.items():
        selected = choose_row(rows, f"rung{rung}", test_set, metric)
        if selected is not None:
            add_entry(rungs[rung], test_set, metric, selected)

    for (rung, test_set, metric), rows in validation.items():
        record = rungs[rung]
        if len(rows) > 1:
            names = ", ".join(f"{row['run']} (row {line})" for _, line, row in rows)
            print(f"Warning: ambiguous validation rung{rung} {test_set} {metric}: {names}", file=sys.stderr)
        elif metric not in record["scores"].get(test_set, {}):
            add_entry(record, test_set, metric, rows[0], validation=True)
    return {"sources": sources, "rungs": rungs}


def collect_details(results):
    """Per-version tables (rung 5 losses, rung 6 styles) and per-epoch validation curves."""
    details = {"curves": {}}
    for path in sorted(results.glob("rung*.csv")):
        source = f"results/{path.name}"
        if match := LOG_FILE.fullmatch(path.name):
            points = [
                [int(row["epoch"]), rounded(row["val_recall_at_1"])]
                for _, row in csv_rows(path, {"epoch", "val_recall_at_1"})
                if row["val_recall_at_1"].strip()
            ]
            details["curves"][match[1]] = {"source": source, "points": points}
        elif match := DETAIL_FILE.fullmatch(path.name):
            rows = []
            for line, row in csv_rows(path, DETAIL_FIELDS):
                epoch = row["best_epoch"].strip()
                rows.append(
                    {
                        "version": row["version"],
                        "kind": row["kind"],
                        "val_recall_at_1": rounded(row["val_recall_at_1"].strip()),
                        "moved_recall_at_1": rounded(row["moved_recall_at_1"].strip()),
                        "best_epoch": int(epoch) if epoch else None,
                        "seed": int(row["seed"]) if row.get("seed", "").strip() else None,
                        "run": row["run"],
                        "trained_by": row["trained_by"],
                        "note": row.get("note", ""),
                        "source": source,
                        "row": line,
                    }
                )
            details[f"rung{match[1]}"] = rows
    return details


def collect_runs(results):
    """Where each validation score came from: config, commit and device, keyed "rung:split"."""
    path, found = results / "ladder_validation.csv", {}
    if not path.is_file():
        return {}
    for line, row in validation_rows(path):
        if row["metric"] == "recall_at_1":
            found.setdefault(f"{int(row['rung'])}:{row['val_split']}", []).append((line, row))
    return {
        key: {
            **{field: rows[0][1][field] for field in RUN_FIELDS if rows[0][1].get(field)},
            "source": "results/ladder_validation.csv",
            "row": rows[0][0],
        }
        for key, rows in sorted(found.items())
        if len(rows) == 1
    }


def collect_configs(root):
    """Each quoted config file, parsed as the training code reads it."""
    paths = set(RECIPES.values())
    for pattern in VERSION_CONFIGS:
        paths.update(path.relative_to(root).as_posix() for path in root.glob(pattern))
    return {path: yaml.safe_load((root / path).read_text(encoding="utf-8")) for path in sorted(paths)}


def split_entry(folder, lines):
    """Picture counts, plus products (SOP) or sessions and objects (CORe50)."""
    entry = {"pictures": len(lines)}
    if folder == "sop_v1":
        entry["products"] = len({Path(line).stem.rsplit("_", 1)[0] for line in lines})
    elif folder == "core50_v1":
        entry["sessions"] = sorted({line.split("/")[0] for line in lines}, key=lambda s: int(s[1:]))
        entry["objects"] = len({line.split("/")[1] for line in lines})
    return entry


def collect_splits(root):
    splits = {}
    for folder in SPLIT_FOLDERS:
        for path in sorted((root / "splits" / folder).glob("*.txt")):
            lines = path.read_text(encoding="utf-8").split()
            splits[path.relative_to(root).as_posix()] = split_entry(folder, lines)
        counts = root / "splits" / folder / "counts.json"
        if counts.is_file():
            splits[counts.relative_to(root).as_posix()] = json.loads(counts.read_text(encoding="utf-8"))
    return splits


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    parser.add_argument("--out", type=Path, default=ROOT / "presentation/data/numbers.js")
    args = parser.parse_args(argv)
    if not args.results.is_dir():
        parser.error(f"Results folder does not exist: {args.results}")
    record = {
        **collect_numbers(args.results),
        "details": collect_details(args.results),
        "runs": collect_runs(args.results),
        "recipes": RECIPES,
        "configs": collect_configs(ROOT),
        "splits": collect_splits(ROOT),
    }
    numbers = json.dumps(record, indent=2, sort_keys=True, allow_nan=False)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(f"window.ZEN_NUMBERS = {numbers};\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
