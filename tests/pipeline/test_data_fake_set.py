import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_data_fake_set(tmp_path):
    out = tmp_path / "generated" / "raw"
    config = ROOT / "configs" / "fake.yaml"
    object_ids = {item["id"] for item in yaml.safe_load(config.read_text())["objects"]}
    configs_before = {p: p.read_bytes() for p in [*ROOT.glob("config*.yaml"), *config.parent.glob("*.yaml")]}
    default_data = ROOT / "data_fake"
    data_before = {p: p.stat().st_mtime_ns for p in default_data.rglob("*")}
    default_existed = default_data.exists()

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "make_fake_data.py"), "--out", str(out), "--clips", "1"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert {p.name for p in out.iterdir()} == {"s1", "s2", "s3", "s4"}
    for session in out.iterdir():
        assert {p.name for p in session.iterdir()} == object_ids
        for object_dir in session.iterdir():
            videos = list(object_dir.glob("clip*.mp4"))
            assert len(videos) == 1
            assert videos[0].stat().st_size > 0
    assert (out.parent / "walkthrough.mp4").stat().st_size > 0

    assert default_data.exists() == default_existed
    assert {p: p.stat().st_mtime_ns for p in default_data.rglob("*")} == data_before
    assert {
        p: p.read_bytes() for p in [*ROOT.glob("config*.yaml"), *config.parent.glob("*.yaml")]
    } == configs_before
    assert not list(tmp_path.rglob("*.yaml"))
