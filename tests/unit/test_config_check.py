from pathlib import Path

import pytest
import yaml

from zen_glasses.common import ConfigError, check_config, load_config


@pytest.fixture
def config():
    return {
        "data_dir": "data_fake",
        "run_name": "fake",
        "splits": {"train": ["s1", "s2"], "val": ["s3"], "test": ["s4"]},
        "image_size": 64,
        "objects": [{"id": "bottle", "name": "Bottle", "group": "bottles", "prompt": "water bottle"}],
        "rung": None,
        "backbone": {"name": "stand_in", "pretrained": False},
        "model": {"unfreeze_blocks": 2, "embed_dim": 128},
        "training": {
            "loss": "triplet",
            "margin": 0.2,
            "miner": "batch_hard",
            "batch": {"p": 4, "k": 2},
            "batches_per_epoch": 2,
            "epochs": 2,
            "lr": {"head": 3.0e-4, "backbone": 1.0e-5},
            "weight_decay": 1.0e-4,
            "seed": 42,
        },
    }


def test_check_config_accepts_raw_settings(config):
    check_config(config)


@pytest.mark.parametrize("section", ["", "model", "training"])
def test_check_config_names_unknown_key(config, section):
    settings = config[section] if section else config
    settings["typo"] = 4
    name = f"{section}.typo" if section else "typo"
    with pytest.raises(ConfigError, match=rf"\b{name}\b"):
        check_config(config)


@pytest.mark.parametrize(
    ("keys", "value", "message"),
    [
        (("training", "epochs"), "2", r"training\.epochs"),
        (("training", "batch"), {"p": 1, "k": 2}, r"training\.batch\.p"),
        (("training", "lr", "head"), 0, r"training\.lr\.head"),
        (("backbone", "name"), "unknown", r"backbone\.name"),
        (("backbone", "pretrained"), True, r"backbone\.pretrained"),
        (("backbone", "name"), "resnet18", r"model\.unfreeze_blocks"),
        (("training", "miner"), "semi_hard", r"training\.miner"),
        (("training", "loss"), "circle", r"training\.loss"),
    ],
)
def test_check_config_rejects_unsupported_settings(config, keys, value, message):
    settings = config
    for key in keys[:-1]:
        settings = settings[key]
    settings[keys[-1]] = value
    with pytest.raises(ConfigError, match=message):
        check_config(config)


def test_load_config_checks_before_deriving_fields(config, tmp_path):
    del config["data_dir"]
    path = tmp_path / "missing.yaml"
    path.write_text(yaml.safe_dump(config))
    with pytest.raises(ConfigError, match="data_dir"):
        load_config(path)


def test_load_config_accepts_the_fake_config():
    config = load_config("configs/fake.yaml")
    assert Path(config["data_dir"]).is_absolute()
    assert Path(config["run_dir"]).name == "fake"
    assert set(config["objects_by_id"]) == {item["id"] for item in config["objects"]}


def test_frozen_knn_needs_no_training_model_or_test_split(config):
    config["method"] = "frozen_knn"
    del config["training"], config["model"], config["splits"]["test"]
    check_config(config)


@pytest.mark.parametrize("missing", [None, "probe", "epochs", "lr", "weight_decay", "batch_size", "seed"])
def test_linear_probe_requires_its_settings(config, missing):
    config["method"] = "linear_probe"
    config["probe"] = {"epochs": 2, "lr": 0.01, "weight_decay": 0.0, "batch_size": 4, "seed": 0}
    del config["training"], config["model"], config["splits"]["test"]
    if missing is None:
        check_config(config)
    else:
        if missing == "probe":
            del config["probe"]
        else:
            del config["probe"][missing]
        with pytest.raises(ConfigError, match=rf"{missing}.*required"):
            check_config(config)


def test_check_config_rejects_unknown_method(config):
    config["method"] = "unknown"
    with pytest.raises(ConfigError, match="method.*frozen_knn"):
        check_config(config)


@pytest.mark.parametrize("protocol", ["gallery", "leave_one_out", "unknown"])
def test_check_config_validates_eval_protocol(config, protocol):
    config["eval_protocol"] = protocol
    if protocol == "unknown":
        with pytest.raises(ConfigError, match="eval_protocol.*gallery.*leave_one_out"):
            check_config(config)
    else:
        check_config(config)


@pytest.mark.parametrize("label_rule", [None, "unknown", "sop_product"])
def test_split_files_require_the_sop_label_rule(config, tmp_path, label_rule):
    config["method"] = "frozen_knn"
    config["splits"] = {"train": "splits/train.txt", "val": "splits/val.txt"}
    del config["training"], config["model"], config["objects"]
    if label_rule is not None:
        config["label_rule"] = label_rule
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config))
    if label_rule == "sop_product":
        assert load_config(path)["objects_by_id"] == {}
    else:
        with pytest.raises(ConfigError, match="label_rule.*sop_product"):
            load_config(path)


def test_fine_tune_still_requires_test_split(config):
    config["method"] = "fine_tune"
    del config["splits"]["test"]
    with pytest.raises(ConfigError, match=r"splits\.test.*required"):
        check_config(config)


def test_check_config_accepts_random_miner(config):
    config["training"]["miner"] = "random"
    check_config(config)


def test_check_config_accepts_standard_augmentation(config):
    config["training"]["augment"] = "standard"
    check_config(config)


def test_check_config_refuses_head_camera_augmentation(config):
    # head_camera is built by task 109; an unknown augmentation is still refused.
    config["training"]["augment"] = "fisheye"
    with pytest.raises(ConfigError, match=r"training\.augment"):
        check_config(config)


@pytest.mark.parametrize("key", ["patience", "batches_per_epoch"])
@pytest.mark.parametrize("value", [None, 1])
def test_check_config_accepts_null_or_positive_integer(config, key, value):
    config["training"][key] = value
    check_config(config)


@pytest.mark.parametrize("key", ["patience", "batches_per_epoch"])
@pytest.mark.parametrize("value", [0, -1, 1.5, True])
def test_check_config_rejects_values_other_than_null_or_positive_integer(config, key, value):
    config["training"][key] = value
    with pytest.raises(ConfigError, match=rf"training\.{key}.*integer"):
        check_config(config)


def test_standard_transform_uses_the_documented_augmentation():
    from torchvision import transforms

    from zen_glasses.common import train_transform

    crop, flip, jitter, tensor, normalize = train_transform(32, kind="standard").transforms

    assert isinstance(crop, transforms.RandomResizedCrop)
    assert crop.size == (32, 32)
    assert crop.scale == (0.6, 1.0)
    assert isinstance(flip, transforms.RandomHorizontalFlip)
    assert isinstance(jitter, transforms.ColorJitter)
    assert jitter.brightness == jitter.contrast == jitter.saturation == (0.8, 1.2)
    assert jitter.hue is None
    assert isinstance(tensor, transforms.ToTensor)
    assert isinstance(normalize, transforms.Normalize)


@pytest.mark.parametrize(
    "settings",
    [
        {},
        {"schedule": {"kind": "constant"}},
        {"schedule": {"kind": "cosine", "warmup_epochs": 1}},
        {"schedule": {"kind": "cosine", "warmup_epochs": 0}},
        {"mixed_precision": "none"},
        {"mixed_precision": "bf16"},
    ],
)
def test_check_config_accepts_optional_schedule_and_mixed_precision(config, settings):
    config["training"].update(settings)
    check_config(config)


@pytest.mark.parametrize(
    ("schedule", "setting"),
    [
        (None, "schedule"),
        ({}, "schedule.kind"),
        ({"kind": "linear"}, "schedule.kind"),
        ({"kind": "constant", "warmup_epochs": 1}, "schedule.warmup_epochs"),
        ({"kind": "cosine"}, "schedule.warmup_epochs"),
        ({"kind": "cosine", "warmup_epochs": -1}, "schedule.warmup_epochs"),
        ({"kind": "cosine", "warmup_epochs": 1.5}, "schedule.warmup_epochs"),
        ({"kind": "cosine", "warmup_epochs": True}, "schedule.warmup_epochs"),
        ({"kind": "cosine", "warmup_epochs": 0, "typo": 1}, "schedule.typo"),
    ],
)
def test_check_config_names_invalid_schedule_setting(config, schedule, setting):
    config["training"]["schedule"] = schedule
    with pytest.raises(ConfigError) as error:
        check_config(config)
    assert str(error.value).startswith(f"training.{setting}:")


@pytest.mark.parametrize("mode", ["fp16", None])
def test_check_config_rejects_invalid_mixed_precision(config, mode):
    config["training"]["mixed_precision"] = mode
    with pytest.raises(ConfigError, match=r"training\.mixed_precision.*none.*bf16"):
        check_config(config)


@pytest.fixture
def config_with_search(config):
    config["search"] = {
        "trials": 3,
        "subset": 0.3,
        "epochs": 1,
        "seed": 0,
        "split": "val",
        "space": {"lr.backbone": {"type": "log_float", "low": 1e-6, "high": 1e-4}},
    }
    return config


def test_check_config_accepts_search_ranges_and_choices(config_with_search):
    config_with_search["search"].update(trials=20, subset=1, epochs=2)
    config_with_search["search"]["space"].update(
        {
            "training.batch.p": {"type": "choice", "values": [2, 4]},
            "training.batch.k": {"type": "int", "low": 1, "high": 4},
            "training.weight_decay": {"type": "float", "low": 0.01, "high": 0.1},
        }
    )
    check_config(config_with_search)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("trials", 0),
        ("trials", 21),
        ("trials", True),
        ("subset", 0),
        ("subset", 1.1),
        ("subset", float("nan")),
        ("epochs", 0),
        ("epochs", 1.5),
        ("split", "test"),
    ],
)
def test_check_config_rejects_invalid_search_settings(config_with_search, key, value):
    config_with_search["search"][key] = value
    with pytest.raises(ConfigError, match=rf"search\.{key}"):
        check_config(config_with_search)


@pytest.mark.parametrize(
    "entry",
    [
        {"type": "unknown"},
        {"type": "float", "low": 0.1, "high": 0.1},
        {"type": "int", "low": 4, "high": 2},
        {"type": "int", "low": 1.5, "high": 2},
        {"type": "log_float", "low": 0, "high": 0.1},
        {"type": "choice"},
        {"type": "choice", "values": []},
        {"type": "choice", "values": "small"},
    ],
)
def test_check_config_rejects_invalid_search_space_entries(config_with_search, entry):
    config_with_search["search"]["space"]["lr.backbone"] = entry
    with pytest.raises(ConfigError, match=r"search\.space\.lr\.backbone"):
        check_config(config_with_search)


@pytest.fixture(
    params=[
        ("contrastive", {"pos_margin": 0, "neg_margin": 0.5}, "temperature"),
        ("triplet", {"margin": 0.2}, "epsilon"),
        ("multi_similarity", {"alpha": 2, "beta": 50, "base": 0.5, "epsilon": 0.1}, "margin"),
        ("arcface", {"margin": 28.6, "scale": 64}, "pos_margin"),
        ("supcon", {"temperature": 0.1}, "scale"),
    ],
    ids=["contrastive", "triplet", "multi_similarity", "arcface", "supcon"],
)
def config_with_loss(config, request):
    loss, params, wrong_key = request.param
    training = config["training"]
    training.update(loss=loss, loss_params=params.copy(), miner="batch_hard" if loss == "triplet" else "none")
    if loss == "arcface":
        training["lr"]["loss"] = 0.01
    return config, wrong_key


def test_check_config_accepts_rung5_losses(config_with_loss):
    cfg, _ = config_with_loss
    check_config(cfg)


def test_check_config_checks_params_for_the_selected_loss(config_with_loss):
    cfg, wrong_key = config_with_loss
    cfg["training"]["loss_params"][wrong_key] = 0.1
    with pytest.raises(ConfigError, match=rf"training\.loss_params\.{wrong_key}: unknown key"):
        check_config(cfg)


@pytest.mark.parametrize("loss", ["contrastive", "multi_similarity", "arcface", "supcon"])
@pytest.mark.parametrize("miner", ["batch_hard", "random"])
def test_check_config_refuses_triplet_miners_for_other_losses(config, loss, miner):
    config["training"].update(loss=loss, miner=miner)
    if loss == "arcface":
        config["training"]["lr"]["loss"] = 0.01
    with pytest.raises(ConfigError, match=r"training\.miner.*none"):
        check_config(config)


def test_check_config_refuses_no_miner_for_triplet(config):
    config["training"]["miner"] = "none"
    with pytest.raises(ConfigError, match=r"training\.miner.*random.*batch_hard"):
        check_config(config)


@pytest.mark.parametrize("rate", [None, 0])
def test_check_config_requires_a_positive_arcface_loss_rate(config, rate):
    config["training"].update(loss="arcface", miner="none")
    if rate is not None:
        config["training"]["lr"]["loss"] = rate
    with pytest.raises(ConfigError, match=r"training\.lr\.loss"):
        check_config(config)


def test_check_config_refuses_loss_rate_without_arcface(config):
    config["training"]["lr"]["loss"] = 0.01
    with pytest.raises(ConfigError, match=r"training\.lr\.loss: unknown key"):
        check_config(config)


def test_check_config_accepts_lora_with_a_frozen_backbone(config):
    config["model"].update(unfreeze_blocks=0, lora={"rank": 8, "alpha": 16})
    check_config(config)


@pytest.mark.parametrize(
    ("lora", "message"),
    [
        ({"rank": 0, "alpha": 8}, r"model\.lora\.rank"),
        ({"rank": 4.0, "alpha": 8}, r"model\.lora\.rank"),
        ({"rank": 4, "alpha": 0}, r"model\.lora\.alpha"),
        ({"rank": 4}, r"model\.lora\.alpha"),
        ({"rank": 4, "alpha": 8, "dropout": 0.1}, r"model\.lora\.dropout"),
    ],
)
def test_check_config_checks_lora_settings(config, lora, message):
    config["model"].update(unfreeze_blocks=0, lora=lora)
    with pytest.raises(ConfigError, match=message):
        check_config(config)


def test_check_config_refuses_lora_with_unfrozen_blocks(config):
    config["model"]["lora"] = {"rank": 4, "alpha": 8}
    with pytest.raises(ConfigError, match=r"model\.lora.*unfreeze_blocks"):
        check_config(config)


def test_check_config_refuses_lora_on_resnet18(config):
    config["backbone"]["name"] = "resnet18"
    config["model"].update(unfreeze_blocks=0, lora={"rank": 4, "alpha": 8})
    with pytest.raises(ConfigError, match=r"model\.lora.*resnet18"):
        check_config(config)


@pytest.mark.parametrize("decay", [None, 0.5, 0.75, 1.0])
def test_check_config_accepts_llrd(config, decay):
    config["training"]["llrd"] = decay
    check_config(config)


@pytest.mark.parametrize("decay", [0.4, 1.1, "0.8", True])
def test_check_config_refuses_llrd_out_of_range(config, decay):
    config["training"]["llrd"] = decay
    with pytest.raises(ConfigError, match=r"training\.llrd"):
        check_config(config)


def test_check_config_accepts_head_camera_with_params(config):
    config["training"]["augment"] = "head_camera"
    config["training"]["augment_params"] = {"blur_kernel": [3, 9], "noise_p": 0.3}
    check_config(config)


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"fish": 1}, r"training\.augment_params\.fish"),
        ({"blur_p": 1.5}, r"training\.augment_params\.blur_p"),
        ({"blur_kernel": [9, 3]}, r"training\.augment_params\.blur_kernel"),
    ],
)
def test_check_config_checks_augment_params(config, params, message):
    config["training"].update(augment="head_camera", augment_params=params)
    with pytest.raises(ConfigError, match=message):
        check_config(config)


def test_check_config_refuses_augment_params_without_head_camera(config):
    config["training"]["augment_params"] = {"blur_p": 0.5}
    with pytest.raises(ConfigError, match=r"training\.augment_params"):
        check_config(config)


def test_check_config_accepts_extra_validation_and_selection(config):
    config["extra_val"] = {
        "name": "lookalikes_s3",
        "data_dir": "datasets/zen",
        "splits": {"train": ["s1"], "val": ["s3"]},
    }
    config["selection"] = "mean"
    check_config(config)


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ({"name": "x", "data_dir": "d", "splits": {"val": ["s3"], "test": ["s3"]}}, r"extra_val.*test"),
        (
            {
                "name": "x",
                "data_dir": "d",
                "splits": {"val": "splits/sop_v1/test.txt"},
                "label_rule": "sop_product",
            },
            r"extra_val.*test",
        ),
        ({"name": "x", "data_dir": "d", "splits": {"val": ["s4"]}}, r"extra_val.*test"),
        (
            {"name": "x", "data_dir": "d", "splits": {"val": "splits/sop_v1/val.txt"}},
            r"extra_val\.label_rule",
        ),
        ({"name": "x", "data_dir": "d", "splits": {}}, r"extra_val\.splits\.val"),
    ],
)
def test_check_config_refuses_bad_extra_validation(config, extra, message):
    config["extra_val"] = extra
    with pytest.raises(ConfigError, match=message):
        check_config(config)


def test_check_config_needs_extra_validation_for_mean_selection(config):
    config["selection"] = "mean"
    with pytest.raises(ConfigError, match=r"selection"):
        check_config(config)


def test_check_config_accepts_session_data_without_an_item_list(config):
    del config["objects"]
    check_config(config)


def test_check_config_accepts_init_from(config):
    config["init_from"] = "runs/rung7"
    check_config(config)


@pytest.mark.parametrize("value", ["", 3, None])
def test_check_config_refuses_bad_init_from(config, value):
    config["init_from"] = value
    with pytest.raises(ConfigError, match=r"init_from"):
        check_config(config)


def _with_search(config, **search):
    config["search"] = {
        "trials": 2,
        "epochs": 1,
        "seed": 0,
        "split": "val",
        "space": {"training.weight_decay": {"type": "float", "low": 0.01, "high": 0.1}},
        **search,
    }
    return config


def test_check_config_accepts_loso_sessions(config):
    check_config(_with_search(config, loso_sessions=["s1", "s2", "s3"]))


@pytest.mark.parametrize("sessions", [["s1"], ["s1", "s4"], "s1", ["s1", ""]])
def test_check_config_refuses_bad_loso_sessions(config, sessions):
    with pytest.raises(ConfigError, match=r"search\.loso_sessions"):
        check_config(_with_search(config, loso_sessions=sessions))


@pytest.mark.parametrize(
    ("backbone", "size", "patch"),
    [("dinov3_small", 230, 16), ("dinov2_small", 230, 14), ("stand_in", 70, 16)],
)
def test_check_config_requires_image_size_to_fit_the_patch_size(config, backbone, size, patch):
    config["backbone"] = {"name": backbone, "pretrained": backbone != "stand_in"}
    config["image_size"] = 224 if backbone != "stand_in" else 64
    check_config(config)
    config["image_size"] = size
    with pytest.raises(ConfigError, match=f"image_size.*multiple of {patch}"):
        check_config(config)


def test_pretrained_ladder_configs_use_dinov3_small():
    configs = Path(__file__).resolve().parents[2] / "configs"
    ladder = [configs / f"rung{rung}.yaml" for rung in range(1, 9) if (configs / f"rung{rung}.yaml").exists()]
    ladder += sorted((configs / "rung5").glob("*.yaml")) + sorted((configs / "rung6").glob("*.yaml"))
    assert len(ladder) >= 20
    for path in ladder:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        check_config(raw)
        assert raw["backbone"]["name"] == "dinov3_small", path.name
    rung0 = yaml.safe_load((configs / "rung0.yaml").read_text(encoding="utf-8"))
    assert rung0["backbone"]["name"] == "resnet18"


@pytest.mark.parametrize("method", ["fine_tune", "frozen_knn", "linear_probe"])
def test_train_evaluate_gallery_config_accepts_non_test_sources(config, method):
    config["method"] = method
    if method == "linear_probe":
        config["probe"] = {"epochs": 1, "lr": 0.01, "weight_decay": 0, "batch_size": 4, "seed": 0}
    config["splits"]["gallery"] = ["s2"]
    check_config(config)
    config["label_rule"] = "sop_product"
    config["splits"]["gallery"] = "splits/teach.txt"
    check_config(config)


@pytest.mark.parametrize("source", ["splits/test.txt", ["s4"]])
def test_train_evaluate_gallery_config_refuses_test_sources(config, source):
    config["splits"]["gallery"] = source
    with pytest.raises(ConfigError, match=r"splits\.gallery.*test"):
        check_config(config)


def test_train_evaluate_extra_val_accepts_core50_and_refuses_test(config):
    config["extra_val"] = {
        "name": "core50_moved",
        "data_dir": "core50",
        "splits": {"train": "splits/teach.txt", "val": "splits/check.txt"},
        "eval_protocol": "gallery",
        "label_rule": "core50_object",
    }
    check_config(config)
    for name in ("train", "val"):
        original = config["extra_val"]["splits"][name]
        config["extra_val"]["splits"][name] = "splits/test.txt"
        with pytest.raises(ConfigError, match=rf"extra_val\.splits\.{name}.*test"):
            check_config(config)
        config["extra_val"]["splits"][name] = original


def test_train_ladder_config_accepts_lamp_and_background(config):
    config["training"].update(
        augment="head_camera",
        augment_params={
            "backgrounds": {"data_dir": "rooms", "list": "kept.txt"},
            "background_p": 0.5,
            "background_border": 0.9,
            "background_white": 240,
            "lamp_p": 0.5,
            "lamp_kelvin": [2700, 6500],
        },
    )
    check_config(config)
    for key, value in {
        "backgrounds": {"data_dir": "rooms", "list": 42},
        "background_p": 1.1,
        "background_border": -0.1,
        "background_white": 256,
        "lamp_p": True,
        "lamp_kelvin": [6500, 40001],
    }.items():
        original = config["training"]["augment_params"][key]
        config["training"]["augment_params"][key] = value
        with pytest.raises(ConfigError, match=key):
            check_config(config)
        config["training"]["augment_params"][key] = original
