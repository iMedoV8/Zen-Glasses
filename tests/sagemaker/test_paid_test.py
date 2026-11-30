import itertools
import json
from pathlib import Path

import pytest
import torch
import yaml
from PIL import Image

from zen_glasses.train import runner


@pytest.fixture
def benchmark(job_repo, stand_in_model, tmp_path, cloud_record, monkeypatch):
    from zen_glasses.sagemaker import paid_test

    def forbidden(*args, **kwargs):
        pytest.fail("The paid test cannot validate, embed or save a model.")

    for name in ("score_validation", "embed_images", "load_trained"):
        monkeypatch.setattr(runner, name, forbidden)
    monkeypatch.setattr(torch, "save", forbidden)

    def guard(opener):
        def checked(path, *args, **kwargs):
            if isinstance(path, (str, Path)):
                assert Path(path).name not in {
                    "test.txt",
                    "val.txt",
                    "6_0.png",
                    "6_1.png",
                    "7_0.png",
                    "7_1.png",
                    "999_0.png",
                }, f"Opened a non-training input: {path}"
            return opener(path, *args, **kwargs)

        return checked

    monkeypatch.setattr(Path, "open", guard(Path.open))
    monkeypatch.setattr(Image, "open", guard(Image.open))
    events = []
    for name in ("synchronize", "reset_peak_memory_stats", "empty_cache"):
        monkeypatch.setattr(torch.cuda, name, lambda *args, _name=name: events.append(_name))
    monkeypatch.setattr(torch.cuda, "max_memory_allocated", lambda device: 102)
    monkeypatch.setattr(torch.cuda, "max_memory_reserved", lambda device: 202)

    ticks = iter(itertools.accumulate(itertools.cycle((3, 1, 2)), initial=0))
    monkeypatch.setattr(paid_test, "perf_counter", lambda: next(ticks))
    return paid_test, tmp_path / "paid_test.json", cloud_record, events


def test_fr005_paid_test_measures_four_training_only_cases(benchmark, monkeypatch, job_repo):
    paid_test, output, cloud, events = benchmark
    full = job_repo / "configs/rung6/full.yaml"
    cfg = yaml.safe_load(full.read_text())
    cfg["training"]["batch"] = {"p": 4, "k": 3}
    full.write_text(yaml.safe_dump(cfg))
    batches, steps, saved = [], [], []
    load, step, write = runner.load_training_batch, runner.training_step, paid_test.atomic_json

    def load_batch(*args):
        batches.append(len(args[0]))
        return load(*args)

    def training_step(*args):
        steps.append(len(args[0]))
        return step(*args)

    def write_case(path, record):
        write(path, record)
        saved.append(len(json.loads(path.read_text())["cases"]))

    monkeypatch.setattr(runner, "load_training_batch", load_batch)
    monkeypatch.setattr(runner, "training_step", training_step)
    monkeypatch.setattr(paid_test, "atomic_json", write_case)
    paid_test.run_paid_test(output.parent, "a" * 40, cloud)

    report = json.loads(output.read_text())
    assert report["commit"] == "a" * 40
    assert report["cloud"] == cloud
    cases = report["cases"]
    assert saved == [1, 2, 3, 4]
    assert [case["loss"] for case in cases] == ["triplet", "supcon", "triplet", "supcon"]
    assert [case["p"] for case in cases] == [3, 3, 4, 4]
    assert [case["k"] for case in cases] == [2, 2, 3, 3]
    assert [case["views"] for case in cases] == [1, 2, 1, 2]
    assert [case["images_per_step"] for case in cases] == [6, 12, 12, 24]
    assert batches == [6] * 50 + [12] * 50
    assert steps == [6] * 25 + [12] * 50 + [24] * 25
    assert events.count("reset_peak_memory_stats") == 4
    for case in cases:
        assert case["status"] == "completed"
        assert case["warmup_steps"] == 5
        assert case["measured_steps"] == 20
        assert case["median_load_seconds"] == 3
        assert case["median_step_seconds"] == 1
        assert case["peak_allocated_bytes"] == 102
        assert case["peak_reserved_bytes"] == 202
        assert case["gpu_total_memory_bytes"] == cloud["gpu_memory_bytes"]
        assert not ({"score", "loss_value", "validation"} & case.keys())
    assert list(output.parent.iterdir()).count(output) == 1
    assert not list(output.parent.rglob("*.pt"))


@pytest.mark.parametrize("other_error", [False, True])
def test_fr005_paid_test_keeps_remaining_cases_after_failure(benchmark, monkeypatch, other_error):
    paid_test, output, cloud, events = benchmark
    step = runner.training_step
    calls = 0

    def training_step(*args):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise torch.cuda.OutOfMemoryError("case too large")
        if other_error and calls == 27:
            raise ValueError("synthetic training problem")
        return step(*args)

    monkeypatch.setattr(runner, "training_step", training_step)
    if other_error:
        with pytest.raises(RuntimeError, match="paid test"):
            paid_test.run_paid_test(output.parent, "a" * 40, cloud)
    else:
        paid_test.run_paid_test(output.parent, "a" * 40, cloud)

    cases = json.loads(output.read_text())["cases"]
    assert [case["status"] for case in cases] == [
        "out_of_memory",
        "completed",
        "failed" if other_error else "completed",
        "completed",
    ]
    assert cases[0]["p"] == 3 and cases[0]["measured_steps"] == 0
    assert cases[0]["peak_allocated_bytes"] == 102
    assert cases[0]["peak_reserved_bytes"] == 202
    if other_error:
        assert cases[2]["error_type"] == "ValueError"
        assert cases[2]["message"] == "synthetic training problem"
    assert events.count("empty_cache") == 4


def test_fr005_paid_test_records_an_invalid_case_and_continues(benchmark, job_repo):
    paid_test, output, cloud, _ = benchmark
    (job_repo / "configs/rung5/triplet.yaml").unlink()
    with pytest.raises(RuntimeError, match="paid test"):
        paid_test.run_paid_test(output.parent, "a" * 40, cloud)
    cases = json.loads(output.read_text())["cases"]
    assert [case["status"] for case in cases] == ["failed", "completed", "completed", "completed"]
    assert cases[0]["error_type"] == "FileNotFoundError"


def test_fr005_paid_test_records_cleanup_failure_and_continues(benchmark, monkeypatch):
    paid_test, output, cloud, _ = benchmark
    cleanups = 0

    def clear():
        nonlocal cleanups
        cleanups += 1
        if cleanups == 1:
            raise RuntimeError("synthetic allocator error")

    monkeypatch.setattr(torch.cuda, "empty_cache", clear)
    with pytest.raises(RuntimeError, match="paid test"):
        paid_test.run_paid_test(output.parent, "a" * 40, cloud)
    cases = json.loads(output.read_text())["cases"]
    assert [case["status"] for case in cases] == ["failed", "completed", "completed", "completed"]
    assert cases[0]["message"] == "synthetic allocator error"
