"""Measure the biggest planned batches using the normal training step."""

import gc
from copy import deepcopy
from pathlib import Path
from statistics import median
from time import perf_counter

import torch

from zen_glasses.common import ConfigError, check_config, list_split, pick_device
from zen_glasses.data.sampler import pk_batches
from zen_glasses.sagemaker.bootstrap import atomic_json
from zen_glasses.train import runner

_WARMUP_STEPS = 5
_MEASURED_STEPS = 20
_TRIPLET = "configs/rung5/triplet.yaml"
_SUPCON = "configs/rung5/supcon.yaml"
_FULL = "configs/rung6/full.yaml"
_CASES = (
    ("rung5_triplet", _TRIPLET),
    ("rung5_supcon", _SUPCON),
    ("rung6_full", _FULL),
    ("rung6_full_supcon", _FULL),
)


def _largest_batch(cfg):
    training = cfg["training"]
    choices = [training["batch"]["p"]]
    space = cfg.get("search", {}).get("space", {})
    for name in ("training.batch.p", "batch.p"):
        if name in space:
            entry = space[name]
            if entry["type"] != "choice":
                raise ConfigError("The paid test needs explicit search choices for batch.p.")
            choices.extend(entry["values"])
    if any(type(value) is not int or value < 2 for value in choices):
        raise ConfigError("Invalid batch.p in the paid test search choices.")
    return max(choices)


def _case_config(name, source):
    from zen_glasses.sagemaker.job import validate_config

    cfg = validate_config(source, "paid-test")
    training = cfg["training"]
    if name == "rung6_full_supcon":
        supcon = validate_config(_SUPCON, "paid-test")["training"]
        for key in ("loss", "margin", "miner"):
            training[key] = supcon[key]
        training.pop("loss_params", None)
        if "loss_params" in supcon:
            training["loss_params"] = deepcopy(supcon["loss_params"])
        training["lr"].pop("loss", None)
    training["batch"]["p"] = _largest_batch(cfg)
    check_config({key: val for key, val in cfg.items() if key not in ("run_dir", "objects_by_id")})
    return cfg


def _measure(cfg, record, device):
    rng = runner.training_rng(cfg["training"])
    crops = list_split(cfg, "train")
    ids = sorted({crop.object_id for crop in crops})
    if len(ids) < record["p"]:
        raise ConfigError("The training split has too few products for the planned batch.")
    index = {label: i for i, label in enumerate(ids)}

    model = runner.new_training_model(cfg, device)
    loss, optimizer = runner.make_training_optimizer(cfg, model, device, len(ids))
    batches = runner.prepare_training_batches(cfg, device, optimizer, loss, len(crops))
    model.train()
    load_seconds, step_seconds = [], []
    for i, batch in enumerate(pk_batches(crops, batches.p, batches.k, _WARMUP_STEPS + _MEASURED_STEPS, rng)):
        measured = i >= _WARMUP_STEPS
        if measured:
            torch.cuda.synchronize(device)
            start = perf_counter()
        x, y = runner.load_training_batch(batch, batches, index, device)
        if measured:
            torch.cuda.synchronize(device)
            loaded = perf_counter()
        runner.training_step(x, y, model, loss, optimizer, batches)
        if measured:
            torch.cuda.synchronize(device)
            finished = perf_counter()
            load_seconds.append(loaded - start)
            step_seconds.append(finished - loaded)
            record["measured_steps"] += 1
        else:
            record["warmup_steps"] += 1

    record.update(median_load_seconds=median(load_seconds), median_step_seconds=median(step_seconds))


def run_paid_test(checkpoints: Path, commit: str, cloud: dict) -> None:
    """Save each result as it finishes and keep going if a case fails."""
    report = {"commit": commit, "cloud": cloud, "cases": []}
    device = pick_device()
    for name, source in _CASES:
        record = {
            "case": name,
            "config": source,
            "status": "completed",
            "warmup_steps": 0,
            "measured_steps": 0,
        }
        try:
            cfg = _case_config(name, source)
            training = cfg["training"]
            p, k = training["batch"]["p"], training["batch"]["k"]
            views = 2 if training["loss"] == "supcon" else 1
            record.update(
                p=p,
                k=k,
                loss=training["loss"],
                views=views,
                images_per_step=p * k * views,
                gpu_total_memory_bytes=cloud["gpu_memory_bytes"],
            )
            torch.cuda.reset_peak_memory_stats(device)
            try:
                _measure(cfg, record, device)
            finally:
                record.update(
                    peak_allocated_bytes=torch.cuda.max_memory_allocated(device),
                    peak_reserved_bytes=torch.cuda.max_memory_reserved(device),
                )
        except torch.cuda.OutOfMemoryError:
            record["status"] = "out_of_memory"
        except Exception as error:
            record.update(status="failed", error_type=type(error).__name__, message=str(error)[:500])
        try:
            gc.collect()
            torch.cuda.empty_cache()
        except Exception as error:
            record.update(status="failed", error_type=type(error).__name__, message=str(error)[:500])
        report["cases"].append(record)
        atomic_json(checkpoints / "paid_test.json", report)
        print(f"Paid test {name}: {record['status']}", flush=True)

    if any(case["status"] == "failed" for case in report["cases"]):
        raise RuntimeError("A paid test case failed. See paid_test.json.")
