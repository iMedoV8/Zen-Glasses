import hashlib
import io
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

_FAKE_JOB = """
import os
import sys
from pathlib import Path

def download_weights():
    assert os.environ.get("HF_HUB_OFFLINE") != "1"
    assert "AWS_SECRET_ACCESS_KEY" not in os.environ
    assert Path(os.environ["HF_HOME"]).name == "hf"
    print("downloaded")

if __name__ == "__main__":
    assert os.environ["HF_HUB_OFFLINE"] == "1"
    assert os.environ["ZEN_DEVICE"] == "cuda"
    assert Path("datasets/sop/items/a.png").is_file()
    output = Path(sys.argv[sys.argv.index("--checkpoints") + 1]) / "runs" / "saved.txt"
    output.parent.mkdir()
    output.write_text("finished")
    print("trained")
"""


@pytest.fixture
def staged_job(tmp_path, commit_repo, fake_pictures, cloud_record):
    from zen_glasses.sagemaker.packages import build_code_package, build_picture_package

    repo, git = commit_repo
    for name, contents in (
        ("configs/rung5/triplet.yaml", "example: true\n"),
        ("splits/sop_v1/train.txt", "items/a.png\nitems/b.png\n"),
        ("splits/sop_v1/val.txt", "items/c.png\n"),
        ("src/zen_glasses/__init__.py", "\n"),
        ("src/zen_glasses/sagemaker/__init__.py", "\n"),
        ("src/zen_glasses/sagemaker/job.py", _FAKE_JOB),
    ):
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)
    bootstrap = "src/zen_glasses/sagemaker/bootstrap.py"
    source = Path(__file__).resolve().parents[2] / bootstrap
    if source.is_file():
        shutil.copyfile(source, repo / bootstrap)
    else:
        (repo / bootstrap).write_text("# missing implementation\n")
    git("add", ".")
    git("commit", "-m", "Fixture package")
    commit = git("rev-parse", "HEAD")
    base = tmp_path / "opt/ml"
    inputs = base / "input/data"
    inputs.mkdir(parents=True)
    code = build_code_package(repo, commit, inputs / "code", "example==1")
    pictures = build_picture_package(*fake_pictures, inputs / "pictures")
    args = [
        "--code-sha256",
        code.sha256,
        "--pictures-sha256",
        pictures.sha256,
        "--weights-sha256",
        cloud_record["starting_weights"]["sha256"],
        "--commit",
        commit,
        "--image",
        cloud_record["image"],
        "--instance-type",
        cloud_record["instance_type"],
        "--config",
        "configs/rung5/triplet.yaml",
        "--mode",
        "train",
    ]
    return base, args


def _result(base):
    checkpoints = base / "checkpoints"
    result = json.loads((checkpoints / "results.json").read_text())
    assert [item["path"] for item in result["files"]] == sorted(
        path.relative_to(checkpoints).as_posix()
        for path in checkpoints.rglob("*")
        if path.is_file() and path.name != "results.json"
    )
    for item in result["files"]:
        data = (checkpoints / item["path"]).read_bytes()
        assert item["size"] == len(data)
        assert item["sha256"] == hashlib.sha256(data).hexdigest()
    return result


def test_repeat_run_records_bootstrap_streams_job_and_hashes_final_log(staged_job, monkeypatch, capsys):
    from zen_glasses.sagemaker import bootstrap

    base, args = staged_job
    seen = []
    run = bootstrap.Children.run
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "synthetic-role-secret")
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")

    def child(self, stage, command, **kwargs):
        seen.append(stage)
        if "-c" in command and "torchvision.__version__" in command[-1]:
            return ['ZG_VERSIONS=["2.10", "0.25"]']
        if "pip" in command:
            assert command == [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--no-deps",
                "--require-hashes",
                "--only-binary=:all:",
                "-r",
                "requirements.txt",
            ]
            return []
        return run(self, stage, command, **kwargs)

    monkeypatch.setattr(bootstrap.Children, "run", child)
    assert bootstrap.main(args, base=base) == 0
    result = _result(base)
    assert result["status"] == "completed"
    assert result["exit_code"] == 0
    assert result["arguments"]["commit"] == args[7]
    assert len(seen) == 5
    output = capsys.readouterr().out
    log = (base / "checkpoints/log.txt").read_text()
    assert log == output
    assert "downloaded\n" in log and "trained\n" in log
    assert "synthetic-role-secret" not in log
    assert not (base / "output/failure").exists()


def test_repeat_run_records_bootstrap_ignores_sagemaker_marker_files(tmp_path, monkeypatch):
    """SageMaker's upload adds and removes its own files while we list the results."""
    from zen_glasses.sagemaker import bootstrap

    (tmp_path / "best.pt").write_bytes(b"weights")
    (tmp_path / "best.pt.sagemaker-uploaded").touch()
    vanished = "log.csv.sagemaker-uploading"
    names = ["best.pt", "best.pt.sagemaker-uploaded", vanished]
    monkeypatch.setattr(bootstrap.os, "walk", lambda _: [(str(tmp_path), [], names)])

    assert not (tmp_path / vanished).exists()
    assert [item["path"] for item in bootstrap._checkpoint_files(tmp_path)] == ["best.pt"]


def test_repeat_run_records_bootstrap_refuses_restored_checkpoints(staged_job):
    from zen_glasses.sagemaker import bootstrap

    base, args = staged_job
    checkpoints = base / "checkpoints"
    checkpoints.mkdir()
    restored = checkpoints / "results.json"
    restored.write_bytes(b"old run")
    assert bootstrap.main(args, base=base) != 0
    assert list(checkpoints.iterdir()) == [restored]
    assert restored.read_bytes() == b"old run"
    assert "checkpoint" in (base / "output/failure").read_text().lower()


def test_repeat_run_records_bootstrap_refuses_changed_torch(staged_job, monkeypatch):
    from zen_glasses.sagemaker import bootstrap

    base, args = staged_job
    versions = iter(['ZG_VERSIONS=["2.10", "0.25"]', 'ZG_VERSIONS=["2.11", "0.25"]'])

    def child(self, stage, command, **kwargs):
        if "pip" in command:
            return []
        assert "torchvision.__version__" in command[-1]
        return [next(versions)]

    monkeypatch.setattr(bootstrap.Children, "run", child)
    assert bootstrap.main(args, base=base) != 0
    assert _result(base)["status"] == "failed"
    assert "changed" in (base / "output/failure").read_text()


@pytest.mark.parametrize(
    "damage",
    [
        "manifest",
        "commit",
        "bootstrap",
        "archive",
        "absolute",
        "parent",
        "backslash",
        "symlink",
        "hardlink",
        "directory",
        "duplicate",
        "unexpected",
        "missing",
        "content",
    ],
)
def test_train_tune_on_validation_bootstrap_refuses_unverified_inputs(staged_job, monkeypatch, damage):
    from zen_glasses.sagemaker import bootstrap

    base, args = staged_job
    channel = base / "input/data/pictures"
    path = channel / "manifest.json"
    manifest = json.loads(path.read_text())
    archive_path = channel / "pictures-000.tar"
    if damage == "manifest":
        path.write_bytes(b"modified")
    elif damage == "commit":
        args[7] = "d" * 40
    elif damage == "bootstrap":
        (base / "input/data/code/bootstrap.py").write_text("modified")
    elif damage == "archive":
        with archive_path.open("ab") as tar:
            tar.write(b"more bytes")
    else:
        with tarfile.open(archive_path) as tar:
            entries = [(member, tar.extractfile(member).read()) for member in tar]
        member, content = entries[0]
        if damage == "duplicate":
            entries.append((member, content))
        elif damage == "missing":
            entries.pop()
        elif damage == "content":
            entries[0] = member, bytes(len(content))
        elif damage in ("symlink", "hardlink", "directory"):
            member.type = {
                "symlink": tarfile.SYMTYPE,
                "hardlink": tarfile.LNKTYPE,
                "directory": tarfile.DIRTYPE,
            }[damage]
            member.linkname = entries[1][0].name
            member.size = 0
        else:
            member.name = {
                "absolute": "/escape.png",
                "parent": "items/../escape.png",
                "backslash": "items\\escape.png",
                "unexpected": "items/escape.png",
            }[damage]
        with tarfile.open(archive_path, "w") as tar:
            for member, content in entries:
                tar.addfile(member, io.BytesIO(content))
        raw = archive_path.read_bytes()
        manifest["archives"][0].update(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
        path.write_text(json.dumps(manifest))
        args[3] = hashlib.sha256(path.read_bytes()).hexdigest()

    def refuse_child(*args, **kwargs):
        pytest.fail("Unverified inputs must stop before any child process")

    monkeypatch.setattr(bootstrap.Children, "run", refuse_child)
    assert bootstrap.main(args, base=base) != 0
    result = _result(base)
    assert result["status"] == "failed"
    assert (base / "output/failure").stat().st_size < 1024


def test_repeat_run_records_bootstrap_stops_between_children(staged_job, monkeypatch):
    from zen_glasses.sagemaker import bootstrap

    base, args = staged_job
    seen = []

    def child(self, stage, command, **kwargs):
        assert not seen
        seen.append(stage)
        os.kill(os.getpid(), signal.SIGTERM)
        return ['ZG_VERSIONS=["2.10", "0.25"]']

    monkeypatch.setattr(bootstrap.Children, "run", child)
    assert bootstrap.main(args, base=base) != 0
    assert len(seen) == 1
    assert _result(base)["status"] == "stopped"


@pytest.mark.parametrize("ignores_term", [False, True])
def test_repeat_run_records_bootstrap_forwards_sigterm(staged_job, ignores_term):
    from zen_glasses.sagemaker import bootstrap

    base, args = staged_job
    handle = "signal.SIG_IGN" if ignores_term else "finish"
    command = (
        "import signal, sys\n"
        "def finish(*args):\n"
        "    print('child received SIGTERM', flush=True)\n"
        "    sys.exit(0)\n"
        f"signal.signal(signal.SIGTERM, {handle})\n"
        "signal.alarm(30)\n"
        "print('child ready', flush=True)\n"
        "while True: signal.pause()\n"
    )
    script = (
        "import sys\n"
        "from pathlib import Path\n"
        "from zen_glasses.sagemaker import bootstrap\n"
        "bootstrap.STOP_SECONDS = 0.2\n"
        "def start(settings, base, children):\n"
        f"    children.run('test child', [sys.executable, '-u', '-c', {command!r}], cwd=base)\n"
        "bootstrap._start = start\n"
        "raise SystemExit(bootstrap.main(sys.argv[2:], base=Path(sys.argv[1])))\n"
    )
    assert bootstrap.__file__
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", script, str(base), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    try:
        data = bytearray()
        for _ in range(10):
            ready, _, _ = select.select([process.stdout], [], [], 2)
            assert ready, data.decode()
            chunk = os.read(process.stdout.fileno(), 65536)
            assert chunk, data.decode()
            data.extend(chunk)
            if b"child ready\n" in data:
                break
        assert b"child ready\n" in data, data.decode()
        process.send_signal(signal.SIGTERM)
        tail, _ = process.communicate(timeout=10)
        assert process.returncode != 0
        assert (b"child received SIGTERM\n" in data + tail) is not ignores_term
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        process.stdout.close()
    assert _result(base)["status"] == "stopped"


def test_repeat_run_records_bootstrap_runs_as_an_isolated_copied_file(staged_job):
    base, args = staged_job
    script = base / "input/data/code/bootstrap.py"
    # Stop before any install by passing a wrong manifest hash.
    args[1] = "e" * 64
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import runpy, sys; from pathlib import Path; "
            "raise SystemExit(runpy.run_path(sys.argv[1])['main'](sys.argv[3:], base=Path(sys.argv[2])))",
            str(script),
            str(base),
            *args,
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 1, result.stderr
    assert _result(base)["status"] == "failed"
    assert "manifest SHA-256" in result.stdout
