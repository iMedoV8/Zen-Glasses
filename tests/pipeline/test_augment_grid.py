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
