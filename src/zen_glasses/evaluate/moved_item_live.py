"""Compare package and camera cutoffs with one or two sets of teaching views."""

import argparse
import csv
import re
from datetime import date
from pathlib import Path

import yaml

from zen_glasses.common import pick_device
from zen_glasses.evaluate.camera_cutoff import (
    UNTAUGHT,
    Entry,
    Sample,
    _directories,
    _picture_paths,
    choose,
    folder_hash,
    load_matcher,
    read_labelled_folder,
    save_json,
    score,
)
from zen_glasses.evaluate.intervals import wilson_interval
from zen_glasses.train.records import git_commit

ROLES = ("teach", "teach_again", "calibrate", "find")
SHARES = ("recall_at_1", "named_right_share", "untaught_named_share")
COLUMNS = [
    "model",
    "trained_by",
    "row",
    "cutoff",
    "taught_pictures",
    "named_right",
    "named_wrong",
    "not_named",
    "untaught_pictures",
    "untaught_named",
    *(column for share in SHARES for column in (share, f"{share}_low", f"{share}_high")),
    "reason",
]


def read_core50(root, sessions: dict[str, str], untaught, test_sessions) -> list[Entry]:
    root = Path(root)
    for role in ROLES:
        session = sessions.get(role)
        if not isinstance(session, str) or not re.fullmatch(r"s[0-9]+", session):
            raise ValueError(f"Choose a CORe50 session like s1 for {role}.")
        if int(session[1:]) in test_sessions:
            raise ValueError("s3, s7 and s10 are CORe50 test sessions; the ladder uses them once at the end.")
    if len({int(sessions[role][1:]) for role in ROLES}) != len(ROLES):
        raise ValueError("Use a different CORe50 session for each role.")
    if any(not re.fullmatch(r"o[0-9]+", label) for label in untaught):
        raise ValueError("Use CORe50 object names like o5 for untaught objects.")

    for folder in (root, *(root / sessions[role] for role in ROLES)):
        if folder.is_symlink() or not folder.is_dir():
            raise ValueError(
                f"Expected a CORe50 folder at {folder}. CORe50 needs the team lead's approval to download."
            )
    entries = []
    for role in ROLES:
        for folder in _directories(root, root / sessions[role]):
            if not re.fullmatch(r"o[0-9]+", folder.name):
                raise ValueError(f"Expected a CORe50 object folder at {folder.relative_to(root)}.")
            label = UNTAUGHT if folder.name in untaught else folder.name
            entries.extend((role, label, path) for path in _picture_paths(root, folder, {".png"}))
    return entries


def _measure(samples: list[Sample], cutoff: float) -> dict:
    taught = right_guess = named_right = named_wrong = untaught_named = 0
    for similarity, guess, label in samples:
        named = guess is not None and similarity >= cutoff
        if label == UNTAUGHT:
            untaught_named += named
        else:
            taught += 1
            right_guess += guess == label
            named_right += named and guess == label
            named_wrong += named and guess != label
    untaught = len(samples) - taught
    row = {
        "taught_pictures": taught,
        "named_right": named_right,
        "named_wrong": named_wrong,
        "not_named": taught - named_right - named_wrong,
        "untaught_pictures": untaught,
        "untaught_named": untaught_named,
    }
    for name, successes, trials in zip(
        SHARES, (right_guess, named_right, untaught_named), (taught, taught, untaught), strict=True
    ):
        low, high = wilson_interval(successes, trials) or (None, None)
        row.update({name: successes / trials if trials else None, f"{name}_low": low, f"{name}_high": high})
    return row


def comparison_rows(
    model_name: str,
    manifest: dict,
    before: list[Sample],
    more_views: list[Sample],
    camera_cutoff: float | None,
    reason: str = "",
) -> list[dict]:
    package_cutoff = manifest.get("package_threshold", manifest["threshold"])
    trained_by = "trained by us" if manifest["trained_by"] == "us" else "pretrained"
    rows = []
    for name, cutoff, samples in (
        ("before", package_cutoff, before),
        ("views_only", package_cutoff, more_views),
        ("cutoff_only", camera_cutoff, before),
        ("after", camera_cutoff, more_views),
    ):
        row = {"model": model_name, "trained_by": trained_by, "row": name, "cutoff": cutoff}
        if cutoff is None:
            row["reason"] = reason
        else:
            row.update(_measure(samples, cutoff))
        rows.append(row)
    return rows


def _package_rows(model, manifest, config, root, entries, places) -> list[dict]:
    teach, teach_again, calibrate, find = (places[role] for role in ROLES)
    models = {model.name: model}
    calibration = score(models, root, [teach], calibrate, entries=entries)[model.name]
    reason = ""
    try:
        cutoff, _ = choose(calibration, config["min_taught_pictures"], config["min_untaught_pictures"])
    except ValueError as error:
        cutoff, reason = None, str(error)
    before = score(models, root, [teach], find, entries=entries)[model.name]
    more_views = score(models, root, [teach, teach_again], find, entries=entries)[model.name]
    return comparison_rows(model.name, manifest, before, more_views, cutoff, reason)


def _print_row(row: dict) -> None:
    title = f"{row['model']} ({row['trained_by']}) {row['row']}"
    if row["cutoff"] is None:
        print(f"{title}. {row['reason']}")
        return
    print(
        f"{title}. Cutoff {row['cutoff']:.4f}. "
        f"Named right {row['named_right']}/{row['taught_pictures']}. "
        f"Untaught named {row['untaught_named']}/{row['untaught_pictures']}."
    )


def _run(args) -> None:
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    note = {"config": str(args.config), "commit": git_commit()}
    if args.core50 is not None:
        root, mode = args.core50, "core50"
        settings = config["core50"]
        sessions = {role: getattr(args, role) or settings.get(role) for role in ROLES}
        untaught = set(settings.get("untaught", []))
        if args.untaught is not None:
            untaught = {label.strip() for label in args.untaught.split(",") if label.strip()}
        entries = read_core50(root, sessions, untaught, settings["test_sessions"])
        places = {role: role for role in ROLES}
        note["core50"] = {"sessions": sessions, "untaught": sorted(untaught)}
    else:
        root, mode = args.pictures, "live"
        places = config["places"]
        entries = read_labelled_folder(root, [places[role] for role in ROLES], teach_place=places["teach"])
    note["folder_hash"] = folder_hash(root, entries)
    device = pick_device()
    rows, packages = [], []
    for folder in args.package:
        model, manifest = load_matcher(folder, device)
        rows.extend(_package_rows(model, manifest, config, root, entries, places))
        packages.append({"name": model.name, "weights_sha256": manifest["weights_sha256"]})
    note["packages"] = packages

    args.results.mkdir(parents=True, exist_ok=True)
    csv_path = args.results / f"moved_item_{mode}_{date.today():%Y%m%d}.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    save_json(csv_path.with_suffix(".json"), note)
    for row in rows:
        _print_row(row)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--package", required=True, type=Path, action="append")
    data = parser.add_mutually_exclusive_group(required=True)
    data.add_argument("--pictures", type=Path)
    data.add_argument("--core50", type=Path)
    for role in ROLES:
        parser.add_argument(f"--{role.replace('_', '-')}", help="CORe50 session, such as s1.")
    parser.add_argument("--untaught", help="Comma-separated CORe50 objects, such as o5,o10.")
    parser.add_argument("--results", type=Path, default=Path("results"))
    try:
        _run(parser.parse_args(argv))
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
