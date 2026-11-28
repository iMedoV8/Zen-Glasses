import pytest

from zen_glasses.perception.video_memory import Memory


def test_video_memory_refuses_a_config_without_an_item_list():
    # The detector needs each item's text prompt, so a config without objects cannot index video.
    with pytest.raises(ValueError, match="objects"):
        Memory({"run_dir": "does-not-matter", "objects_by_id": {}})
