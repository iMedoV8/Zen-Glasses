import hashlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def checkpoint_job(launch_project, settings_data, private_folder, fake_aws, aws_identity):
    from zen_glasses.sagemaker.plan import State, check_settings, request_arguments

    cli, prepare, _, _ = launch_project
    plan, _, _ = prepare()
    request = plan.requests[0]
    name = plan.names[0]
    state = State(private_folder, check_settings(settings_data))
    with state.lock():
        state.consume(plan)
        state.finish_job(name, state.begin_job(request), "started")
    arguments = request_arguments(request)
    prefix = f"zen/test/jobs/{name}/checkpoints/"
    out = private_folder / "restored"

    def start(status="Completed", **changes):
        aws_identity()
        fake_aws.expect(
            "sagemaker",
            "describe-training-job",
            {
                **request,
                "TrainingJobStatus": status,
                "TrainingJobArn": f"arn:aws:sagemaker:us-east-1:123456789012:training-job/{name}",
                **changes,
            },
        )

    return cli, start, name, prefix, out, arguments


def _entry(name, body=b"data"):
    return {"path": name, "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def _manifest(arguments, files, status="completed"):
    return json.dumps(
        {
            "status": status,
            "exit_code": 0 if status == "completed" else 1,
            "reason": "synthetic",
            "arguments": arguments,
            "files": files,
        }
    ).encode()


_ETAG = '"' + "f" * 32 + '"'


def _list(fake, prefix, files):
    fake.expect(
        "s3api",
        "list-objects-v2",
        {
            "Contents": [
                {"Key": prefix + name, "Size": len(body), "ETag": _ETAG} for name, body in files.items()
            ],
        },
    )


def _get(fake, prefix, name, body):
    fake.expect(
        "s3api",
        "get-object",
        {"ContentLength": len(body), "ETag": _ETAG, "ContentRange": f"bytes 0-{len(body) - 1}/{len(body)}"},
        params={
            "Bucket": "zen-fake-bucket",
            "ExpectedBucketOwner": "123456789012",
            "Key": prefix + name,
            "IfMatch": _ETAG,
            "Range": f"bytes=0-{len(body) - 1}",
        },
        body=body,
    )


@pytest.mark.parametrize("status", ["Completed", "Failed", "Stopped"])
def test_repeat_run_records_downloads_only_verified_manifest_files(checkpoint_job, fake_aws, capsys, status):
    cli, start, job, prefix, out, arguments = checkpoint_job
    assert cli("download", job, "--out", out) == 0
    assert not fake_aws.calls
    body = b"fake log"
    record = _manifest(arguments, [_entry("runs/log.txt", body)], status.lower())
    start(status)
    _list(
        fake_aws,
        prefix,
        {
            "results.json": record,
            "runs/log.txt": body,
            "runs/log.txt.sagemaker-uploaded": b"",
            "temporary\ncontent": b"random",
        },
    )
    _get(fake_aws, prefix, "results.json", record)
    _get(fake_aws, prefix, "runs/log.txt", body)
    assert cli("download", job, "--out", out, "--start") == 0
    assert (out / job / "runs/log.txt").read_bytes() == body
    assert {p.relative_to(out / job).as_posix() for p in (out / job).rglob("*") if p.is_file()} == {
        "results.json",
        "runs/log.txt",
    }
    display = capsys.readouterr().out
    assert status in display and "2 extra" in display and "temporary content" in display
    if status != "Completed":
        assert "complete" not in display.lower()


@pytest.mark.parametrize(
    "files",
    [
        ["../outside.log"],
        ["dir/log.txt", "DIR/LOG.TXT"],
        ["log", "log/more.txt"],
        ["résumé.txt", "re\u0301sume\u0301.txt"],
        ["RESULTS.JSON"],
        ["bad\nfile"],
        ["a", "a"],
    ],
)
def test_repeat_run_records_download_refuses_unsafe_file_list(checkpoint_job, fake_aws, capsys, files):
    cli, start, job, prefix, out, arguments = checkpoint_job
    start()
    record = _manifest(arguments, [_entry(path) for path in files])
    _list(fake_aws, prefix, {"results.json": record})
    _get(fake_aws, prefix, "results.json", record)
    assert cli("download", job, "--out", out, "--start") == 1
    assert not (out / job).exists()
    assert (out / f"{job}.unverified-1" / "results.json").read_bytes() == record
    assert "path" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("problem", ["missing-results", "missing-file", "hash", "arguments", "disk"])
def test_repeat_run_records_preserves_unverified_downloads(
    checkpoint_job, fake_aws, capsys, monkeypatch, problem
):
    cli, start, job, prefix, out, arguments = checkpoint_job
    start("Failed")
    expected = b"data"
    given = b"bad!"
    if problem == "arguments":
        arguments = {**arguments, "mode": "seeds"}
    record = _manifest(arguments, [_entry("log.txt", expected)], "failed")
    files = {}
    if problem != "missing-results":
        files["results.json"] = record
    if problem != "missing-file":
        files["log.txt"] = given
    _list(fake_aws, prefix, files)
    if problem != "missing-results":
        _get(fake_aws, prefix, "results.json", record)
    if problem == "hash":
        _get(fake_aws, prefix, "log.txt", given)
    if problem == "disk":
        from zen_glasses.sagemaker import download

        monkeypatch.setattr(download, "_free_bytes", lambda folder: len(record))
    assert cli("download", job, "--out", out, "--start") == 1
    display = capsys.readouterr().err.lower()
    assert {
        "missing-results": "results.json is missing",
        "missing-file": "missing log.txt",
        "hash": "sha-256",
        "arguments": "start record",
        "disk": "disk space",
    }[problem] in display
    assert "failed" in display
    saved = out / f"{job}.unverified-1"
    assert saved.is_dir() and not (out / job).exists()
    assert (saved / "results.json").is_file() == (problem != "missing-results")
    if problem == "hash":
        assert (saved / "log.txt").read_bytes() == given


def test_repeat_run_records_existing_empty_folder_is_never_replaced(checkpoint_job, capsys):
    cli, start, job, _, out, _ = checkpoint_job
    target = out / job
    target.mkdir(parents=True)
    inode = target.stat().st_ino
    start()
    assert cli("download", job, "--out", out, "--start") == 1
    assert target.stat().st_ino == inode
    assert "already exists" in capsys.readouterr().err


def test_repeat_run_records_cannot_promote_over_a_concurrently_created_folder(tmp_path):
    from zen_glasses.sagemaker.download import _rename_new

    source = tmp_path / "source"
    source.mkdir()
    (source / "file").write_text("original")
    destination = tmp_path / "destination"
    destination.mkdir()
    with pytest.raises(FileExistsError):
        _rename_new(source, destination)
    assert list(destination.iterdir()) == []
    assert (source / "file").read_text() == "original"


def test_repeat_run_records_download_refuses_active_unowned_or_changed_job(
    checkpoint_job, aws_identity, capsys
):
    cli, start, job, _, out, _ = checkpoint_job
    start("InProgress")
    assert cli("download", job, "--out", out, "--start") == 1
    assert "ended" in capsys.readouterr().err
    aws_identity()
    assert cli("download", "zen-unknown-job", "--out", out, "--start") == 1
    start(AlgorithmSpecification={"TrainingImage": "changed"})
    assert cli("download", job, "--out", out, "--start") == 1
    assert "differs" in capsys.readouterr().err
    assert not Path(out).exists()


def test_repeat_run_records_unverified_path_is_reported_even_if_parent_sync_fails(
    checkpoint_job,
    fake_aws,
    monkeypatch,
    capsys,
):
    from zen_glasses.sagemaker import download

    cli, start, job, prefix, out, _ = checkpoint_job
    start("Failed")
    _list(fake_aws, prefix, {})

    def failed_sync(_path):
        raise OSError("synthetic sync error")

    monkeypatch.setattr(download, "_sync_directory", failed_sync)
    assert cli("download", job, "--out", out, "--start") == 1
    saved = out / f"{job}.unverified-1"
    assert saved.is_dir()
    assert str(saved) in capsys.readouterr().err
