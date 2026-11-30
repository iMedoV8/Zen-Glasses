import json

import pytest

from zen_glasses.train import records


def test_repeat_run_records_packaged_commit_wins_over_parent_git(commit_repo):
    repo, git = commit_repo
    git("commit", "--allow-empty", "-m", "Parent commit")
    packaged = repo / "package"
    packaged.mkdir()
    expected = "a" * 40
    (packaged / "COMMIT").write_text(expected + "\n")
    assert records.git_commit(packaged) == expected
    (repo / "COMMIT").write_text(expected)
    assert records.git_commit(repo) == git("rev-parse", "HEAD")
    for invalid in (expected.upper(), f"{expected} \n", f"{expected}\n\n", f"{expected}\n{expected}"):
        (packaged / "COMMIT").write_text(invalid)
        assert records.git_commit(packaged) == git("rev-parse", "HEAD")


def _record(run_dir):
    cfg = {"data_dir": str(run_dir), "splits": {}, "method": "frozen_knn"}
    return records.write_run_metadata(run_dir, cfg, "cpu", {})


def test_repeat_run_records_saves_cloud_metadata(tmp_path, monkeypatch, cloud_record):
    path = tmp_path / "cloud.json"
    path.write_text(json.dumps(cloud_record))
    monkeypatch.setenv("ZG_CLOUD_RECORD", str(path))
    assert _record(tmp_path)["cloud"] == cloud_record
    assert json.loads((tmp_path / "metadata.json").read_text())["cloud"] == cloud_record
    monkeypatch.delenv("ZG_CLOUD_RECORD")
    assert "cloud" not in _record(tmp_path)


@pytest.mark.parametrize("contents", [None, "broken JSON", "null", "{}", '{"native_bf16": "yes"}'])
def test_repeat_run_records_refuses_invalid_cloud_metadata(tmp_path, monkeypatch, contents):
    path = tmp_path / "cloud.json"
    if contents is not None:
        path.write_text(contents)
    monkeypatch.setenv("ZG_CLOUD_RECORD", str(path))
    with pytest.raises((ValueError, OSError)):
        _record(tmp_path)
    assert not (tmp_path / "metadata.json").exists()


@pytest.mark.parametrize("field", ["image", "pictures_sha256", "starting_weights"])
def test_repeat_run_records_refuses_invalid_cloud_digests(tmp_path, monkeypatch, cloud_record, field):
    cloud_record[field] = (
        {"repository": "timm/fake", "filename": "model.safetensors", "sha256": "bad"}
        if (field == "starting_weights")
        else "bad"
    )
    path = tmp_path / "cloud.json"
    path.write_text(json.dumps(cloud_record))
    monkeypatch.setenv("ZG_CLOUD_RECORD", str(path))
    with pytest.raises(ValueError):
        _record(tmp_path)
