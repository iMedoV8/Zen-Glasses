"""Record each allowed use durably before opening a held-out split."""

import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

from zen_glasses import common
from zen_glasses.evaluate.locking import lock_folder
from zen_glasses.evaluate.runs import resolved_sessions, test_source
from zen_glasses.train.frozen import validation_protocol

USE_COLUMNS = ("used_at", "rung", "run", "test_set", "seed", "settings_sha256", "weights_sha256", "commit")
# The final setting runs three seeds. Rung 5 reports all 5 losses and rung 6 all 10 variants.
# Without these limits, someone could keep trying until a test score looks good.
FINAL_SEEDS = (0, 1, 2)
SETTINGS_PER_RUNG = {5: 5, 6: 10}  # every other rung has one


def _git(repository, *args):
    git = shutil.which("git")
    if git is None:
        raise ValueError("The final evaluation needs git.")
    try:
        return subprocess.run(  # noqa: S603 - Resolved Git executable, fixed arguments at each call.
            [git, "--no-optional-locks", "-c", "core.fsmonitor=false", *args],
            cwd=repository,
            env={key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
            check=True,
            capture_output=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as error:
        raise ValueError("A required git check failed.") from error


def _head_with_targets(repository, targets):
    top = _git(repository, "rev-parse", "--show-toplevel").rstrip(b"\n")
    if Path(os.fsdecode(top)).resolve() != repository:
        raise ValueError("The evaluation directory must be the git repository root.")
    commit = _git(repository, "rev-parse", "--verify", "HEAD").decode().strip()
    # Use name-only comparisons. Status can refresh the index and read a touched test list.
    dirty = (
        _git(repository, "diff-files", "--name-only", "--no-ext-diff", "--")
        or _git(repository, "diff-index", "--cached", "--name-only", "--no-ext-diff", "HEAD", "--")
        or _git(repository, "ls-files", "--others", "--exclude-standard", "-z")
    )
    if dirty:
        raise ValueError(
            "Final evaluation needs a clean git working tree. "
            "If `git status` already says it is clean, run this command again."
        )
    if not targets.is_file() or targets.is_symlink() or targets.stat().st_nlink != 1:
        raise ValueError("Commit nonempty results/targets.md before final evaluation.")
    committed = _git(repository, "show", "HEAD:results/targets.md")
    if not committed.strip() or targets.read_bytes() != committed:
        raise ValueError("results/targets.md must match the nonempty file at HEAD.")
    return commit


def settings_sha256(run):
    cfg = deepcopy(run.recorded_config)
    extra = cfg.get("extra_val", {})
    extra_data = run.extra_cfg["data_dir"] if extra else None
    # Names, local directories and seeds identify a copy or a repeat of the setting.
    # Keep the model, data selection, protocols and all training/search knobs.
    for key in ("run_name", "run_dir", "data_dir", "objects_by_id", "seed"):
        cfg.pop(key, None)
    for section in ("training", "probe", "search"):
        if section in cfg:
            cfg[section].pop("seed", None)
    if "extra_val" in cfg:
        cfg["extra_val"].pop("data_dir", None)
    if "init_from" in cfg:
        # The initialization weights affect the setting, their local path does not.
        fingerprint = run.metadata.get("init_from_sha256")
        if not fingerprint:
            raise ValueError("The run has no initialization checkpoint sha256.")
        cfg["init_from"] = fingerprint
    for section, data_dir in ((cfg, run.cfg["data_dir"]), (extra, extra_data)):
        for name, source in section.get("splits", {}).items():
            if isinstance(source, str):
                path = (common.ROOT / source).resolve()
                if path.is_relative_to(common.ROOT):
                    section["splits"][name] = path.relative_to(common.ROOT).as_posix()
            else:
                section["splits"][name] = resolved_sessions(source, data_dir)
    canonical = json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _check_available(rows, rung, test_set, seed, settings):
    used = {
        (row["settings_sha256"], row["seed"])
        for row in rows
        if (row["rung"], row["test_set"]) == (str(rung), test_set)
    }
    if (settings, str(seed)) in used:
        raise ValueError("This setting and seed already used the test set.")
    used_settings = {used_setting for used_setting, _ in used}
    if settings not in used_settings and len(used_settings) >= SETTINGS_PER_RUNG.get(rung, 1):
        raise ValueError("Every planned setting of this rung already used the test set.")


def _valid_row(row):
    if any(not value or any(char in value for char in "\r\n\0") for value in row.values()):
        return False
    stamp = datetime.fromisoformat(row["used_at"])
    return (
        stamp.utcoffset() == UTC.utcoffset(stamp)
        and re.fullmatch(r"[0-8]", row["rung"])
        and re.fullmatch(r"0|[1-9][0-9]*", row["seed"])
        and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", row["commit"])
        and all(re.fullmatch(r"[0-9a-f]{64}", row[key]) for key in ("settings_sha256", "weights_sha256"))
    )


def _read_uses(path):
    if path.is_symlink():
        raise ValueError("The test-use record must be a regular file.")
    if not path.exists():
        return []
    try:
        if not path.is_file() or path.stat().st_nlink != 1:
            raise ValueError
        contents = path.read_bytes()
        if not contents.endswith(b"\n") or b"\r" in contents:
            raise ValueError
        reader = csv.reader(io.StringIO(contents.decode("utf-8"), newline=""), strict=True)
        if tuple(next(reader, [])) != USE_COLUMNS:
            raise ValueError
        rows = []
        for fields in reader:
            row = dict(zip(USE_COLUMNS, fields, strict=True))
            if not _valid_row(row):
                raise ValueError
            _check_available(
                rows, int(row["rung"]), row["test_set"], int(row["seed"]), row["settings_sha256"]
            )
            rows.append(row)
        return rows
    except (OSError, ValueError, csv.Error) as error:
        raise ValueError("The test-use record is damaged.") from error


def _append_use(path, row):
    if not _valid_row(row):
        raise ValueError("Invalid fields for the test-use record.")
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=USE_COLUMNS, lineterminator="\n")
    if not path.exists():
        writer.writeheader()
    writer.writerow(row)
    with path.open("ab") as file:  # _read_uses has already refused links
        file.write(buffer.getvalue().encode("utf-8"))
        file.flush()
        os.fsync(file.fileno())
    if os.name != "nt":  # Windows cannot flush a folder, only the file
        folder = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)


def evaluate_final(run, *, repository=None):
    repository = Path(repository or common.ROOT).resolve()
    rung = run.cfg.get("rung")
    seed = run.metadata.get("seed")
    if type(rung) is not int or not 0 <= rung <= 8:
        raise ValueError("Final evaluation requires a rung number from 0 to 8.")
    if type(seed) is not int or seed not in FINAL_SEEDS:
        raise ValueError("Final evaluation uses seeds 0, 1 and 2.")
    source = test_source(run.cfg)
    if not source:
        raise ValueError("The run has no test split.")
    if validation_protocol(run.cfg) == "gallery" and (
        not isinstance(source, list)
        or any(not isinstance(run.cfg["splits"].get(name), list) for name in ("train", "val"))
    ):
        raise ValueError("The final gallery needs session lists for train, validation and test.")
    test_set = run.split_name(source)
    settings = settings_sha256(run)
    folder = repository / "results"
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("Commit results/targets.md in the repository's results directory first.")
    record = folder / "test_set_uses.csv"

    # Lock before checking git or the record, so a second evaluation sees the first one's use.
    with lock_folder(folder):
        commit = _head_with_targets(repository, folder / "targets.md")
        _check_available(_read_uses(record), rung, test_set, seed, settings)
        run.reproduce_validation()
        _append_use(
            record,
            {
                "used_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "rung": str(rung),
                "run": run.path.name,
                "test_set": test_set,
                "seed": str(seed),
                "settings_sha256": settings,
                "weights_sha256": run.weights_sha256,
                "commit": commit,
            },
        )

    scored = run._score_test(source)
    scored.commit = commit
    return scored
