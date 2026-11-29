import csv
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from zen_glasses.common import Crop


@pytest.fixture
def evaluation(tmp_path):
    from zen_glasses.evaluate.retrieval import QueryScore, Retrieval
    from zen_glasses.evaluate.runs import ScoredSplit

    def make(name, hits, *, split_hash="a" * 64, labels=("a", "b"), files=("a.jpg", "b.jpg")):
        data = tmp_path / "data_fake"
        run_dir = tmp_path / name
        run_dir.mkdir(exist_ok=True)
        cfg = {
            "rung": 1,
            "run_name": name,
            "data_dir": str(data),
            "backbone": {"name": "stand_in", "pretrained": False},
        }
        run = SimpleNamespace(
            path=run_dir,
            cfg=cfg,
            recorded_config=cfg,
            metadata={"config": cfg, "seed": 0},
            method="frozen_knn",
            device="cpu",
            versions={"python": "test"},
            weights_sha256="b" * 64,
        )
        scored = ScoredSplit(
            "sop_v1/val",
            split_hash,
            [Crop(data / path, label, "val") for path, label in zip(files, labels, strict=True)],
            Retrieval([QueryScore(i, hit, True, float(hit), None, None) for i, hit in enumerate(hits)], 0),
            "leave_one_out",
        )
        return run, scored

    return make


def _rows(path):
    with path.open(newline="") as file:
        return list(csv.DictReader(file))


def test_train_evaluate_summary_extends_old_columns_and_replaces_validation(evaluation, tmp_path):
    from zen_glasses.evaluate.reports import save_evaluation

    out = tmp_path / "summary"
    out.mkdir()
    summary = out / "ladder_summary.csv"
    summary.write_text(
        "rung,test_set,metric,value,ci_low,ci_high,run\n"
        "0,sop_v1/test,recall_at_1,0.12345678912345678,,,earlier\n"
    )
    run, scored = evaluation("run", [True, False])
    save_evaluation(run, scored, out=out)
    run, scored = evaluation("run", [True, True])
    save_evaluation(run, scored, out=out)
    rows = _rows(summary)
    assert list(rows[0]) == [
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
    ]
    assert rows[0]["value"] == "0.12345678912345678"
    assert len(rows) == 4
    (recall,) = [r for r in rows if r["run"] == "run" and r["metric"] == "recall_at_1"]
    # Both independent products hit, so all means and limits are 1.
    assert [
        float(recall[field])
        for field in ("value", "ci_low", "ci_high", "ci_low_pictures", "ci_high_pictures")
    ] == [1] * 5
    assert (recall["products"], recall["queries"]) == ("2", "2")
    assert b"\r" not in summary.read_bytes()

    folder = run.path / "eval/sop_v1/val"
    assert [row["query"] for row in _rows(folder / "per_query.csv")] == ["a.jpg", "b.jpg"]
    saved = json.loads((folder / "scores.json").read_text())
    assert saved["weights_sha256"] == run.weights_sha256
    assert saved["split_sha256"] == scored.sha256
    assert saved["bootstrap_seed"] == 0
    assert saved["bootstrap_resamples"] == 1000


def test_train_evaluate_does_not_replace_test_results(evaluation, tmp_path):
    from zen_glasses.evaluate.reports import save_evaluation

    out = tmp_path / "summary"
    run, scored = evaluation("run", [True, False])
    scored.name = "sop_v1/test"
    save_evaluation(run, scored, out=out, is_test=True)
    summary = out / "ladder_summary.csv"
    original = summary.read_bytes()
    with pytest.raises(ValueError, match="test result"):
        save_evaluation(run, scored, out=out, is_test=True)
    assert summary.read_bytes() == original


@pytest.mark.parametrize(
    ("hits", "other_hits", "value", "verdict"),
    [
        ([True, True], [False, False], 1, "better"),
        ([False, False], [True, True], -1, "worse"),
        ([True, False], [False, True], 0, "no clear difference"),
    ],
)
def test_train_evaluate_compares_saved_hits(evaluation, tmp_path, hits, other_hits, value, verdict):
    from zen_glasses.evaluate.reports import save_evaluation

    out = tmp_path / "summary"
    other, old = evaluation("other", other_hits)
    save_evaluation(other, old, out=out)
    run, scored = evaluation("run", hits)
    report = save_evaluation(run, scored, out=out, against=other.path)
    assert report["verdict"] == verdict
    (difference,) = [r for r in _rows(out / "ladder_summary.csv") if r["metric"] == "recall_at_1_difference"]
    # Uniform differences are always +/-1; two opposite differences average zero.
    assert float(difference["value"]) == value
    assert difference["run"] == "run vs other"


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"split_hash": "c" * 64}, "sha256"),
        ({"files": ("b.jpg", "a.jpg")}, "queries"),
        ({"labels": ("b", "a")}, "labels"),
        ({"copy": True}, "same run"),
    ],
)
def test_train_evaluate_refuses_an_unpaired_or_duplicate_run(evaluation, tmp_path, changes, message):
    from zen_glasses.evaluate.reports import save_evaluation

    out = tmp_path / "summary"
    other, old = evaluation("other", [True, True])
    save_evaluation(other, old, out=out)
    arguments = {key: value for key, value in changes.items() if key != "copy"}
    run, scored = evaluation("run", [True, True], **arguments)
    if changes.get("copy"):
        run.metadata = other.metadata
    with pytest.raises(ValueError, match=message):
        save_evaluation(run, scored, out=out, against=other.path)
    assert not (run.path / "eval").exists()


@pytest.mark.parametrize("out", [None, Path("results/nested"), Path("alias")])
def test_train_evaluate_fake_runs_cannot_write_repository_results(evaluation, tmp_path, monkeypatch, out):
    from zen_glasses.evaluate.reports import save_evaluation

    results = tmp_path / "results"
    results.mkdir()
    (tmp_path / "alias").symlink_to(results, target_is_directory=True)
    monkeypatch.chdir(tmp_path)
    run, scored = evaluation("fake", [True, False])
    with pytest.raises(ValueError, match="--out"):
        save_evaluation(run, scored, out=out, repository=tmp_path)
    assert list(results.iterdir()) == []
    assert not (run.path / "eval").exists()


def test_train_evaluate_summary_can_share_the_eval_directory(evaluation, monkeypatch):
    import fcntl

    from zen_glasses.evaluate.reports import save_evaluation

    run, scored = evaluation("run", [True, False])
    dest = run.path / "eval" / scored.name
    lock = fcntl.flock

    def no_block(fd, operation):
        lock(fd, operation | fcntl.LOCK_NB)

    monkeypatch.setattr(fcntl, "flock", no_block)
    save_evaluation(run, scored, out=dest)
    assert (dest / "ladder_summary.csv").is_file()
    assert (dest / "scores.json").is_file()


def test_train_evaluate_rung_0_is_a_real_run(evaluation, tmp_path):
    from zen_glasses.evaluate.reports import save_evaluation

    (tmp_path / "results").mkdir()
    run, scored = evaluation("rung0", [True, False])
    # Rung 0 starts from random weights on purpose. We train it on real data.
    run.method = "fine_tune"
    run.cfg.update(rung=0, data_dir=str(tmp_path / "sop"), backbone={"name": "resnet18", "pretrained": False})
    scored.crops = [Crop(tmp_path / "sop" / crop.path.name, crop.object_id, "val") for crop in scored.crops]
    save_evaluation(run, scored, repository=tmp_path)
    rows = _rows(tmp_path / "results" / "ladder_summary.csv")
    assert {row["trained_by"] for row in rows} == {"us (from random weights)"}

    run.method = "frozen_knn"  # random weights that nobody trained are only a stand-in
    with pytest.raises(ValueError, match="--out"):
        save_evaluation(run, scored, repository=tmp_path)


def test_train_evaluate_removes_comparisons_of_changed_scores(evaluation, tmp_path):
    from zen_glasses.evaluate.reports import save_evaluation

    def comparisons():
        return {row["run"] for row in _rows(tmp_path / "ladder_summary.csv") if " vs " in row["run"]}

    for name in ("one", "two"):
        run, scored = evaluation(name, [True, False])
        save_evaluation(run, scored, out=tmp_path)
    for other in ("one", "two"):
        run, scored = evaluation("new", [True, True])
        save_evaluation(run, scored, out=tmp_path, against=tmp_path / other)
    assert comparisons() == {"new vs one", "new vs two"}  # same scores: both comparisons stay

    run, scored = evaluation("one", [False, False])
    save_evaluation(run, scored, out=tmp_path)
    assert comparisons() == {"new vs two"}  # "one" changed, so its comparison was out of date
    run, scored = evaluation("new", [False, True])
    save_evaluation(run, scored, out=tmp_path)
    assert comparisons() == set()


def test_train_evaluate_no_queries_gives_no_score(evaluation, tmp_path):
    from zen_glasses.evaluate.reports import save_evaluation

    run, scored = evaluation("empty", [], labels=(), files=())
    report = save_evaluation(run, scored, out=tmp_path)
    assert [row["value"] for row in report["metrics"]] == [None, None, None]


def test_train_evaluate_compares_saved_test_results_without_scoring(
    evaluation, tmp_path, monkeypatch, capsys
):
    from zen_glasses.evaluate import __main__ as command
    from zen_glasses.evaluate.reports import save_evaluation

    runs = {}
    for name, hits in (("old", [False, False]), ("new", [True, True])):
        runs[name], scored = evaluation(name, hits)
        scored.name = "sop_v1/test"
        runs[name].test_name = lambda: "sop_v1/test"
        save_evaluation(runs[name], scored, out=tmp_path, is_test=True)
    before = {row["run"]: row for row in _rows(tmp_path / "ladder_summary.csv")}
    monkeypatch.setattr(command, "RecordedRun", lambda path, data_dir: runs[Path(path).name])
    monkeypatch.setattr(command, "evaluate_final", lambda run: pytest.fail("The test set was scored again"))
    args = ["--run", str(tmp_path / "new"), "--split", "test", "--out", str(tmp_path)]
    for _ in range(2):  # repeating the comparison changes nothing
        command.main([*args, "--against", str(tmp_path / "old")])
        assert "new vs old | better" in capsys.readouterr().out
    rows = {row["run"]: row for row in _rows(tmp_path / "ladder_summary.csv")}
    assert rows.pop("new vs old")["value"] == "1.0"
    assert rows == before
