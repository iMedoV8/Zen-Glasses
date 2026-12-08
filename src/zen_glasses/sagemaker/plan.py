"""Check local plans, estimate their cost and keep one-time approvals durable."""

import fcntl
import hashlib
import json
import os
import re
import stat
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_CEILING, Decimal, localcontext
from pathlib import Path

import yaml

from zen_glasses.sagemaker.bootstrap import EXTRA_OPTION, JOB_OPTIONS, _check_arguments, _safe_path

HASH = r"[0-9a-f]{64}"
COMMIT = r"[0-9a-f]{40}"
NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"
MAX_HOURS = 48
MAX_SECONDS = MAX_HOURS * 3600
MAX_LOCAL_JSON = 4 * 1024 * 1024
INSTANCE_TYPES = frozenset(f"ml.g{g}.{s}xlarge" for g in (5, 6) for s in ("", 2, 4))
SCOPE_KEYS = ("profile", "region", "account_id", "bucket", "prefix", "role_arn")
_ARGUMENT_KEYS = tuple(option.replace("-", "_") for option in JOB_OPTIONS)
_BASE_PLAN = {
    "name",
    "kind",
    "commit",
    "code_folder",
    "code_sha256",
    "pictures_folder",
    "pictures_sha256",
    "other_costs_usd",
    "batch_limit_usd",
}
# Rungs 7 and 8 (Decision 24): an optional third package, given as both keys or neither.
_EXTRA_PLAN = {"extra_folder", "extra_sha256"}
# Only these configs may use the extra package, and they must use it.
_EXTRA_CONFIGS = ("configs/rung7.yaml", "configs/rung8.yaml")
_TRAIN_PLAN = {
    "jobs",
    "weights_sha256",
    "image",
    "instance_type",
    "volume_gb",
    "hours_per_job",
    "price_per_hour_usd",
    "max_jobs",
}


def matches(value, pattern):
    return isinstance(value, str) and re.fullmatch(pattern, value, re.ASCII) is not None


def exact_keys(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError(f"Invalid or unexpected fields in {label}.")
    return value


def integer(value, least, most, label):
    if type(value) is not int or not least <= value <= most:
        raise ValueError(f"{label} must be an integer from {least} to {most}.")
    return value


def amount(value):
    if type(value) is int:
        value = str(value)
    if not matches(value, r"[0-9]{1,12}(?:\.[0-9]{1,8})?"):
        raise ValueError("Amounts need a nonnegative integer or quoted decimal (up to eight decimal places).")
    return Decimal(value)


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


def redact(message, *, hashes=()):
    # Preserve known hashes without treating hex-shaped names as hashes.
    known = frozenset(hashes) | set(re.findall(rf"@sha256:({HASH})(?![0-9a-f])", message))
    pattern = r"(?<![0-9a-f])(?:[0-9a-f]{64}|[0-9a-f]{40})(?![0-9a-f])|[0-9]{12,}"

    def replace(match):
        value = match[0]
        return value if value in known else re.sub(r"[0-9]{12,}", "<ACCOUNT>", value)

    return re.sub(pattern, replace, message)


def clean_line(message):
    return redact("".join(char if char.isprintable() else " " for char in str(message)))


def _pairs(items):
    result = {}
    for key, value in items:
        if not isinstance(key, str) or key in result:
            raise ValueError("Duplicate or invalid field in a local input.")
        result[key] = value
    return result


def strict_json(raw):
    def invalid_number(_value):
        raise ValueError("Invalid JSON number.")

    return json.loads(raw, object_pairs_hook=_pairs, parse_constant=invalid_number)


class _Yaml(yaml.SafeLoader):
    """Refuse aliases and duplicate keys so each field has just one value."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise ValueError("YAML aliases are unsupported.")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        return _pairs(self.construct_pairs(node, deep=deep))


def outside_git(path):
    """Check the spelling and every ancestor before following or opening a path."""
    try:
        path = Path(path).expanduser().absolute()
    except RuntimeError:
        raise ValueError("The path uses an unknown home folder.") from None
    if ".." in path.parts or any(not char.isprintable() for char in str(path)):
        raise ValueError("Use a direct path without parent steps or control characters.")
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Links are not allowed in local paths.")
        if stat.S_ISDIR(info.st_mode) and (
            info.st_uid not in (0, os.getuid()) or (info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX)
        ):
            raise ValueError("A path folder can be changed by others.")
        if os.path.lexists(part / ".git") or ((part / "HEAD").is_file() and (part / "objects").is_dir()):
            raise ValueError("This path must be outside every git repository.")
    return path


def _private_stat(info, *, directory):
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if (
        not expected(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or (not directory and info.st_nlink != 1)
    ):
        raise ValueError("Expected an owned private directory (0700) or a private unlinked file (0600).")


def private_path(path, root, *, directory=False):
    path, root = outside_git(path), outside_git(root)
    if not path.is_relative_to(root):
        raise ValueError("Keep settings, plans, approvals and state in the private folder.")
    for folder in reversed(path.parents):
        if folder.is_relative_to(root):
            _private_stat(folder.lstat(), directory=True)
    _private_stat(path.lstat(), directory=directory)
    return path


def read_bytes(path, root, limit=MAX_LOCAL_JSON):
    path = private_path(path, root)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as file:
        _private_stat(os.fstat(file.fileno()), directory=False)
        raw = file.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("A local input exceeds its size limit.")
    return raw


def read_yaml(path, root):
    try:
        loader = _Yaml(read_bytes(path, root))
        try:
            return loader.get_single_data()
        finally:
            loader.dispose()
    except (yaml.YAMLError, UnicodeError, RecursionError):
        raise ValueError("Invalid YAML in a private input.") from None


def check_settings(value):
    value = exact_keys(value, {*SCOPE_KEYS, "sign_in", "total_limit_usd", "job_limits"}, "settings")
    account = value["account_id"]
    if not matches(account, r"[0-9]{12}") or value["sign_in"] != "root":
        raise ValueError("Settings need a quoted 12-digit account ID and sign_in: root.")
    if not matches(value["profile"], r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}"):
        raise ValueError("Invalid AWS profile name.")
    if not matches(value["region"], r"(?:af|ap|ca|eu|il|me|mx|sa|us)-[a-z]+-[0-9]"):
        raise ValueError("Use a commercial AWS Region.")
    bucket = value["bucket"]
    if (
        not matches(bucket, r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]")
        or ".." in bucket
        or matches(bucket, r"[0-9]+(?:\.[0-9]+){3}")
        or bucket.startswith(("xn--", "sthree-", "amzn-s3-demo-"))
        or bucket.endswith(("-s3alias", "--ol-s3", ".mrap", "--x-s3", "--table-s3", "-an"))
    ):
        raise ValueError("Use a general-purpose S3 bucket name.")
    role = rf"arn:aws:iam::{account}:role/(?:[a-zA-Z0-9_+=,.@-]+/)*[a-zA-Z0-9_+=,.@-]{{1,64}}"
    if not matches(value["role_arn"], role) or len(value["role_arn"]) > 256:
        raise ValueError("Use an IAM role ARN in the configured account.")
    prefix = value["prefix"]
    if not matches(prefix, r"[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*") or len(prefix) > 256:
        raise ValueError("Use a simple nonempty S3 prefix.")
    limits = value["job_limits"]
    if not isinstance(limits, dict) or not limits or not limits.keys() <= INSTANCE_TYPES:
        raise ValueError("Specify job limits for supported computer types.")
    for limit in limits.values():
        integer(limit, 0, 1000, "Computer job limit")
    return {**value, "job_limits": dict(limits), "total_limit_usd": str(amount(value["total_limit_usd"]))}


def read_settings(path, root):
    return check_settings(read_yaml(path, root))


def package_prefix(settings, kind, sha):
    if kind not in ("code", "pictures", "extra") or not matches(sha, HASH):
        raise ValueError("Invalid package identity.")
    return f"{settings['prefix']}/packages/{kind}-{sha}/"


def job_prefix(settings, name):
    check_job_name(name)
    return f"{settings['prefix']}/jobs/{name}/"


def check_job_name(name):
    if not matches(name, rf"zen-{NAME}") or len(name) > 63:
        raise ValueError("Use a launcher job name of up to 63 lowercase letters, digits and single hyphens.")
    return name


def check_job_arguments(args, settings):
    exact_keys(
        args, {*_ARGUMENT_KEYS, *(["extra_sha256"] if "extra_sha256" in args else [])}, "job arguments"
    )
    if any(not isinstance(value, str) or len(value) > 256 for value in args.values()):
        raise ValueError("Job arguments must be text of at most 256 characters.")
    _check_arguments(args)
    host = rf"763104351884\.dkr\.ecr\.{re.escape(settings['region'])}\.amazonaws\.com"
    if not matches(args["image"], rf"{host}/pytorch-training@sha256:{HASH}"):
        raise ValueError("Use the official regional AWS PyTorch training registry and an image digest.")
    if args["instance_type"] not in INSTANCE_TYPES:
        raise ValueError("The training computer must use a supported size.")
    config = args["config"]
    if not _safe_path(config) or not matches(config, r"configs/(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.yaml"):
        raise ValueError("Use a relative YAML path under configs/.")


def create_request(settings, name, args, volume, seconds):
    """Build just the approved request, with no caller-provided AWS options."""
    check_job_name(name)
    check_job_arguments(args, settings)
    integer(volume, 20, 200, "Volume GB")
    integer(seconds, 1, MAX_SECONDS, "Runtime in seconds")
    bucket = f"s3://{settings['bucket']}/"
    dest = bucket + job_prefix(settings, name)
    if ("extra_sha256" in args) != (args["config"] in _EXTRA_CONFIGS):
        raise ValueError("Rung 7 and 8 jobs, and only they, use the extra package.")
    kinds = ("code", "pictures", "extra") if "extra_sha256" in args else ("code", "pictures")
    channels = [
        {
            "ChannelName": kind,
            "DataSource": {
                "S3DataSource": {
                    "S3DataType": "S3Prefix",
                    "S3Uri": bucket + package_prefix(settings, kind, args[f"{kind}_sha256"]),
                    "S3DataDistributionType": "FullyReplicated",
                }
            },
        }
        for kind in kinds
    ]
    arguments = [
        value
        for option, key in zip(JOB_OPTIONS, _ARGUMENT_KEYS, strict=True)
        for value in (f"--{option}", args[key])
    ]
    if "extra_sha256" in args:
        arguments += [f"--{EXTRA_OPTION}", args["extra_sha256"]]
    return {
        "TrainingJobName": name,
        "RoleArn": settings["role_arn"],
        "AlgorithmSpecification": {
            "TrainingImage": args["image"],
            "TrainingInputMode": "File",
            "ContainerEntrypoint": ["python3", "-I", "/opt/ml/input/data/code/bootstrap.py"],
            "ContainerArguments": arguments,
        },
        "InputDataConfig": channels,
        "OutputDataConfig": {"S3OutputPath": dest + "output/"},
        "CheckpointConfig": {"S3Uri": dest + "checkpoints/", "LocalPath": "/opt/ml/checkpoints"},
        "ResourceConfig": {
            "InstanceType": args["instance_type"],
            "InstanceCount": 1,
            "VolumeSizeInGB": volume,
        },
        "StoppingCondition": {"MaxRuntimeInSeconds": seconds},
        "EnableManagedSpotTraining": False,
        "EnableNetworkIsolation": False,
        "ProfilerConfig": {"DisableProfiler": True},
    }


def request_arguments(request):
    supplied = request["AlgorithmSpecification"]["ContainerArguments"]
    expected = [f"--{option}" for option in JOB_OPTIONS]
    keys = list(_ARGUMENT_KEYS)
    if isinstance(supplied, list) and len(supplied) == len(JOB_OPTIONS) * 2 + 2:
        expected.append(f"--{EXTRA_OPTION}")
        keys.append("extra_sha256")
    if not isinstance(supplied, list) or len(supplied) != len(expected) * 2 or supplied[::2] != expected:
        raise ValueError("Unexpected training request arguments.")
    return dict(zip(keys, supplied[1::2], strict=True))


@dataclass(frozen=True)
class Plan:
    values: dict
    requests: tuple
    sha256: str
    highest: Decimal

    @property
    def names(self):
        return [request["TrainingJobName"] for request in self.requests]

    @property
    def price(self):
        return self.values.get("price_per_hour_usd", "0")


def _job_requests(value, settings):
    hours = amount(value["hours_per_job"])
    price = amount(value["price_per_hour_usd"])
    seconds = int(hours * 3600)
    if not (1 <= seconds and hours <= MAX_HOURS and price > 0):
        raise ValueError(f"Use at least one second and at most {MAX_HOURS} hours, with a positive price.")
    max_jobs = integer(value["max_jobs"], 1, 1000, "Maximum jobs")
    if not isinstance(value["instance_type"], str) or value["instance_type"] not in settings["job_limits"]:
        raise ValueError("Set a job limit for the training computer type.")
    jobs = value["jobs"]
    if not isinstance(jobs, list) or not 1 <= len(jobs) <= max_jobs:
        raise ValueError("The batch needs at least one job and must fit max_jobs.")
    paid = value["kind"] == "paid-test"
    if paid and len(jobs) != 1:
        raise ValueError("A paid-test batch needs exactly one job.")
    requests, names = [], set()
    shared = {key: value[key] for key in _ARGUMENT_KEYS if key not in ("config", "mode")}
    if "extra_sha256" in value:
        shared["extra_sha256"] = value["extra_sha256"]
    for job in jobs:
        exact_keys(job, {"name", "config", "mode"}, "job")
        if not matches(job["name"], NAME) or (job["mode"] == "paid-test") != paid:
            raise ValueError("Invalid job name or a mode that differs from the batch kind.")
        name = f"zen-{value['name']}-{job['name']}"
        if name in names:
            raise ValueError("Duplicate job name.")
        names.add(name)
        args = {**shared, "config": job["config"], "mode": job["mode"]}
        requests.append(create_request(settings, name, args, value["volume_gb"], seconds))
    return tuple(requests), hours * price * len(jobs)


def plan_kinds(values):
    """The packages a plan uses: code and pictures, plus extra for rungs 7 and 8."""
    return ("code", "pictures", "extra") if "extra_sha256" in values else ("code", "pictures")


def check_plan(value, settings):
    """Check the plan and its exact AWS requests without importing training code."""
    kind = value.get("kind") if isinstance(value, dict) else None
    if kind not in ("upload", "training", "paid-test"):
        raise ValueError("Choose upload, training or paid-test as the plan kind.")
    keys = _BASE_PLAN if kind == "upload" else _BASE_PLAN | _TRAIN_PLAN
    if _EXTRA_PLAN & value.keys():
        keys = keys | _EXTRA_PLAN
    value = dict(exact_keys(value, keys, "plan"))
    if not matches(value["name"], NAME) or len(value["name"]) > 63 or not matches(value["commit"], COMMIT):
        raise ValueError("Use a lowercase batch name and the full lowercase Git commit SHA.")
    for package in plan_kinds(value):
        if not matches(value[f"{package}_sha256"], HASH) or not isinstance(value[f"{package}_folder"], str):
            raise ValueError("Each package needs its folder and manifest SHA-256.")
        folder = outside_git(value[f"{package}_folder"])
        if not value[f"{package}_folder"] or folder == folder.parent:
            raise ValueError("Each package needs a dedicated folder.")
        value[f"{package}_folder"] = str(folder)
    with localcontext() as context:
        context.prec = 60
        requests, job_cost = ((), Decimal(0)) if kind == "upload" else _job_requests(value, settings)
        highest = (job_cost + amount(value["other_costs_usd"])).quantize(
            Decimal("0.01"), rounding=ROUND_CEILING
        )
        if highest > amount(value["batch_limit_usd"]):
            raise ValueError("Highest cost exceeds the batch limit.")
    for key in ("hours_per_job", "price_per_hour_usd", "other_costs_usd", "batch_limit_usd"):
        if key in value:
            value[key] = str(amount(value[key]))
    sha = digest({"plan": value, "settings": settings, "requests": requests})
    return Plan(value, requests, sha, highest)


def check_approval(path, root, plan):
    try:
        approval = exact_keys(
            strict_json(read_bytes(path, root)),
            {"plan_sha256", "price_per_hour_usd", "limit_usd"},
            "approval",
        )
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError("Could not read a strict approval file.") from None
    if (
        approval["plan_sha256"] != plan.sha256
        or not isinstance(approval["price_per_hour_usd"], str)
        or not isinstance(approval["limit_usd"], str)
        or approval["price_per_hour_usd"] != plan.price
        or approval["limit_usd"] != plan.values["batch_limit_usd"]
    ):
        raise ValueError("Approval hash, price or limit differs from the checked plan.")


def _sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write_new(path, record):
    """Write ahead of AWS and leave even a partial record as a refusal."""
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as file:
        file.write(canonical_json(record) + "\n")
        file.flush()
        os.fsync(file.fileno())
    _sync_directory(path.parent)


class State:
    def __init__(self, root, settings):
        self.root = private_path(root, root, directory=True)
        self.settings = settings
        self.scope = digest({key: settings[key] for key in SCOPE_KEYS})
        self.region_scope = digest([settings["region"], settings["account_id"]])
        self._locked = False

    def _directory(self, name, *, create=False):
        path = self.root / name
        if create:
            path.mkdir(mode=0o700, exist_ok=True)
            _sync_directory(self.root)
        if os.path.lexists(path):
            return private_path(path, self.root, directory=True)
        return None

    @contextmanager
    def lock(self):
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            _private_stat(os.fstat(fd), directory=True)
            fcntl.flock(fd, fcntl.LOCK_EX)
            self._locked = True
            try:
                yield
            finally:
                self._locked = False
        finally:
            os.close(fd)

    def _approvals(self):
        folder = self._directory("used")
        records, batches, jobs = {}, set(), {}
        for path in sorted(folder.iterdir()) if folder is not None else ():
            if not matches(path.name, rf"{HASH}\.json"):
                raise ValueError("Unexpected file in the used approvals folder.")
            try:
                record = exact_keys(
                    strict_json(read_bytes(path, self.root)),
                    {"highest_cost_usd", "batch", "jobs", "time", "scope", "region_scope", "requests"},
                    "used approval",
                )
                cost = amount(record["highest_cost_usd"])
                if cost.as_tuple().exponent != -2:
                    raise ValueError("Used cost must be in cents.")
                datetime.fromisoformat(record["time"])
                batch, names = record["batch"], record["jobs"]
                if (
                    not matches(batch, NAME)
                    or len(batch) > 63
                    or batch in batches
                    or not isinstance(names, list)
                    or not matches(record["scope"], HASH)
                    or not matches(record["region_scope"], HASH)
                ):
                    raise ValueError("Invalid used approval batch.")
                request_hashes = exact_keys(record["requests"], names, "used request hashes")
                for name in names:
                    check_job_name(name)
                    if not matches(request_hashes[name], HASH):
                        raise ValueError("Invalid used request hash.")
                    if name in jobs or not name.startswith(f"zen-{batch}-"):
                        raise ValueError("Invalid used approval job.")
                    jobs[name] = record["scope"], record["region_scope"], request_hashes[name]
                batches.add(batch)
                records[path.stem] = cost
            except (OSError, TypeError, ValueError, RecursionError):
                raise ValueError("Could not verify a used approval record.") from None
        return records, batches, jobs

    def check_budget(self, plan):
        records, batches, jobs = self._approvals()
        if plan.sha256 in records or plan.values["name"] in batches or jobs.keys() & set(plan.names):
            raise ValueError("This approval, batch or job name was already used.")
        with localcontext() as context:
            context.prec = 60
            spent = sum(records.values(), Decimal(0))
            if spent + plan.highest > amount(self.settings["total_limit_usd"]):
                raise ValueError("Highest cost plus used approvals exceeds the total limit.")
        return spent

    def consume(self, plan):
        if not self._locked:
            raise ValueError("The state lock is required to consume an approval.")
        self.check_budget(plan)
        folder = self._directory("used", create=True)
        try:
            _write_new(
                folder / f"{plan.sha256}.json",
                {
                    "highest_cost_usd": str(plan.highest),
                    "batch": plan.values["name"],
                    "jobs": plan.names,
                    "time": datetime.now(UTC).isoformat(),
                    "scope": self.scope,
                    "region_scope": self.region_scope,
                    "requests": {request["TrainingJobName"]: digest(request) for request in plan.requests},
                },
            )
        except FileExistsError:
            raise ValueError("This approval was already used.") from None

    def jobs(self):
        folder = self._directory("jobs")
        if folder is None:
            return {}
        _, _, approved = self._approvals()
        records = {}
        for path in sorted(folder.iterdir()):
            if not path.name.endswith(".json"):
                raise ValueError("Unexpected file in the job records folder.")
            check_job_name(path.stem)
            try:
                record = exact_keys(
                    strict_json(read_bytes(path, self.root)),
                    {
                        "scope",
                        "region_scope",
                        "arguments",
                        "outcome",
                        "volume_gb",
                        "runtime_seconds",
                    },
                    "job record",
                )
                if (
                    not matches(record["scope"], HASH)
                    or not matches(record["region_scope"], HASH)
                    or record["outcome"]
                    not in (
                        "pending",
                        "started",
                        "failed",
                    )
                ):
                    raise ValueError("Invalid job record.")
                used = approved.get(path.stem)
                if used is None or used[:2] != (record["scope"], record["region_scope"]):
                    raise ValueError("Job record has no matching used approval.")
                if record["scope"] == self.scope:
                    checked = create_request(
                        self.settings,
                        path.stem,
                        record["arguments"],
                        record["volume_gb"],
                        record["runtime_seconds"],
                    )
                    if digest(checked) != used[2]:
                        raise ValueError("Job record differs from its approved request.")
                records[path.stem] = record
            except (OSError, TypeError, ValueError, RecursionError):
                raise ValueError("Could not verify a job record.") from None
        return records

    def begin_job(self, request):
        if not self._locked:
            raise ValueError("The state lock is required to record a start request.")
        name = check_job_name(request["TrainingJobName"])
        _, _, approved = self._approvals()
        if approved.get(name) != (self.scope, self.region_scope, digest(request)):
            raise ValueError("Starting a job needs a matching used approval.")
        folder = self._directory("jobs", create=True)
        record = {
            "scope": self.scope,
            "region_scope": self.region_scope,
            "arguments": request_arguments(request),
            "outcome": "pending",
            "volume_gb": request["ResourceConfig"]["VolumeSizeInGB"],
            "runtime_seconds": request["StoppingCondition"]["MaxRuntimeInSeconds"],
        }
        _write_new(folder / f"{name}.json", record)
        return record

    def finish_job(self, name, record, outcome):
        if not self._locked or outcome not in ("started", "failed"):
            raise ValueError("Invalid job record update.")
        path = private_path(self.root / "jobs" / f"{check_job_name(name)}.json", self.root)
        if record.get("outcome") != "pending" or strict_json(read_bytes(path, self.root)) != record:
            raise ValueError("The job does not have the expected pending record.")
        with tempfile.NamedTemporaryFile(dir=self.root, delete=False) as file:
            temporary = Path(file.name)
            try:
                # The pending record survives until the replacement is complete.
                file.write((canonical_json({**record, "outcome": outcome}) + "\n").encode())
                file.flush()
                os.fsync(file.fileno())
                temporary.replace(path)
                _sync_directory(path.parent)
            finally:
                temporary.unlink(missing_ok=True)
