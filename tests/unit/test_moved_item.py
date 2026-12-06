from pathlib import Path

import yaml


def test_moved_item_check_config():
    path = Path(__file__).resolve().parents[2] / "configs" / "moved_item_check.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert config["places"] == {
        "teach": "teach",
        "teach_again": "teach_again",
        "calibrate": "calibrate",
        "find": "find",
    }
    assert "find" not in config["cutoff_places"]
    assert config["cutoff_places"] == ["teach", "calibrate"]
    assert config["min_taught_pictures"] == 30
    assert config["min_untaught_pictures"] == 10
    assert config["core50"] == {
        "test_sessions": [3, 7, 10],
        "teach": None,
        "teach_again": None,
        "calibrate": None,
        "find": None,
        "untaught": [],
    }
