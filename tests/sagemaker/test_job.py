import builtins
import io
import json
from pathlib import Path

import pytest
import yaml
from PIL import Image

from zen_glasses import common


def _job_args(checkpoints, mode, config, cloud):
    return [
        "--config",
        config,
        "--mode",
        mode,
        "--commit",
        "a" * 40,
        "--checkpoints",
        str(checkpoints),
        "--image",
        cloud["image"],
        "--instance-type",
        cloud["instance_type"],
        "--weights-sha256",
        cloud["starting_weights"]["sha256"],
        "--code-sha256",
        cloud["code_sha256"],
        "--pictures-sha256",
        cloud["pictures_sha256"],
    ]


@pytest.mark.parametrize(
    ("config", "mode", "changes"),
    [
        ("configs/rung4_tuned.yaml", "train", {}),
        ("configs/rung5/triplet.yaml", "loso", {}),
        ("configs/rung5/../rung4_tuned.yaml", "train", {}),
        ("configs/rung5/triplet.yaml", "train", {"rung": 6}),
        ("configs/rung5/triplet.yaml", "train", {"method": "frozen_knn"}),
        ("configs/rung5/triplet.yaml", "train", {"extra_val": {}}),
        ("configs/rung5/triplet.yaml", "train", {"init_from": "runs/other"}),
        ("configs/rung5/triplet.yaml", "train", {"backbone": {"name": "dinov3_small", "pretrained": False}}),
        ("configs/rung5/triplet.yaml", "train", {"data_dir": "../outside"}),
        ("configs/rung5/triplet.yaml", "train", {"run_name": "../../escape"}),
        ("configs/rung5/triplet.yaml", "train", {"splits": {"train": "other", "val": "val", "test": "test"}}),
    ],
)
def test_train_ladder_refuses_ineligible_config(job_repo, config, mode, changes):
    from zen_glasses.sagemaker.job import validate_config

    path = job_repo / config
    cfg = yaml.safe_load(path.read_text())
    path.write_text(yaml.safe_dump({**cfg, **changes}))
    with pytest.raises(ValueError):
        validate_config(config, mode)


def test_train_ladder_resolves_config_paths_before_loading(job_repo):
    from zen_glasses.sagemaker.job import validate_config

    original = job_repo / "configs/rung5/triplet.yaml"
    outside = job_repo.parent / "outside.yaml"
    original.rename(outside)
    original.symlink_to(outside)
    with pytest.raises(ValueError):
        validate_config("configs/rung5/triplet.yaml", "train")


@pytest.mark.parametrize("mode", ["train", "search", "folds", "seeds"])
def test_train_tune_on_validation_job_modes_preserve_config_without_test(
    job_repo, stand_in_model, tmp_path, monkeypatch, cloud_record, mode
):
    from zen_glasses.sagemaker import job
    from zen_glasses.train import search

    config = "configs/rung4_tuned.yaml" if mode == "seeds" else "configs/rung5/triplet.yaml"
    cfg = common.load_config(config)
    expected = {name: value for name, value in cfg.items() if name not in ("run_dir", "objects_by_id")}
    checkpoints = tmp_path / "checkpoints"
    checkpoints.mkdir()
    seen = []
    gpu = {key: cloud_record[key] for key in ("gpu_name", "gpu_memory_bytes", "cuda_version", "native_bf16")}
    monkeypatch.setattr(job, "_gpu_record", lambda: seen.append("gpu") or gpu)
    monkeypatch.setattr(
        job, "_verify_weights", lambda _: seen.append("weights") or cloud_record["starting_weights"]
    )

    def guard(opener):
        def open_checked(path, *args, **kwargs):
            if isinstance(path, (str, Path)):
                assert Path(path).name not in {"test.txt", "999_0.png"}, f"Opened protected input {path}"
            return opener(path, *args, **kwargs)

        return open_checked

    for target in (builtins, io, Path, Image):
        monkeypatch.setattr(target, "open", guard(target.open))
    assert job.main(_job_args(checkpoints, mode, config, cloud_record)) == 0
    assert seen == ["gpu", "weights"]

    records = sorted(checkpoints.glob("runs/**/metadata.json"))
    assert len(records) == (3 if mode in ("seeds", "folds") else 1)
    for index, path in enumerate(records):
        metadata = json.loads(path.read_text())
        assert metadata["git_commit"] == "a" * 40
        assert metadata["cloud"] == cloud_record
        assert "test" not in metadata["splits"]
        if mode == "search":
            compared = search.apply_overrides(cfg, {"training.batch.p": 3})
            compared["training"].update(epochs=cfg["search"]["epochs"], seed=7, patience=None)
            assert metadata["config"] == {key: compared[key] for key in expected}
        elif mode in ("folds", "seeds"):
            assert metadata["config"] == {
                **expected,
                "training": {**expected["training"], "seed": 7 if mode == "folds" else index},
            }
        else:
            assert metadata["config"] == expected
    assert not (job_repo / cfg["splits"]["test"]).exists()


def test_repeat_run_records_job_refuses_wrong_commit(job_repo, monkeypatch, tmp_path, cloud_record):
    from zen_glasses.sagemaker import job

    def unexpected():
        pytest.fail("Checked the GPU for a different commit")

    monkeypatch.setattr(job, "_gpu_record", unexpected)
    (job_repo / "COMMIT").write_text("e" * 40 + "\n")
    with pytest.raises(ValueError, match="commit"):
        job.main(_job_args(tmp_path, "train", "configs/rung5/triplet.yaml", cloud_record))


@pytest.mark.parametrize("cuda", [False, True])
def test_fr006_refuses_gpu_without_native_bf16(monkeypatch, cuda):
    import torch

    from zen_glasses.sagemaker import job

    monkeypatch.setattr(torch.cuda, "is_available", lambda: cuda)
    calls = []
    monkeypatch.setattr(torch.cuda, "is_bf16_supported", lambda **kw: calls.append(kw) or False)
    with pytest.raises(RuntimeError, match="CUDA|bf16"):
        job._gpu_record()
    assert calls == ([{"including_emulation": False}] if cuda else [])


def test_fr006_dinov3_hash_checks_timm_cache_entry(tmp_path, monkeypatch):
    import hashlib

    import huggingface_hub
    import timm
    from timm.models import _hub

    from zen_glasses.models.backbones import BACKBONES
    from zen_glasses.sagemaker import job

    weights = tmp_path / "model.safetensors"
    weights.write_bytes(b"fake weights, never deserialized")
    digest = hashlib.sha256(weights.read_bytes()).hexdigest()
    calls = []

    def download(**kw):
        calls.append(kw)
        return str(weights)

    monkeypatch.setattr(huggingface_hub, "hf_hub_download", download)
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_OFFLINE", True)
    monkeypatch.setattr(_hub, "hf_hub_download", download)
    monkeypatch.setattr(_hub.safetensors.torch, "load_file", lambda path, **kw: path)
    job.download_weights()
    record = job._verify_weights(digest)
    assert record["repository"] == timm.models.get_pretrained_cfg(BACKBONES["dinov3_small"]).hf_hub_id
    assert record["filename"] == "model.safetensors"
    assert record["sha256"] == digest
    assert _hub.load_state_dict_from_hf(record["repository"]) == str(weights)
    online, offline, timm_call = calls
    for key in ("repo_id", "filename", "revision"):
        assert online[key] == offline[key] == timm_call[key]
    assert online["local_files_only"] is False
    assert offline["local_files_only"] is True
    with pytest.raises(ValueError, match="SHA-256"):
        job._verify_weights("a" * 64)
