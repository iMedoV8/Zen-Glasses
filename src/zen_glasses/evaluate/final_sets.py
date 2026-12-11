"""Final test of any final model on SOP test, CORe50's test sessions or PODS (task 137).

`evaluate --final` scores a run on its own test split only. This scores the final models of every
rung on the three test sets of training and data §8, through the same rules: committed targets, a
clean working tree, and one recorded use per setting and seed, written before any test picture is
read. Commit the results after each use, before the next one.

    uv run python -m zen_glasses.evaluate.final_sets --run <run folder> --test-set sop|core50|pods

--data-dir points at the run's own training data when its record names another computer's folder.
"""

import argparse
import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from zen_glasses import common
from zen_glasses.data.splits import read_split_file
from zen_glasses.evaluate.final import (
    FINAL_SEEDS,
    _append_use,
    _check_available,
    _head_with_targets,
    _read_uses,
    settings_sha256,
)
from zen_glasses.evaluate.locking import lock_folder
from zen_glasses.evaluate.reports import (
    _combine,
    _read_summary,
    _refuse_saved_test,
    is_fake,
    output_directory,
    save_evaluation,
)
from zen_glasses.evaluate.retrieval import gallery, leave_one_out
from zen_glasses.evaluate.runs import (
    VALIDATION_TOLERANCE,
    RecordedRun,
    ScoredSplit,
    _ensure_disjoint,
    _file_hash,
)

PODS_GROUPS = ("in_distribution", "pose", "distractors", "pose_and_distractors")


def _core50_kind(label):
    """CORe50's 50 objects come in 10 kinds of 5 lookalikes: o1-o5, o6-o10, ..."""
    return f"kind{(int(label[1:]) - 1) // 5}"


def _pods_kind(label):
    """PODS names objects <kind>_<name>, for example mugs_pink_plain."""
    return label.split("_", 1)[0]


@dataclass(frozen=True)
class TestSet:
    name: str
    data: str  # under the datasets folder
    label_rule: str
    gallery: str | None  # None: each picture searches all the others
    queries: dict = field(default_factory=dict)
    kind: object = None


TEST_SETS = {
    "sop": TestSet("sop_v1/test", "sop", "sop_product", None, {"test": "splits/sop_v1/test.txt"}),
    "core50": TestSet(
        "core50_v1/test",
        "core50/core50_128x128",
        "core50_object",
        "splits/core50_v1/teach.txt",
        {"test": "splits/core50_v1/test.txt"},
        _core50_kind,
    ),
    "pods": TestSet(
        "pods_v1/test",
        "pods/pictures",
        "pods_object",
        "splits/pods_v1/teach.txt",
        {group: f"splits/pods_v1/{group}.txt" for group in PODS_GROUPS},
        _pods_kind,
    ),
}


def _names(spec):
    if len(spec.queries) == 1:
        return [spec.name]
    return [*(f"{spec.name.split('/')[0]}/{group}" for group in spec.queries), spec.name]


def _features(run, crops):
    embeddings = common.embed_images(
        run.model, [crop.path for crop in crops], run.cfg["image_size"], run.device
    )
    # Rung 2: the probe's scores, normalised, are its features on items it never saw (§2.2).
    return run._logits(embeddings, "leave_one_out") if run.probe is not None else embeddings


def _search(spec, crops, embeddings, memory, memory_embeddings):
    labels = np.asarray([crop.object_id for crop in crops])
    groups = {label: spec.kind(label) for label in set(labels)} if spec.kind else None
    if memory is None:
        return leave_one_out(embeddings, labels, groups=groups)
    memory_labels = [crop.object_id for crop in memory]
    return gallery(embeddings, labels, memory_embeddings, memory_labels, groups=groups)


def score_test_set(run, key, repository, datasets, *, commit=None):
    """Read and score one test set with a loaded run. Call only after its use is recorded."""
    spec = TEST_SETS[key]
    root = (Path(datasets) / spec.data).resolve()
    repository = Path(repository)
    memory = memory_embeddings = None
    if spec.gallery:
        memory = read_split_file(repository / spec.gallery, root, spec.label_rule)
    pieces = []
    for list_path in spec.queries.values():
        crops = read_split_file(repository / list_path, root, spec.label_rule)
        if not crops:
            raise ValueError(f"No pictures in {list_path}.")
        if memory is not None:
            _ensure_disjoint(crops, memory)
        pieces.append((crops, _file_hash(repository / list_path)))
    if memory is not None:
        memory_embeddings = _features(run, memory)
    protocol = "gallery" if memory is not None else "leave_one_out"
    scored, all_crops, all_embeddings = [], [], []
    for name, (crops, sha256) in zip(_names(spec)[: len(pieces)], pieces, strict=True):
        embeddings = _features(run, crops)
        result = _search(spec, crops, embeddings, memory, memory_embeddings)
        scored.append(ScoredSplit(name, sha256, crops, result, protocol, commit, root))
        all_crops += crops
        all_embeddings.append(embeddings)
    if len(pieces) > 1:  # every group together, searched against the same gallery
        embeddings = np.concatenate(all_embeddings)
        result = _search(spec, all_crops, embeddings, memory, memory_embeddings)
        sha256 = hashlib.sha256("".join(sha for _, sha in pieces).encode()).hexdigest()
        scored.append(ScoredSplit(spec.name, sha256, all_crops, result, protocol, commit, root))
    return scored


def check_model(run):
    """Load the model and show it is the recorded one, by reproducing its validation score."""
    blend = run.metadata.get("blend")
    if blend is None:
        run.reproduce_validation()
        return
    # A blend (rung 6) has no training scores of its own; moved_item.json holds its SOP validation.
    saved = json.loads((run.path / "moved_item.json").read_text(encoding="utf-8"))
    run._load_model()
    crops, _ = run._load_split(run.cfg, "val", expected=run._expected_hash("val"), protect_test=True)
    labels = [crop.object_id for crop in crops]
    result = leave_one_out(run._embed(crops, run.cfg), labels)
    value = float(np.mean([query.hit_at_1 for query in result.queries]))
    if not abs(value - saved["sop_val_recall_at_1"]) <= VALIDATION_TOLERANCE:
        raise ValueError(
            f"Could not reproduce the blend's validation Recall@1 ({value:.4f}, saved "
            f"{saved['sop_val_recall_at_1']:.4f})."
        )


def evaluate_test_set(run_path, key, *, data_dir=None, datasets=None, out=None, repository=None):
    """Record one use of a test set for this model, then score it and save the results."""
    if key not in TEST_SETS:
        raise ValueError(f"--test-set: expected one of {', '.join(TEST_SETS)}")
    spec = TEST_SETS[key]
    repository = Path(repository or common.ROOT).resolve()
    datasets = Path(datasets or repository / "datasets")
    run = RecordedRun(run_path, data_dir=data_dir)
    rung, seed = run.cfg.get("rung"), run.metadata.get("seed")
    if is_fake(run):
        raise ValueError("A fake run cannot use the test set.")
    if type(rung) is not int or not 0 <= rung <= 8:
        raise ValueError("Final evaluation requires a rung number from 0 to 8.")
    if type(seed) is not int or seed not in FINAL_SEEDS:
        raise ValueError("Final evaluation uses seeds 0, 1 and 2.")
    # Find saving problems first: a use cannot be taken back.
    destination = output_directory(run, out, repository=repository)
    names = _names(spec)
    for name in names:
        _refuse_saved_test(run.path / "eval" / name / "scores.json", is_test=True)
    keys = [{"rung": rung, "test_set": name, "run": run.path.name} for name in names]
    _combine(_read_summary(destination / "ladder_summary.csv"), keys, is_test=True)

    folder = repository / "results"
    record = folder / "test_set_uses.csv"
    settings = settings_sha256(run)
    with lock_folder(folder):
        commit = _head_with_targets(repository, folder / "targets.md")
        _check_available(_read_uses(record), rung, spec.name, seed, settings)
        check_model(run)
        _append_use(
            record,
            {
                "used_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "rung": str(rung),
                "run": run.path.name,
                "test_set": spec.name,
                "seed": str(seed),
                "settings_sha256": settings,
                "weights_sha256": run.weights_sha256,
                "commit": commit,
            },
        )
    scored = score_test_set(run, key, repository, datasets, commit=commit)
    return [save_evaluation(run, split, out=out, is_test=True, repository=repository) for split in scored]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--test-set", choices=tuple(TEST_SETS), required=True)
    parser.add_argument("--data-dir", type=Path, help="the run's own training data on this computer")
    parser.add_argument("--datasets", type=Path, help="folder holding sop/, core50/ and pods/")
    args = parser.parse_args(argv)
    try:
        reports = evaluate_test_set(args.run, args.test_set, data_dir=args.data_dir, datasets=args.datasets)
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(str(error)) from None
    for report in reports:
        recall = next(row for row in report["metrics"] if row["metric"] == "recall_at_1")
        print(
            f"TEST SET | {report['test_set']} | {report['run']} | rung {report['rung']} | "
            f"Recall@1 {recall['value']:.4f} [{recall['ci_low']:.4f}, {recall['ci_high']:.4f}] "
            f"| {recall['queries']} queries"
        )
    print("Commit results/ before the next test use.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
