from datetime import datetime, timedelta, timezone
from io import BytesIO

import numpy as np
import pytest
from PIL import Image

SEEN_AT = datetime(2026, 1, 1, 1, tzinfo=timezone(timedelta(hours=2)))


@pytest.mark.parametrize(("size", "expected"), [((960, 480), (640, 320)), ((20, 40), (20, 40))])
def test_privacy_no_video_stored_snapshot_is_whole_small_jpeg_without_metadata(tmp_path, size, expected):
    from zen_glasses.memory.snapshots import Snapshots

    exif = Image.Exif()
    exif[270] = "private test metadata"
    source = BytesIO()
    width, height = size
    original = Image.new("RGB", size, (235, 25, 10))
    original.paste((10, 25, 235), (width // 2, 0, width, height))
    original.save(source, "JPEG", exif=exif)
    with Image.open(source) as picture:
        frame = np.array(picture)[:, :, ::-1]  # the perception pipeline uses BGR

    snapshots = Snapshots(tmp_path)
    first = snapshots.write(frame, SEEN_AT)
    second = snapshots.write(frame, SEEN_AT)
    assert first != second
    assert first.startswith("snapshots/2025-12-31/")
    assert snapshots.valid_file(first.rsplit("/", 1)[-1])
    assert set(file for file in tmp_path.rglob("*") if file.is_file()) == {
        tmp_path / first,
        tmp_path / second,
    }
    with Image.open(tmp_path / first) as saved:
        assert saved.format == "JPEG"
        assert saved.size == expected
        assert not saved.getexif()
        assert saved.getpixel((1, 1))[0] > 200
        assert saved.getpixel((saved.width - 2, saved.height - 2))[2] > 200


def test_reliable_demo_twice_snapshot_failure_removes_partial_file(tmp_path, monkeypatch):
    from zen_glasses.memory.snapshots import Snapshots

    def fail_save(_picture, output, *args, **kwargs):
        output.write(b"partial")
        raise OSError("write failed")

    monkeypatch.setattr(Image.Image, "save", fail_save)
    with pytest.raises(OSError):
        Snapshots(tmp_path).write(np.zeros((4, 6, 3), dtype=np.uint8), SEEN_AT)
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_reliable_demo_twice_snapshot_reaches_the_disk_before_it_gets_its_name(tmp_path, monkeypatch):
    from zen_glasses.memory import snapshots

    steps = []
    fsync, replace = snapshots.os.fsync, snapshots.os.replace
    monkeypatch.setattr(snapshots.os, "fsync", lambda fd: (steps.append("disk"), fsync(fd)))
    monkeypatch.setattr(snapshots.os, "replace", lambda *a, **k: (steps.append("name"), replace(*a, **k)))
    snapshots.Snapshots(tmp_path).write(np.zeros((4, 6, 3), dtype=np.uint8), SEEN_AT)
    assert steps == ["disk", "name"]


@pytest.mark.parametrize("component", ["snapshots", "date"])
def test_security_upload_checks_snapshot_save_refuses_symlink_folders(tmp_path, component):
    from zen_glasses.memory.snapshots import Snapshots

    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "snapshots"
    target = root
    if component == "date":
        root.mkdir()
        target = root / "2025-12-31"
    target.symlink_to(outside, target_is_directory=True)
    with pytest.raises(OSError):
        Snapshots(tmp_path).write(np.zeros((4, 6, 3), dtype=np.uint8), SEEN_AT)
    assert not list(outside.iterdir())
