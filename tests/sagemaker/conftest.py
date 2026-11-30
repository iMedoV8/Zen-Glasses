import subprocess
import sys

import pytest
from PIL import Image

# Packages are built on macOS or Linux, and jobs run on Linux. Run records are still tested on Windows.
collect_ignore = (
    [
        "test_bootstrap.py",
        "test_packages.py",
        "test_plan.py",
        "test_aws.py",
        "test_launch.py",
        "test_download.py",
    ]
    if sys.platform == "win32"
    else []
)


GET_OPTIONS = {
    "Bucket": "--bucket",
    "Key": "--key",
    "ExpectedBucketOwner": "--expected-bucket-owner",
    "IfMatch": "--if-match",
    "Range": "--range",
}


@pytest.fixture
def commit_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True, timeout=20).strip()

    git("init", "--quiet", "--initial-branch=main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgsign", "false")
    git("config", "core.hooksPath", str(repo / "no-hooks"))
    return repo, git


@pytest.fixture
def fake_pictures(tmp_path):
    data = tmp_path / "pictures"
    (data / "items").mkdir(parents=True)
    paths = ["items/a.png", "items/b.png", "items/c.png"]
    for index, path in enumerate(paths):
        Image.new("RGB", (16, 16), (index, 0, 0)).save(data / path)
    train, val = tmp_path / "train.txt", tmp_path / "val.txt"
    train.write_text(paths[1] + "\n" + paths[0] + "\n")
    val.write_text(paths[2] + "\n")
    return data, train, val


@pytest.fixture
def cloud_record():
    return {
        "image": "image.example.invalid/training@sha256:" + "a" * 64,
        "instance_type": "ml.g6.2xlarge",
        "gpu_name": "Fake GPU",
        "gpu_memory_bytes": 1024,
        "cuda_version": "13.0",
        "native_bf16": True,
        "starting_weights": {
            "repository": "timm/fake",
            "filename": "model.safetensors",
            "sha256": "b" * 64,
        },
        "code_sha256": "c" * 64,
        "pictures_sha256": "d" * 64,
    }


@pytest.fixture
def job_repo(tmp_path, monkeypatch):
    import yaml

    from zen_glasses import common
    from zen_glasses.train import records, search

    source = common.ROOT
    code = tmp_path / "code"
    sop = code / "datasets/sop"
    sop.mkdir(parents=True)
    split_dir = code / "splits/sop_v1"
    split_dir.mkdir(parents=True)
    for name, products in (("train", range(6)), ("val", range(6, 8))):
        pictures = []
        for product in products:
            for index in range(2):
                picture = f"{product}_{index}.png"
                Image.new("RGB", (32, 32), (20 * product, index * 50, 0)).save(sop / picture)
                pictures.append(picture)
        (split_dir / f"{name}.txt").write_text("\n".join(pictures) + "\n")
    for config in ("rung4_tuned.yaml", "rung5/triplet.yaml", "rung5/supcon.yaml", "rung6/full.yaml"):
        cfg = yaml.safe_load((source / "configs" / config).read_text())
        cfg["image_size"] = 32
        cfg["model"]["embed_dim"] = 8
        cfg["training"].update(epochs=1, batches_per_epoch=1, batch={"p": 2, "k": 2})
        cfg["search"].update(trials=1, subset=1.0, epochs=1, seed=7)
        cfg["search"]["space"] = {"training.batch.p": {"type": "choice", "values": [3]}}
        dest = code / "configs" / config
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(yaml.safe_dump(cfg))
    (code / "COMMIT").write_text("a" * 40 + "\n")
    monkeypatch.setattr(common, "ROOT", code)
    monkeypatch.setattr(records, "ROOT", code)
    monkeypatch.setattr(search, "ROOT", code)
    monkeypatch.setenv("ZEN_DEVICE", "cpu")
    return code


@pytest.fixture
def stand_in_model(monkeypatch):
    import torch
    from torch import nn

    from zen_glasses.models import embedding

    class TinyBackbone(nn.Module):
        num_features = 8

        def __init__(self):
            super().__init__()
            self.blocks = nn.Sequential(nn.Linear(3, 8), nn.Linear(8, 8))
            self.norm = nn.LayerNorm(8)

        def forward(self, images):
            return self.norm(self.blocks(images.mean(dim=(-1, -2))))

    monkeypatch.setattr(embedding, "build_backbone", lambda *_args, **_options: TinyBackbone())
    before = torch.get_num_threads()
    torch.set_num_threads(1)
    yield
    torch.set_num_threads(before)


@pytest.fixture(autouse=True)
def forbid_real_aws(monkeypatch):
    import os
    from pathlib import Path

    original = subprocess.Popen.__init__

    def guarded(self, args, *positional, **options):
        command = args if isinstance(args, (list, tuple)) else [args]
        for program in (options.get("executable"), *command[:1]):
            if program is not None and Path(os.fsdecode(program)).name.lower() in {"aws", "aws.exe"}:
                pytest.fail("Tests must use the fake AWS runner")
        return original(self, args, *positional, **options)

    monkeypatch.setattr(subprocess.Popen, "__init__", guarded)


@pytest.fixture
def private_folder(tmp_path):
    folder = tmp_path.resolve() / "private"
    folder.mkdir(mode=0o700)
    return folder


@pytest.fixture
def settings_data():
    return {
        "profile": "zen-test",
        "region": "us-east-1",
        "account_id": "123456789012",
        "sign_in": "root",
        "bucket": "zen-fake-bucket",
        "prefix": "zen/test",
        "role_arn": "arn:aws:iam::123456789012:role/zen-training",
        "total_limit_usd": "10",
        "job_limits": {"ml.g6.2xlarge": 3},
    }


@pytest.fixture
def training_data(private_folder):
    return {
        "name": "rung-five",
        "kind": "training",
        "commit": "a" * 40,
        "code_folder": str(private_folder / "code"),
        "code_sha256": "b" * 64,
        "pictures_folder": str(private_folder / "pictures"),
        "pictures_sha256": "c" * 64,
        "weights_sha256": "d" * 64,
        "image": "763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training@sha256:" + "1" * 64,
        "instance_type": "ml.g6.2xlarge",
        "volume_gb": 50,
        "hours_per_job": "0.33333",
        "price_per_hour_usd": "1.222",
        "other_costs_usd": "0.007",
        "batch_limit_usd": "5",
        "max_jobs": 3,
        "jobs": [{"name": "triplet", "config": "configs/rung5/triplet.yaml", "mode": "search"}],
    }


@pytest.fixture
def write_private():
    def write(path, contents):
        path.write_text(contents, encoding="utf-8")
        path.chmod(0o600)
        return path

    return write


@pytest.fixture
def fake_aws(tmp_path, monkeypatch):
    import json
    import shutil
    from collections import deque
    from pathlib import Path

    class Runner:
        def __init__(self):
            self.calls = []
            self.expected = deque()

        def expect(self, service, action, reply=None, *, params=None, stderr=None, body=None):
            self.expected.append(((service, action), reply, params, stderr, body))

        def __call__(self, argv, **options):
            invoked = tuple(argv[1:3])
            request = {}
            if "--cli-input-json" in argv:
                path = Path(argv[argv.index("--cli-input-json") + 1].removeprefix("file://"))
                assert path.stat().st_mode & 0o777 == 0o600
                request = json.loads(path.read_text())
            if invoked == ("s3api", "get-object"):
                # The real AWS tool 2.42.7 refuses --cli-input-json here. Each value must be an option.
                assert "--cli-input-json" not in argv, "Unknown options: --cli-input-json"
                for field, option in GET_OPTIONS.items():
                    values = [item.partition("=")[2] for item in argv if item.startswith(option + "=")]
                    if values:
                        (request[field],) = values
                assert {"Bucket", "Key"} <= request.keys(), "Required: --bucket, --key"
            self.calls.append((invoked, request, argv, options))
            assert self.expected, f"Unexpected AWS call: {invoked}"
            expected, reply, params, stderr, body = self.expected.popleft()
            assert invoked == expected
            if params is not None:
                assert request == params
            if isinstance(reply, Exception):
                raise reply
            if body is not None:
                if invoked == ("s3api", "get-object"):
                    Path(argv[-1]).write_bytes(body)
                else:
                    assert Path(argv[argv.index("--body") + 1]).read_bytes() == body
            return subprocess.CompletedProcess(
                argv, int(stderr is not None), "" if reply is None else json.dumps(reply), stderr or ""
            )

    original = shutil.which
    program = tmp_path.resolve() / "aws"
    program.write_text("Fake runner only\n")
    program.chmod(0o700)
    monkeypatch.setattr(
        shutil, "which", lambda name, *a, **kw: str(program) if name == "aws" else original(name, *a, **kw)
    )
    runner = Runner()
    yield runner
    assert not runner.expected, "Expected AWS calls were not made"


@pytest.fixture
def aws_identity(settings_data, fake_aws):
    def expect():
        account = settings_data["account_id"]
        fake_aws.expect(
            "sts", "get-caller-identity", {"Account": account, "Arn": f"arn:aws:iam::{account}:root"}
        )

    return expect


@pytest.fixture
def aws_bucket(fake_aws):
    def expect():
        fake_aws.expect("s3api", "get-bucket-location", {"LocationConstraint": None})
        blocks = ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")
        fake_aws.expect(
            "s3api",
            "get-public-access-block",
            {"PublicAccessBlockConfiguration": dict.fromkeys(blocks, True)},
        )
        fake_aws.expect(
            "s3api",
            "get-bucket-encryption",
            {
                "ServerSideEncryptionConfiguration": {
                    "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}],
                }
            },
        )

    return expect


@pytest.fixture
def launch_project(
    commit_repo,
    fake_pictures,
    fake_aws,
    private_folder,
    write_private,
    settings_data,
    training_data,
    monkeypatch,
):
    import json

    import yaml

    from zen_glasses.sagemaker import launch, packages
    from zen_glasses.sagemaker.plan import check_plan, check_settings

    repo, git = commit_repo
    data, train, val = fake_pictures
    for name, contents in (
        ("src/zen_glasses/sagemaker/bootstrap.py", "# fake bootstrap\n"),
        ("configs/rung5/triplet.yaml", "fixture: true\n"),
        ("splits/sop_v1/train.txt", train.read_text()),
        ("splits/sop_v1/val.txt", val.read_text()),
    ):
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)
    git("add", ".")
    git("commit", "-m", "Test launcher")
    head = git("rev-parse", "HEAD")
    git("remote", "add", "origin", "git@github.com:iMedoV8/Zen-Glasses.git")

    (repo / "datasets").mkdir()
    data.rename(repo / "datasets/sop")
    monkeypatch.setattr(packages, "export_requirements", lambda _repo, _head: "fake==1")
    monkeypatch.setattr(launch, "validate_job_configs", lambda _repo, _plan: None)
    git_calls, real_git = [], launch._git

    def git_run(folder, *args, **kw):
        git_calls.append(args)
        if args[0] == "ls-remote":
            return subprocess.CompletedProcess(args, 0, f"{head}\trefs/heads/main\n", "")
        return real_git(folder, *args, **kw)

    monkeypatch.setattr(launch, "_git", git_run)
    write_private(private_folder / "settings.yaml", yaml.safe_dump(settings_data))

    def cli(*args):
        return launch.main(list(map(str, args)), repo=repo, root=private_folder, runner=fake_aws)

    built = private_folder / "inputs"
    assert cli("build", "--out", built) == 0
    training_data.update(
        commit=head,
        code_folder=str(built / "code"),
        pictures_folder=str(built / "pictures"),
    )
    for kind in ("code", "pictures"):
        import hashlib

        training_data[f"{kind}_sha256"] = hashlib.sha256(
            (built / kind / "manifest.json").read_bytes()
        ).hexdigest()

    def prepare(kind="training", **changes):
        data = {**training_data, **changes}
        if kind == "upload":
            data = {
                name: data[name]
                for name in (
                    "name",
                    "kind",
                    "commit",
                    "code_folder",
                    "code_sha256",
                    "pictures_folder",
                    "pictures_sha256",
                    "other_costs_usd",
                    "batch_limit_usd",
                )
            }
        data["kind"] = kind
        plan = check_plan(data, check_settings(settings_data))
        plan_path = write_private(private_folder / "plan.yaml", yaml.safe_dump(data))
        approval = write_private(
            private_folder / "approval.json",
            json.dumps(
                {
                    "plan_sha256": plan.sha256,
                    "price_per_hour_usd": plan.price,
                    "limit_usd": plan.values["batch_limit_usd"],
                }
            ),
        )
        return plan, plan_path, approval

    return cli, prepare, git, git_calls
