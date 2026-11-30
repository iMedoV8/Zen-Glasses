import base64
import hashlib
import json
import subprocess
import threading
from pathlib import Path

import pytest
import yaml


def _objects(plan):
    for kind in ("code", "pictures"):
        folder = Path(plan.values[f"{kind}_folder"])
        prefix = f"zen/test/packages/{kind}-{plan.values[f'{kind}_sha256']}/"
        files = sorted(item for item in folder.iterdir() if item.name != "manifest.json")
        yield prefix, [*files, folder / "manifest.json"]


def _s3_ready(fake, plan, *, present):
    for prefix, files in _objects(plan):
        fake.expect(
            "s3api",
            "list-objects-v2",
            {
                "Contents": [{"Key": prefix + path.name, "Size": path.stat().st_size} for path in files]
                if present
                else [],
            },
        )
        if present:
            for path in files:
                fake.expect(
                    "s3api",
                    "head-object",
                    {
                        "ContentLength": path.stat().st_size,
                        "ChecksumSHA256": base64.b64encode(
                            hashlib.sha256(path.read_bytes()).digest()
                        ).decode(),
                    },
                )


def _job_preflight(fake, plan, *, running=None):
    fake.expect("sagemaker", "list-training-jobs", {"TrainingJobSummaries": [running] if running else []})
    fake.expect("sagemaker", "list-training-jobs", {"TrainingJobSummaries": []})
    if running:
        fake.expect("sagemaker", "describe-training-job", running)
    else:
        _s3_ready(fake, plan, present=True)
        for _name in plan.names:
            fake.expect("s3api", "list-objects-v2", {"Contents": []})
            fake.expect(
                "sagemaker",
                "describe-training-job",
                stderr='{"Message": "Requested resource not found.", "Code": "ValidationException"}',
            )


def _description(name, status, **request):
    return {
        **request,
        "TrainingJobName": name,
        "TrainingJobStatus": status,
        "TrainingJobArn": f"arn:aws:sagemaker:us-east-1:123456789012:training-job/{name}",
    }


def test_fr001_dry_runs_make_no_aws_calls(launch_project, fake_aws, private_folder, capsys):
    cli, prepare, _, git_calls = launch_project
    plan, plan_path, _ = prepare()
    for arguments in (("plan", plan_path), ("train", plan_path), ("status",)):
        assert cli(*arguments) == 0
    _, upload, _ = prepare("upload")
    assert cli("upload", upload) == 0
    output = capsys.readouterr().out
    assert plan.sha256 in output and "0.42" in output and "SOP" in output
    assert "763104351884" not in output and "123456789012" not in output
    assert not fake_aws.calls and not (private_folder / "used").exists()
    assert not any(args[0] == "ls-remote" for args in git_calls)


def test_fr004_upload_puts_manifests_last_and_spends_once(
    launch_project,
    fake_aws,
    aws_identity,
    aws_bucket,
    private_folder,
):
    cli, prepare, _, git_calls = launch_project
    plan, plan_path, approval = prepare("upload")
    aws_identity()
    aws_bucket()
    _s3_ready(fake_aws, plan, present=False)
    for prefix, files in _objects(plan):
        for path in files:
            body = path.read_bytes()
            encoded = base64.b64encode(hashlib.sha256(body).digest()).decode()
            fake_aws.expect(
                "s3api",
                "put-object",
                {"ChecksumSHA256": encoded},
                body=body,
                params={
                    "Key": prefix + path.name,
                    "Bucket": "zen-fake-bucket",
                    "ExpectedBucketOwner": "123456789012",
                    "ContentLength": len(body),
                    "IfNoneMatch": "*",
                    "ServerSideEncryption": "AES256",
                    "ChecksumAlgorithm": "SHA256",
                    "ChecksumSHA256": encoded,
                },
            )
    assert cli("upload", plan_path, "--start", "--approval", approval) == 0
    assert (private_folder / "used" / f"{plan.sha256}.json").is_file()
    assert any(args[0] == "ls-remote" for args in git_calls)
    aws_identity()
    assert cli("upload", plan_path, "--start", "--approval", approval) == 1


def test_fr004_upload_does_not_write_on_bad_package_or_origin(
    launch_project,
    aws_identity,
    private_folder,
    write_private,
    capsys,
):
    cli, prepare, git, _ = launch_project
    plan, plan_path, approval = prepare("upload")
    git("remote", "set-url", "origin", "https://github.com/other/Zen-Glasses.git")
    aws_identity()
    assert cli("upload", plan_path, "--start", "--approval", approval) == 1
    assert "origin" in capsys.readouterr().err
    git("remote", "set-url", "origin", "git@github.com:iMedoV8/Zen-Glasses.git")
    (Path(plan.values["code_folder"]) / "code.tar").write_bytes(b"damaged")
    aws_identity()
    assert cli("upload", plan_path, "--start", "--approval", approval) == 1
    assert "SHA-256" in capsys.readouterr().err
    assert not (private_folder / "used").exists()
    write_private(plan_path, yaml.safe_dump({**plan.values, "commit": "f" * 40}))
    assert cli("plan", plan_path) == 1


def test_fr004_quota_counts_foreign_running_jobs(
    launch_project, fake_aws, aws_identity, aws_bucket, private_folder
):
    cli, prepare, _, _ = launch_project
    plan, plan_path, approval = prepare(max_jobs=1)
    aws_identity()
    aws_bucket()
    running = _description("foreign-job", "InProgress", ResourceConfig={"InstanceType": "ml.p5.48xlarge"})
    _job_preflight(fake_aws, plan, running=running)
    assert cli("train", plan_path, "--start", "--approval", approval) == 1
    assert not (private_folder / "used").exists()


@pytest.mark.parametrize("lost", [False, True])
def test_fr004_train_records_before_request_and_stops_after_failure(
    launch_project,
    fake_aws,
    aws_identity,
    aws_bucket,
    private_folder,
    capsys,
    lost,
):
    cli, prepare, _, _ = launch_project
    job = {"config": "configs/rung5/triplet.yaml", "mode": "search"}
    plan, plan_path, approval = prepare(jobs=[{"name": name, **job} for name in ("first", "second", "third")])
    aws_identity()
    aws_bucket()
    _job_preflight(fake_aws, plan)
    first, second, third = plan.names
    fake_aws.expect(
        "sagemaker",
        "create-training-job",
        {
            "TrainingJobArn": _description(first, "InProgress")["TrainingJobArn"],
        },
        params=plan.requests[0],
    )
    action = "create-training-job"
    if lost:
        fake_aws.expect("sagemaker", action, subprocess.TimeoutExpired(["fake"], 5), params=plan.requests[1])
    else:
        fake_aws.expect(
            "sagemaker",
            action,
            stderr='{"Code": "ResourceLimitExceeded", "Message": "quota"}',
            params=plan.requests[1],
        )
    assert cli("train", plan_path, "--start", "--approval", approval) == 1
    folder = private_folder / "jobs"
    assert json.loads((folder / f"{first}.json").read_text())["outcome"] == "started"
    assert json.loads((folder / f"{second}.json").read_text())["outcome"] == ("pending" if lost else "failed")
    assert not (folder / f"{third}.json").exists()
    message = capsys.readouterr().err
    assert first in message and second in message and third in message
    assert ("check this one" in message) is lost


def test_fr001a_stop_checks_exact_confirmation_and_own_description(
    launch_project,
    fake_aws,
    aws_identity,
    private_folder,
    settings_data,
):
    from zen_glasses.sagemaker.plan import State, check_settings

    cli, prepare, _, _ = launch_project
    plan, _, _ = prepare()
    state = State(private_folder, check_settings(settings_data))
    name = plan.names[0]
    with state.lock():
        state.consume(plan)
        record = state.begin_job(plan.requests[0])
        state.finish_job(name, record, "started")
    assert cli("stop", name) == 0
    aws_identity()
    assert cli("stop", name, "--start", "--confirm", "mismatch") == 1
    aws_identity()
    desc = _description(name, "InProgress", **plan.requests[0])
    fake_aws.expect("sagemaker", "describe-training-job", desc)
    fake_aws.expect("sagemaker", "stop-training-job")
    assert cli("stop", name, "--start", "--confirm", name) == 0

    # If AWS shows a setting differently, our own paid job must still be stoppable.
    aws_identity()
    different = {**desc, "StoppingCondition": {"MaxRuntimeInSeconds": 1}}
    fake_aws.expect("sagemaker", "describe-training-job", different)
    fake_aws.expect("sagemaker", "stop-training-job")
    assert cli("stop", name, "--start", "--confirm", name) == 0


def test_fr004_staged_and_unstaged_changes_refused(launch_project, fake_aws, private_folder, capsys):
    cli, prepare, git, _ = launch_project
    _, plan_path, _ = prepare()
    repo = private_folder.parent / "repo"
    path = repo / "configs/rung5/triplet.yaml"
    path.write_text("fixture: changed\n")
    assert cli("plan", plan_path) == 1
    git("add", "configs/rung5/triplet.yaml")
    assert cli("plan", plan_path) == 1
    assert capsys.readouterr().err.count("tracked") == 2
    assert not fake_aws.calls


def test_fr004_git_origin_cannot_be_smuggled_in_through_a_rewrite(launch_project, aws_identity, capsys):
    cli, prepare, git, _ = launch_project
    _, path, approval = prepare("upload")
    git("config", "url.https://github.com/iMedoV8/Zen-Glasses.git.insteadOf", "other-origin")
    git("remote", "set-url", "origin", "other-origin")
    aws_identity()
    assert cli("upload", path, "--start", "--approval", approval) == 1
    assert "origin" in capsys.readouterr().err


def test_fr004_previously_started_job_is_visible_after_limits_change(
    launch_project,
    settings_data,
    private_folder,
    write_private,
    aws_identity,
    fake_aws,
    capsys,
):
    from zen_glasses.sagemaker.plan import State, check_settings

    cli, prepare, _, _ = launch_project
    plan, _, _ = prepare()
    state = State(private_folder, check_settings(settings_data))
    with state.lock():
        state.consume(plan)
        state.finish_job(plan.names[0], state.begin_job(plan.requests[0]), "started")
    write_private(
        private_folder / "settings.yaml",
        yaml.safe_dump(
            {
                **settings_data,
                "job_limits": {"ml.g5.2xlarge": 1},
            }
        ),
    )
    aws_identity()
    fake_aws.expect(
        "sagemaker",
        "describe-training-job",
        _description(
            plan.names[0],
            "Failed",
            **plan.requests[0],
        ),
    )
    assert cli("status", "--start") == 0
    assert "Failed" in capsys.readouterr().out


def test_fr004_cannot_upload_later_packages_after_the_first_put_times_out(
    launch_project,
    fake_aws,
    aws_identity,
    aws_bucket,
    private_folder,
):
    cli, prepare, _, _ = launch_project
    plan, path, approval = prepare("upload")
    aws_identity()
    aws_bucket()
    _s3_ready(fake_aws, plan, present=False)
    fake_aws.expect("s3api", "put-object", subprocess.TimeoutExpired(["fake"], 5))
    assert cli("upload", path, "--start", "--approval", approval) == 1
    assert (private_folder / "used" / f"{plan.sha256}.json").is_file()
    assert not (private_folder / "jobs").exists()


class _Uploads:
    """Stands in for Aws. Records what starts and finishes, and the most files being sent at once."""

    def __init__(self, send):
        self.send, self.lock = send, threading.Lock()
        self.started, self.finished, self.active, self.most = [], [], 0, 0

    def put_object(self, _key, _path, entry):
        with self.lock:
            self.started.append(entry.name)
            self.active += 1
            self.most = max(self.most, self.active)
        try:
            self.send(entry.name)
            with self.lock:
                self.finished.append(entry.name)
        finally:
            with self.lock:
                self.active -= 1


def _files_to_send(archives):
    from zen_glasses.sagemaker.aws import Object

    names = ["bootstrap.py", "code.tar", "manifest.json"]
    names += [f"pictures-{number:03}.tar" for number in range(archives)] + ["manifest.json"]
    return [(f"key/{name}", Path(name), Object(name, 1, "a" * 64)) for name in names]


def test_fr001_upload_sends_four_archives_at_once_and_the_manifest_last(capsys):
    from zen_glasses.sagemaker import launch

    together = threading.Barrier(4)

    def send(name):
        if name.startswith("pictures-"):
            together.wait(timeout=10)  # Passes only when 4 archives are being sent at once.

    uploads, files = _Uploads(send), _files_to_send(archives=8)
    launch._send_files(uploads, files)
    names = [entry.name for _, _, entry in files]
    assert uploads.most == 4
    assert uploads.finished[:3] == names[:3] and uploads.started[:3] == names[:3]
    assert sorted(uploads.finished[3:-1]) == names[3:-1]
    assert uploads.started[-1] == uploads.finished[-1] == "manifest.json"
    shown = capsys.readouterr().out.splitlines()
    assert len(shown) == len(files)
    assert "1 of 12" in shown[0] and "bootstrap.py" in shown[0]
    assert "12 of 12" in shown[-1] and "manifest.json" in shown[-1]


def test_fr002_upload_starts_nothing_new_after_a_failure():
    from zen_glasses.sagemaker import launch
    from zen_glasses.sagemaker.aws import AwsError

    stop, together = threading.Event(), threading.Barrier(4)

    def send(name):
        if not name.startswith("pictures-"):
            return
        together.wait(timeout=10)
        if name == "pictures-002.tar":
            raise AwsError("AWS did not answer in time.")
        assert stop.wait(timeout=10)  # Files already being sent finish after the failure.

    uploads = _Uploads(send)
    with pytest.raises(ValueError, match="did not answer in time.*pictures-002.tar.*6 of 12"):
        launch._send_files(uploads, _files_to_send(archives=8), stop)
    assert sorted(uploads.started[3:]) == [f"pictures-{number:03}.tar" for number in range(4)]
    assert uploads.finished.count("manifest.json") == 1  # Only the code manifest.


def test_fr002_interrupting_an_upload_starts_nothing_new(monkeypatch):
    from zen_glasses.sagemaker import launch

    stop, all_started, together = threading.Event(), threading.Event(), threading.Barrier(4)

    def send(name):
        if name.startswith("pictures-"):
            together.wait(timeout=10)
            all_started.set()
            assert stop.wait(timeout=10)

    real = launch.as_completed

    def interrupted(futures):
        if len(futures) < 8:
            return real(futures)
        assert all_started.wait(timeout=10)
        raise KeyboardInterrupt

    monkeypatch.setattr(launch, "as_completed", interrupted)
    uploads = _Uploads(send)
    with pytest.raises(KeyboardInterrupt):
        launch._send_files(uploads, _files_to_send(archives=8), stop)
    assert len(uploads.started) == 3 + 4
    assert uploads.finished.count("manifest.json") == 1


def test_fr004_a_stopped_upload_says_how_much_was_uploaded(
    launch_project, fake_aws, aws_identity, aws_bucket, private_folder, capsys
):
    cli, prepare, _, _ = launch_project
    plan, path, approval = prepare("upload")
    aws_identity()
    aws_bucket()
    _s3_ready(fake_aws, plan, present=False)
    files = [item for _, group in _objects(plan) for item in group]
    first = base64.b64encode(hashlib.sha256(files[0].read_bytes()).digest()).decode()
    fake_aws.expect("s3api", "put-object", {"ChecksumSHA256": first})
    fake_aws.expect("s3api", "put-object", stderr='aws: [ERROR]: Read timeout on endpoint URL: "x"')
    assert cli("upload", path, "--start", "--approval", approval) == 1
    message = capsys.readouterr().err
    assert files[1].name in message and f"1 of {len(files)}" in message
    assert "did not answer in time" in message and "approval has been used" in message
    assert (private_folder / "used" / f"{plan.sha256}.json").is_file()


def test_fr004_a_new_file_time_alone_does_not_block_a_start(commit_repo):
    """A restored or copied file gets a new time. Only changed contents may stop a start."""
    import os

    from zen_glasses.sagemaker import launch

    repo, git = commit_repo
    path = repo / "splits/sop_v1/train.txt"
    path.parent.mkdir(parents=True)
    path.write_text("synthetic.jpg\n")
    (repo / "splits/sop_v1/test.txt").write_text("synthetic, never part of an upload\n")
    git("add", ".")
    git("commit", "-m", "Synthetic splits")
    head = git("rev-parse", "HEAD")
    for name in ("train.txt", "test.txt"):
        os.utime(repo / "splits/sop_v1" / name, (1_000_000_000, 1_000_000_000))
    assert launch.check_head(repo.resolve()) == head

    (repo / "splits/sop_v1/test.txt").write_text("changed, with a different size\n")
    with pytest.raises(ValueError, match="tracked"):
        launch.check_head(repo.resolve())


def test_fr004_asking_github_uses_the_normal_git_sign_in(tmp_path, monkeypatch):
    """The repository is private, so only this call may use the user's git settings."""
    from zen_glasses.sagemaker import launch

    commit, seen = "a" * 40, {}

    def run(command, **options):
        action = next(word for word in ("config", "remote", "ls-remote") if word in command)
        seen[action] = options["env"]
        replies = {
            "config": launch._ORIGIN + "\n",
            "remote": launch._ORIGIN + "\n",
            "ls-remote": f"{commit}\trefs/heads/main\n",
        }
        return subprocess.CompletedProcess(command, 0, replies[action], "")

    monkeypatch.setattr(launch.subprocess, "run", run)
    launch.check_main(tmp_path, commit)
    assert not {"GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM"} & seen["ls-remote"].keys()
    assert seen["ls-remote"]["GIT_TERMINAL_PROMPT"] == "0"
    assert "GIT_CONFIG_GLOBAL" in seen["config"] and "GIT_CONFIG_GLOBAL" in seen["remote"]


def test_fr004_confirmed_start_is_reported_even_when_saving_the_outcome_fails(
    launch_project,
    fake_aws,
    aws_identity,
    aws_bucket,
    monkeypatch,
    private_folder,
    capsys,
):
    from zen_glasses.sagemaker.aws import Aws
    from zen_glasses.sagemaker.plan import State

    cli, prepare, _, _ = launch_project
    job = {"config": "configs/rung5/triplet.yaml", "mode": "search"}
    plan, path, approval = prepare(jobs=[{"name": name, **job} for name in ("first", "second")])
    first, second = plan.names
    record_path = private_folder / "jobs" / f"{first}.json"
    original = Aws.create_job

    def check_pending(aws, request):
        assert (private_folder / "used" / f"{plan.sha256}.json").is_file()
        assert json.loads(record_path.read_text())["outcome"] == "pending"
        return original(aws, request)

    def failed_write(*_args):
        raise OSError("synthetic local disk error")

    monkeypatch.setattr(Aws, "create_job", check_pending)
    monkeypatch.setattr(State, "finish_job", failed_write)
    aws_identity()
    aws_bucket()
    _job_preflight(fake_aws, plan)
    fake_aws.expect(
        "sagemaker",
        "create-training-job",
        {
            "TrainingJobArn": _description(first, "InProgress")["TrainingJobArn"],
        },
    )
    assert cli("train", path, "--start", "--approval", approval) == 1
    message = capsys.readouterr().err
    assert f"Started {first}." in message and f"Not attempted {second}." in message
    assert "may have started" not in message
    assert json.loads(record_path.read_text())["outcome"] == "pending"


def test_fr004_reads_the_verified_ssh_origin_without_fetching(launch_project, aws_identity):
    cli, prepare, _, git_calls = launch_project
    _, path, approval = prepare("upload")
    approval.write_text("{}")
    aws_identity()
    assert cli("upload", path, "--start", "--approval", approval) == 1
    assert not any(args[0] == "ls-remote" for args in git_calls)

    # The commit check must use the approved SSH transport for an SSH origin.
    _, path, approval = prepare("upload")
    calls = []

    def record_remote(*args):
        from zen_glasses.sagemaker import launch

        original = launch._git

        def record(folder, *argv, **options):
            if argv[0] == "ls-remote":
                calls.append(argv)
                raise ValueError("synthetic end of check")
            return original(folder, *argv, **options)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(launch, "_git", record)
            return cli(*args)

    aws_identity()
    assert record_remote("upload", path, "--start", "--approval", approval) == 1
    assert calls == [
        ("ls-remote", "--exit-code", "ssh://git@github.com/iMedoV8/Zen-Glasses.git", "refs/heads/main")
    ]
