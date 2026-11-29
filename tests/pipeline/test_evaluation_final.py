import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from zen_glasses import common


def _git(root, *args):
    subprocess.run(
        ["git", "-c", "user.name=Evaluation tests", "-c", "user.email=test@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
    )


def _commit(root):
    _git(root, "add", "--all")
    _git(root, "commit", "-m", "Synthetic evaluation fixture")


@pytest.fixture
def fake_repository(tmp_path, monkeypatch):
    root = tmp_path
    monkeypatch.setattr(common, "ROOT", root)
    monkeypatch.setenv("ZEN_DEVICE", "cpu")
    _git(root, "init")
    (root / ".gitignore").write_text("/data_fake/\n/runs/\n/lists/\n.evaluation.lock\n")
    results = root / "results"
    results.mkdir()
    (results / "targets.md").write_text("Synthetic target\n")
    _commit(root)
    data = root / "data_fake"
    (root / "lists").mkdir()
    splits, fingerprints = {}, {}
    for split in ("val", "test"):
        files = []
        for item, color in enumerate(("red", "blue")):
            for i in range(2):
                path = data / f"{split}{item}_{i}.jpg"
                path.parent.mkdir(exist_ok=True)
                Image.new("RGB", (32, 32), color).save(path)
                files.append(path.name)
        path = root / "lists" / f"{split}.txt"
        contents = ("\n".join(files) + "\n").encode()
        path.write_bytes(contents)
        splits[split] = str(path)
        fingerprints[split] = {"sha256": hashlib.sha256(contents).hexdigest(), "crops": 4}
    run = root / "runs" / "baseline"
    run.mkdir(parents=True)
    cfg = {
        "data_dir": str(data),
        "run_name": "baseline",
        "method": "frozen_knn",
        "rung": 1,
        "image_size": 32,
        "backbone": {"name": "resnet18", "pretrained": False},
        "label_rule": "sop_product",
        "splits": splits,
    }
    (run / "metadata.json").write_text(json.dumps({"config": cfg, "seed": 0, "splits": fingerprints}))
    # For each of the four synthetic pictures, an identical picture of its product comes first.
    (run / "scores.json").write_text(json.dumps({"recall_at_1": 1, "recall_at_5": 1}))
    return root, run, Path(splits["test"])


def _change_run(run, **changes):
    path = run / "metadata.json"
    record = json.loads(path.read_text())
    record["config"].update(changes)
    path.write_text(json.dumps(record))


def _deny_test_reads(monkeypatch, test_file):
    original = Path.open

    def checked(path, *args, **kwargs):
        assert path.resolve() != test_file.resolve(), "Test list was opened before the use was recorded"
        if path.is_relative_to(test_file.parents[1] / "data_fake"):
            assert not path.name.startswith("test"), "A test picture was opened before its use was recorded"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", checked)


@pytest.mark.parametrize(
    ("reason", "message"),
    [
        ("untracked", "clean"),
        ("modified", "clean"),
        ("staged", "clean"),
        ("empty targets", "targets"),
        ("missing targets", "targets"),
        ("wrong validation", "reproduce"),
        ("no rung", "rung"),
        ("no git", "git"),
        ("bad git", "git"),
        ("damaged log", "record"),
    ],
)
def test_train_tune_on_validation_refusals_leave_test_unread(fake_repository, monkeypatch, reason, message):
    from zen_glasses.evaluate.final import evaluate_final
    from zen_glasses.evaluate.runs import RecordedRun

    root, run, test_file = fake_repository
    targets = root / "results" / "targets.md"
    log = root / "results" / "test_set_uses.csv"
    if reason == "untracked":
        (root / "untracked.txt").touch()
    elif reason == "modified":
        targets.write_text("Changed targets")
    elif reason == "staged":
        targets.write_text("Changed targets")
        _git(root, "add", "results/targets.md")
    elif reason == "empty targets":
        targets.write_text("  \n")
        _commit(root)
    elif reason == "missing targets":
        targets.unlink()
        _commit(root)
        (root / "results").mkdir(exist_ok=True)
    elif reason == "wrong validation":
        (run / "scores.json").write_text('{"recall_at_1": 0}')
    elif reason == "no rung":
        _change_run(run, rung=None)
    elif reason == "no git":
        monkeypatch.setenv("PATH", "")
    elif reason == "bad git":
        (root / ".git").rename(root / "saved-git")
    elif reason == "damaged log":
        log.write_text("used_at,wrong\n")
        _commit(root)
    _deny_test_reads(monkeypatch, test_file)
    with pytest.raises(ValueError, match=message):
        evaluate_final(RecordedRun(run), repository=root)
    if reason == "damaged log":
        assert log.read_text() == "used_at,wrong\n"
    else:
        assert not log.exists()


@pytest.mark.parametrize("failure", ["crash", "changed list", "success"])
def test_train_tune_on_validation_use_is_synced_before_test_access(fake_repository, monkeypatch, failure):
    from zen_glasses.evaluate.final import evaluate_final
    from zen_glasses.evaluate.runs import RecordedRun

    root, run, test_file = fake_repository
    log = root / "results" / "test_set_uses.csv"
    if failure == "changed list":
        test_file.write_bytes(test_file.read_bytes() + b"\n")
    original_open = Path.open
    original_sync = os.fsync
    synced_log = False

    def sync(fd):
        nonlocal synced_log
        original_sync(fd)
        if log.exists() and log.stat().st_ino == os.fstat(fd).st_ino:
            synced_log = True

    def checked(path, *args, **kwargs):
        if path.resolve() == test_file or path.name.startswith("test0") or path.name.startswith("test1"):
            assert synced_log
            with original_open(log, newline="") as file:
                (row,) = csv.DictReader(file)
            assert row["run"] == "baseline"
            assert row["seed"] == "0"
            assert row["test_set"] == "lists/test"
            if failure == "crash":
                raise RuntimeError("simulated scoring crash")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(os, "fsync", sync)
    monkeypatch.setattr(Path, "open", checked)
    if failure == "success":
        evaluated = evaluate_final(RecordedRun(run), repository=root)
        assert all(query.hit_at_1 for query in evaluated.retrieval.queries)
    else:
        error, message = (RuntimeError, "crash") if failure == "crash" else (ValueError, "sha256")
        with pytest.raises(error, match=message):
            evaluate_final(RecordedRun(run), repository=root)
    assert synced_log
    _commit(root)
    synced_log = False
    with pytest.raises(ValueError, match="already"):
        evaluate_final(RecordedRun(run), repository=root)
    assert not synced_log


@pytest.mark.parametrize("alias", ["symlink", "parent", "hardlink", "sessions"])
def test_train_tune_on_validation_recognizes_an_aliased_test_split(fake_repository, monkeypatch, alias):
    from zen_glasses.evaluate.runs import RecordedRun

    root, run, test_file = fake_repository
    if alias in ("symlink", "hardlink"):
        path = root / "lists" / "alternate.txt"
        if alias == "symlink":
            path.symlink_to(test_file)
        else:
            path.hardlink_to(test_file)
        splits = {"val": str(path)}
    elif alias == "parent":
        splits = {"val": str(test_file.parent / ".." / "lists" / "test.txt")}
    else:
        crops = root / "data_fake" / "crops"
        (crops / "s4").mkdir(parents=True)
        (crops / "s3").symlink_to(crops / "s4", target_is_directory=True)
        splits = {"val": ["s3"], "test": ["s4"]}
    _change_run(run, splits=splits)
    _deny_test_reads(monkeypatch, test_file)
    monkeypatch.setattr(common, "list_split", lambda *args: pytest.fail("Listed an aliased test set"))
    with pytest.raises(ValueError, match="test split"):
        RecordedRun(run).reproduce_validation()


@pytest.mark.parametrize("rung", [1, 5, 6])
def test_train_tune_on_validation_one_setting_per_rung_and_one_use_per_seed(fake_repository, rung):
    from zen_glasses.evaluate.final import evaluate_final
    from zen_glasses.evaluate.runs import RecordedRun

    root, run, _ = fake_repository
    path = run / "metadata.json"
    record = json.loads(path.read_text())
    record["config"]["rung"] = rung
    path.write_text(json.dumps(record))
    evaluate_final(RecordedRun(run), repository=root)
    _commit(root)
    record["config"].update(run_name="renamed", data_dir="/another/computer/data_fake")
    path.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="already"):
        evaluate_final(RecordedRun(run, data_dir=root / "data_fake"), repository=root)
    record["seed"] = 1
    path.write_text(json.dumps(record))
    evaluate_final(RecordedRun(run, data_dir=root / "data_fake"), repository=root)
    _commit(root)
    record["config"]["image_size"] = 64
    record["seed"] = 0
    path.write_text(json.dumps(record))
    if rung in (5, 6):
        evaluate_final(RecordedRun(run, data_dir=root / "data_fake"), repository=root)
    else:
        with pytest.raises(ValueError, match="setting"):
            evaluate_final(RecordedRun(run, data_dir=root / "data_fake"), repository=root)


def test_train_tune_on_validation_two_processes_cannot_both_pass(fake_repository):
    root, run, _ = fake_repository
    code = """
import sys
from pathlib import Path
from zen_glasses import common
from zen_glasses.evaluate.final import evaluate_final
from zen_glasses.evaluate.runs import RecordedRun

common.ROOT = Path(sys.argv[1])
try:
    evaluate_final(RecordedRun(sys.argv[2]), repository=common.ROOT)
except ValueError as error:
    print(error)
    raise SystemExit(1) from None
"""
    args = [sys.executable, "-c", code, str(root), str(run)]
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as left:
        with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as right:
            outputs = [process.communicate(timeout=40) for process in (left, right)]
            assert sorted([left.returncode, right.returncode]) == [0, 1], outputs
    assert any("clean" in stdout for stdout, _ in outputs)
    with (root / "results" / "test_set_uses.csv").open(newline="") as file:
        assert len(list(csv.DictReader(file))) == 1


@pytest.mark.parametrize("overlap", [False, True])
def test_train_tune_on_validation_session_gallery_stays_disjoint(fake_repository, monkeypatch, overlap):
    from zen_glasses.evaluate.final import evaluate_final
    from zen_glasses.evaluate.runs import RecordedRun
    from zen_glasses.train.records import split_fingerprint

    root, run, _ = fake_repository
    data = root / "data_fake"
    queries = []
    for session in ("s1", "s3", "s4"):
        for label, color in (("a", "red"), ("b", "blue")):
            p = data / "crops" / session / label / "0.jpg"
            p.parent.mkdir(parents=True)
            Image.new("RGB", (32, 32), color).save(p)
            if session == "s4":
                queries.append(p)
    if overlap:
        shared = data / "crops" / "s3" / "a" / "0.jpg"
        shared.unlink()
        shared.hardlink_to(queries[0])
    path = run / "metadata.json"
    record = json.loads(path.read_text())
    record["config"].update(splits={"train": ["s1"], "val": ["s3"], "test": ["s4"]}, eval_protocol="gallery")
    record["splits"] = {"test": {"sha256": split_fingerprint(queries, data), "crops": 2}}
    path.write_text(json.dumps(record))
    original = common.embed_images
    embedded = []

    def track(model, paths, *args):
        embedded.append({p.parent.parent.name for p in paths})
        return original(model, paths, *args)

    monkeypatch.setattr(common, "embed_images", track)
    if overlap:
        with pytest.raises(ValueError, match="hard-linked"):
            evaluate_final(RecordedRun(run), repository=root)
        assert embedded == []
        assert not (root / "results" / "test_set_uses.csv").exists()
    else:
        scored = evaluate_final(RecordedRun(run), repository=root)
        assert scored.name == "data_fake/s4"
        assert scored.sha256 == record["splits"]["test"]["sha256"]
        assert {"s1", "s3"} in embedded
        # Red and blue each have an identical gallery picture.
        assert [q.hit_at_1 for q in scored.retrieval.queries] == [True, True]


def test_train_tune_on_validation_data_override_does_not_change_test_set_identity(fake_repository):
    from shutil import copytree

    from zen_glasses.evaluate.final import evaluate_final
    from zen_glasses.evaluate.runs import RecordedRun

    root, run, _ = fake_repository
    data = root / "data_fake"
    for session in ("s3", "s4"):
        for label, color in (("a", "red"), ("b", "blue")):
            for image in range(2):
                path = data / "crops" / session / label / f"{image}.jpg"
                path.parent.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (32, 32), color).save(path)
    _change_run(run, splits={"val": ["s3"], "test": ["s4"]}, eval_protocol="leave_one_out")
    record_path = run / "metadata.json"
    record = json.loads(record_path.read_text())
    record["splits"] = {}
    record_path.write_text(json.dumps(record))
    evaluate_final(RecordedRun(run), repository=root)
    _commit(root)
    relocated = data / "renamed-copy"
    copytree(data, relocated)
    with pytest.raises(ValueError, match="already"):
        evaluate_final(RecordedRun(run, data_dir=relocated), repository=root)
    with (root / "results/test_set_uses.csv").open(newline="") as file:
        assert [row["test_set"] for row in csv.DictReader(file)] == ["data_fake/s4"]


def test_train_tune_on_validation_allows_only_the_planned_seeds(fake_repository):
    from zen_glasses.evaluate.final import evaluate_final
    from zen_glasses.evaluate.runs import RecordedRun

    root, run, _ = fake_repository
    record = json.loads((run / "metadata.json").read_text())
    record["seed"] = 3  # the final setting runs seeds 0, 1 and 2
    (run / "metadata.json").write_text(json.dumps(record))
    with pytest.raises(ValueError, match="seeds 0, 1 and 2"):
        evaluate_final(RecordedRun(run), repository=root)
    assert not (root / "results" / "test_set_uses.csv").exists()


@pytest.mark.parametrize(("rung", "planned"), [(1, 1), (5, 5), (6, 10)])
def test_train_tune_on_validation_allows_only_the_planned_number_of_settings(rung, planned):
    from zen_glasses.evaluate.final import _check_available

    rows = []
    for number in range(planned):
        setting = f"{number:064x}"
        _check_available(rows, rung, "sop_v1/test", 0, setting)
        rows.append({"rung": str(rung), "test_set": "sop_v1/test", "seed": "0", "settings_sha256": setting})
    with pytest.raises(ValueError, match="setting"):
        _check_available(rows, rung, "sop_v1/test", 0, f"{planned:064x}")
    _check_available(rows, rung, "sop_v1/test", 1, f"{0:064x}")  # another seed of a setting already used


def _final(monkeypatch, run, *args):
    """Run the final command, but fail the test if it ever gets as far as using the test set."""
    from zen_glasses.evaluate import __main__ as command

    monkeypatch.setattr(command, "evaluate_final", lambda run: pytest.fail("The test set was used"))
    command.main(["--run", str(run), "--split", "test", "--final", *args])


def test_train_tune_on_validation_final_refuses_to_compare_first(fake_repository, monkeypatch, capsys):
    _, run, _ = fake_repository
    with pytest.raises(SystemExit):
        _final(monkeypatch, run, "--against", str(run.parent / "missing"))
    assert "Score first" in capsys.readouterr().err


def test_train_tune_on_validation_fake_run_cannot_use_the_record(fake_repository, monkeypatch, tmp_path):
    _, run, _ = fake_repository
    with pytest.raises(SystemExit, match="fake"):
        _final(monkeypatch, run, "--out", str(tmp_path / "elsewhere"))


@pytest.mark.parametrize("problem", ["summary columns", "saved result", "summary row"])
def test_train_tune_on_validation_checks_saving_before_using_the_test_set(
    fake_repository, monkeypatch, problem
):
    from zen_glasses.evaluate import reports

    root, run, _ = fake_repository
    monkeypatch.setattr(reports, "is_fake", lambda run: False)
    summary = root / "results" / "ladder_summary.csv"
    if problem == "summary columns":
        summary.write_text("something,else\n")
    elif problem == "summary row":
        summary.write_text(
            ",".join(reports.SUMMARY_COLUMNS) + "\n1,lists/test,recall_at_1,1,,,baseline,,,,,\n"
        )
    else:
        saved = run / "eval" / "lists" / "test"
        saved.mkdir(parents=True)
        (saved / "scores.json").write_text("{}")
    with pytest.raises(SystemExit, match="columns|already exists"):
        _final(monkeypatch, run)


def test_repeat_run_records_evaluation_also_starts_on_windows():
    # Windows has no fcntl module. Rung 3's weights are on a Windows laptop.
    code = """
import sys
import pandas, sklearn.linear_model, timm, torch, torchvision
sys.modules["fcntl"] = None  # importing it now fails, as on Windows
import zen_glasses.evaluate.__main__
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr[-800:]
