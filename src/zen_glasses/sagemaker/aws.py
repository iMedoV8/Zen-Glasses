"""The only AWS CLI boundary. Check the action and resources before every call."""

import base64
import os
import re
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from zen_glasses.sagemaker.bootstrap import _safe_path
from zen_glasses.sagemaker.plan import (
    HASH,
    canonical_json,
    check_job_name,
    check_settings,
    clean_line,
    create_request,
    exact_keys,
    job_prefix,
    matches,
    outside_git,
    request_arguments,
    strict_json,
)

MAX_PUT_BYTES = 5_000_000_000

# This repository. A tool inside it could have been put there by a change we did not check.
PROJECT = Path(__file__).resolve().parents[3]
_BUCKET_ACTIONS = {"get-bucket-location", "get-public-access-block", "get-bucket-encryption"}
_S3_FIELDS = {
    **dict.fromkeys(_BUCKET_ACTIONS, frozenset()),
    "list-objects-v2": {"Prefix"},
    "head-object": {"Key", "ChecksumMode"},
    "put-object": {
        "Key",
        "ContentLength",
        "IfNoneMatch",
        "ServerSideEncryption",
        "ChecksumAlgorithm",
        "ChecksumSHA256",
    },
    "get-object": {"Key", "IfMatch"},
}
_TIMEOUTS = {
    **{("s3api", action): 45 for action in _S3_FIELDS},
    ("s3api", "list-objects-v2"): 180,
    # One file can be slow on a home connection.
    ("s3api", "put-object"): 3600,
    ("s3api", "get-object"): 3600,
    ("sts", "get-caller-identity"): 45,
    ("sagemaker", "list-training-jobs"): 180,
    ("sagemaker", "describe-training-job"): 45,
    ("sagemaker", "create-training-job"): 60,
    ("sagemaker", "stop-training-job"): 60,
}
# The AWS tool also uses its connection limit while it sends a file, so a pause longer than that limit stops
# an upload. File transfers allow long pauses. Quick checks should fail quickly.
_TRANSFERS = {"put-object", "get-object"}
# The tool prints connection problems as plain text with the address. Show only these fixed messages.
_CONNECTION_PROBLEMS = {
    "Could not connect to the endpoint URL": "Could not connect to AWS.",
    "Connect timeout on endpoint URL": "Could not connect to AWS in time.",
    "Connection was closed before we received a valid response": (
        "The connection to AWS closed before it answered."
    ),
    "Read timeout on endpoint URL": "AWS did not answer in time.",
}
# get-object is the only listed action that refuses --cli-input-json.
_GET_OPTIONS = {
    "Bucket": "--bucket",
    "Key": "--key",
    "ExpectedBucketOwner": "--expected-bucket-owner",
    "IfMatch": "--if-match",
    "Range": "--range",
}
_RUNNING = ("InProgress", "Stopping")
ENDED = ("Completed", "Failed", "Stopped")
_BUCKET_BLOCKS = {"BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets"}
_JOB_NAME = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_ETAG = r'"[0-9a-fA-F]{32}(?:-[0-9]+)?"'
_ARCHIVES = {
    "code": r"(?:code\.tar|bootstrap\.py|manifest\.json)",
    "pictures": r"(?:pictures-[0-9]{3,}\.tar|manifest\.json)",
    "extra": r"(?:extra-[0-9]{3,}\.tar|manifest\.json)",
}
_REJECTIONS = {
    "404": "The resource was not found.",
    "412": "The object already exists.",
    "AccessDenied": "AWS denied access.",
    "AccessDeniedException": "AWS denied access.",
    "ConflictException": "AWS reported a resource conflict.",
    "ExpiredToken": "The sign-in expired.",
    "ExpiredTokenException": "The sign-in expired.",
    "NoSuchBucket": "The bucket was not found.",
    "NoSuchKey": "The object was not found.",
    "NotFound": "The resource was not found.",
    "PreconditionFailed": "An object precondition failed.",
    "ResourceInUse": "The resource is in use.",
    "ResourceLimitExceeded": "AWS reported a resource limit.",
    "ResourceNotFound": "The resource was not found.",
    "ResourceNotFoundException": "The resource was not found.",
    "ValidationException": "AWS rejected the request.",
}


class AwsError(ValueError):
    def __init__(self, message, *, code=None, uncertain=True, missing=False):
        super().__init__(message)
        self.code = code
        self.uncertain = uncertain
        self.missing = missing


def _aws_error(service, action, stderr):
    """Read the tool's JSON error. Its normal error text changes between versions."""
    try:
        error = strict_json(stderr)
        code, detail = error["Code"], error["Message"]
    except (KeyError, TypeError, ValueError, RecursionError):
        code, detail = None, ""
    if not isinstance(code, str):
        code = None
    if code not in _REJECTIONS:
        # Nobody knows whether the action happened. AWS's own message can contain private details.
        text = stderr.strip().removeprefix("aws: [ERROR]: ")
        for start, message in _CONNECTION_PROBLEMS.items():
            if text.startswith(start):
                return AwsError(message)
        if matches(code, r"[A-Za-z][A-Za-z0-9]{0,63}"):
            return AwsError(f"AWS returned the error {clean_line(code)}, which the launcher does not know.")
        return AwsError("AWS returned an error without a recognized response code.")
    missing = (
        (service, action) == ("s3api", "head-object")
        and (code, detail) in {("404", "Not Found"), ("NotFound", "Not Found")}
    ) or (
        (service, action) == ("sagemaker", "describe-training-job")
        and (
            code in {"ResourceNotFound", "ResourceNotFoundException"}
            or (code == "ValidationException" and detail == "Requested resource not found.")
        )
    )
    return AwsError(f"AWS {code}. {_REJECTIONS[code]}", code=code, uncertain=False, missing=missing)


def subprocess_runner(command, **options):
    return subprocess.run(command, **options)  # noqa: S603 - Validated fixed CLI and resources, no shell.


def checksum(sha):
    return base64.b64encode(bytes.fromhex(sha)).decode("ascii")


@dataclass(frozen=True)
class Object:
    name: str
    size: int
    sha256: str = ""
    etag: str = ""


def _all_pages(reply):
    if {"NextToken", "NextContinuationToken", "NextMarker"} & reply.keys() or (
        "IsTruncated" in reply and reply["IsTruncated"] is not False
    ):
        raise ValueError("AWS returned an incomplete or unclear page of results.")


class Aws:
    def __init__(self, settings, run=subprocess_runner):
        self.settings = check_settings(settings)
        program = shutil.which("aws")
        if program is None or not Path(program).is_absolute():
            raise ValueError("Could not find an absolute path to the AWS CLI.")
        resolved = Path(program).resolve(strict=True)
        # Homebrew's own folder is a git repository, so check only for this project.
        if any(path.is_relative_to(PROJECT) for path in (Path(program), resolved)):
            raise ValueError("The AWS CLI must not come from inside this project.")
        if not resolved.is_file():
            raise ValueError("The AWS CLI path must point to a regular file.")
        self._program = str(resolved)
        self._run = run
        self._proposed = {}
        self._own = set()
        self._count_names = set()

    def propose(self, requests):
        self._proposed = {request["TrainingJobName"]: canonical_json(request) for request in requests}

    def own_jobs(self, names):
        self._own = {check_job_name(name) for name in names}

    def _scope(self):
        return {"Bucket": self.settings["bucket"], "ExpectedBucketOwner": self.settings["account_id"]}

    def _package_key(self, key, *, prefix):
        for kind, leaf in _ARCHIVES.items():
            pattern = rf"{re.escape(self.settings['prefix'])}/packages/{kind}-{HASH}/"
            if matches(key, pattern if prefix else pattern + leaf):
                return True
        return False

    def _validate_s3(self, action, request, file):
        scope = self._scope()
        fields = scope.keys() | _S3_FIELDS[action]
        if action == "get-object" and "Range" in request:
            fields.add("Range")
        exact_keys(request, fields, "S3 request")
        if any(request[key] != value for key, value in scope.items()):
            raise ValueError("S3 request is for a different bucket or owner.")
        if action in _BUCKET_ACTIONS:
            return
        jobs = {job_prefix(self.settings, name) for name in self._proposed}
        checkpoints = {job_prefix(self.settings, name) + "checkpoints/" for name in self._own}
        if action == "list-objects-v2":
            prefix = request["Prefix"]
            if not isinstance(prefix, str) or not (
                prefix in jobs | checkpoints or self._package_key(prefix, prefix=True)
            ):
                raise ValueError("S3 list prefix is outside the allowed folders.")
            return
        key = request["Key"]
        if not isinstance(key, str) or not key.isprintable() or len(key.encode()) > 1024:
            raise ValueError("Invalid S3 key.")
        if action == "get-object":
            if not any(key.startswith(prefix) and _safe_path(key[len(prefix) :]) for prefix in checkpoints):
                raise ValueError("S3 get key is outside the recorded checkpoint folder.")
            if not matches(request["IfMatch"], _ETAG):
                raise ValueError("S3 download needs a checked object ETag.")
            if "Range" in request and not matches(request["Range"], r"bytes=0-[0-9]{1,13}"):
                raise ValueError("S3 download needs a bounded byte range.")
            if not isinstance(file, Path) or not file.is_absolute() or os.path.lexists(file):
                raise ValueError("S3 download needs a new absolute output path.")
            outside_git(file)
            return
        if not self._package_key(key, prefix=False):
            raise ValueError("S3 key is outside an allowed package folder.")
        if action == "head-object" and request["ChecksumMode"] != "ENABLED":
            raise ValueError("S3 head must request checksums.")
        if action == "put-object":
            size = request["ContentLength"]
            if (
                type(size) is not int
                or not 0 < size <= MAX_PUT_BYTES
                or not isinstance(file, Path)
                or not file.is_absolute()
                or not stat.S_ISREG(file.lstat().st_mode)
                or file.stat().st_size != size
                or request["IfNoneMatch"] != "*"
                or request["ServerSideEncryption"] != "AES256"
                or request["ChecksumAlgorithm"] != "SHA256"
                or not matches(request["ChecksumSHA256"], r"[A-Za-z0-9+/]{43}=")
            ):
                raise ValueError("S3 upload must be conditional, encrypted and checked.")

    def _validate_sagemaker(self, action, request):
        if action == "list-training-jobs":
            exact_keys(request, {"StatusEquals"}, "job list request")
            if request["StatusEquals"] not in _RUNNING:
                raise ValueError("Only running or stopping jobs may be listed.")
        elif action == "create-training-job":
            try:
                name = check_job_name(request["TrainingJobName"])
                expected = create_request(
                    self.settings,
                    name,
                    request_arguments(request),
                    request["ResourceConfig"]["VolumeSizeInGB"],
                    request["StoppingCondition"]["MaxRuntimeInSeconds"],
                )
                raw = canonical_json(request)
            except (KeyError, TypeError, ValueError) as error:
                raise ValueError("Invalid SageMaker create request.") from error
            instance = expected["ResourceConfig"]["InstanceType"]
            if (
                instance not in self.settings["job_limits"]
                or raw != canonical_json(expected)
                or raw != self._proposed.get(name)
            ):
                raise ValueError("SageMaker create request differs from the checked plan.")
        else:
            exact_keys(request, {"TrainingJobName"}, "job name request")
            name = request["TrainingJobName"]
            allowed = self._own
            if action == "describe-training-job":
                allowed = allowed | self._proposed.keys() | self._count_names
            if not matches(name, _JOB_NAME) or name not in allowed:
                raise ValueError("This SageMaker job is outside the allowed request scope.")

    def _call(self, service, action, request=None, *, file=None):
        """Recheck all request fields here. Except for get-object, send them in a private file."""
        timeout = _TIMEOUTS.get((service, action))
        if timeout is None:
            raise ValueError("This AWS action is not allowed.")
        if request is None:
            request = {}
        if file is not None and (service, action) not in {("s3api", "put-object"), ("s3api", "get-object")}:
            raise ValueError("This AWS action does not accept a file.")
        if service == "s3api":
            self._validate_s3(action, request, file)
        elif service == "sagemaker":
            self._validate_sagemaker(action, request)
        else:
            exact_keys(request, (), "identity request")
        connect, read = ("300", "300") if action in _TRANSFERS else ("10", "30")
        command = [
            self._program,
            service,
            action,
            "--profile",
            self.settings["profile"],
            "--region",
            self.settings["region"],
            "--output",
            "json",
            "--no-cli-pager",
            "--no-cli-auto-prompt",
            "--cli-connect-timeout",
            connect,
            "--cli-read-timeout",
            read,
            "--cli-error-format",
            "json",
        ]
        env = {
            "HOME": str(Path.home()),
            "PATH": os.defpath,
            "LANG": "C",
            "AWS_MAX_ATTEMPTS": "1",
            "AWS_IGNORE_CONFIGURED_ENDPOINT_URLS": "true",
        }
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as input_file:
            if action == "get-object":
                # The checks above limit every value. "--option=value" cannot become another option.
                command.extend(f"{_GET_OPTIONS[field]}={value}" for field, value in request.items())
            elif request:
                input_file.write(canonical_json(request))
                input_file.flush()
                command.extend(("--cli-input-json", "file://" + input_file.name))
            if action == "put-object":
                command.extend(("--body", str(file)))
            if action == "get-object":
                command.append(str(file))
            try:
                result = self._run(
                    command,
                    timeout=timeout,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="strict",
                )
            except subprocess.TimeoutExpired:
                raise AwsError("AWS timed out. The response was not received.") from None
            except (OSError, UnicodeError):
                raise AwsError("The AWS CLI could not return a usable response.") from None
        if result.returncode:
            raise _aws_error(service, action, result.stderr)
        try:
            if action == "stop-training-job" and not result.stdout.strip():
                return {}
            reply = strict_json(result.stdout)
            if isinstance(reply, dict):
                return reply
        except (ValueError, UnicodeError, RecursionError):
            pass
        raise AwsError("AWS returned invalid JSON.")

    def check_identity(self):
        reply = self._call("sts", "get-caller-identity")
        account = self.settings["account_id"]
        if reply.get("Account") != account or reply.get("Arn") != f"arn:aws:iam::{account}:root":
            raise ValueError("AWS identity does not match the configured root account.")

    def check_bucket(self):
        result = self._call("s3api", "get-bucket-location", self._scope())
        region = self.settings["region"]
        expected = None if region == "us-east-1" else "EU" if region == "eu-west-1" else region
        if "LocationConstraint" not in result or result["LocationConstraint"] not in (region, expected):
            raise ValueError("The S3 bucket is not in the configured Region.")
        result = self._call("s3api", "get-public-access-block", self._scope())
        blocks = exact_keys(
            result.get("PublicAccessBlockConfiguration"), _BUCKET_BLOCKS, "public access block"
        )
        if any(value is not True for value in blocks.values()):
            raise ValueError("The bucket must block all four forms of public access.")
        result = self._call("s3api", "get-bucket-encryption", self._scope())
        try:
            rules = result["ServerSideEncryptionConfiguration"]["Rules"]
            default = rules[0]["ApplyServerSideEncryptionByDefault"]
            algorithm = default["SSEAlgorithm"]
            if (
                isinstance(rules, list)
                and len(rules) == 1
                and algorithm in ("AES256", "aws:kms", "aws:kms:dsse")
            ):
                return
        except (KeyError, IndexError, TypeError):
            pass
        raise ValueError("Could not verify the bucket's default encryption.")

    def _arn(self, name):
        return (
            f"arn:aws:sagemaker:{self.settings['region']}:{self.settings['account_id']}:training-job/{name}"
        )

    def _job_summary(self, reply, name):
        if (
            reply.get("TrainingJobName") != name
            or reply.get("TrainingJobArn") != self._arn(name)
            or reply.get("TrainingJobStatus") not in (*_RUNNING, *ENDED)
        ):
            raise ValueError("AWS returned an unclear or different job identity or status.")
        return reply

    def describe_job(self, name):
        return self._job_summary(
            self._call("sagemaker", "describe-training-job", {"TrainingJobName": name}), name
        )

    def name_available(self, name):
        try:
            self.describe_job(name)
        except AwsError as error:
            if error.missing:
                return
            raise
        raise ValueError(f"SageMaker already has job {name}.")

    def running_jobs(self):
        names = set()
        for status in _RUNNING:
            reply = self._call("sagemaker", "list-training-jobs", {"StatusEquals": status})
            _all_pages(reply)
            summaries = reply.get("TrainingJobSummaries")
            if not isinstance(summaries, list):
                raise ValueError("AWS did not provide the list of running jobs.")
            for summary in summaries:
                if not isinstance(summary, dict):
                    raise ValueError("Invalid running-job summary.")
                name = summary.get("TrainingJobName")
                if (
                    not matches(name, _JOB_NAME)
                    or summary.get("TrainingJobStatus") != status
                    or summary.get("TrainingJobArn") != self._arn(name)
                    or name in names
                ):
                    raise ValueError("AWS returned a duplicate or unclear running job.")
                names.add(name)
        self._count_names = names
        try:
            return {name: self.computer(self.describe_job(name)) for name in sorted(names)}
        finally:
            self._count_names = set()

    @staticmethod
    def computer(reply):
        resource = reply.get("ResourceConfig")
        instance = resource.get("InstanceType") if isinstance(resource, dict) else None
        if not matches(instance, r"ml\.[a-z0-9-]+\.[a-z0-9-]+"):
            raise ValueError("AWS did not report a running job's computer type.")
        return instance

    def create_job(self, request):
        reply = self._call("sagemaker", "create-training-job", request)
        if reply.get("TrainingJobArn") != self._arn(request["TrainingJobName"]):
            raise AwsError("AWS did not confirm the expected training job.")

    def stop_job(self, name):
        reply = self._call("sagemaker", "stop-training-job", {"TrainingJobName": name})
        if reply:
            raise AwsError("AWS returned an unclear stop response.")

    def list_objects(self, prefix):
        reply = self._call("s3api", "list-objects-v2", {**self._scope(), "Prefix": prefix})
        _all_pages(reply)
        if reply.get("Prefix", prefix) != prefix or reply.get("CommonPrefixes"):
            raise ValueError("AWS returned the wrong S3 listing prefix.")
        contents = reply.get("Contents")
        if "Contents" not in reply and reply.get("Prefix") == prefix and reply.get("KeyCount", 0) == 0:
            contents = []
        if not isinstance(contents, list):
            raise ValueError("AWS did not return a complete S3 object listing.")
        if "KeyCount" in reply and (type(reply["KeyCount"]) is not int or reply["KeyCount"] != len(contents)):
            raise ValueError("S3 listing has an inconsistent object count.")
        found = {}
        for item in contents:
            if not isinstance(item, dict):
                raise ValueError("Invalid S3 listing entry.")
            key, size, etag = item.get("Key"), item.get("Size"), item.get("ETag", "")
            if (
                not isinstance(key, str)
                or not key.startswith(prefix)
                or key in found
                or len(key.encode()) > 1024
                or type(size) is not int
                or size < 0
                or not isinstance(etag, str)
            ):
                raise ValueError("S3 listed an invalid, duplicate or out-of-prefix object.")
            found[key] = Object(key[len(prefix) :], size, etag=etag)
        return found

    def head_object(self, key):
        try:
            return self._call(
                "s3api", "head-object", {**self._scope(), "Key": key, "ChecksumMode": "ENABLED"}
            )
        except AwsError as error:
            if error.missing:
                return None
            raise

    def put_object(self, key, path, entry):
        expected = checksum(entry.sha256)
        reply = self._call(
            "s3api",
            "put-object",
            {
                **self._scope(),
                "Key": key,
                "ContentLength": entry.size,
                "IfNoneMatch": "*",
                "ServerSideEncryption": "AES256",
                "ChecksumAlgorithm": "SHA256",
                "ChecksumSHA256": expected,
            },
            file=path,
        )
        if (
            reply.get("ChecksumSHA256") != expected
            or reply.get("ChecksumType", "FULL_OBJECT") != "FULL_OBJECT"
        ):
            raise AwsError("AWS did not confirm the uploaded SHA-256.")

    def get_object(self, key, path, entry):
        request = {**self._scope(), "Key": key, "IfMatch": entry.etag}
        if entry.size:
            request["Range"] = f"bytes=0-{entry.size - 1}"
        reply = self._call("s3api", "get-object", request, file=path)
        if (
            type(reply.get("ContentLength")) is not int
            or reply["ContentLength"] != entry.size
            or reply.get("ETag") != entry.etag
            or (entry.size and reply.get("ContentRange") != f"bytes 0-{entry.size - 1}/{entry.size}")
        ):
            raise ValueError("S3 download size, range or ETag differs from the listing.")
