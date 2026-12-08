"""Verify and start the job. SageMaker runs this copied, standard-library-only file."""

import argparse
import hashlib
import json
import os
import re
import selectors
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from contextlib import suppress
from pathlib import Path, PurePosixPath, PureWindowsPath

STOP_SECONDS = 60
HASH_OPTIONS = ("code-sha256", "pictures-sha256", "weights-sha256")
JOB_OPTIONS = (*HASH_OPTIONS, "commit", "image", "instance-type", "config", "mode")
MODES = ("train", "search", "folds", "seeds", "paid-test")
CODE_FILES = {"COMMIT", "requirements.txt", "splits/sop_v1/train.txt", "splits/sop_v1/val.txt"}
# Rungs 7 and 8 (Decision 24): optional lists in the code package. Never CORe50's test list or PODS.
OPTIONAL_CODE_FILES = {
    "splits/core50_v1/train.txt",
    "splits/core50_v1/teach.txt",
    "splits/core50_v1/check.txt",
    "splits/core50_v1/sessions.json",
    "splits/backgrounds_v1/kept.txt",
}
# Rungs 7 and 8: the optional "extra" package holds only these. Its hash is an optional job option.
EXTRA_OPTION = "extra-sha256"
EXTRA_PREFIXES = ("datasets/core50/core50_128x128/", "datasets/backgrounds/")
EXTRA_CHECKPOINT = "runs/rung7/best.pt"
CORE50_TEST_SESSIONS = ("s3", "s7", "s10")
BOOTSTRAP_SOURCE = "src/zen_glasses/sagemaker/bootstrap.py"
# SageMaker's own upload markers. They can disappear at any time and are not results.
UPLOAD_MARKERS = (".sagemaker-uploading", ".sagemaker-uploaded")


class JobStopped(Exception):
    """SageMaker requested a stop."""


class JobFailed(Exception):
    """A child exited before completing its stage."""

    def __init__(self, stage, returncode):
        super().__init__(f"{stage} exited with code {returncode}.")
        self.exit_code = returncode if returncode > 0 else 128 - returncode


class JobParser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(f"Invalid job arguments: {message}")


def extra_name_ok(name):
    """A file the extra package may hold: CORe50 training or check pictures, a kept background,
    or rung 7's checkpoint. Never a CORe50 test session, a test list or anything from PODS."""
    if not _safe_path(name) or "pods" in name.lower() or name.endswith("test.txt"):
        return False
    if name == EXTRA_CHECKPOINT:
        return True
    core50 = EXTRA_PREFIXES[0]
    if name.startswith(core50):
        parts = name[len(core50) :].split("/")
        return (
            len(parts) == 3
            and re.fullmatch(r"s(?:[1-9]|1[01])", parts[0]) is not None
            and parts[0] not in CORE50_TEST_SESSIONS
            and re.fullmatch(r"o(?:[1-9]|[1-4][0-9]|50)", parts[1]) is not None
            and re.fullmatch(r"[A-Za-z0-9_.-]+\.png", parts[2]) is not None
        )
    rest = name[len(EXTRA_PREFIXES[1]) :] if name.startswith(EXTRA_PREFIXES[1]) else ""
    return bool(rest) and PurePosixPath(rest).suffix.lower() in (".jpg", ".jpeg", ".png")


def _arguments(argv):
    parser = JobParser(description=__doc__, allow_abbrev=False)
    for option in JOB_OPTIONS:
        parser.add_argument(f"--{option}", required=True)
    # Only rung 7 and 8 jobs pass it; without it the arguments are exactly as before.
    parser.add_argument(f"--{EXTRA_OPTION}", default=argparse.SUPPRESS)
    return vars(parser.parse_args(argv))


def _check_arguments(args):
    if "extra_sha256" in args and not re.fullmatch(r"[0-9a-f]{64}", str(args["extra_sha256"])):
        raise ValueError("Invalid extra_sha256 SHA.")
    for key, length in [(option.replace("-", "_"), 64) for option in HASH_OPTIONS] + [("commit", 40)]:
        if not re.fullmatch(rf"[0-9a-f]{{{length}}}", args[key]):
            raise ValueError(f"Invalid {key} SHA.")
    if not re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", args["image"]):
        raise ValueError("The job image must include its SHA-256 digest.")
    if args["mode"] not in MODES:
        raise ValueError("Unsupported job mode.")


def atomic_json(path: Path, record: dict) -> None:
    """Publish complete JSON so checkpoint readers never see a partial record."""
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temp = Path(file.name)
        try:
            json.dump(record, file, indent=2)
            file.write("\n")
            file.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _hash_stream(file, check_running=None, output=None):
    digest, length = hashlib.sha256(), 0
    while chunk := file.read(1024 * 1024):
        if check_running is not None:
            check_running()
        digest.update(chunk)
        length += len(chunk)
        if output is not None:
            output.write(chunk)
    return {"sha256": digest.hexdigest(), "size": length}


def _file_record(path, name, check_running=None):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"Expected a regular file: {name}")
    with path.open("rb") as file:
        return {"path": name, **_hash_stream(file, check_running)}


def _safe_path(name):
    if not isinstance(name, str) or "\\" in name or "\x00" in name:
        return False
    path = PurePosixPath(name)
    return (
        bool(path.parts)
        and not path.is_absolute()
        and ".." not in path.parts
        and path.as_posix() == name
        and not PureWindowsPath(name).drive
    )


def _entries(items):
    entries = {}
    if not isinstance(items, list):
        raise ValueError("Expected a file list in the manifest.")
    for item in items:
        if not isinstance(item, dict) or set(item) != {"path", "size", "sha256"}:
            raise ValueError("Invalid manifest file entry.")
        name = item["path"]
        if (
            not _safe_path(name)
            or name in entries
            or type(item["size"]) is not int
            or item["size"] < 0
            or not isinstance(item["sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", item["sha256"])
        ):
            raise ValueError("Invalid or duplicate manifest path, size or SHA-256.")
        entries[name] = item
    return entries


def _manifest(channel, expected, kind, commit, check_running):
    path = channel / "manifest.json"
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f"Expected a regular {kind} manifest.")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError(f"The {kind} manifest SHA-256 differs.")
    manifest = json.loads(raw)
    if manifest["kind"] != kind:
        raise ValueError(f"Expected a {kind} manifest.")
    archives = _entries(manifest["archives"])
    files = _entries(manifest["files"])
    if kind == "code":
        if manifest.get("commit") != commit:
            raise ValueError("The code manifest commit differs.")
        if set(archives) != {"code.tar"} or not CODE_FILES | {BOOTSTRAP_SOURCE} <= files.keys():
            raise ValueError("Missing required files in the code manifest.")
        allowed = CODE_FILES | OPTIONAL_CODE_FILES
        if any(name not in allowed and not name.startswith(("src/", "configs/")) for name in files):
            raise ValueError("Unexpected file path in the code manifest.")
        extra = _entries(manifest["extra"])
        if extra != {"bootstrap.py": {**files[BOOTSTRAP_SOURCE], "path": "bootstrap.py"}}:
            raise ValueError("The bootstrap copy differs from the source listed in the code manifest.")
    elif kind == "pictures":
        extra = {}
        if not archives or any(not re.fullmatch(r"pictures-[0-9]{3,}\.tar", name) for name in archives):
            raise ValueError("Invalid picture archive names.")
    elif kind == "extra":
        extra = {}
        if not archives or any(not re.fullmatch(r"extra-[0-9]{3,}\.tar", name) for name in archives):
            raise ValueError("Invalid extra archive names.")
        if not files or any(not extra_name_ok(name) for name in files):
            raise ValueError("The extra package lists a file it may not hold.")
    else:
        raise ValueError("Unknown input kind.")
    for entry in (*archives.values(), *extra.values()):
        name = entry["path"]
        if _file_record(channel / name, name, check_running) != entry:
            raise ValueError(f"Size or SHA-256 differs for {kind} input {name}.")
    return archives, files


def _extract(channel, destination, archives, files, check_running, *, into_existing=False):
    # The extra package lands inside the code folder; open(..., "xb") still refuses to replace a file.
    destination.mkdir(parents=True, exist_ok=into_existing)
    for name in archives:
        with tarfile.open(channel / name, "r:") as archive:
            for member in archive:
                check_running()
                if (
                    member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE)
                    or not _safe_path(member.name)
                    or member.name not in files
                    or member.size != files[member.name]["size"]
                ):
                    raise ValueError(f"Unexpected, unsafe or duplicate file in {name}: {member.name!r}")
                safe_member = tarfile.data_filter(member, destination)
                path = destination / safe_member.name
                path.parent.mkdir(parents=True, exist_ok=True)
                expected = files.pop(member.name)
                with archive.extractfile(member) as source, path.open("xb") as output:
                    found = _hash_stream(source, check_running, output)
                if {"path": member.name, **found} != expected:
                    raise ValueError(f"Extracted file differs: {member.name}")
    if files:
        raise ValueError("The archive is missing files listed in the manifest.")


def _redact(message):
    for key, value in os.environ.items():
        if value and key.startswith("AWS_") and any(word in key for word in ("KEY", "TOKEN", "SECRET")):
            message = message.replace(value, "[redacted]")
    return message


def _log_line(log, line):
    line = _redact(line)
    print(line, flush=True)
    print(line, file=log, flush=True)


class Children:
    """Stream one child at a time and act on SIGTERM outside the signal handler."""

    def __init__(self, log):
        self.log = log
        self.stopped = False

    def request_stop(self, _signum, _frame):
        self.stopped = True

    def check_running(self):
        if self.stopped:
            raise JobStopped("Received SIGTERM.")

    def _read_output(self, child, collect):
        lines, buffer, deadline = [], bytearray(), None
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ)
            while selector.get_map() or child.poll() is None:
                if self.stopped and deadline is None:
                    with suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGTERM)
                    deadline = time.monotonic() + STOP_SECONDS
                if deadline is not None and time.monotonic() >= deadline:
                    with suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
                    break
                if not selector.get_map():
                    with suppress(subprocess.TimeoutExpired):
                        child.wait(timeout=0.1)
                    continue
                for key, _ in selector.select(timeout=0.1):
                    chunk = os.read(key.fd, 65536)
                    if not chunk:
                        selector.unregister(key.fileobj)
                        continue
                    parts = (buffer + chunk).split(b"\n")
                    buffer = parts.pop()
                    for part in parts:
                        line = part.decode("utf-8", errors="replace")
                        _log_line(self.log, line)
                        if collect:
                            lines.append(line)
                if child.poll() is not None and not self.stopped:
                    # Drain bytes already in the pipe, even if a descendant kept it open.
                    if selector.get_map() and not selector.select(timeout=0):
                        break
        if buffer:
            line = buffer.decode("utf-8", errors="replace")
            _log_line(self.log, line)
            if collect:
                lines.append(line)
        return lines

    def run(self, stage, command, *, cwd, env=None, collect=False):
        self.check_running()
        _log_line(self.log, stage)
        child = subprocess.Popen(  # noqa: S603 - Fixed Python commands, without a shell.
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            lines = self._read_output(child, collect)
        finally:
            try:
                if child.poll() is None:
                    with suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=5)
            finally:
                child.stdout.close()
        self.check_running()
        if child.returncode:
            raise JobFailed(stage, child.returncode)
        return lines


def _versions(children, code, env):
    lines = children.run(
        "Checking image torch and torchvision versions",
        [
            sys.executable,
            "-I",
            "-u",
            "-c",
            'import json, torch, torchvision; print("ZG_VERSIONS=" + '
            "json.dumps([torch.__version__, torchvision.__version__]))",
        ],
        cwd=code,
        env=env,
        collect=True,
    )
    matches = [line.removeprefix("ZG_VERSIONS=") for line in lines if line.startswith("ZG_VERSIONS=")]
    versions = json.loads(matches[0]) if len(matches) == 1 else None
    if (
        not isinstance(versions, list)
        or len(versions) != 2
        or not all(isinstance(version, str) and version for version in versions)
    ):
        raise ValueError("Could not check both image package versions.")
    return versions


def _child_environment():
    # All three stages need only the image, PyPI and the public Hub.
    separate = {
        "PYTHONPATH",
        "HF_HUB_OFFLINE",
        "HF_HUB_CACHE",
        "HUGGINGFACE_HUB_CACHE",
        "HF_TOKEN",
        "HF_TOKEN_PATH",
        "ZG_CLOUD_RECORD",
        "TIMM_USE_OLD_CACHE",
    }
    return {
        key: value for key, value in os.environ.items() if not key.startswith("AWS_") and key not in separate
    }


def _start(settings, base, children):
    inputs, work = base / "input/data", base / "work"
    code = work / "code"
    _log_line(children.log, "Verifying code and picture inputs")
    channels = [(inputs / "code", code, "code"), (inputs / "pictures", code / "datasets/sop", "pictures")]
    if "extra_sha256" in settings:
        channels.append((inputs / "extra", code, "extra"))
    verified = [
        _manifest(channel, settings[f"{kind}_sha256"], kind, settings["commit"], children.check_running)
        for channel, _, kind in channels
    ]
    for (channel, target, kind), (archives, files) in zip(channels, verified, strict=True):
        _extract(channel, target, archives, files, children.check_running, into_existing=kind == "extra")

    env = {**_child_environment(), "PYTHONUNBUFFERED": "1"}
    before = _versions(children, code, env)
    children.run(
        "Installing locked requirements",
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--require-hashes",
            "--only-binary=:all:",
            "-r",
            "requirements.txt",
        ],
        cwd=code,
        env=env,
    )
    if before != _versions(children, code, env):
        raise ValueError("Installing requirements changed torch or torchvision.")

    env.update(HF_HOME=str(work / "hf"), PYTHONPATH=str(code / "src"), ZEN_DEVICE="cuda")
    children.run(
        "Downloading DINOv3 starting weights",
        [
            sys.executable,
            "-u",
            "-c",
            "from zen_glasses.sagemaker.job import download_weights; download_weights()",
        ],
        cwd=code,
        env=env,
    )
    command = [sys.executable, "-u", "-m", "zen_glasses.sagemaker.job"]
    for option in JOB_OPTIONS:
        command.extend((f"--{option}", settings[option.replace("-", "_")]))
    if "extra_sha256" in settings:
        command.extend((f"--{EXTRA_OPTION}", settings["extra_sha256"]))
    command.extend(("--checkpoints", str(base / "checkpoints")))
    children.run("Running the offline training job", command, cwd=code, env={**env, "HF_HUB_OFFLINE": "1"})


def _checkpoint_files(checkpoints):
    files = []
    for folder, _, names in os.walk(checkpoints):
        for name in names:
            if name.endswith(UPLOAD_MARKERS):
                continue
            path = Path(folder) / name
            relative = path.relative_to(checkpoints).as_posix()
            if relative != "results.json" and stat.S_ISREG(path.lstat().st_mode):
                files.append(_file_record(path, relative))
    return sorted(files, key=lambda item: item["path"])


def _failure(base, reason):
    output = base / "output"
    output.mkdir(parents=True, exist_ok=True)
    (output / "failure").write_bytes(
        reason.encode("utf-8", errors="replace")[:1022].decode("utf-8", errors="ignore").encode("utf-8")
        + b"\n"
    )


def _run(argv, base, children):
    checkpoints = base / "checkpoints"
    if checkpoints.is_symlink() or (
        checkpoints.exists() and (not checkpoints.is_dir() or any(checkpoints.iterdir()))
    ):
        reason = "The checkpoint directory already contains data. Start a new job folder."
        print(reason, flush=True)
        _failure(base, reason)
        return 1
    checkpoints.mkdir(parents=True, exist_ok=True)
    settings, status, exit_code, reason = {}, "completed", 0, ""
    with (checkpoints / "log.txt").open("x", encoding="utf-8") as log:
        children.log = log
        try:
            children.check_running()
            settings = _arguments(argv)
            _check_arguments(settings)
            _start(settings, base, children)
            children.check_running()
        except Exception as error:
            status, exit_code = "failed", getattr(error, "exit_code", 1)
            reason = _redact(f"{type(error).__name__}: {error}")
            _log_line(log, reason)
    files = _checkpoint_files(checkpoints)
    if children.stopped:
        status, exit_code, reason = "stopped", 128 + signal.SIGTERM, "Received SIGTERM."
    if exit_code:
        _failure(base, reason)
    atomic_json(
        checkpoints / "results.json",
        {"status": status, "exit_code": exit_code, "reason": reason, "arguments": settings, "files": files},
    )
    return exit_code


def main(argv=None, base=Path("/opt/ml")):
    children = Children(None)
    handler = signal.signal(signal.SIGTERM, children.request_stop)
    try:
        return _run(argv, base.resolve(), children)
    finally:
        signal.signal(signal.SIGTERM, handler)


if __name__ == "__main__":
    raise SystemExit(main())
