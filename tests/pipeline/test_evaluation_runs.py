import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from zen_glasses import common
from zen_glasses.train.runner import train


@pytest.fixture
def make_run(tmp_path, monkeypatch):
    monkeypatch.setenv("ZEN_DEVICE", "cpu")

    def make(method, *, files=False):
        data = tmp_path / "original"
        cfg = common.load_config("configs/fake.yaml")
        cfg.update(data_dir=str(data), method=method, image_size=32, rung=7)
        cfg["objects"] = cfg["objects"][:2]
        cfg["objects_by_id"] = {item["id"]: item for item in cfg["objects"]}
        cfg["training"].update(epochs=1, batches_per_epoch=1, batch={"p": 2, "k": 2})
        cfg["probe"] = {"epochs": 1, "lr": 0.01, "weight_decay": 0, "batch_size": 4, "seed": 1}
        rng = np.random.default_rng(1)
        sessions = {"train": ["s1"], "val": ["s3"], "test": ["s4"]}
        cfg["splits"] = {}
        for split, (session,) in sessions.items():
            paths = []
            for i, item in enumerate(cfg["objects"]):
                for j in range(2):
                    pic = (
                        data / "products" / f"{split}{i}_{j}.jpg"
                        if files
                        else data / "crops" / session / item["id"] / f"{j}.jpg"
                    )
                    pic.parent.mkdir(parents=True, exist_ok=True)
                    Image.fromarray(rng.integers(0, 256, (32, 32, 3), dtype=np.uint8)).save(pic)
                    paths.append(pic.relative_to(data).as_posix())
            if files:
                source = tmp_path / f"{split}.txt"
                source.write_text("\n".join(paths) + "\n")
                cfg["splits"][split] = str(source)
                cfg["label_rule"] = "sop_product"
            else:
                cfg["splits"][split] = [session]
        run = train(cfg, tmp_path / "run")
        return run, data

    return make


def _snapshot(run):
    return {path.relative_to(run): path.read_bytes() for path in run.rglob("*") if path.is_file()}


@pytest.mark.parametrize(
    ("method", "files"),
    [("fine_tune", False), ("frozen_knn", True), ("linear_probe", False), ("linear_probe", True)],
)
def test_repeat_run_records_rebuilds_saved_models_without_changing_run(make_run, tmp_path, method, files):
    from zen_glasses.evaluate.runs import RecordedRun

    run, data = make_run(method, files=files)
    before = _snapshot(run)
    moved = data.rename(tmp_path / "moved")
    rebuilt = RecordedRun(run, data_dir=moved)
    scored = rebuilt.reproduce_validation()
    saved = json.loads(before[Path("scores.json")])
    # Four pictures: each recall is one quarter times the number of successful searches.
    assert len(scored.retrieval.queries) == 4
    for k in (1, 5):
        assert sum(getattr(q, f"hit_at_{k}") for q in scored.retrieval.queries) / 4 == pytest.approx(
            saved[f"recall_at_{k}"], abs=0.005
        )
    assert len(rebuilt.weights_sha256) == 64
    if not files:
        assert all(q.group == "bottles" for q in scored.retrieval.queries)
    assert _snapshot(run) == before


def test_repeat_run_records_refuses_changed_split_file(make_run, tmp_path, monkeypatch):
    from zen_glasses.evaluate.runs import RecordedRun

    run, _ = make_run("frozen_knn", files=True)
    with (tmp_path / "val.txt").open("a") as file:
        file.write("\n")  # Same rows and scores, different file hash.

    def forbidden(*args, **kwargs):
        pytest.fail("Validation pictures were opened before the split hash was checked.")

    monkeypatch.setattr(common, "embed_images", forbidden)
    before = _snapshot(run)
    with pytest.raises(ValueError, match="sha256"):
        RecordedRun(run).reproduce_validation()
    assert _snapshot(run) == before


def test_repeat_run_records_refuses_wrong_validation_score(make_run):
    from zen_glasses.evaluate.runs import RecordedRun

    run, _ = make_run("fine_tune")
    path = run / "scores.json"
    saved = json.loads(path.read_text())
    saved["recall_at_1"] = 0 if saved["recall_at_1"] > 0.5 else 1
    path.write_text(json.dumps(saved))
    before = _snapshot(run)
    with pytest.raises(ValueError, match="reproduce"):
        RecordedRun(run).reproduce_validation()
    assert _snapshot(run) == before


def test_repeat_run_records_cache_requires_current_settings(make_run, monkeypatch):
    from zen_glasses.evaluate.runs import RecordedRun
    from zen_glasses.train import records

    run, _ = make_run("frozen_knn", files=True)
    before = _snapshot(run)
    embed = common.embed_images
    calls = []

    def track(*args, **kwargs):
        calls.append(True)
        return embed(*args, **kwargs)

    monkeypatch.setattr(common, "embed_images", track)
    RecordedRun(run).reproduce_validation()
    assert calls == []
    monkeypatch.setattr(records, "software_versions", lambda: {"python": "different"})
    RecordedRun(run).reproduce_validation()
    assert calls == [True]
    assert _snapshot(run) == before


def test_train_evaluate_run_command_prints_both_intervals(make_run, tmp_path, capsys):
    from zen_glasses.evaluate.__main__ import main

    run, _ = make_run("frozen_knn", files=True)
    capsys.readouterr()
    main(["--run", str(run), "--split", "val", "--out", str(tmp_path / "summary")])
    output = capsys.readouterr().out
    assert "validation" in output
    assert "products" in output and "decides" in output and "pictures" in output
    assert "4 queries" in output and "2 products" in output
    assert "trained_by" in output
    assert (tmp_path / "summary" / "ladder_summary.csv").exists()


def test_train_evaluate_legacy_command_still_scores_validation(make_run, tmp_path, monkeypatch, capsys):
    import yaml

    from zen_glasses.evaluate import baselines
    from zen_glasses.evaluate.__main__ import main

    run, _ = make_run("fine_tune")
    root_run = tmp_path / "runs"
    root_run.mkdir()
    run = run.rename(root_run / "fake")
    monkeypatch.setattr(common, "ROOT", tmp_path)
    monkeypatch.setattr(baselines, "ROOT", tmp_path)
    cfg = json.loads((run / "metadata.json").read_text())["config"]
    config = tmp_path / "legacy.yaml"
    config.write_text(yaml.safe_dump(cfg))
    capsys.readouterr()
    main(["--config", str(config), "--split", "val"])
    assert "Results on the val split" in capsys.readouterr().out
    assert (run / "summary.csv").exists()


@pytest.mark.parametrize("args", [["--run", "unopened-run"], ["--config", "unopened-config"]])
def test_train_tune_on_validation_command_refuses_unguarded_test_before_inputs(args, capsys):
    from zen_glasses.evaluate.__main__ import main

    with pytest.raises(SystemExit):
        main([*args, "--split", "test"])
    assert "test" in capsys.readouterr().err.lower()


def test_train_tune_on_validation_legacy_config_cannot_alias_the_test_file(tmp_path, monkeypatch):
    import yaml

    from zen_glasses.evaluate.__main__ import main

    monkeypatch.setattr(common, "ROOT", tmp_path)
    test = tmp_path / "splits/sop_v1/test.txt"
    test.parent.mkdir(parents=True)
    test.write_text("fake test list\n")
    val = tmp_path / "validation.txt"
    val.symlink_to(test)
    cfg = {
        "data_dir": str(tmp_path),
        "run_name": "fake",
        "method": "frozen_knn",
        "image_size": 32,
        "backbone": {"name": "stand_in", "pretrained": False},
        "label_rule": "sop_product",
        "splits": {"train": "train.txt", "val": str(val)},
    }
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(cfg))
    original = Path.open

    def deny_open(path, *args, **kwargs):
        assert path.resolve() != test
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", deny_open)
    with pytest.raises(SystemExit, match="test split"):
        main(["--config", str(path)])


def test_train_tune_on_validation_legacy_config_cannot_open_an_aliased_test_crop(tmp_path, monkeypatch):
    import yaml

    from zen_glasses.evaluate import baselines
    from zen_glasses.evaluate.__main__ import main

    cfg = yaml.safe_load((common.ROOT / "configs/fake.yaml").read_text())
    cfg["data_dir"] = str(tmp_path)
    item = cfg["objects"][0]["id"]
    test_crop = tmp_path / "crops" / "s4" / item / "test.jpg"
    val_crop = tmp_path / "crops" / "s3" / item / "alias.jpg"
    test_crop.parent.mkdir(parents=True)
    val_crop.parent.mkdir(parents=True)
    Image.new("RGB", (32, 32), "red").save(test_crop)
    val_crop.symlink_to(test_crop)
    config = tmp_path / "legacy.yaml"
    config.write_text(yaml.safe_dump(cfg))
    monkeypatch.setattr(baselines, "load_trained", lambda *args: pytest.fail("Reached model loading"))
    with pytest.raises(SystemExit, match="session|symlink"):
        main(["--config", str(config)])


def test_repeat_run_records_reproduces_rung7_extra_validation_after_data_move(make_run, tmp_path):
    from zen_glasses.evaluate.runs import RecordedRun

    run, data = make_run("fine_tune")
    record = run / "metadata.json"
    metadata = json.loads(record.read_text())
    metadata["config"]["extra_val"] = {
        "name": "extra_s3",
        "data_dir": str(data),
        "splits": {"train": ["s1"], "val": ["s3"], "test": ["s4"]},
    }
    record.write_text(json.dumps(metadata))
    score_file = run / "scores.json"
    scores = json.loads(score_file.read_text())
    # The extra set repeats this fixture's primary validation, so its best-epoch score is equal.
    scores["extra_val_after"] = scores["recall_at_1"]
    score_file.write_text(json.dumps(scores))
    before = _snapshot(run)
    rebuilt = RecordedRun(run, data_dir=data.rename(tmp_path / "moved"))
    rebuilt.reproduce_validation()
    assert _snapshot(run) == before
