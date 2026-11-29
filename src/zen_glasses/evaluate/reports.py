"""Save auditable scores and compare paired queries without rescoring the other run."""

import csv
import hashlib
import io
import json
import os
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from zen_glasses import common
from zen_glasses.evaluate.intervals import BOOTSTRAP_SEED, RESAMPLES, bootstrap_intervals
from zen_glasses.evaluate.locking import lock_folder
from zen_glasses.models.backbones import short_name
from zen_glasses.train.records import git_commit

SUMMARY_COLUMNS = (
    "rung",
    "test_set",
    "metric",
    "value",
    "ci_low",
    "ci_high",
    "run",
    "ci_low_pictures",
    "ci_high_pictures",
    "trained_by",
    "products",
    "queries",
)
QUERY_COLUMNS = ("query", "label", "hit_at_1", "hit_at_5", "average_precision", "group", "lookalike_hit")


def is_fake(run):
    """Fake data, stand-in models, and random weights that nobody trained. Rung 0 is real: we train it."""
    backbone = run.cfg["backbone"]
    locations = (run.cfg["data_dir"], run.recorded_config["data_dir"], run.path.name, run.cfg["run_name"])
    return (
        (run.method != "fine_tune" and not backbone["pretrained"])
        or short_name(backbone["name"]) == "stand_in"
        or any(
            part.lower().startswith(("fake", "data_fake")) for path in locations for part in Path(path).parts
        )
    )


def output_directory(run, out=None, *, repository=None):
    repository = Path(repository or common.ROOT)
    results = (repository / "results").resolve()
    destination = results if out is None else Path(out).resolve()
    if is_fake(run) and (destination.is_relative_to(results) or run.path.is_relative_to(results)):
        raise ValueError("Use --out outside the repository results directory for fake or random-weight runs.")
    return destination


def _trained_by(run):
    pretrained = run.cfg["backbone"]["pretrained"]
    if run.method == "frozen_knn":
        return "pretrained" if pretrained else "stand-in (random weights)"
    return "us (from pretrained weights)" if pretrained else "us (from random weights)"


def _per_query_rows(run, scored):
    root = Path(run.cfg["data_dir"])
    for result in scored.retrieval.queries:
        query = scored.crops[result.index]
        yield {
            "query": query.path.relative_to(root).as_posix(),
            "label": query.object_id,
            "hit_at_1": int(result.hit_at_1),
            "hit_at_5": int(result.hit_at_5),
            "average_precision": result.average_precision,
            "group": result.group,
            "lookalike_hit": None if result.lookalike_hit is None else int(result.lookalike_hit),
        }


def _metric_row(metric, values, labels, fields, *, against=None):
    intervals = bootstrap_intervals(values, labels, against=against)
    products = intervals.products or (None, None)
    pictures = intervals.pictures or (None, None)
    if against is not None:
        values = np.asarray(values) - np.asarray(against)
    return {
        **fields,
        "metric": metric,
        "value": float(np.mean(values)) if len(values) else None,
        "ci_low": products[0],
        "ci_high": products[1],
        "ci_low_pictures": pictures[0],
        "ci_high_pictures": pictures[1],
        "products": len(set(labels)),
        "queries": len(labels),
    }


def _score_rows(queries, fields):
    labels = [row["label"] for row in queries]
    rows = []
    for metric, column in (
        ("recall_at_1", "hit_at_1"),
        ("recall_at_5", "hit_at_5"),
        ("map_at_r", "average_precision"),
    ):
        rows.append(_metric_row(metric, [q[column] for q in queries], labels, fields))
    lookalikes = [q for q in queries if q["lookalike_hit"] is not None]
    if lookalikes:
        rows.append(
            _metric_row(
                "lookalike_recall_at_1",
                [q["lookalike_hit"] for q in lookalikes],
                [q["label"] for q in lookalikes],
                fields,
            )
        )
    return rows


def _saved_evaluation(run, test_set):
    """Read a saved evaluation and check that its two files belong together."""
    folder = Path(run).resolve() / "eval" / test_set
    if not (folder / "scores.json").is_file():
        raise ValueError(f"{Path(run).name} has no saved evaluation on {test_set}. Evaluate it first.")
    saved = json.loads((folder / "scores.json").read_text(encoding="utf-8"))
    contents = (folder / "per_query.csv").read_bytes()
    if hashlib.sha256(contents).hexdigest() != saved["per_query_sha256"]:
        raise ValueError(f"The per-query results of {Path(run).name} do not match its saved scores.")
    queries = list(csv.DictReader(io.StringIO(contents.decode("utf-8"), newline="")))
    return saved, [{**row, "hit_at_1": int(row["hit_at_1"])} for row in queries]


def _comparison(other, report, queries, fields):
    saved, old = _saved_evaluation(other, report["test_set"])
    if saved["run_id"] == report["run_id"]:
        raise ValueError("Cannot compare two copies of the same run.")
    if saved["split_sha256"] != report["split_sha256"] or saved["is_test"] != report["is_test"]:
        raise ValueError("The runs were not scored on the same split sha256.")
    if [row["query"] for row in old] != [row["query"] for row in queries]:
        raise ValueError("The runs do not have the same ordered queries.")
    labels = [q["label"] for q in queries]
    if [row["label"] for row in old] != labels:
        raise ValueError("The runs do not have the same query labels.")
    row = _metric_row(
        "recall_at_1_difference",
        [q["hit_at_1"] for q in queries],
        labels,
        {
            **fields,
            "run": f"{fields['run']} vs {saved['run']}",
            "trained_by": f"{fields['trained_by']} vs {saved['trained_by']}",
        },
        against=[q["hit_at_1"] for q in old],
    )
    verdict = "no clear difference"
    if row["ci_low"] is not None and row["ci_low"] > 0:
        verdict = "better"
    elif row["ci_high"] is not None and row["ci_high"] < 0:
        verdict = "worse"
    return row, verdict


def _csv_text(columns, rows):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _write_atomic(path, contents):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temp_path = Path(temporary.name)
        try:
            temporary.write(contents.encode("utf-8"))
            temporary.close()
            os.replace(temp_path, path)
        finally:
            temp_path.unlink(missing_ok=True)


@contextmanager
def _locks(*folders):
    """Lock each folder once, always in the same order, so two evaluations cannot block each other."""
    with ExitStack() as locks:
        for folder in sorted({Path(folder).resolve() for folder in folders}):
            locks.enter_context(lock_folder(folder))
        yield


def _read_summary(path):
    if not path.exists():
        return []
    if path.is_symlink():
        raise ValueError("The ladder summary must be a regular file.")
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) not in (SUMMARY_COLUMNS, SUMMARY_COLUMNS[:7]):
            raise ValueError("Unexpected ladder summary columns.")
        return list(reader)


def _as_text(row):
    return {key: "" if row.get(key) is None else str(row[key]) for key in SUMMARY_COLUMNS}


def _run_key(row):
    return row["rung"], row["test_set"], row["run"]


def _combine(existing, new, *, is_test):
    """Replace validation rows, never test rows. Drop comparisons whose scores have changed."""
    existing, new = [_as_text(row) for row in existing], [_as_text(row) for row in new]
    keys = {_run_key(row) for row in new}
    replaced = [row for row in existing if _run_key(row) in keys]
    if is_test and replaced:
        raise ValueError("A test result already exists in the summary.")
    kept = [row for row in existing if _run_key(row) not in keys]
    for row in replaced:
        if " vs " not in row["run"] and row not in new:  # this run's own score has changed
            kept = [
                other
                for other in kept
                if other["test_set"] != row["test_set"] or row["run"] not in other["run"].split(" vs ")
            ]
    return sorted(kept + new, key=lambda row: (*_run_key(row), row["metric"]))


def _refuse_saved_test(scores, *, is_test):
    if scores.exists() and (is_test or json.loads(scores.read_text(encoding="utf-8")).get("is_test")):
        raise ValueError("A test result already exists for this run and split.")


def check_can_save_test(run, *, out=None):
    """Find saving problems before the test set is used, because that use cannot be taken back."""
    if is_fake(run):
        raise ValueError("A fake run cannot use the test set.")
    destination = output_directory(run, out)
    test_set = run.test_name()
    folder = run.path / "eval" / test_set
    _refuse_saved_test(folder / "scores.json", is_test=True)
    key = {"rung": run.cfg.get("rung"), "test_set": test_set, "run": run.path.name}
    _combine(_read_summary(destination / "ladder_summary.csv"), [key], is_test=True)
    for path in (destination, folder):
        path.mkdir(parents=True, exist_ok=True)
        _write_atomic(path / ".evaluation-write-check", "")
        (path / ".evaluation-write-check").unlink()


def compare_saved_test(run, against, *, out=None):
    """Compare two saved test results. This never opens or scores the test set."""
    destination = output_directory(run, out)
    report, queries = _saved_evaluation(run.path, run.test_name())
    if not report["is_test"]:
        raise ValueError("The saved evaluation is not a test result.")
    fields = {key: report[key] for key in ("rung", "test_set", "run", "trained_by")}
    row, verdict = _comparison(against, report, queries, fields)
    summary = destination / "ladder_summary.csv"
    destination.mkdir(parents=True, exist_ok=True)
    with _locks(destination):
        existing = _read_summary(summary)
        if _as_text(row) not in [_as_text(old) for old in existing]:
            _write_atomic(summary, _csv_text(SUMMARY_COLUMNS, _combine(existing, [row], is_test=True)))
    return {**report, "metrics": [row], "verdict": verdict}


def save_evaluation(run, scored, *, out=None, is_test=False, against=None, repository=None):
    destination = output_directory(run, out, repository=repository)
    folder = run.path / "eval" / scored.name
    if is_fake(run) and folder.resolve().is_relative_to(
        (Path(repository or common.ROOT) / "results").resolve()
    ):
        raise ValueError("An evaluation folder may not send fake scores into repository results.")
    queries = list(_per_query_rows(run, scored))
    query_csv = _csv_text(QUERY_COLUMNS, queries)
    fields = {
        "rung": run.cfg.get("rung"),
        "test_set": scored.name,
        "run": run.path.name,
        "trained_by": _trained_by(run),
    }
    rows = _score_rows(queries, fields)
    report = {
        **fields,
        "run_id": hashlib.sha256(json.dumps(run.metadata, sort_keys=True).encode("utf-8")).hexdigest(),
        "is_test": is_test,
        "split_sha256": scored.sha256,
        "per_query_sha256": hashlib.sha256(query_csv.encode("utf-8")).hexdigest(),
        "weights_sha256": run.weights_sha256,
        "seed": run.metadata["seed"],
        "device": str(run.device),
        "versions": run.versions,
        "git_commit": scored.commit or git_commit(repository or common.ROOT),
        "training_commit": run.metadata.get("git_commit"),
        "config": run.recorded_config,
        "data_dir": run.cfg["data_dir"],
        "protocol": scored.protocol,
        "dropped": scored.retrieval.dropped,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_resamples": RESAMPLES,
        "metrics": rows,
    }
    if against is not None:
        if Path(against).resolve() == run.path:
            raise ValueError("Cannot compare a run against the same run.")
        comparison, report["verdict"] = _comparison(against, report, queries, fields)
        rows.append(comparison)

    destination.mkdir(parents=True, exist_ok=True)
    folder.mkdir(parents=True, exist_ok=True)
    summary = destination / "ladder_summary.csv"
    report_json = json.dumps(report, indent=2, allow_nan=False) + "\n"
    with _locks(destination, folder):
        scores = folder / "scores.json"
        _refuse_saved_test(scores, is_test=is_test)
        combined = _combine(_read_summary(summary), rows, is_test=is_test)
        # Save the run's own files first: the summary can be rebuilt from them.
        _write_atomic(folder / "per_query.csv", query_csv)
        _write_atomic(scores, report_json)
        _write_atomic(summary, _csv_text(SUMMARY_COLUMNS, combined))
    return report
