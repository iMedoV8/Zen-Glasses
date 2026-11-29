from io import BytesIO
from uuid import uuid4

import pytest
from PIL import Image


def closeup_bytes(size=(256, 256)):
    output = BytesIO()
    Image.new("RGB", size).save(output, "JPEG")
    return output.getvalue()


@pytest.mark.parametrize("folder", ["0", "01", "-1", "1/2", "١", str(2**63), "9" * 5000])
def test_privacy_no_video_stored_closeups_reject_invalid_entity_folders(tmp_path, folder):
    from zen_glasses.memory.snapshots import Closeups

    assert not Closeups.valid_folder(folder)
    assert Closeups(tmp_path).read(folder, f"{uuid4().hex}.jpg") is None


def test_privacy_no_video_stored_closeups_share_generated_files_and_link_checks(tmp_path):
    from zen_glasses.memory.snapshots import Closeups

    closeups = Closeups(tmp_path)
    entity = 2**63 - 1
    assert closeups.create_folder(entity)
    picture = closeup_bytes()
    path = closeups.write(entity, picture)
    _, folder, name = path.split("/")
    assert folder == str(entity) and Closeups.valid_file(name)
    assert closeups.read(folder, name) == picture
    (tmp_path / path).write_bytes(closeup_bytes((255, 256)))
    assert closeups.read(folder, name) is None
    with pytest.raises(ValueError):
        closeups.write(entity, closeup_bytes((256, 255)))

    external = tmp_path / "outside"
    external.mkdir()
    target = external / name
    target.write_bytes(picture)
    alias = tmp_path / "examples" / "2"
    alias.symlink_to(external, target_is_directory=True)
    assert closeups.read("2", name) is None
    with pytest.raises(OSError):
        closeups.create_folder(2)
    loose = tmp_path / "examples" / folder / f"{uuid4().hex}.jpg.tmp"
    loose.write_bytes(b"partial")
    (tmp_path / "examples" / folder / "notes.txt").touch()
    closeups.remove_unreferenced({path})
    assert (tmp_path / path).is_file() and target.read_bytes() == picture
    assert not loose.exists()
    assert (loose.parent / "notes.txt").exists()
