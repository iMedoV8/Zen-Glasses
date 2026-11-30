import json
from decimal import Decimal

import pytest
import yaml


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("hours_per_job", 1.2),
        ("hours_per_job", "48.0001"),
        ("hours_per_job", "0.0001"),
        ("price_per_hour_usd", "NaN"),
        ("batch_limit_usd", "0.41"),
        ("other_costs_usd", "-1"),
        ("instance_type", "ml.g6.12xlarge"),
        ("image", "123456789012.dkr.ecr.us-east-1.amazonaws.com/pytorch-training@sha256:" + "a" * 64),
        ("name", "a--b"),
        ("kind", "paid-test"),
        ("max_jobs", True),
    ],
)
def test_fr004_plan_rejects_unsafe_values(settings_data, training_data, field, value):
    from zen_glasses.sagemaker.plan import check_plan, check_settings

    with pytest.raises(ValueError):
        check_plan({**training_data, field: value}, check_settings(settings_data))


@pytest.mark.parametrize("prefix", ["", "/zen", "zen/", "zen//test", "zen/../other", "zen..other"])
def test_fr001a_settings_refuse_unsafe_prefix(settings_data, prefix):
    from zen_glasses.sagemaker.plan import check_settings

    with pytest.raises(ValueError):
        check_settings({**settings_data, "prefix": prefix})


def test_fr004_request_matches_bootstrap_and_is_pinned(settings_data, training_data):
    from zen_glasses.sagemaker.plan import check_plan, check_settings, redact

    plan = check_plan(training_data, check_settings(settings_data))
    code = "s3://zen-fake-bucket/zen/test/packages/code-" + "b" * 64 + "/"
    pictures = "s3://zen-fake-bucket/zen/test/packages/pictures-" + "c" * 64 + "/"
    dest = "s3://zen-fake-bucket/zen/test/jobs/zen-rung-five-triplet/"
    assert plan.requests == (
        {
            "TrainingJobName": "zen-rung-five-triplet",
            "RoleArn": settings_data["role_arn"],
            "AlgorithmSpecification": {
                "TrainingImage": training_data["image"],
                "TrainingInputMode": "File",
                "ContainerEntrypoint": ["python3", "-I", "/opt/ml/input/data/code/bootstrap.py"],
                "ContainerArguments": [
                    "--code-sha256",
                    "b" * 64,
                    "--pictures-sha256",
                    "c" * 64,
                    "--weights-sha256",
                    "d" * 64,
                    "--commit",
                    "a" * 40,
                    "--image",
                    training_data["image"],
                    "--instance-type",
                    "ml.g6.2xlarge",
                    "--config",
                    "configs/rung5/triplet.yaml",
                    "--mode",
                    "search",
                ],
            },
            "InputDataConfig": [
                {
                    "ChannelName": kind,
                    "DataSource": {
                        "S3DataSource": {
                            "S3DataType": "S3Prefix",
                            "S3Uri": uri,
                            "S3DataDistributionType": "FullyReplicated",
                        }
                    },
                }
                for kind, uri in (("code", code), ("pictures", pictures))
            ],
            "OutputDataConfig": {"S3OutputPath": dest + "output/"},
            "CheckpointConfig": {"S3Uri": dest + "checkpoints/", "LocalPath": "/opt/ml/checkpoints"},
            "ResourceConfig": {"InstanceType": "ml.g6.2xlarge", "InstanceCount": 1, "VolumeSizeInGB": 50},
            "StoppingCondition": {"MaxRuntimeInSeconds": 1199},
            "EnableManagedSpotTraining": False,
            "EnableNetworkIsolation": False,
            "ProfilerConfig": {"DisableProfiler": True},
        },
    )
    assert plan.highest == Decimal("0.42")
    assert "1" * 64 in redact(training_data["image"])
    assert "763104351884" not in redact(training_data["image"])
    for field, value in {"hours_per_job": "0.4", "commit": "f" * 40, "price_per_hour_usd": "1.223"}.items():
        assert (
            check_plan({**training_data, field: value}, check_settings(settings_data)).sha256 != plan.sha256
        )
    assert (
        check_plan(training_data, check_settings({**settings_data, "profile": "different"})).sha256
        != plan.sha256
    )


def test_fr001a_private_files_and_strict_yaml(private_folder, write_private, settings_data, commit_repo):
    from zen_glasses.sagemaker.plan import read_settings

    path = write_private(private_folder / "settings.yaml", yaml.safe_dump(settings_data))
    assert read_settings(path, private_folder)["account_id"] == "123456789012"
    for content in ("profile: first\nprofile: second", yaml.safe_dump({**settings_data, "extra": "no"})):
        with pytest.raises(ValueError):
            read_settings(write_private(path, content), private_folder)
    write_private(path, yaml.safe_dump(settings_data))
    path.chmod(0o620)
    with pytest.raises(ValueError):
        read_settings(path, private_folder)
    repo, _ = commit_repo
    with pytest.raises(ValueError, match="git"):
        read_settings(write_private(repo / "settings.yaml", yaml.safe_dump(settings_data)), private_folder)
    other = private_folder / "other.yaml"
    other.symlink_to(path)
    with pytest.raises(ValueError, match="[Ll]ink"):
        read_settings(other, private_folder)


def test_fr004_approval_is_exact_durable_and_cumulative(
    private_folder, write_private, settings_data, training_data
):
    from zen_glasses.sagemaker.plan import State, check_approval, check_plan, check_settings

    settings = check_settings({**settings_data, "total_limit_usd": "0.80"})
    plan = check_plan(training_data, settings)
    approval = {"plan_sha256": plan.sha256, "price_per_hour_usd": "1.222", "limit_usd": "5"}
    path = write_private(private_folder / "approval.json", json.dumps(approval))
    check_approval(path, private_folder, plan)
    for changes in ({"limit_usd": "6"}, {"price_per_hour_usd": 1.222}, {"plan_sha256": "f" * 64}):
        with pytest.raises(ValueError):
            check_approval(write_private(path, json.dumps({**approval, **changes})), private_folder, plan)
    state = State(private_folder, settings)
    with state.lock():
        state.consume(plan)
    record = private_folder / "used" / f"{plan.sha256}.json"
    assert record.stat().st_mode & 0o777 == 0o600
    assert json.loads(record.read_text())["highest_cost_usd"] == "0.42"
    with state.lock(), pytest.raises(ValueError, match="used"):
        state.consume(plan)
    with state.lock(), pytest.raises(ValueError, match="total"):
        state.consume(check_plan({**training_data, "name": "another"}, settings))
    record.write_text("bad")
    with state.lock(), pytest.raises(ValueError, match="approval"):
        state.consume(check_plan({**training_data, "name": "another"}, settings))


def test_fr001a_redaction_preserves_only_actual_hashes():
    from zen_glasses.sagemaker.plan import redact

    sha = "1" * 64
    profile = "af" * 14 + "123456789012"
    assert len(profile) == 40
    cleaned = redact(f"profile: {profile}, hash: {sha}, other: 1234567890123", hashes=(sha,))
    assert sha in cleaned
    assert "123456789012" not in cleaned
    assert cleaned.count("<ACCOUNT>") == 2


def test_fr001a_private_files_refuse_unsafe_ancestors(tmp_path, settings_data, write_private):
    from zen_glasses.sagemaker.plan import read_settings

    shared = tmp_path.resolve() / "shared"
    shared.mkdir(mode=0o777)
    shared.chmod(0o777)
    private = shared / "private"
    private.mkdir(mode=0o700)
    settings = write_private(private / "settings.yaml", yaml.safe_dump(settings_data))
    with pytest.raises(ValueError, match="others"):
        read_settings(settings, private)


def test_fr004_jobs_must_belong_to_a_used_approval(private_folder, settings_data, training_data):
    from zen_glasses.sagemaker.plan import State, check_plan, check_settings

    settings = check_settings(settings_data)
    state = State(private_folder, settings)
    plan = check_plan(training_data, settings)
    with state.lock(), pytest.raises(ValueError, match="approval"):
        state.begin_job(plan.requests[0])
    assert not (private_folder / "jobs").exists()


def test_fr004_competing_consumers_cannot_both_pass(private_folder, settings_data, training_data):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from zen_glasses.sagemaker.plan import State, check_plan, check_settings

    settings = check_settings({**settings_data, "total_limit_usd": "0.80"})
    ready = Barrier(2)

    def consume(name):
        state = State(private_folder, settings)
        plan = check_plan({**training_data, "name": name}, settings)
        ready.wait(timeout=10)
        with state.lock():
            try:
                state.consume(plan)
            except ValueError as error:
                return str(error)
        return "used"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(consume, ("first", "second")))
    assert outcomes.count("used") == 1
    assert any("total limit" in outcome for outcome in outcomes)
    assert len(list((private_folder / "used").iterdir())) == 1
