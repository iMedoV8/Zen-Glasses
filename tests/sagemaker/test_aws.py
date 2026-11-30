import base64
import subprocess

import pytest


@pytest.mark.parametrize(
    ("service", "action"),
    [
        ("iam", "get-user"),
        ("iam", "create-role"),
        ("iam", "attach-role-policy"),
        ("s3", "rm"),
        ("s3", "sync"),
        ("s3api", "delete-object"),
        ("s3api", "delete-objects"),
        ("s3api", "put-bucket-policy"),
        ("s3api", "create-bucket"),
        ("s3api", "put-public-access-block"),
        ("s3api", "put-bucket-encryption"),
        ("service-quotas", "get-service-quota"),
        ("budgets", "create-budget"),
        ("freetier", "upgrade-account-plan"),
        ("ce", "get-cost-and-usage"),
        ("sagemaker", "delete-training-job"),
        ("sagemaker", "delete-model"),
        ("sagemaker", "update-training-job"),
        ("sts", "assume-role"),
        ("s3api", "copy-object"),
        ("s3api", "list-buckets"),
        ("sts", "get-session-token"),
        ("--endpoint-url", "https://fake.invalid"),
    ],
)
def test_fr001a_aws_refuses_all_other_actions(settings_data, fake_aws, service, action):
    from zen_glasses.sagemaker.aws import Aws

    with pytest.raises(ValueError):
        Aws(settings_data, fake_aws)._call(service, action)
    assert not fake_aws.calls


def test_fr001a_aws_starts_in_fixed_environment(settings_data, fake_aws, monkeypatch):
    from zen_glasses.sagemaker.aws import Aws

    for key in ("AWS_ACCESS_KEY_ID", "AWS_CONFIG_FILE", "AWS_PROFILE", "AWS_ENDPOINT_URL"):
        monkeypatch.setenv(key, "synthetic-unsafe")
    aws = Aws(settings_data, fake_aws)
    fake_aws.expect(
        "sts",
        "get-caller-identity",
        {
            "Account": settings_data["account_id"],
            "Arn": "arn:aws:iam::123456789012:root",
            "UserId": "123456789012",
        },
    )
    aws.check_identity()
    _, _, command, options = fake_aws.calls[0]
    assert command[0].startswith("/")
    assert command[3:] == [
        "--profile",
        "zen-test",
        "--region",
        "us-east-1",
        "--output",
        "json",
        "--no-cli-pager",
        "--no-cli-auto-prompt",
        "--cli-connect-timeout",
        "10",
        "--cli-read-timeout",
        "30",
        "--cli-error-format",
        "json",
    ]
    assert options["env"].keys() == {
        "HOME",
        "PATH",
        "LANG",
        "AWS_MAX_ATTEMPTS",
        "AWS_IGNORE_CONFIGURED_ENDPOINT_URLS",
    }
    assert options["env"]["AWS_MAX_ATTEMPTS"] == "1"
    assert options["env"]["AWS_IGNORE_CONFIGURED_ENDPOINT_URLS"] == "true"
    assert not options.get("shell")


@pytest.mark.parametrize(
    "change",
    [
        {"Bucket": "other"},
        {"ExpectedBucketOwner": "234567890123"},
        {"Key": "zen/test-other/manifest.json"},
        {"Region": "us-west-2"},
        {"Prefix": "zen/test/../../other"},
    ],
)
def test_fr001a_aws_boundary_checks_resources(settings_data, fake_aws, change):
    from zen_glasses.sagemaker.aws import Aws

    key = "zen/test/packages/code-" + "a" * 64 + "/manifest.json"
    params = {
        "Bucket": "zen-fake-bucket",
        "ExpectedBucketOwner": "123456789012",
        "Key": key,
        "ChecksumMode": "ENABLED",
    }
    with pytest.raises(ValueError):
        Aws(settings_data, fake_aws)._call("s3api", "head-object", {**params, **change})
    assert not fake_aws.calls


def test_fr001a_aws_refuses_changed_create_and_unowned_jobs(settings_data, training_data, fake_aws):
    from zen_glasses.sagemaker.aws import Aws
    from zen_glasses.sagemaker.plan import check_plan, check_settings

    plan = check_plan(training_data, check_settings(settings_data))
    request = plan.requests[0]
    aws = Aws(settings_data, fake_aws)
    aws.propose(plan.requests)
    for changed in (
        {**request, "RoleArn": "arn:aws:iam::123456789012:root"},
        {**request, "OutputDataConfig": {"S3OutputPath": "s3://other/zen/test"}},
        {**request, "Environment": {"AWS_ACCESS_KEY_ID": "fake"}},
        {**request, "ResourceConfig": {**request["ResourceConfig"], "InstanceCount": True}},
    ):
        with pytest.raises(ValueError):
            aws.create_job(changed)
    with pytest.raises(ValueError):
        aws.stop_job(request["TrainingJobName"])
    with pytest.raises(ValueError):
        aws.describe_job("someone-else")
    assert not fake_aws.calls


def test_fr001a_bucket_checks_and_no_overwrite(settings_data, fake_aws, tmp_path):
    from zen_glasses.sagemaker.aws import Aws, Object

    aws = Aws(settings_data, fake_aws)
    scope = {"Bucket": settings_data["bucket"], "ExpectedBucketOwner": settings_data["account_id"]}
    fake_aws.expect("s3api", "get-bucket-location", {"LocationConstraint": None}, params=scope)
    fake_aws.expect(
        "s3api",
        "get-public-access-block",
        {
            "PublicAccessBlockConfiguration": {
                "BlockPublicAcls": True,
                "IgnorePublicAcls": True,
                "BlockPublicPolicy": True,
                "RestrictPublicBuckets": True,
            }
        },
        params=scope,
    )
    fake_aws.expect(
        "s3api",
        "get-bucket-encryption",
        {
            "ServerSideEncryptionConfiguration": {
                "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}],
            }
        },
        params=scope,
    )
    aws.check_bucket()
    path = tmp_path / "manifest.json"
    path.write_bytes(b"fake")
    sha = "a" * 64
    key = "zen/test/packages/code-" + "b" * 64 + "/manifest.json"
    checksum = base64.b64encode(bytes.fromhex(sha)).decode()
    fake_aws.expect(
        "s3api",
        "put-object",
        {"ChecksumSHA256": checksum},
        body=b"fake",
        params={
            **scope,
            "Key": key,
            "ContentLength": 4,
            "IfNoneMatch": "*",
            "ServerSideEncryption": "AES256",
            "ChecksumAlgorithm": "SHA256",
            "ChecksumSHA256": checksum,
        },
    )
    aws.put_object(key, path, Object("manifest.json", 4, sha))


def test_fr001a_unexpected_not_found_and_aws_errors_are_safe(settings_data, fake_aws):
    from zen_glasses.sagemaker.aws import Aws, AwsError

    aws = Aws(settings_data, fake_aws)
    key = "zen/test/packages/code-" + "b" * 64 + "/manifest.json"
    fake_aws.expect(
        "s3api",
        "head-object",
        # The real AWS tool 2.42.7 prints exactly this with --cli-error-format json.
        stderr='{\n    "Code": "404",\n    "Message": "Not Found"\n}\n',
    )
    assert aws.head_object(key) is None
    fake_aws.expect(
        "s3api",
        "head-object",
        stderr='{"Code": "AccessDenied", "Message": "123456789012 secret-token private-role"}',
    )
    with pytest.raises(AwsError, match="AccessDenied") as error:
        aws.head_object(key)
    assert all(word not in str(error.value) for word in ("123456789012", "secret-token", "private-role"))
    fake_aws.expect("sts", "get-caller-identity", subprocess.TimeoutExpired(["aws", "secret"], 1))
    with pytest.raises(AwsError, match="timed out") as error:
        aws.check_identity()
    assert error.value.uncertain and "secret" not in str(error.value)


@pytest.mark.parametrize(
    "stderr",
    [
        "aws: [ERROR]: An error occurred (404) when calling the HeadObject operation: Not Found",
        "",
        "[]",
        '{"Code": 404, "Message": "Not Found"}',
        '{"Code": "404", "Message": "Something else"}',
        '{"Code": "Unknown", "Message": "Not Found"}',
    ],
)
def test_fr001a_only_the_exact_not_found_answer_counts(settings_data, fake_aws, stderr):
    from zen_glasses.sagemaker.aws import Aws, AwsError

    fake_aws.expect("s3api", "head-object", stderr=stderr)
    with pytest.raises(AwsError) as error:
        Aws(settings_data, fake_aws).head_object("zen/test/packages/code-" + "b" * 64 + "/manifest.json")
    assert not error.value.missing


def test_fr001a_accepts_the_homebrew_tool_but_not_one_inside_this_project(
    settings_data, fake_aws, tmp_path, monkeypatch
):
    """Homebrew's own folder is a git repository, so only this project's folder may be refused."""
    from zen_glasses.sagemaker import aws as aws_module

    homebrew = tmp_path.resolve() / "homebrew"
    (homebrew / ".git").mkdir(parents=True)
    (homebrew / "bin").mkdir()
    tool = homebrew / "Cellar" / "aws"
    tool.parent.mkdir()
    tool.write_text("Fake tool only\n")
    (homebrew / "bin/aws").symlink_to(tool)
    monkeypatch.setattr(aws_module.shutil, "which", lambda _name: str(homebrew / "bin/aws"))
    assert aws_module.Aws(settings_data, fake_aws)._program == str(tool)

    monkeypatch.setattr(aws_module, "PROJECT", homebrew)
    with pytest.raises(ValueError, match="project"):
        aws_module.Aws(settings_data, fake_aws)


@pytest.mark.parametrize("action", ["put-object", "get-object", "head-object"])
def test_fr001_only_file_transfers_allow_long_pauses(settings_data, fake_aws, private_folder, action):
    """The real AWS tool also uses its connection limit while it sends a file."""
    from zen_glasses.sagemaker.aws import Aws, Object, checksum

    aws = Aws(settings_data, fake_aws)
    key, sha = "zen/test/packages/code-" + "b" * 64 + "/manifest.json", "a" * 64
    if action == "put-object":
        path = private_folder / "manifest.json"
        path.write_bytes(b"data")
        fake_aws.expect("s3api", action, {"ChecksumSHA256": checksum(sha)})
        aws.put_object(key, path, Object("manifest.json", 4, sha))
    elif action == "get-object":
        aws.own_jobs(["zen-batch-job"])
        etag = '"' + "f" * 32 + '"'
        reply = {"ContentLength": 4, "ETag": etag, "ContentRange": "bytes 0-3/4"}
        fake_aws.expect("s3api", action, reply, body=b"data")
        aws.get_object(
            "zen/test/jobs/zen-batch-job/checkpoints/log.txt",
            private_folder / "log.txt",
            Object("log.txt", 4, etag=etag),
        )
    else:
        fake_aws.expect("s3api", action, {})
        aws.head_object(key)
    command = fake_aws.calls[0][2]
    limits = [command[command.index(f"--cli-{kind}-timeout") + 1] for kind in ("connect", "read")]
    assert limits == (["10", "30"] if action == "head-object" else ["300", "300"])


@pytest.mark.parametrize(
    ("stderr", "shown"),
    [
        # The real AWS tool 2.42.7 printed these four, with a local address instead of this one.
        ('aws: [ERROR]: Read timeout on endpoint URL: "https://secret-place/x"', "did not answer in time"),
        (
            "aws: [ERROR]: Connection was closed before we received a valid response from endpoint URL: "
            '"https://secret-place/x".',
            "connection to AWS closed",
        ),
        ('aws: [ERROR]: Could not connect to the endpoint URL: "https://secret-place/x"', "not connect"),
        ('{"Code": "RequestTimeout", "Message": "secret-place 123456789012"}', "RequestTimeout"),
        ('{"Code": "123456789012", "Message": "secret-place"}', "recognized"),
        ('{"Code": "bad code https://secret-place", "Message": "x"}', "recognized"),
        ("secret-place 123456789012", "recognized"),
    ],
)
def test_fr002_failures_say_what_happened_without_private_details(settings_data, fake_aws, stderr, shown):
    from zen_glasses.sagemaker.aws import Aws, AwsError

    fake_aws.expect("s3api", "head-object", stderr=stderr)
    with pytest.raises(AwsError, match=shown) as error:
        Aws(settings_data, fake_aws).head_object("zen/test/packages/code-" + "b" * 64 + "/manifest.json")
    assert error.value.uncertain and not error.value.missing
    assert all(word not in str(error.value) for word in ("secret-place", "https", "123456789012"))


def test_fr004_slow_connections_have_time_to_move_each_file():
    """One file has an hour, and picture archives are small enough for a 1 Mbit/s connection."""
    import inspect

    from zen_glasses.sagemaker import aws, packages

    size = inspect.signature(packages.build_picture_package).parameters["max_archive_bytes"].default
    for action in ("put-object", "get-object"):
        assert aws._TIMEOUTS[("s3api", action)] == 3600
    assert size * 8 / 1_000_000 < 3600 / 4


def test_fr001a_rejects_wrong_identity_and_incomplete_pagination(settings_data, fake_aws):
    from zen_glasses.sagemaker.aws import Aws

    aws = Aws(settings_data, fake_aws)
    fake_aws.expect(
        "sts",
        "get-caller-identity",
        {
            "Account": settings_data["account_id"],
            "Arn": "arn:aws:iam::123456789012:user/other",
        },
    )
    with pytest.raises(ValueError, match="identity"):
        aws.check_identity()
    fake_aws.expect("sagemaker", "list-training-jobs", {"TrainingJobSummaries": [], "NextToken": "more"})
    with pytest.raises(ValueError, match="page"):
        aws.running_jobs()


def test_fr001a_s3_refuses_an_inconsistent_listing_count(settings_data, fake_aws):
    from zen_glasses.sagemaker.aws import Aws

    aws = Aws(settings_data, fake_aws)
    prefix = "zen/test/packages/code-" + "b" * 64 + "/"
    fake_aws.expect("s3api", "list-objects-v2", {"Prefix": prefix, "Contents": [], "KeyCount": 1})
    with pytest.raises(ValueError, match="count"):
        aws.list_objects(prefix)
