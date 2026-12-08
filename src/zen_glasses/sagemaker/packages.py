"""Build repeatable job inputs without reading working-tree code or test data."""

import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

_SPLITS = ("splits/sop_v1/train.txt", "splits/sop_v1/val.txt")
# Rungs 7 and 8: carried when the commit has them (bootstrap.OPTIONAL_CODE_FILES); never a test list.
_OPTIONAL_SPLITS = (
    "splits/backgrounds_v1/kept.txt",
    "splits/core50_v1/check.txt",
    "splits/core50_v1/sessions.json",
    "splits/core50_v1/teach.txt",
    "splits/core50_v1/train.txt",
)
_BOOTSTRAP = "src/zen_glasses/sagemaker/bootstrap.py"
_PRUNED = ("torch", "torchvision", "clip", "ultralytics", "streamlit", "fastapi", "uvicorn", "websockets")


@dataclass(frozen=True)
class Package:
    path: Path
    sha256: str


def _git(repo, *args, **kwargs):
    git = shutil.which("git")
    if git is None:
        raise FileNotFoundError("Git is required to build a code package.")
    return subprocess.run(  # noqa: S603 - Resolved Git executable, without a shell.
        [git, "--no-replace-objects", *args],
        cwd=repo,
        check=True,
        stderr=subprocess.PIPE,
        timeout=120,
        **kwargs,
    )


def _check_commit(repo, commit):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Expected a full lowercase git commit SHA.")
    try:
        kind = _git(repo, "cat-file", "-t", commit, stdout=subprocess.PIPE, text=True).stdout.strip()
    except subprocess.CalledProcessError:
        raise ValueError("The git commit does not exist.") from None
    if kind != "commit":
        raise ValueError("The SHA must name a git commit.")


def export_requirements(repo: Path, commit: str) -> str:
    """Export the commit's locked requirements without changing its checkout."""
    _check_commit(repo, commit)
    with tempfile.TemporaryDirectory() as folder:
        for name in ("pyproject.toml", "uv.lock"):
            (Path(folder) / name).write_bytes(
                _git(repo, "show", f"{commit}:{name}", stdout=subprocess.PIPE).stdout
            )
        cmd = ["uv", "export", "--frozen", "--offline", "--no-dev", "--no-emit-project", "-q"]
        for name in _PRUNED:
            cmd.extend(("--prune", name))
        result = subprocess.run(  # noqa: S603 - Fixed offline uv command, without a shell.
            cmd,
            cwd=folder,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "UV_NO_CACHE": "1"},
        )
    lines = [
        line for line in result.stdout.splitlines() if line.strip() and not line.lstrip().startswith("#")
    ]
    requirements = "\n".join(lines) + "\n"
    for line in requirements.replace("\\\n", "").splitlines():
        spec, *hashes = line.split(" --hash=")
        pinned = re.fullmatch(r"([a-zA-Z0-9._-]+)==([^\s;@]+)(?:\s*;\s*[^@]+)?", spec.rstrip())
        if (
            not pinned
            or pinned[1].lower() in ("torch", "torchvision")
            or not hashes
            or any(not re.fullmatch(r"sha256:[0-9a-f]{64}", value.strip()) for value in hashes)
        ):
            raise ValueError("Expected each requirement to be a pinned package with SHA-256 hashes.")
    return requirements


def _tar_member(name, size):
    member = tarfile.TarInfo(name)
    member.size = size
    member.mode = 0o644
    return member


class _HashingReader:
    """Hash the same bytes that go into the archive."""

    def __init__(self, file):
        self.file = file
        self.digest = hashlib.sha256()

    def read(self, size):
        data = self.file.read(size)
        self.digest.update(data)
        return data


def _entry(name, size, digest):
    return {"path": name, "size": size, "sha256": digest.hexdigest()}


def _add(archive, member, file):
    reader = _HashingReader(file)
    archive.addfile(member, reader)
    return _entry(member.name, member.size, reader.digest)


def _file_entry(path):
    with path.open("rb") as file:
        return _entry(path.name, os.fstat(file.fileno()).st_size, hashlib.file_digest(file, "sha256"))


def _manifest(folder, **record):
    raw = (json.dumps(record, sort_keys=True, indent=2) + "\n").encode()
    (folder / "manifest.json").write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


@contextmanager
def _staging(out: Path) -> Iterator[Path]:
    if os.path.lexists(out):
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        folder = Path(temp) / "package"
        folder.mkdir()
        yield folder
        if os.path.lexists(out):
            raise FileExistsError(out)
        folder.rename(out)


def build_code_package(repo: Path, commit: str, out: Path, requirements: str) -> Package:
    """Archive only the committed code, config and two approved split lists."""
    _check_commit(repo, commit)
    out = Path(out)
    listed = _git(
        repo, "ls-tree", "-r", "--name-only", commit, "--", *_OPTIONAL_SPLITS, stdout=subprocess.PIPE
    )
    optional = [name for name in _OPTIONAL_SPLITS if name in listed.stdout.decode().splitlines()]
    with _staging(out) as folder, tempfile.TemporaryFile() as source:
        _git(
            repo,
            "archive",
            "--format=tar",
            commit,
            "--",
            "configs",
            "src",
            *_SPLITS,
            *optional,
            stdout=source,
        )
        source.seek(0)
        generated = {"COMMIT": (commit + "\n").encode(), "requirements.txt": requirements.encode()}
        files = []
        tar_path = folder / "code.tar"
        with tarfile.open(fileobj=source, mode="r:") as saved, tarfile.open(tar_path, "w") as archive:
            members = {member.name: member for member in saved if not member.isdir()}
            if not {_BOOTSTRAP, *_SPLITS} <= members.keys():
                raise ValueError("The commit must contain the bootstrap and both split lists.")
            for name in sorted(members.keys() | generated.keys()):
                if name in generated:
                    data = generated[name]
                    files.append(_add(archive, _tar_member(name, len(data)), io.BytesIO(data)))
                    continue
                member = members[name]
                if member.type not in (tarfile.REGTYPE, tarfile.AREGTYPE):
                    raise ValueError(f"Expected a regular committed file: {name}")
                with saved.extractfile(member) as file:
                    files.append(_add(archive, _tar_member(name, member.size), file))
                if name == _BOOTSTRAP:
                    (folder / "bootstrap.py").write_bytes(saved.extractfile(member).read())
        identity = _manifest(
            folder,
            kind="code",
            commit=commit,
            archives=[_file_entry(tar_path)],
            files=files,
            extra=[_file_entry(folder / "bootstrap.py")],
        )
    return Package(out, identity)


def _picture_names(train_list, val_list):
    names = set()
    for split in (train_list, val_list):
        split = Path(split)
        if split.name == "test.txt":
            raise ValueError("A picture package cannot use a test split list.")
        info = split.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Split lists must be unlinked regular files.")
        for line in split.read_text(encoding="utf-8").splitlines():
            if not (line := line.strip()):
                continue
            path = PurePosixPath(line)
            if (
                not path.parts
                or path.is_absolute()
                or ".." in path.parts
                or "\\" in line
                or PureWindowsPath(line).drive
            ):
                raise ValueError(f"Expected a relative picture path: {line!r}")
            if path.name == "test.txt":
                raise ValueError("A picture package cannot include a test split list.")
            if path.as_posix() in names:
                raise ValueError(f"Duplicate picture: {line}")
            names.add(path.as_posix())
    return sorted(names)


@contextmanager
def _open_picture(root, name):
    """Open each path part without following links, even if it changes during packaging."""
    *parents, leaf = name.split("/")
    folder = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parents:
            nested = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=folder)
            os.close(folder)
            folder = nested
        fd = os.open(leaf, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        with os.fdopen(fd, "rb") as file:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                raise ValueError(f"Expected an unlinked regular picture: {name}")
            yield file, before.st_size
            after = os.fstat(fd)
            if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size,
                after.st_mtime_ns,
                after.st_ctime_ns,
            ):
                raise ValueError(f"Picture changed while packing: {name}")
    except OSError:
        raise ValueError(f"Could not open a regular picture: {name}") from None
    finally:
        os.close(folder)


def _round_up(size, unit):
    return (size + unit - 1) // unit * unit


def _archive_size(payload):
    return _round_up(payload + 2 * tarfile.BLOCKSIZE, tarfile.RECORDSIZE)


def build_picture_package(
    data_dir: Path, train_list: Path, val_list: Path, out: Path, max_archive_bytes: int = 50_000_000
) -> Package:
    """Stream only the named pictures into size-limited plain tar archives."""
    out = Path(out)
    if max_archive_bytes <= 0:
        raise ValueError("The archive size limit must be positive.")
    with _staging(out) as folder:
        archives, files = [], []
        archive = None
        try:
            for name in _picture_names(train_list, val_list):
                with _open_picture(data_dir, name) as (file, size):
                    member = _tar_member(name, size)
                    cost = len(member.tobuf()) + _round_up(size, tarfile.BLOCKSIZE)
                    if archive is not None and _archive_size(archive.offset + cost) > max_archive_bytes:
                        archive.close()
                        archive = None
                    if archive is None:
                        path = folder / f"pictures-{len(archives):03}.tar"
                        archives.append(path)
                        archive = tarfile.open(path, "w")
                    files.append(_add(archive, member, file))
        finally:
            if archive is not None:
                archive.close()
        identity = _manifest(
            folder, kind="pictures", archives=[_file_entry(path) for path in archives], files=files
        )
    return Package(out, identity)


_CORE50_PREFIX = "datasets/core50/core50_128x128/"
_BACKGROUNDS_PREFIX = "datasets/backgrounds/"
_CHECKPOINT = "runs/rung7/best.pt"


def _list_names(split):
    """Relative picture paths from one list, refusing test lists, PODS and unsafe paths."""
    split = Path(split)
    if split.name == "test.txt" or "pods" in str(split).lower():
        raise ValueError("The extra package cannot use a test list or PODS.")
    info = split.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Split lists must be unlinked regular files.")
    names = []
    for line in split.read_text(encoding="utf-8").splitlines():
        if not (line := line.strip()):
            continue
        path = PurePosixPath(line)
        if (
            not path.parts
            or path.is_absolute()
            or ".." in path.parts
            or "\\" in line
            or PureWindowsPath(line).drive
        ):
            raise ValueError(f"Expected a relative picture path: {line!r}")
        names.append(path.as_posix())
    if len(names) != len(set(names)):
        raise ValueError(f"Duplicate picture in {split.name}")
    return names


def build_extra_package(
    core50_dir: Path,
    backgrounds_dir: Path,
    core50_lists: list[Path],
    kept_list: Path,
    out: Path,
    *,
    init_checkpoint: Path | None = None,
    max_archive_bytes: int = 50_000_000,
) -> Package:
    """Rungs 7 and 8 (Decision 24): CORe50's training, teaching and check pictures, the kept
    backgrounds, and optionally rung 7's best.pt. Never a CORe50 test session or PODS."""
    from zen_glasses.sagemaker.bootstrap import extra_name_ok

    out = Path(out)
    if max_archive_bytes <= 0:
        raise ValueError("The archive size limit must be positive.")
    # The teaching pictures are also training pictures, so the lists may share names.
    members = {}
    for split in core50_lists:
        for name in _list_names(split):
            members[_CORE50_PREFIX + name] = (Path(core50_dir), name)
    for name in _list_names(kept_list):
        members[_BACKGROUNDS_PREFIX + name] = (Path(backgrounds_dir), name)
    if init_checkpoint is not None:
        checkpoint = Path(init_checkpoint)
        if checkpoint.name != "best.pt":
            raise ValueError("The rung 7 checkpoint must be a best.pt file.")
        members[_CHECKPOINT] = (checkpoint.parent, checkpoint.name)
    bad = sorted(name for name in members if not extra_name_ok(name))
    if bad:
        raise ValueError(
            f"The extra package may not hold {bad[0]} (a CORe50 test session, PODS or other data)."
        )
    with _staging(out) as folder:
        archives, files = [], []
        archive = None
        try:
            for name in sorted(members):
                root, relative = members[name]
                with _open_picture(root, relative) as (file, size):
                    member = _tar_member(name, size)
                    cost = len(member.tobuf()) + _round_up(size, tarfile.BLOCKSIZE)
                    if archive is not None and _archive_size(archive.offset + cost) > max_archive_bytes:
                        archive.close()
                        archive = None
                    if archive is None:
                        path = folder / f"extra-{len(archives):03}.tar"
                        archives.append(path)
                        archive = tarfile.open(path, "w")
                    files.append(_add(archive, member, file))
        finally:
            if archive is not None:
                archive.close()
        identity = _manifest(
            folder, kind="extra", archives=[_file_entry(path) for path in archives], files=files
        )
    return Package(out, identity)
