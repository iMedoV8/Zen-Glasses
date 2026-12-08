"""SageMaker support for rungs 7 and 8 (Decision 24): the optional extra package and channel."""

import hashlib
import json
import tarfile
from pathlib import Path

import pytest
import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP = "src/zen_glasses/sagemaker/bootstrap.py"


def _copy_rung78(code):
    for name in ("rung7.yaml", "rung8.yaml"):
        (code / "configs" / name).write_text((ROOT / "configs" / name).read_text())


@pytest.mark.parametrize(
    ("config", "mode", "allowed"),
    [
        ("configs/rung7.yaml", "train", True),
        ("configs/rung7.yaml", "search", True),
        ("configs/rung7.yaml", "folds", True),
        ("configs/rung7.yaml", "seeds", True),
        ("configs/rung7.yaml", "paid-test", False),
        ("configs/rung8.yaml", "train", True),
        ("configs/rung8.yaml", "seeds", True),
        ("configs/rung8.yaml", "folds", False),
        ("configs/rung8.yaml", "paid-test", False),
    ],
)
def test_train_ladder_rung78_jobs_allow_only_their_modes(job_repo, config, mode, allowed):
    from zen_glasses.common import ConfigError
    from zen_glasses.sagemaker.job import validate_config

    _copy_rung78(job_repo)
    if allowed:
        assert validate_config(config, mode)["rung"] == int(config[-6])
    else:
        with pytest.raises(ConfigError):
            validate_config(config, mode)


@pytest.mark.parametrize(
    ("config", "change"),
    [
        ("rung7.yaml", lambda raw: raw["extra_val"].update(name="other")),
        ("rung7.yaml", lambda raw: raw["extra_val"]["splits"].update(val="splits/core50_v1/test.txt")),
        ("rung7.yaml", lambda raw: raw["training"]["augment_params"]["backgrounds"].update(list="x.txt")),
        ("rung7.yaml", lambda raw: raw.update(init_from="runs/rung6")),
        ("rung8.yaml", lambda raw: raw.update(init_from="runs/other")),
        ("rung8.yaml", lambda raw: raw["splits"].update(gallery="splits/core50_v1/train.txt")),
        ("rung8.yaml", lambda raw: raw.update(selection="val")),
    ],
)
def test_privacy_rung78_jobs_refuse_other_data(job_repo, config, change):
    from zen_glasses.common import ConfigError
    from zen_glasses.sagemaker.job import validate_config

    _copy_rung78(job_repo)
    path = job_repo / "configs" / config
    raw = yaml.safe_load(path.read_text())
    change(raw)
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError):
        validate_config(f"configs/{config}", "train")


def test_privacy_rung6_jobs_still_refuse_extra_val(job_repo):
    from zen_glasses.common import ConfigError
    from zen_glasses.sagemaker.job import validate_config

    path = job_repo / "configs/rung6/full.yaml"
    raw = yaml.safe_load(path.read_text())
    raw["extra_val"] = yaml.safe_load((ROOT / "configs/rung7.yaml").read_text())["extra_val"]
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError, match="extra_val"):
        validate_config("configs/rung6/full.yaml", "train")


@pytest.mark.parametrize(
    ("name", "allowed"),
    [
        ("datasets/core50/core50_128x128/s1/o1/C_01_01_000.png", True),
        ("datasets/core50/core50_128x128/s3/o1/C_03_01_000.png", False),
        ("datasets/core50/core50_128x128/s7/o9/C_07_09_005.png", False),
        ("datasets/core50/core50_128x128/s10/o9/C_10_09_005.png", False),
        ("datasets/backgrounds/arkit/room.jpg", True),
        ("datasets/backgrounds/", False),
        ("datasets/pods/pictures/teach/a.png", False),
        ("datasets/backgrounds/pods/a.png", False),
        ("runs/rung7/best.pt", True),
        ("runs/rung6/best.pt", False),
        ("splits/core50_v1/test.txt", False),
        ("datasets/sop/1_0.jpg", False),
        ("datasets/core50/core50_128x128/../s3/o1/a.png", False),
        ("datasets/core50/core50_128x128/s1/o1/notes.txt", False),
        ("datasets/core50/core50_128x128/s12/o1/a.png", False),
        ("datasets/core50/core50_128x128/s1/o51/a.png", False),
        ("datasets/core50/core50_128x128/s03/o1/a.png", False),
        ("datasets/backgrounds/secret.key", False),
    ],
)
def test_privacy_extra_package_names(name, allowed):
    from zen_glasses.sagemaker.bootstrap import extra_name_ok

    assert extra_name_ok(name) is allowed


def _extra_inputs(tmp_path):
    core, rooms = tmp_path / "core", tmp_path / "rooms"
    for session in ("s1", "s2", "s3"):
        folder = core / session / "o1"
        folder.mkdir(parents=True)
        Image.new("RGB", (8, 8), (int(session[1]), 0, 0)).save(folder / "C_0_01_000.png")
    rooms.mkdir()
    Image.new("RGB", (8, 8), "green").save(rooms / "room.jpg")
    lists = tmp_path / "lists"
    lists.mkdir()
    (lists / "train.txt").write_text("s1/o1/C_0_01_000.png\n")
    (lists / "teach.txt").write_text("s1/o1/C_0_01_000.png\n")
    (lists / "check.txt").write_text("s2/o1/C_0_01_000.png\n")
    (lists / "kept.txt").write_text("room.jpg\n")
    checkpoint = tmp_path / "rung7" / "best.pt"
    checkpoint.parent.mkdir()
    checkpoint.write_bytes(b"weights")
    return core, rooms, lists, checkpoint


def test_privacy_extra_package_holds_only_allowed_files(tmp_path):
    from zen_glasses.sagemaker.packages import build_extra_package

    core, rooms, lists, checkpoint = _extra_inputs(tmp_path)
    core_lists = [lists / name for name in ("train.txt", "teach.txt", "check.txt")]
    package = build_extra_package(
        core, rooms, core_lists, lists / "kept.txt", tmp_path / "extra", init_checkpoint=checkpoint
    )
    raw = (package.path / "manifest.json").read_bytes()
    assert package.sha256 == hashlib.sha256(raw).hexdigest()
    manifest = json.loads(raw)
    assert manifest["kind"] == "extra"
    assert [entry["path"] for entry in manifest["files"]] == [
        "datasets/backgrounds/room.jpg",
        "datasets/core50/core50_128x128/s1/o1/C_0_01_000.png",
        "datasets/core50/core50_128x128/s2/o1/C_0_01_000.png",
        "runs/rung7/best.pt",
    ]
    with tarfile.open(package.path / "extra-000.tar") as archive:
        assert archive.getnames() == [entry["path"] for entry in manifest["files"]]

    (lists / "check.txt").write_text("s3/o1/C_0_01_000.png\n")
    with pytest.raises(ValueError, match="may not hold"):
        build_extra_package(core, rooms, core_lists, lists / "kept.txt", tmp_path / "bad")
    (lists / "check.txt").write_text("s2/o1/C_0_01_000.png\n")
    test_list = lists / "test.txt"
    test_list.write_text("s1/o1/C_0_01_000.png\n")
    with pytest.raises(ValueError, match="test list"):
        build_extra_package(core, rooms, [test_list], lists / "kept.txt", tmp_path / "bad2")
    (core / "s2/o1/link.png").symlink_to(core / "s1/o1/C_0_01_000.png")
    (lists / "check.txt").write_text("s2/o1/link.png\n")
    with pytest.raises(ValueError, match="regular picture"):
        build_extra_package(core, rooms, core_lists, lists / "kept.txt", tmp_path / "bad3")


def test_privacy_bootstrap_verifies_and_extracts_the_extra_package(tmp_path):
    from zen_glasses.sagemaker import bootstrap
    from zen_glasses.sagemaker.packages import build_extra_package

    core, rooms, lists, checkpoint = _extra_inputs(tmp_path)
    core_lists = [lists / name for name in ("train.txt", "check.txt")]
    package = build_extra_package(
        core, rooms, core_lists, lists / "kept.txt", tmp_path / "extra", init_checkpoint=checkpoint
    )
    code = tmp_path / "code"
    (code / "src").mkdir(parents=True)
    (code / "src/kept.py").write_text("code\n")
    archives, files = bootstrap._manifest(package.path, package.sha256, "extra", "a" * 40, lambda: None)
    bootstrap._extract(package.path, code, archives, files, lambda: None, into_existing=True)
    assert (code / "runs/rung7/best.pt").read_bytes() == b"weights"
    assert (code / "datasets/backgrounds/room.jpg").is_file()
    assert (code / "src/kept.py").read_text() == "code\n"

    forged = tmp_path / "forged"
    forged.mkdir()
    manifest = json.loads((package.path / "manifest.json").read_text())
    manifest["files"][1]["path"] = "datasets/core50/core50_128x128/s3/o1/C_0_01_000.png"
    raw = json.dumps(manifest).encode()
    (forged / "manifest.json").write_bytes(raw)
    with pytest.raises(ValueError, match="may not hold"):
        bootstrap._manifest(forged, hashlib.sha256(raw).hexdigest(), "extra", "a" * 40, lambda: None)


def test_repeat_run_records_job_arguments_only_gain_extra_when_given():
    from zen_glasses.sagemaker.bootstrap import JOB_OPTIONS, _arguments

    base = [value for option in JOB_OPTIONS for value in (f"--{option}", "x")]
    assert "extra_sha256" not in _arguments(base)
    assert _arguments([*base, "--extra-sha256", "e" * 64])["extra_sha256"] == "e" * 64


def _args(config, extra):
    args = {
        "code_sha256": "b" * 64,
        "pictures_sha256": "c" * 64,
        "weights_sha256": "d" * 64,
        "commit": "a" * 40,
        "image": "763104351884.dkr.ecr.us-east-1.amazonaws.com/pytorch-training@sha256:" + "1" * 64,
        "instance_type": "ml.g6.2xlarge",
        "config": config,
        "mode": "train",
    }
    if extra:
        args["extra_sha256"] = "e" * 64
    return args


def test_privacy_rung78_requests_add_the_extra_channel(settings_data):
    from zen_glasses.sagemaker.plan import check_settings, create_request, request_arguments

    settings = check_settings(settings_data)
    request = create_request(settings, "zen-rung-seven-a", _args("configs/rung7.yaml", True), 50, 3600)
    assert [channel["ChannelName"] for channel in request["InputDataConfig"]] == ["code", "pictures", "extra"]
    uri = request["InputDataConfig"][2]["DataSource"]["S3DataSource"]["S3Uri"]
    assert uri == "s3://zen-fake-bucket/zen/test/packages/extra-" + "e" * 64 + "/"
    assert request["AlgorithmSpecification"]["ContainerArguments"][-2:] == ["--extra-sha256", "e" * 64]
    assert request_arguments(request) == _args("configs/rung7.yaml", True)

    rung6 = create_request(settings, "zen-rung-six-a", _args("configs/rung6/full.yaml", False), 50, 3600)
    assert [channel["ChannelName"] for channel in rung6["InputDataConfig"]] == ["code", "pictures"]
    assert request_arguments(rung6) == _args("configs/rung6/full.yaml", False)
    for config, extra in (
        ("configs/rung7.yaml", False),
        ("configs/rung8.yaml", False),
        ("configs/rung6/full.yaml", True),
    ):
        with pytest.raises(ValueError, match="extra package"):
            create_request(settings, "zen-rung-x-a", _args(config, extra), 50, 3600)


def test_privacy_code_package_carries_core50_lists_but_never_test(commit_repo, tmp_path):
    from zen_glasses.sagemaker.packages import build_code_package

    repo, git = commit_repo
    files = {
        BOOTSTRAP: "# bootstrap\n",
        "configs/rung7.yaml": "x: 1\n",
        "splits/sop_v1/train.txt": "a.png\n",
        "splits/sop_v1/val.txt": "b.png\n",
        "splits/core50_v1/train.txt": "s1/o1/a.png\n",
        "splits/core50_v1/teach.txt": "s1/o1/a.png\n",
        "splits/core50_v1/check.txt": "s2/o1/a.png\n",
        "splits/core50_v1/test.txt": "s3/o1/a.png\n",
        "splits/core50_v1/sessions.json": "{}\n",
        "splits/backgrounds_v1/kept.txt": "room.jpg\n",
        "splits/pods_v1/teach.txt": "x/a.png\n",
    }
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    git("add", ".")
    git("commit", "--quiet", "-m", "lists")
    commit = git("rev-parse", "HEAD")
    package = build_code_package(
        repo, commit, tmp_path / "code", "sample==1 --hash=sha256:" + "f" * 64 + "\n"
    )
    names = {entry["path"] for entry in json.loads((package.path / "manifest.json").read_text())["files"]}
    assert {
        "splits/core50_v1/train.txt",
        "splits/core50_v1/check.txt",
        "splits/backgrounds_v1/kept.txt",
    } <= names
    assert "splits/core50_v1/test.txt" not in names
    assert not any("pods" in name for name in names)


def test_privacy_build_extra_packages_committed_lists_and_plans_show_it(
    launch_project, private_folder, settings_data, capsys
):
    import yaml

    from zen_glasses.sagemaker.plan import check_plan, check_settings

    cli, _, git, _ = launch_project
    repo = Path(git("rev-parse", "--show-toplevel"))
    core, rooms = repo / "datasets/core50/core50_128x128", repo / "datasets/backgrounds"
    for session in ("s1", "s2"):
        (core / session / "o1").mkdir(parents=True)
        Image.new("RGB", (8, 8)).save(core / session / "o1" / "a.png")
    rooms.mkdir(parents=True)
    Image.new("RGB", (8, 8), "green").save(rooms / "room.jpg")
    lists = {
        "splits/core50_v1/train.txt": "s1/o1/a.png\n",
        "splits/core50_v1/teach.txt": "s1/o1/a.png\n",
        "splits/core50_v1/check.txt": "s2/o1/a.png\n",
        "splits/backgrounds_v1/kept.txt": "room.jpg\n",
    }
    for name, text in lists.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    git("add", "splits")
    git("commit", "--quiet", "-m", "Lists")
    head = git("rev-parse", "HEAD")

    built = private_folder / "inputs2"
    assert cli("build", "--out", built) == 0
    assert cli("build-extra", "--out", private_folder / "extra_inputs") == 0
    extra = private_folder / "extra_inputs/extra"
    manifest = json.loads((extra / "manifest.json").read_text())
    assert [entry["path"] for entry in manifest["files"]] == [
        "datasets/backgrounds/room.jpg",
        "datasets/core50/core50_128x128/s1/o1/a.png",
        "datasets/core50/core50_128x128/s2/o1/a.png",
    ]
    assert cli("build-extra", "--out", private_folder / "extra_inputs") == 1  # a new folder each time

    def sha(folder):
        return hashlib.sha256((folder / "manifest.json").read_bytes()).hexdigest()

    plan = {
        "name": "rung-seven-upload",
        "kind": "upload",
        "commit": head,
        "code_folder": str(built / "code"),
        "code_sha256": sha(built / "code"),
        "pictures_folder": str(built / "pictures"),
        "pictures_sha256": sha(built / "pictures"),
        "extra_folder": str(extra),
        "extra_sha256": sha(extra),
        "other_costs_usd": "0.01",
        "batch_limit_usd": "1",
    }
    assert check_plan(plan, check_settings(settings_data)).values["extra_sha256"] == sha(extra)
    path = private_folder / "plan_extra.yaml"
    path.write_text(yaml.safe_dump(plan))
    path.chmod(0o600)
    capsys.readouterr()
    assert cli("upload", path) == 0
    output = capsys.readouterr().out
    assert '"extra"' in output and "Never CORe50's test sessions or PODS" in output


def test_privacy_rung78_search_cannot_tune_the_fixed_augmentation(job_repo):
    from zen_glasses.common import ConfigError
    from zen_glasses.sagemaker.job import validate_config

    _copy_rung78(job_repo)
    path = job_repo / "configs/rung7.yaml"
    raw = yaml.safe_load(path.read_text())
    raw["search"]["space"]["training.augment_params.background_p"] = {
        "type": "float",
        "low": 0.1,
        "high": 0.9,
    }
    path.write_text(yaml.safe_dump(raw))
    with pytest.raises(ConfigError, match="augment"):
        validate_config("configs/rung7.yaml", "search")


def test_repeat_run_records_rung6_keeps_an_explicit_selection_val(job_repo):
    from zen_glasses.sagemaker.job import validate_config

    path = job_repo / "configs/rung6/full.yaml"
    raw = yaml.safe_load(path.read_text())
    raw["selection"] = "val"
    path.write_text(yaml.safe_dump(raw))
    assert validate_config("configs/rung6/full.yaml", "train")["rung"] == 6


def test_repeat_run_records_cloud_record_accepts_the_extra_package(tmp_path, cloud_record, monkeypatch):
    from zen_glasses.train.records import _read_cloud_record

    path = tmp_path / "cloud.json"
    path.write_text(json.dumps({**cloud_record, "extra_sha256": "e" * 64}))
    assert _read_cloud_record(str(path))["extra_sha256"] == "e" * 64
    path.write_text(json.dumps({**cloud_record, "extra_sha256": "not-a-hash"}))
    with pytest.raises(ValueError, match="SHA-256"):
        _read_cloud_record(str(path))
    path.write_text(json.dumps(cloud_record))
    assert "extra_sha256" not in _read_cloud_record(str(path))


def test_privacy_rung8_plan_needs_rung7_model_in_the_extra_package(tmp_path):
    from zen_glasses.sagemaker.launch import check_rung8_checkpoint
    from zen_glasses.sagemaker.packages import build_extra_package

    core, rooms, lists, checkpoint = _extra_inputs(tmp_path)
    core_lists = [lists / "train.txt", lists / "check.txt"]
    without = build_extra_package(core, rooms, core_lists, lists / "kept.txt", tmp_path / "without")
    with_model = build_extra_package(
        core, rooms, core_lists, lists / "kept.txt", tmp_path / "with", init_checkpoint=checkpoint
    )
    jobs = [{"name": "a", "config": "configs/rung8.yaml", "mode": "train"}]
    with pytest.raises(ValueError, match="rung 7's model"):
        check_rung8_checkpoint({"jobs": jobs, "extra_folder": str(without.path)})
    check_rung8_checkpoint({"jobs": jobs, "extra_folder": str(with_model.path)})
    check_rung8_checkpoint(
        {"jobs": [{**jobs[0], "config": "configs/rung7.yaml"}], "extra_folder": str(without.path)}
    )
