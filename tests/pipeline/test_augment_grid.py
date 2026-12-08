import numpy as np
import pytest
import yaml
from PIL import Image

from zen_glasses.common import ROOT
from zen_glasses.train.augment_grid import main


def _setup(tmp_path):
    data = tmp_path / "data"
    crop = data / "crops" / "s1" / "mug" / "0.png"
    crop.parent.mkdir(parents=True)
    rng = np.random.default_rng(0)
    Image.fromarray(rng.integers(0, 256, size=(40, 40, 3), dtype=np.uint8)).save(crop)
    raw = yaml.safe_load((ROOT / "configs/fake_rung7.yaml").read_text())
    raw["data_dir"] = str(data)
    raw["image_size"] = 32
    raw.pop("extra_val", None)
    raw.pop("selection", None)
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump(raw))
    return config, crop


def test_augment_grid_writes_a_four_by_four_picture(tmp_path):
    config, crop = _setup(tmp_path)
    out = tmp_path / "grid.png"
    main(["--config", str(config), "--image", str(crop), "--out", str(out)])
    grid = Image.open(out)
    # 4 x 4 pictures of 32 px with torchvision's 2 px padding: 4 * 32 + 5 * 2 = 138.
    assert grid.size == (138, 138)


def test_augment_grid_refuses_outside_data_dir(tmp_path):
    config, _ = _setup(tmp_path)
    outside = tmp_path / "face.png"
    Image.fromarray(np.zeros((40, 40, 3), dtype=np.uint8)).save(outside)
    with pytest.raises(SystemExit, match="data_dir"):
        main(["--config", str(config), "--image", str(outside), "--out", str(tmp_path / "grid.png")])


def test_train_ladder_augment_grid_shows_the_new_steps(tmp_path):
    config, _ = _setup(tmp_path)
    data = tmp_path / "data"
    photo = data / "products" / "1_0.jpg"
    photo.parent.mkdir(parents=True)
    picture = Image.new("RGB", (40, 40), "white")
    picture.paste((200, 30, 30), (12, 12, 28, 28))
    picture.save(photo)
    rooms = tmp_path / "rooms"
    rooms.mkdir()
    Image.new("RGB", (50, 30), (0, 90, 0)).save(rooms / "room.png")
    (rooms / "kept.txt").write_text("room.png\n")
    raw = yaml.safe_load(config.read_text())
    raw["training"]["augment_params"] = {
        "background_p": 0.5,
        "lamp_p": 0.5,
        "backgrounds": {"data_dir": str(rooms), "list": str(rooms / "kept.txt")},
    }
    config.write_text(yaml.safe_dump(raw))
    out = tmp_path / "new.png"
    main(["--config", str(config), "--image", str(photo), "--out", str(out), "--only-new"])
    grid = np.asarray(Image.open(out).convert("RGB"))
    corner = grid[3, 3]
    assert corner[1] > corner[0] and corner[1] > corner[2]  # the green room replaced the white
