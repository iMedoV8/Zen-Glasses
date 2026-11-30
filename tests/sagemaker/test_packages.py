import hashlib
import json
import shutil
import subprocess
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
BOOTSTRAP = "src/zen_glasses/sagemaker/bootstrap.py"


def _verify_manifest(out, package):
    raw = (out / "manifest.json").read_bytes()
    assert package.sha256 == hashlib.sha256(raw).hexdigest()
    manifest = json.loads(raw)
    for entry in manifest["archives"] + manifest.get("extra", []):
        payload = (out / entry["path"]).read_bytes()
        assert entry["sha256"] == hashlib.sha256(payload).hexdigest()
        assert entry["size"] == len(payload)
    archived = {}
    for entry in manifest["archives"]:
        with tarfile.open(out / entry["path"], "r:") as archive:
            names = archive.getnames()
            assert names == sorted(names)
            for member in archive:
                assert member.isfile()
                assert (member.mtime, member.uid, member.gid, member.mode) == (0, 0, 0, 0o644)
                assert (member.uname, member.gname) == ("", "")
                archived[member.name] = archive.extractfile(member).read()
    assert manifest["files"] == [
        {"path": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        for name, data in sorted(archived.items())
    ]
    return manifest, archived


def test_privacy_nothing_in_git_code_package_is_from_one_commit(commit_repo, tmp_path):
    from zen_glasses.sagemaker.packages import build_code_package

    repo, git = commit_repo
    original = {
        BOOTSTRAP: b"# committed bootstrap\n",
        "configs/example.yaml": b"committed: true\n",
        "splits/sop_v1/train.txt": b"one.png\n",
        "splits/sop_v1/val.txt": b"two.png\n",
        "outside-key": b"synthetic excluded file\n",
    }
    for name, data in original.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    git("add", ".")
    git("commit", "-m", "Fixture commit")
    commit = git("rev-parse", "HEAD")
    (repo / BOOTSTRAP).write_text("# working tree\n")
    (repo / "configs/local.yaml").write_text("local: true\n")

    requirements = "sample==1 --hash=sha256:" + "f" * 64 + "\n"
    first, second = tmp_path / "first", tmp_path / "second"
    package = build_code_package(repo, commit, first, requirements)
    build_code_package(repo, commit, second, requirements)
    manifest, archived = _verify_manifest(first, package)
    del original["outside-key"]
    assert archived == {
        **original,
        "COMMIT": (commit + "\n").encode(),
        "requirements.txt": requirements.encode(),
    }
    assert (first / "bootstrap.py").read_bytes() == original[BOOTSTRAP]
    assert manifest["kind"] == "code"
    assert manifest["commit"] == commit
    assert {path.name for path in first.iterdir()} == {"manifest.json", "code.tar", "bootstrap.py"}
    for path in first.iterdir():
        assert path.read_bytes() == (second / path.name).read_bytes()
    for invalid in ("HEAD", commit[:9], "f" * 40):
        with pytest.raises(ValueError, match="commit"):
            build_code_package(repo, invalid, tmp_path / "missing", requirements)
    with pytest.raises(FileExistsError):
        build_code_package(repo, commit, first, requirements)


def test_train_tune_on_validation_picture_package_is_repeatable(fake_pictures, tmp_path):
    from zen_glasses.sagemaker.packages import build_picture_package

    data, train, val = fake_pictures
    (data / "outside.png").write_bytes(b"unused")
    # Give one allowed picture enough bytes to exceed the archive limit.
    large = data / "items/b.png"
    large.write_bytes(large.read_bytes() + b"x" * 25000)
    out, second = tmp_path / "package", tmp_path / "second"
    first = build_picture_package(data, train, val, out, max_archive_bytes=10240)
    again = build_picture_package(data, train, val, second, max_archive_bytes=10240)
    manifest, archived = _verify_manifest(out, first)
    assert manifest["kind"] == "pictures"
    assert "commit" not in manifest
    assert first.sha256 == again.sha256
    assert list(archived) == ["items/a.png", "items/b.png", "items/c.png"]
    assert [a["path"] for a in manifest["archives"]] == [f"pictures-{i:03}.tar" for i in range(3)]
    assert [a["size"] > 10240 for a in manifest["archives"]] == [False, True, False]
    for name, content in archived.items():
        assert content == (data / name).read_bytes()


@pytest.mark.parametrize(
    "entry",
    [
        "/outside",
        "../outside",
        "items/../outside",
        "items\\a.png",
        "items/c.png",
        "items/a.png\n./items/a.png",
        "missing",
        "items",
        "file-link",
        "hard-link",
        "folder-link/a.png",
    ],
)
def test_train_tune_on_validation_rejects_unsafe_pictures(fake_pictures, tmp_path, entry):
    from zen_glasses.sagemaker.packages import build_picture_package

    data, train, val = fake_pictures
    (data / "file-link").symlink_to(data / "items/a.png")
    (data / "hard-link").hardlink_to(data / "items/a.png")
    (data / "folder-link").symlink_to(data / "items", target_is_directory=True)
    train.write_text(f"{entry}\n")
    before = set(tmp_path.iterdir())
    with pytest.raises(ValueError):
        build_picture_package(data, train, val, tmp_path / "package")
    assert set(tmp_path.iterdir()) == before


@pytest.mark.parametrize(
    "bad", ["sample==1", "torch==1", "torchvision==1", "sample @ https://example.invalid/a"]
)
def test_repeat_run_records_refuses_unlocked_requirements(monkeypatch, bad):
    from zen_glasses.sagemaker.packages import export_requirements

    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=20).strip()
    run = subprocess.run

    def fake_export(args, **kwargs):
        if args[1] == "export":
            return subprocess.CompletedProcess(args, 0, bad + "\n")
        return run(args, **kwargs)

    monkeypatch.setattr(subprocess, "run", fake_export)
    with pytest.raises(ValueError, match="requirement"):
        export_requirements(ROOT, commit)


def test_repeat_run_records_exports_hashes_offline(commit_repo):
    from zen_glasses.sagemaker.packages import export_requirements

    assert shutil.which("uv"), "uv is required for the repository checks"
    repo, git = commit_repo
    home_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=20
    ).strip()
    for name in ("pyproject.toml", "uv.lock"):
        (repo / name).write_bytes(
            subprocess.check_output(["git", "show", f"{home_commit}:{name}"], cwd=ROOT, timeout=20)
        )
    git("add", "pyproject.toml", "uv.lock")
    git("commit", "-m", "Locked project")
    (repo / "pyproject.toml").write_text("invalid working tree")
    (repo / "uv.lock").unlink()
    requirements = export_requirements(repo, git("rev-parse", "HEAD"))
    assert "timm==1.0.31" in requirements
    assert "--hash=sha256:" in requirements
    assert not any(line.lstrip().startswith("#") for line in requirements.splitlines())
    assert not any(
        line.startswith(("torch==", "torchvision==", "ultralytics==")) for line in requirements.splitlines()
    )
    assert " @ " not in requirements


def test_repeat_run_records_rejects_a_tag_object_as_the_commit(commit_repo, tmp_path):
    from zen_glasses.sagemaker.packages import build_code_package

    repo, git = commit_repo
    for name in (BOOTSTRAP, "configs/example.yaml", "splits/sop_v1/train.txt", "splits/sop_v1/val.txt"):
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture\n")
    git("add", ".")
    git("commit", "-m", "Fixture commit")
    git("tag", "-a", "tag", "-m", "Annotated tag")
    with pytest.raises(ValueError, match="commit"):
        build_code_package(repo, git("rev-parse", "tag"), tmp_path / "package", "example==1")


def test_train_tune_on_validation_package_refuses_a_test_list(fake_pictures):
    from zen_glasses.sagemaker.packages import build_picture_package

    data, train, val = fake_pictures
    protected = train.with_name("test.txt")
    train.rename(protected)
    with pytest.raises(ValueError, match="test"):
        build_picture_package(data, protected, val, train.parent / "package")
