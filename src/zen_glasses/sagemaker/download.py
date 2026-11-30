"""Restore verified checkpoints without replacing an existing result folder."""

import ctypes
import hashlib
import itertools
import os
import shutil
import stat
import sys
import tempfile
import unicodedata
from pathlib import Path

from zen_glasses.sagemaker.aws import ENDED
from zen_glasses.sagemaker.bootstrap import _entries
from zen_glasses.sagemaker.plan import (
    _sync_directory,
    check_job_name,
    clean_line,
    exact_keys,
    job_prefix,
    outside_git,
    strict_json,
)

MAX_RESULTS_BYTES = 4 * 1024 * 1024
MAX_FILES = 20_000
_RESULTS = "results.json"


def _rename_new(source, target):
    """Publish atomically even when a different program creates an empty folder."""
    libc = ctypes.CDLL(None, use_errno=True)
    src, dst = os.fsencode(source), os.fsencode(target)
    try:
        if sys.platform == "darwin":
            rename = libc.renamex_np
            rename.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
            result = rename(src, dst, 4)  # RENAME_EXCL
        elif sys.platform.startswith("linux"):
            rename = libc.renameat2
            rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
            result = rename(-100, src, -100, dst, 1)  # AT_FDCWD, RENAME_NOREPLACE
        else:
            raise ValueError("This platform cannot publish a download without replacement.")
    except AttributeError:
        raise ValueError("This system lacks atomic directory rename without replacement.") from None
    if result != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code), str(target))


def _output_folder(out):
    path = outside_git(out)
    parent = path if path.exists() else path.parent
    info = parent.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise ValueError("Use an owned output folder outside Git that others cannot write.")
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def _free_bytes(folder):
    return shutil.disk_usage(folder).free


def _room(folder, size):
    if size > _free_bytes(folder):
        raise ValueError("There is not enough free disk space for the checkpoint files.")


def _get(aws, stage, key, entry, sha=None):
    target = stage / entry.name
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    aws.get_object(key, target, entry)
    fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size != entry.size:
            raise ValueError(f"Downloaded size or file type differs for {entry.name}.")
        if sha is not None and hashlib.file_digest(file, "sha256").hexdigest() != sha:
            raise ValueError(f"Downloaded SHA-256 differs for {entry.name}.")
        os.fchmod(fd, 0o600)
        os.fsync(fd)
        if sha is None:
            return file.read(MAX_RESULTS_BYTES + 1)
    return None


def _manifest_paths(files):
    if not isinstance(files, list) or len(files) > MAX_FILES:
        raise ValueError(f"Use a results file list with at most {MAX_FILES} entries.")
    entries = _entries(files)
    known = {_RESULTS: (_RESULTS, True)}
    for path in entries:
        if any(not char.isprintable() for char in path):
            raise ValueError("A results path contains a control character.")
        parts = path.split("/")
        prefixes = []
        for index, part in enumerate(parts):
            if len(part.encode()) > 255:
                raise ValueError("A results path component is too long.")
            prefixes.append(part)
            name = "/".join(prefixes)
            folded = unicodedata.normalize("NFD", name.casefold())
            leaf = index == len(parts) - 1
            if folded in known and (known[folded] != (name, leaf) or name == _RESULTS):
                raise ValueError("A results path collides with another file or folder.")
            known[folded] = name, leaf
    return entries


def _checked_manifest(raw, arguments, job_status):
    if len(raw) > MAX_RESULTS_BYTES:
        raise ValueError("results.json exceeds the size limit.")
    try:
        result = exact_keys(
            strict_json(raw), {"status", "exit_code", "reason", "arguments", "files"}, "results.json"
        )
    except (ValueError, RecursionError):
        raise ValueError("results.json is malformed or has unexpected fields.") from None
    status, code = result["status"], result["exit_code"]
    if (
        status not in ("completed", "failed", "stopped")
        or type(code) is not int
        or not 0 <= code <= 255
        or (code == 0) != (status == "completed")
        or (job_status == "Completed" and status != "completed")
        or not isinstance(result["reason"], str)
    ):
        raise ValueError("results.json has an invalid or conflicting job status.")
    if result["arguments"] != arguments:
        raise ValueError("results.json arguments differ from the start record.")
    return _manifest_paths(result["files"])


def _restore(aws, stage, prefix, arguments, status):
    listed = aws.list_objects(prefix)
    manifest = listed.get(prefix + _RESULTS)
    if manifest is None:
        raise ValueError("results.json is missing from the checkpoint folder.")
    if not 0 < manifest.size <= MAX_RESULTS_BYTES:
        raise ValueError("results.json is empty or exceeds the size limit.")
    initial_space = _free_bytes(stage)
    if manifest.size > initial_space:
        raise ValueError("There is not enough free disk space for results.json.")
    data = _get(aws, stage, prefix + _RESULTS, manifest)
    wanted = _checked_manifest(data, arguments, status)
    for name, entry in wanted.items():
        found = listed.get(prefix + name)
        if found is None:
            raise ValueError(f"Checkpoint folder is missing {name}.")
        if found.size != entry["size"]:
            raise ValueError(f"Checkpoint listing size differs for {name}.")
    payload_size = sum(entry["size"] for entry in wanted.values())
    if manifest.size + payload_size > initial_space:
        raise ValueError("There is not enough free disk space for the checkpoint files.")
    _room(stage, payload_size)
    for name, entry in wanted.items():
        _room(stage, entry["size"])
        _get(aws, stage, prefix + name, listed[prefix + name], sha=entry["sha256"])
    return sorted(set(listed) - {prefix + _RESULTS, *(prefix + name for name in wanted)})


def _preserve(stage, target):
    for number in itertools.count(1):
        path = target.with_name(f"{target.name}.unverified-{number}")
        try:
            _rename_new(stage, path)
            return path
        except FileExistsError:
            continue


def download(aws, name, arguments, status, out):
    """Keep all files received so far if the remote or local checks fail."""
    check_job_name(name)
    if status not in ENDED:
        raise ValueError(f"Job {name} must have ended before downloading.")
    folder = _output_folder(out)
    target = folder / name
    if os.path.lexists(target):
        raise ValueError("The download target already exists.")
    stage = Path(tempfile.mkdtemp(prefix=f".{name}-", dir=folder))
    prefix = job_prefix(aws.settings, name) + "checkpoints/"
    try:
        extras = _restore(aws, stage, prefix, arguments, status)
        _sync_directory(stage)
        _rename_new(stage, target)
    except (ValueError, OSError, RecursionError) as error:
        reason = (
            (error.strerror or "A local file operation failed.") if isinstance(error, OSError) else str(error)
        )
        try:
            saved = _preserve(stage, target)
        except (ValueError, OSError):
            saved = stage
        note = ""
        try:
            _sync_directory(folder)
        except OSError:
            note = " The output folder metadata could not be synced."
        raise ValueError(f"{name} ({status}). {reason} Unverified files kept in {saved}.{note}") from None
    try:
        _sync_directory(folder)
    except OSError:
        raise ValueError(
            f"{name} ({status}). Verified files are in {target}. "
            "The output folder metadata could not be synced."
        ) from None
    detail = ""
    if 0 < len(extras) <= 5:
        detail = " " + ", ".join(key[len(prefix) :] or "(folder marker)" for key in extras) + "."
    print(
        clean_line(
            f"{name} ({status}). Verified files saved in {target}. "
            f"Ignored {len(extras)} extra objects.{detail}"
        )
    )
