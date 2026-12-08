"""Show plans locally and start only approved Zen Glasses SageMaker jobs."""

import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from itertools import groupby
from pathlib import Path

from zen_glasses.sagemaker import packages
from zen_glasses.sagemaker.aws import MAX_PUT_BYTES, Aws, AwsError, Object, checksum, subprocess_runner
from zen_glasses.sagemaker.bootstrap import (
    BOOTSTRAP_SOURCE,
    CODE_FILES,
    OPTIONAL_CODE_FILES,
    _entries,
    extra_name_ok,
)
from zen_glasses.sagemaker.plan import (
    COMMIT,
    MAX_HOURS,
    State,
    _write_new,
    check_approval,
    check_job_name,
    check_plan,
    clean_line,
    create_request,
    digest,
    exact_keys,
    job_prefix,
    matches,
    outside_git,
    package_prefix,
    plan_kinds,
    private_path,
    read_bytes,
    read_settings,
    read_yaml,
    redact,
    strict_json,
)

_ORIGIN = "https://github.com/iMedoV8/Zen-Glasses.git"
_SSH_ORIGIN = "ssh://git@github.com/iMedoV8/Zen-Glasses.git"
_ORIGINS = {
    "https://github.com/iMedoV8/Zen-Glasses",
    _ORIGIN,
    "git@github.com:iMedoV8/Zen-Glasses",
    "git@github.com:iMedoV8/Zen-Glasses.git",
    "ssh://git@github.com/iMedoV8/Zen-Glasses",
    _SSH_ORIGIN,
}
_RECEIPT_KEYS = ("commit", "code_sha256", "pictures_sha256")
# Rungs 7 and 8: build-extra records its own receipt for the extra package.
_EXTRA_RECEIPT_KEYS = ("commit", "extra_sha256")
_EXTRA_LISTS = ("splits/core50_v1/train.txt", "splits/core50_v1/teach.txt", "splits/core50_v1/check.txt")
_KEPT_LIST = "splits/backgrounds_v1/kept.txt"
_MAX_MANIFEST = 32 * 1024 * 1024
# One connection can be slow when AWS is far away, so send a few picture archives at once.
_UPLOADS_AT_ONCE = 4


def _git(repo, *args, check=True, user_settings=False):
    """Run Git. Only the question to GitHub uses the user's settings, for their normal sign-in."""
    program = shutil.which("git")
    if program is None:
        raise ValueError("Git is required for commit checks.")
    env = {
        "HOME": str(Path.home()),
        "PATH": os.defpath,
        "LANG": "C",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_ALLOW_PROTOCOL": "https:ssh",
        "GIT_SSH_COMMAND": "/usr/bin/ssh -F /dev/null -o BatchMode=yes -o StrictHostKeyChecking=yes",
    }
    if not user_settings:
        env.update(
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_SYSTEM=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
        )
    if "SSH_AUTH_SOCK" in os.environ:
        env["SSH_AUTH_SOCK"] = os.environ["SSH_AUTH_SOCK"]
    result = subprocess.run(  # noqa: S603 - Fixed Git operations with checked arguments, no shell.
        [
            str(Path(program).resolve()),
            "--no-replace-objects",
            "-c",
            "core.fsmonitor=false",
            "-c",
            "http.followRedirects=false",
            *args,
        ],
        cwd=repo,
        env=env,
        timeout=45,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        errors="surrogateescape",
    )
    if check and result.returncode:
        raise ValueError(f"Could not verify Git {args[0]}.")
    return result


def check_head(repo, commit=None):
    if Path(_git(repo, "rev-parse", "--show-toplevel").stdout.strip()).resolve() != repo:
        raise ValueError("Run the launcher from the repository root.")
    head = _git(repo, "rev-parse", "--verify", "HEAD").stdout.strip()
    if not matches(head, COMMIT) or (commit is not None and head != commit):
        raise ValueError("The plan's commit must be HEAD.")
    tracked = _git(repo, "ls-files", "-v", "-z").stdout.split("\0")
    if any(entry and not entry.startswith("H ") for entry in tracked):
        raise ValueError("Could not verify tracked files with hidden changes or merge conflicts.")
    if _git(repo, "status", "--porcelain", "--untracked-files=no", "--ignore-submodules=none").stdout:
        raise ValueError("Use a working tree with no changed tracked files.")
    return head


def check_main(repo, commit):
    configured = _git(repo, "config", "--local", "--get-all", "remote.origin.url", check=False)
    resolved = _git(repo, "remote", "get-url", "--all", "origin", check=False)
    for remote in (configured, resolved):
        urls = remote.stdout.splitlines()
        if remote.returncode or len(urls) != 1 or urls[0] not in _ORIGINS:
            raise ValueError("Git origin must be this project's GitHub address.")
    url = _ORIGIN if configured.stdout.startswith("https://") else _SSH_ORIGIN
    # Run outside the checkout so local Git config cannot rewrite a verified origin.
    with tempfile.TemporaryDirectory() as folder:
        reply = _git(
            Path(folder), "ls-remote", "--exit-code", url, "refs/heads/main", user_settings=True
        ).stdout
    found = re.fullmatch(rf"({COMMIT})\trefs/heads/main\n", reply)
    if not found:
        raise ValueError("GitHub returned an unclear main branch SHA.")
    main_commit = found[1]
    if main_commit == commit:
        return
    if _git(repo, "cat-file", "-t", main_commit, check=False).stdout != "commit\n":
        raise ValueError("GitHub's main commit is missing here. Run git fetch origin.")
    if _git(repo, "merge-base", "--is-ancestor", commit, main_commit, check=False).returncode:
        raise ValueError("Could not prove the plan's commit is an ancestor of GitHub main.")


def _safe_source(repo, relative, *, directory=False):
    path = repo / relative
    for part in (path, *path.parents):
        if part == repo:
            break
        if part.is_symlink():
            raise ValueError("Links are not allowed in the build or config paths.")
    if not (path.is_dir() if directory else path.is_file()):
        raise ValueError(f"Missing required build or config input {relative}.")
    return path


def validate_job_configs(repo, plan):
    if not plan.requests:
        return
    from zen_glasses import common
    from zen_glasses.sagemaker.job import validate_config

    if repo != common.ROOT.resolve():
        raise ValueError("Run the launcher using the Python environment from this repository.")
    for job in plan.values["jobs"]:
        path = _safe_source(repo, job["config"])
        # An untracked config would be absent from the code package.
        if _git(repo, "ls-files", "--error-unmatch", "--", job["config"], check=False).returncode:
            raise ValueError("Each job config must be tracked in Git.")
        validate_config(path, job["mode"])


def _owned(path, *, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if (
        not expected(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o022
        or (not directory and info.st_nlink != 1)
    ):
        raise ValueError("Use owned, unlinked package files and folders that others cannot write.")
    return info


def _package_file(path, *, raw=False):
    _owned(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise ValueError("A package file changed before it was opened.")
        if raw:
            if info.st_size > _MAX_MANIFEST:
                raise ValueError("The package manifest is too large.")
            content = file.read(_MAX_MANIFEST + 1)
            sha = hashlib.sha256(content).hexdigest()
            if len(content) != info.st_size:
                raise ValueError("A package manifest changed while reading it.")
        else:
            content = None
            sha = hashlib.file_digest(file, "sha256").hexdigest()
        after = os.fstat(file.fileno())
        if (info.st_size, info.st_ctime_ns) != (after.st_size, after.st_ctime_ns):
            raise ValueError("A package file changed while checking its SHA-256.")
    return Object(path.name, info.st_size, sha), content


def _package_entries(kind, folder, expected, commit):
    _owned(outside_git(folder), directory=True)
    manifest, raw = _package_file(folder / "manifest.json", raw=True)
    if manifest.sha256 != expected:
        raise ValueError(f"The {kind} package manifest SHA-256 differs.")
    keys = {"kind", "archives", "files"} | ({"commit", "extra"} if kind == "code" else set())
    record = exact_keys(strict_json(raw), keys, f"{kind} manifest")
    if record["kind"] != kind:
        raise ValueError("The package kind differs from the plan.")
    archives, files = _entries(record["archives"]), _entries(record["files"])
    if not files or not archives:
        raise ValueError("The package must contain files and archives.")
    if kind == "code":
        extra = _entries(record["extra"])
        if (
            record["commit"] != commit
            or set(archives) != {"code.tar"}
            or set(extra) != {"bootstrap.py"}
            or not CODE_FILES | {BOOTSTRAP_SOURCE} <= files.keys()
            or any(
                name not in CODE_FILES | OPTIONAL_CODE_FILES and not name.startswith(("src/", "configs/"))
                for name in files
            )
            or extra["bootstrap.py"] != {**files[BOOTSTRAP_SOURCE], "path": "bootstrap.py"}
        ):
            raise ValueError("The code manifest does not match the commit or expected files.")
        archives.update(extra)
    if kind == "pictures" and not all(matches(name, r"pictures-[0-9]{3,}\.tar") for name in archives):
        raise ValueError("The picture archive names are invalid.")
    if kind == "extra" and (
        not all(matches(name, r"extra-[0-9]{3,}\.tar") for name in archives)
        or not all(extra_name_ok(name) for name in files)
    ):
        raise ValueError("The extra package has invalid archive names or a file it may not hold.")
    if {path.name for path in folder.iterdir()} != archives.keys() | {"manifest.json"}:
        raise ValueError("The package folder contains missing or unexpected files.")
    entries = []
    for name, item in sorted(archives.items()):
        found, _ = _package_file(folder / name)
        if not 0 < found.size <= MAX_PUT_BYTES:
            raise ValueError(f"Package file {name} has an unsupported size for one S3 upload.")
        if (found.size, found.sha256) != (item["size"], item["sha256"]):
            raise ValueError(f"Size or SHA-256 differs for {kind} package file {name}.")
        entries.append(found)
    return [*entries, manifest]


def check_rung8_checkpoint(values):
    """A rung 8 job starts from rung 7's model, so its extra package must carry it."""
    if not any(job["config"] == "configs/rung8.yaml" for job in values.get("jobs", [])):
        return
    _, raw = _package_file(Path(values["extra_folder"]) / "manifest.json", raw=True)
    names = {entry["path"] for entry in strict_json(raw)["files"]}
    if "runs/rung7/best.pt" not in names:
        raise ValueError("A rung 8 job needs rung 7's model: build the extra package with --init-checkpoint.")


def _check_packages(values):
    return {
        kind: _package_entries(
            kind, Path(values[f"{kind}_folder"]), values[f"{kind}_sha256"], values["commit"]
        )
        for kind in plan_kinds(values)
    }


def _receipt(root, values, *, save=False, keys=_RECEIPT_KEYS):
    """Tie the packages to the checkout used by the local build command."""
    record = {key: values[key] for key in keys}
    folder = root / "built"
    if save:
        folder.mkdir(mode=0o700, exist_ok=True)
    private_path(folder, root, directory=True)
    path = folder / (digest(record) + ".json")
    if save:
        try:
            _write_new(path, record)
        except FileExistsError:
            pass
    if strict_json(read_bytes(path, root)) != record:
        raise ValueError("The local package build record differs from the plan.")


def _show_packages(values, packages_found):
    return {
        kind: {
            "folder": values[f"{kind}_folder"],
            "sha256": values[f"{kind}_sha256"],
            "files": len(entries),
            "bytes": sum(item.size for item in entries),
        }
        for kind, entries in packages_found.items()
    }


def _show_plan(settings, plan, packages_found, spent):
    display = {
        "plan": plan.values,
        "settings": settings,
        "packages": _show_packages(plan.values, packages_found),
        "create_training_job": plan.requests,
        "highest_cost_usd": str(plan.highest),
        "used_cost_usd": str(spent),
        "price_per_hour_usd": plan.price,
        "plan_sha256": plan.sha256,
    }
    shown_hashes = [plan.sha256, *(plan.values[key] for key in _RECEIPT_KEYS)]
    if "extra_sha256" in plan.values:
        shown_hashes.append(plan.values["extra_sha256"])
    if "weights_sha256" in plan.values:
        shown_hashes.append(plan.values["weights_sha256"])
    print(redact(json.dumps(display, sort_keys=True, indent=2), hashes=shown_hashes))
    print(f"Runtime is limited to {MAX_HOURS} hours per job. The cost is an estimate.")
    print("Upload copies SOP train and validation pictures to private S3 storage. The team lead must decide.")
    if "extra_sha256" in plan.values:
        print(
            "The extra package adds CORe50's training and check pictures, the kept backgrounds and, "
            "if built with it, rung 7's model. Never CORe50's test sessions or PODS."
        )


def _prepare_root(root):
    root = outside_git(root)
    if not root.parent.exists():
        root.parent.mkdir(mode=0o700)
    root.mkdir(mode=0o700, exist_ok=True)
    return private_path(root, root, directory=True)


def _build(repo, root, out):
    commit = check_head(repo)
    out = outside_git(out)
    _owned(out.parent, directory=True)
    if os.path.lexists(out):
        raise ValueError("Use a new output folder for build.")
    data = _safe_source(repo, "datasets/sop", directory=True)
    requirements = packages.export_requirements(repo, commit)
    out.mkdir(mode=0o700)
    code = packages.build_code_package(repo, commit, out / "code", requirements)
    # Use the actual split lists that went into the code package, from that commit.
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        with tarfile.open(code.path / "code.tar", "r:") as archive:
            for split in ("train.txt", "val.txt"):
                path = f"splits/sop_v1/{split}"
                member = archive.getmember(path)
                if not member.isfile():
                    raise ValueError("Expected a regular train or validation split list.")
                with archive.extractfile(member) as source, (folder / split).open("xb") as target:
                    shutil.copyfileobj(source, target)
        pictures = packages.build_picture_package(
            data, folder / "train.txt", folder / "val.txt", out / "pictures"
        )
    check_head(repo, commit)
    values = {
        "commit": commit,
        "code_folder": str(code.path),
        "code_sha256": code.sha256,
        "pictures_folder": str(pictures.path),
        "pictures_sha256": pictures.sha256,
    }
    entries = _check_packages(values)
    _receipt(_prepare_root(root), values, save=True)
    shown_hashes = [values[key] for key in _RECEIPT_KEYS]
    print(redact(json.dumps(_show_packages(values, entries), sort_keys=True, indent=2), hashes=shown_hashes))


def _build_extra(repo, root, out, init_checkpoint=None):
    """Rungs 7 and 8: package CORe50's lists from the commit, the kept backgrounds and rung 7's model."""
    commit = check_head(repo)
    out = outside_git(out)
    _owned(out.parent, directory=True)
    if os.path.lexists(out):
        raise ValueError("Use a new output folder for build-extra.")
    core50 = _safe_source(repo, "datasets/core50/core50_128x128", directory=True)
    backgrounds = _safe_source(repo, "datasets/backgrounds", directory=True)
    checkpoint = None
    if init_checkpoint is not None:
        checkpoint = Path(init_checkpoint).resolve(strict=True)
        _owned(checkpoint)
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        lists = []
        # Use the lists from the commit, as the code package does, not the working tree.
        for name in (*_EXTRA_LISTS, _KEPT_LIST):
            shown = _git(repo, "show", f"{commit}:{name}", check=False)
            if shown.returncode:
                raise ValueError(f"The commit has no {name}. Commit the lists first.")
            content = shown.stdout
            path = folder / name.replace("/", "_")
            path.write_text(content, encoding="utf-8")
            lists.append(path)
        extra = packages.build_extra_package(
            core50, backgrounds, lists[:3], lists[3], out / "extra", init_checkpoint=checkpoint
        )
    check_head(repo, commit)
    values = {"commit": commit, "extra_folder": str(extra.path), "extra_sha256": extra.sha256}
    _package_entries("extra", extra.path, extra.sha256, commit)
    _receipt(_prepare_root(root), values, save=True, keys=_EXTRA_RECEIPT_KEYS)
    print(redact(json.dumps(values, sort_keys=True, indent=2), hashes=[extra.sha256]))


def _checked_head(aws, key, entry):
    info = aws.head_object(key)
    if info is None or (
        type(info.get("ContentLength")) is not int
        or info["ContentLength"] != entry.size
        or info.get("ChecksumSHA256") != checksum(entry.sha256)
        or info.get("ChecksumType", "FULL_OBJECT") != "FULL_OBJECT"
    ):
        raise ValueError(f"S3 package object {entry.name} is missing or has a different size or SHA-256.")


def _package_preflight(aws, plan, packages_found, *, upload):
    missing = []
    for kind, entries in packages_found.items():
        prefix = package_prefix(aws.settings, kind, plan.values[f"{kind}_sha256"])
        keys = {prefix + entry.name: entry for entry in entries}
        present = aws.list_objects(prefix)
        if not present.keys() <= keys.keys():
            raise ValueError("S3 package folder contains unexpected objects.")
        if present.keys() != keys.keys() and (not upload or prefix + "manifest.json" in present):
            raise ValueError("S3 package is incomplete.")
        for key, entry in keys.items():
            if key in present:
                if present[key].size != entry.size:
                    raise ValueError(f"S3 listing size differs for {entry.name}.")
                _checked_head(aws, key, entry)
            else:
                missing.append((key, Path(plan.values[f"{kind}_folder"]) / entry.name, entry))
    return missing


def _send_file(aws, item, stop, failures):
    """Send one file, unless the upload has stopped. Return whether it was uploaded."""
    key, path, entry = item
    if stop.is_set():
        return False
    try:
        try:
            aws.put_object(key, path, entry)
        except AwsError as error:
            if error.code not in ("412", "PreconditionFailed"):
                raise
            _checked_head(aws, key, entry)
    except (ValueError, OSError) as error:
        failures.append((entry.name, error))
        stop.set()
        return False
    except BaseException:
        stop.set()
        raise
    return True


def _is_archive(item):
    return matches(item[2].name, r"(?:pictures|extra)-[0-9]{3,}\.tar")


def _send_files(aws, missing, stop=None):
    """Send picture archives a few at a time and other files in order, so each manifest goes last."""
    stop = stop or threading.Event()
    done, failures = 0, []
    for archives, group in groupby(missing, key=_is_archive):
        # Leaving this block waits for the files already being sent.
        with ThreadPoolExecutor(_UPLOADS_AT_ONCE if archives else 1) as pool:
            sending = {pool.submit(_send_file, aws, item, stop, failures): item[2].name for item in group}
            try:
                for future in as_completed(sending):
                    if future.result():
                        done += 1
                        print(f"Uploaded {done} of {len(missing)}: {sending[future]}", flush=True)
            except BaseException:
                stop.set()
                raise
        if failures:
            name, error = failures[0]
            reason = "A local file could not be read." if isinstance(error, OSError) else error
            raise ValueError(
                f"{reason} The upload stopped at {name}. {done} of {len(missing)} new files were "
                "uploaded. This approval has been used, so another attempt needs a new one."
            )


def _upload(aws, state, plan, packages_found):
    missing = _package_preflight(aws, plan, packages_found, upload=True)
    if not missing:
        print("All packages already match in S3.")
        return
    if _check_packages(plan.values) != packages_found:
        raise ValueError("Packages changed during the upload checks.")
    state.consume(plan)
    _send_files(aws, missing)
    print("All packages are present and verified in S3.")


def _contains(found, expected):
    """Describe replies may add service defaults to the fields we sent."""
    if isinstance(expected, dict):
        return isinstance(found, dict) and all(
            key in found and _contains(found[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return (
            isinstance(found, list)
            and len(found) == len(expected)
            and all(_contains(actual, wanted) for actual, wanted in zip(found, expected, strict=True))
        )
    return type(found) is type(expected) and found == expected


def _verify_own_job(aws, name, record):
    reply = aws.describe_job(name)
    expected = create_request(
        aws.settings,
        name,
        record["arguments"],
        record["volume_gb"],
        record["runtime_seconds"],
    )
    for field in (
        "RoleArn",
        "AlgorithmSpecification",
        "InputDataConfig",
        "ResourceConfig",
        "CheckpointConfig",
        "OutputDataConfig",
        "StoppingCondition",
    ):
        if not _contains(reply.get(field), expected[field]):
            raise ValueError(f"Job {name} differs from the local start record in {field}.")
    return reply


def _capacity(aws, plan, own, all_records, region_scope):
    running = aws.running_jobs()
    for name, record in all_records.items():
        if record["outcome"] == "failed" or name in running or record["region_scope"] != region_scope:
            continue
        if name not in own:
            raise ValueError(f"Check job {name} using its recorded settings before choosing another batch.")
        try:
            reply = _verify_own_job(aws, name, record)
        except AwsError as error:
            if error.missing:
                raise ValueError(
                    f"Could not account for job {name}. Check this one before starting."
                ) from None
            raise
        if reply["TrainingJobStatus"] in ("InProgress", "Stopping"):
            running[name] = aws.computer(reply)
    instance = plan.values["instance_type"]
    new = len(plan.requests)
    if len(running) + new > plan.values["max_jobs"]:
        raise ValueError("Running and new jobs exceed the batch's max_jobs.")
    if sum(item == instance for item in running.values()) + new > aws.settings["job_limits"][instance]:
        raise ValueError("Running and new jobs exceed the computer type's job limit.")


def _train(aws, state, plan, packages_found):
    aws.propose(plan.requests)
    all_records = state.jobs()
    own = {
        name: record
        for name, record in all_records.items()
        if record["scope"] == state.scope and record["outcome"] != "failed"
    }
    aws.own_jobs(own)
    _capacity(aws, plan, own, all_records, state.region_scope)
    _package_preflight(aws, plan, packages_found, upload=False)
    for name in plan.names:
        if aws.list_objects(job_prefix(aws.settings, name)):
            raise ValueError(f"Job {name} already has files in its S3 folder.")
        aws.name_available(name)
    state.consume(plan)
    started = []
    for index, request in enumerate(plan.requests):
        name = request["TrainingJobName"]
        record = None
        confirmed = False
        try:
            record = state.begin_job(request)
            aws.create_job(request)
            confirmed = True
            started.append(name)
            state.finish_job(name, record, "started")
        except (AwsError, OSError, ValueError) as error:
            uncertain = record is not None
            if isinstance(error, AwsError) and not error.uncertain:
                try:
                    state.finish_job(name, record, "failed")
                    uncertain = False
                except (ValueError, OSError):
                    # The pending record is still conservative when the outcome cannot be saved.
                    pass
            outcome = "may have started (check this one)" if uncertain else "failed"
            current = f"{name} {outcome}." if not confirmed else "The start outcome could not be saved."
            detail = clean_line(error) if isinstance(error, ValueError) else "Could not save local job state."
            raise ValueError(
                f"Started {', '.join(started) or 'none'}. {current} "
                f"Not attempted {', '.join(plan.names[index + 1 :]) or 'none'}. {detail}"
            ) from None
    print(clean_line("Started " + ", ".join(started) + "."))


def _planned(args, repo, state, settings, aws):
    plan = check_plan(read_yaml(args.plan, state.root), settings)
    expected = "upload" if plan.values["kind"] == "upload" else "train"
    if args.command not in ("plan", expected):
        raise ValueError("The command does not match the plan kind.")
    check_head(repo, plan.values["commit"])
    validate_job_configs(repo, plan)
    _receipt(state.root, plan.values)
    if "extra_sha256" in plan.values:
        _receipt(state.root, plan.values, keys=_EXTRA_RECEIPT_KEYS)
    entries = _check_packages(plan.values)
    check_rung8_checkpoint(plan.values)
    if aws is None:
        _show_plan(settings, plan, entries, state.check_budget(plan))
        return
    if args.approval is None:
        raise ValueError("This start needs an exact approval file.")
    check_approval(args.approval, state.root, plan)
    with state.lock():
        state.check_budget(plan)
        check_head(repo, plan.values["commit"])
        check_main(repo, plan.values["commit"])
        aws.check_bucket()
        if expected == "upload":
            _upload(aws, state, plan, entries)
        else:
            _train(aws, state, plan, entries)


def _job_command(args, state, aws):
    own = {name: record for name, record in state.jobs().items() if record["scope"] == state.scope}
    if args.command != "status":
        name = check_job_name(args.job)
        if name not in own or own[name]["outcome"] == "failed":
            raise ValueError("This launcher has no eligible start record for that job.")
    if aws is None:
        if args.command == "status":
            print(clean_line("Would check " + (", ".join(own) or "no recorded jobs") + "."))
        else:
            print(clean_line(f"Would {args.command} {name}."))
        return
    aws.own_jobs(name for name, record in own.items() if record["outcome"] != "failed")
    if args.command == "status":
        _status(aws, own)
    elif args.command == "stop":
        if args.confirm != name:
            raise ValueError("Stopping a job requires --confirm with its exact name.")
        # Our record and the exact name are enough. A setting AWS shows differently must not keep it running.
        status = aws.describe_job(name)["TrainingJobStatus"]
        if status != "InProgress":
            raise ValueError(f"Job {name} is {status}. No stop was requested.")
        try:
            aws.stop_job(name)
        except AwsError as error:
            if error.uncertain:
                raise ValueError(f"Stop for {name} was not confirmed. Check its status. {error}") from None
            raise
        print(clean_line(f"Stop requested for {name}."))
    else:
        from zen_glasses.sagemaker.download import download

        status = _verify_own_job(aws, name, own[name])["TrainingJobStatus"]
        download(aws, name, own[name]["arguments"], status, args.out)


def _status(aws, own):
    lines = []
    for name, record in own.items():
        outcome = record["outcome"]
        if outcome == "failed":
            lines.append(f"{name} start failed.")
            continue
        try:
            status = aws.describe_job(name)["TrainingJobStatus"]
            lines.append(f"{name} {status}.")
        except AwsError as error:
            if not error.missing or outcome != "pending":
                raise
            lines.append(f"{name} may have started (check this one).")
    print(clean_line(" ".join(lines) or "No recorded jobs."))


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        raise ValueError("Invalid command or arguments. Use --help.")


def _parse(argv):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)

    def command(name):
        return sub.add_parser(name, allow_abbrev=False)

    command("build").add_argument("--out", type=Path, required=True)
    extra = command("build-extra")
    extra.add_argument("--out", type=Path, required=True)
    extra.add_argument("--init-checkpoint", type=Path)
    command("plan").add_argument("plan", type=Path)
    for name in ("upload", "train"):
        cmd = command(name)
        cmd.add_argument("plan", type=Path)
        cmd.add_argument("--start", action="store_true")
        cmd.add_argument("--approval", type=Path)
    command("status").add_argument("--start", action="store_true")
    stop = command("stop")
    stop.add_argument("job")
    stop.add_argument("--start", action="store_true")
    stop.add_argument("--confirm")
    get = command("download")
    get.add_argument("job")
    get.add_argument("--start", action="store_true")
    get.add_argument("--out", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv=None, *, repo=None, root=None, runner=subprocess_runner):
    try:
        args = _parse(argv)
        repo = Path.cwd().resolve() if repo is None else Path(repo).resolve(strict=True)
        root = outside_git(Path.home() / ".zen-glasses/sagemaker" if root is None else root)
        if args.command == "build":
            _build(repo, root, args.out)
            return 0
        if args.command == "build-extra":
            _build_extra(repo, root, args.out, args.init_checkpoint)
            return 0
        settings = read_settings(root / "settings.yaml", root)
        aws = Aws(settings, run=runner) if getattr(args, "start", False) else None
        if aws is not None:
            aws.check_identity()
        state = State(root, settings)
        if args.command in ("plan", "upload", "train"):
            _planned(args, repo, state, settings, aws)
        else:
            _job_command(args, state, aws)
        return 0
    except (ValueError, UnicodeError) as error:
        print(clean_line(error), file=sys.stderr)
    except FileNotFoundError as error:
        print(
            clean_line(f"Required local file or folder is missing. {error.filename or ''}"), file=sys.stderr
        )
    except OSError as error:
        print(clean_line(f"Local file operation failed. {error.strerror or ''}"), file=sys.stderr)
    except (subprocess.SubprocessError, tarfile.TarError):
        print("A required local tool could not complete its check.", file=sys.stderr)
    except (KeyError, TypeError, RecursionError, OverflowError):
        print("Invalid or unclear input. Check the plan, settings and local records.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
