"""Run the existing training commands with checked weights and cloud run records."""

import os
from pathlib import Path, PureWindowsPath

import torch

from zen_glasses import common
from zen_glasses.common import ConfigError, load_config
from zen_glasses.models.backbones import BACKBONES
from zen_glasses.sagemaker.bootstrap import JOB_OPTIONS, JobParser, _check_arguments, atomic_json
from zen_glasses.train.records import git_commit
from zen_glasses.train.runner import train
from zen_glasses.train.search import run_mode

_SOP_SPLITS = {name: f"splits/sop_v1/{name}.txt" for name in ("train", "val", "test")}
_WEIGHTS_FILENAME = "model.safetensors"


def validate_config(config: str | Path, mode: str) -> dict:
    """Load a config allowed for this job mode, without touching CUDA or data."""
    path = (common.ROOT / config).resolve()
    configs = common.ROOT / "configs"
    if path == configs / "rung4_tuned.yaml" and mode == "seeds":
        rung = 4
    elif (
        path.parent in (configs / "rung5", configs / "rung6")
        and path.suffix == ".yaml"
        and mode in ("train", "search", "folds", "seeds", "paid-test")
    ):
        rung = int(path.parent.name[-1])
    else:
        raise ConfigError("Config and mode must be rung 4 tuned seeds or a rung 5 or 6 job.")

    cfg = load_config(path)
    if cfg.get("rung") != rung or cfg.get("method") != "fine_tune":
        raise ConfigError("The config needs its folder's rung and method: fine_tune.")
    if "extra_val" in cfg or "init_from" in cfg:
        raise ConfigError("SageMaker configs cannot use extra_val or init_from.")
    if cfg["splits"] != _SOP_SPLITS or Path(cfg["data_dir"]) != common.ROOT / "datasets/sop":
        raise ConfigError("SageMaker configs need the sop_v1 splits and datasets/sop.")
    if cfg["backbone"] != {"name": "dinov3_small", "pretrained": True}:
        raise ConfigError("SageMaker configs need pretrained dinov3_small.")
    training = cfg["training"]
    if training.get("mixed_precision") != "bf16":
        raise ConfigError("SageMaker configs need training.mixed_precision: bf16.")
    name = cfg["run_name"]
    if (
        not isinstance(name, str)
        or Path(name).parts != (name,)
        or name == ".."
        or ("\\" in name or PureWindowsPath(name).drive)
    ):
        raise ConfigError("run_name must be a plain folder name.")
    if mode == "search":
        if "search" not in cfg:
            raise ConfigError("Search mode needs a search block.")
        for name in cfg["search"]["space"]:
            first, dot, rest = name.partition(".")
            setting = rest if first == "training" and dot else name
            if setting == "mixed_precision" or (
                setting.split(".")[0] not in training and not (first == "model" and dot)
            ):
                raise ConfigError(f"Search cannot override {name} in a SageMaker job.")
    return cfg


def _gpu_record():
    if not torch.cuda.is_available():
        raise RuntimeError("The job needs a CUDA GPU.")
    if not torch.cuda.is_bf16_supported(including_emulation=False):
        raise RuntimeError("The job needs native bf16 on the CUDA GPU.")
    gpu = torch.cuda.get_device_properties(torch.cuda.current_device())
    return {
        "gpu_name": gpu.name,
        "gpu_memory_bytes": gpu.total_memory,
        "cuda_version": torch.version.cuda,
        "native_bf16": True,
    }


def _weights_file(*, local_files_only):
    import timm
    from huggingface_hub import hf_hub_download
    from timm.models import _hub

    cfg = timm.models.get_pretrained_cfg(BACKBONES["dinov3_small"])
    if (
        not _hub._has_safetensors
        or not cfg.hf_hub_id
        or cfg.hf_hub_filename not in (None, _hub.HF_WEIGHTS_NAME, _WEIGHTS_FILENAME)
    ):
        raise RuntimeError("The timm model does not use the expected Hub safetensors file.")
    repository, revision = _hub.hf_split(cfg.hf_hub_id)
    path = hf_hub_download(
        repo_id=repository,
        filename=_WEIGHTS_FILENAME,
        revision=revision,
        local_files_only=local_files_only,
    )
    return repository, Path(path)


def download_weights() -> None:
    """Fill the Hub cache in the separate process with network access."""
    _weights_file(local_files_only=False)


def _verify_weights(expected):
    import hashlib

    from huggingface_hub.constants import HF_HUB_OFFLINE

    if not HF_HUB_OFFLINE:
        raise RuntimeError("The training process must use the offline Hub cache.")
    repository, path = _weights_file(local_files_only=True)
    with path.open("rb") as file:
        sha256 = hashlib.file_digest(file, "sha256").hexdigest()
    if sha256 != expected:
        raise ValueError("The cached starting weights SHA-256 differs from the job settings.")
    return {"repository": repository, "filename": _WEIGHTS_FILENAME, "sha256": sha256}


def main(argv: list[str] | None = None) -> int:
    parser = JobParser(description=__doc__, allow_abbrev=False)
    for option in JOB_OPTIONS:
        parser.add_argument(f"--{option}", required=True)
    parser.add_argument("--checkpoints", required=True)
    args = parser.parse_args(argv)
    _check_arguments(vars(args))
    cfg = validate_config(args.config, args.mode)
    if git_commit(common.ROOT) != args.commit:
        raise ValueError("The packaged commit differs from the job settings.")
    cloud = {
        "image": args.image,
        "instance_type": args.instance_type,
        **_gpu_record(),
        "starting_weights": _verify_weights(args.weights_sha256),
        "code_sha256": args.code_sha256,
        "pictures_sha256": args.pictures_sha256,
    }
    checkpoints = Path(args.checkpoints).resolve()
    run_dir = checkpoints / "runs" / cfg["run_name"]
    cfg["run_dir"] = str(run_dir)
    cloud_path = common.ROOT.parent / "cloud.json"
    atomic_json(cloud_path, cloud)
    previous = os.environ.get("ZG_CLOUD_RECORD")
    os.environ["ZG_CLOUD_RECORD"] = str(cloud_path)
    try:
        if args.mode == "train":
            train(cfg, run_dir, record_test=False)
        elif args.mode == "paid-test":
            from zen_glasses.sagemaker.paid_test import run_paid_test

            run_paid_test(checkpoints, args.commit, cloud)
        else:
            run_mode(cfg, args.mode)
    finally:
        if previous is None:
            os.environ.pop("ZG_CLOUD_RECORD", None)
        else:
            os.environ["ZG_CLOUD_RECORD"] = previous
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
