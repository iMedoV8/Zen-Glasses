from pathlib import Path

import pytest
from PIL import Image


def picture(root, relative, *, colour=(255, 0, 0), size=(8, 8)):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, colour).save(path)
    return path


def test_camera_cutoff_reads_labelled_folder(tmp_path):
    from zen_glasses.evaluate.camera_cutoff import folder_hash, read_labelled_folder

    last = picture(tmp_path, "teach/first/002.jpeg")
    first = picture(tmp_path, "teach/first/001.JPG")
    query = picture(tmp_path, "calibrate/untaught/001.png")
    (last.parent / "notes.txt").write_text("ignore")
    entries = read_labelled_folder(tmp_path, ["teach", "calibrate"])

    assert entries == [("calibrate", "untaught", query), ("teach", "first", first), ("teach", "first", last)]
    original = folder_hash(tmp_path, entries)
    assert len(original) == 64
    assert folder_hash(tmp_path, entries[::-1]) == original
    picture(tmp_path, "teach/first/002.jpeg", colour=(0, 255, 0))
    assert folder_hash(tmp_path, entries) != original


@pytest.mark.parametrize("unexpected", ["calibrate/unknown", "teach/untaught"])
def test_camera_cutoff_rejects_unknown_label(tmp_path, unexpected):
    from zen_glasses.evaluate.camera_cutoff import read_labelled_folder

    picture(tmp_path, "teach/first/001.jpg")
    picture(tmp_path, f"{unexpected}/001.jpg")
    (tmp_path / "calibrate").mkdir(exist_ok=True)
    with pytest.raises(ValueError, match=unexpected):
        read_labelled_folder(tmp_path, ["teach", "calibrate"])


@pytest.mark.parametrize("entry", ["symlink", "directory"])
def test_camera_cutoff_refuses_non_picture_paths(tmp_path, entry):
    from zen_glasses.evaluate.camera_cutoff import read_labelled_folder

    original = picture(tmp_path, "teach/first/001.png")
    bad = original.with_name("002.png")
    if entry == "symlink":
        bad.symlink_to(original)
    else:
        bad.mkdir()
    with pytest.raises(ValueError, match="teach/first/002"):
        read_labelled_folder(tmp_path, ["teach"])


@pytest.mark.parametrize("problem", ["content", "format", "bytes", "dimensions"])
def test_camera_cutoff_bad_picture(tmp_path, problem):
    from zen_glasses.evaluate.camera_cutoff import read_labelled_folder, read_picture

    path = picture(tmp_path, "teach/first/001.png", size=(1025, 8) if problem == "dimensions" else (8, 8))
    if problem == "bytes":
        path.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    if problem == "content":
        path.write_bytes(b"x")
    if problem == "format":
        Image.new("RGB", (8, 8)).save(path, format="GIF")
    assert read_labelled_folder(tmp_path, ["teach"]) == [("teach", "first", path)]
    with pytest.raises(ValueError, match="teach/first/001.png"):
        read_picture(tmp_path, path)


def test_camera_cutoff_converts_pictures_to_rgb(tmp_path):
    from zen_glasses.evaluate.camera_cutoff import read_picture

    path = Path(tmp_path) / "grey.png"
    Image.new("L", (8, 4), 17).save(path)
    rgb = read_picture(tmp_path, path)
    assert rgb.shape == (4, 8, 3)
    assert rgb[0, 0].tolist() == [17, 17, 17]


class ColourEmbedder:
    name = "colours"
    dim = 3

    def embed(self, crops):
        import numpy as np

        return np.asarray([crop[0, 0] for crop in crops], dtype=np.float32)


def test_camera_cutoff_scores_gallery_ties(tmp_path):
    from zen_glasses.evaluate.camera_cutoff import score
    from zen_glasses.perception.matcher import ObjectMatcher

    picture(tmp_path, "teach/first/001.png")
    picture(tmp_path, "teach/second/001.png", colour=(0, 255, 0))
    picture(tmp_path, "calibrate/first/001.png")
    picture(tmp_path, "calibrate/second/001.png", colour=(255, 255, 0))
    picture(tmp_path, "calibrate/untaught/001.png", colour=(255, 0, 255))
    matcher = ObjectMatcher(ColourEmbedder(), 0.8, "us", "cpu")

    samples = score({"model": matcher}, tmp_path, ["teach"], "calibrate")["model"]
    assert [guess for _, guess, _ in samples] == ["first", None, "first"]
    assert [label for _, _, label in samples] == ["first", "second", "untaught"]
    assert [similarity for similarity, _, _ in samples] == pytest.approx([1, 2**-0.5, 2**-0.5])


def test_train_threshold_camera_matches_pick_threshold():
    from zen_glasses.evaluate.camera_cutoff import choose, cutoff_shares
    from zen_glasses.evaluate.threshold import pick_threshold

    samples = [(0.9, "a", "a"), (0.72, "b", "b"), (0.6, "a", "untaught"), (0.5, "a", "a")]
    expected = pick_threshold([0.9, 0.72, 0.6, 0.5], [True, True, False, True])
    assert choose(samples, min_taught=3, min_untaught=1) == expected
    assert cutoff_shares(samples, expected[0]) == (1.0, 2 / 3)


@pytest.mark.parametrize(
    ("minimums", "message"), [((2, 1), "taught pictures"), ((1, 2), "untaught pictures")]
)
def test_train_threshold_too_few_pictures(minimums, message):
    from zen_glasses.evaluate.camera_cutoff import choose

    with pytest.raises(ValueError, match=message):
        choose([(0.8, "a", "a"), (0.2, "a", "untaught")], *minimums)


def test_train_threshold_no_cutoff():
    from zen_glasses.evaluate.camera_cutoff import choose

    with pytest.raises(ValueError, match="0.95"):
        choose([(0.8, "a", "a"), (0.9, "a", "untaught")], 1, 1)


def test_camera_cutoff_never_reads_find(tmp_path, monkeypatch):
    from zen_glasses.evaluate.camera_cutoff import calibration_samples
    from zen_glasses.perception.matcher import ObjectMatcher

    picture(tmp_path, "teach/first/001.png")
    picture(tmp_path, "calibrate/first/001.png")
    find = tmp_path / "find"
    find.mkdir()
    list_folder, open_file = Path.iterdir, Path.open

    def guard_list(path):
        assert path != tmp_path and not path.is_relative_to(find), "Listed the find folder"
        return list_folder(path)

    def guard_open(path, *args, **kwargs):
        assert not path.is_relative_to(find), "Opened a find picture"
        return open_file(path, *args, **kwargs)

    monkeypatch.setattr(Path, "iterdir", guard_list)
    monkeypatch.setattr(Path, "open", guard_open)
    matcher = ObjectMatcher(ColourEmbedder(), 0.8, "us", "cpu")
    config = {"cutoff_places": ["teach", "calibrate"], "places": {"find": "find"}}
    entries, samples = calibration_samples({"model": matcher}, tmp_path, config)

    assert {place for place, _, _ in entries} == {"teach", "calibrate"}
    assert samples == {"model": [(1.0, "first", "first")]}
    with pytest.raises(ValueError, match="find"):
        calibration_samples({"model": matcher}, tmp_path, {**config, "cutoff_places": ["teach", "find"]})


@pytest.fixture
def cutoff_run(tmp_path, monkeypatch):
    import numpy as np

    from zen_glasses.export.package import write_package
    from zen_glasses.models.backbones import build_backbone
    from zen_glasses.models.embedder import TorchEmbedder

    def embed_colours(self, crops):
        vectors = np.zeros((len(crops), self.dim), dtype=np.float32)
        vectors[:, :3] = [crop[0, 0] for crop in crops]
        return vectors

    monkeypatch.setenv("ZEN_DEVICE", "cpu")
    monkeypatch.setattr(TorchEmbedder, "embed", embed_colours)
    model = build_backbone("stand_in", pretrained=False, image_size=32)
    folder = tmp_path / "package"
    write_package(
        folder,
        name="fake",
        kind="stand_in",
        trained_by="pretrained",
        model_state=model.state_dict(),
        dim=model.num_features,
        threshold=0.75,
        threshold_rule="max_f1_precision_0.95",
        source_run="fake-run",
        image_size=32,
    )
    config = tmp_path / "check.yaml"
    config.write_text("cutoff_places: [teach, calibrate]\nmin_taught_pictures: 1\nmin_untaught_pictures: 1\n")
    pictures = tmp_path / "pictures"
    picture(pictures, "teach/first/001.png")
    picture(pictures, "calibrate/first/001.png")
    picture(pictures, "calibrate/untaught/001.png", colour=(0, 0, 255))
    results = tmp_path / "results"
    args = [
        "--config",
        str(config),
        "--package",
        str(folder),
        "--pictures",
        str(pictures),
        "--results",
        str(results),
    ]
    return args, folder, pictures, results


def test_train_threshold_camera_report_only(cutoff_run):
    import json
    from datetime import date

    from zen_glasses.evaluate.camera_cutoff import main

    args, folder, _, results = cutoff_run
    manifest_path = folder / "manifest.json"
    original = manifest_path.read_bytes()
    main(args)
    (report,) = results.iterdir()
    assert report.name == f"camera_cutoff_fake_{date.today():%Y%m%d}.json"
    report = json.loads(report.read_text())
    assert report["cutoff"] == report["precision"] == report["coverage"] == 1
    assert report["package_threshold"] == 0.75
    assert report["trained_by"] == "pretrained"
    assert report["counts"] == {"first": 1, "untaught": 1}
    assert report["weights_sha256"] == json.loads(original)["weights_sha256"]
    assert len(report["folder_hash"]) == 64 and report["commit"]
    assert next(row for row in report["table"] if row["chosen"])["threshold"] == 1
    assert manifest_path.read_bytes() == original


def test_train_threshold_write_keeps_package_threshold(cutoff_run):
    import json

    from zen_glasses.evaluate.camera_cutoff import main
    from zen_glasses.perception.matcher import ObjectMatcher

    args, folder, _, results = cutoff_run
    manifest_path = folder / "manifest.json"
    original = json.loads(manifest_path.read_text())
    main([*args, "--write"])
    saved = json.loads(manifest_path.read_text())

    assert saved.pop("threshold") == ObjectMatcher.load(folder, "untrained", "cpu").threshold == 1.0
    assert saved.pop("package_threshold") == original.pop("threshold")
    assert saved.pop("threshold_rule") == "camera_max_f1_precision_0.95"
    original.pop("threshold_rule")
    source = saved.pop("threshold_source")
    (report_path,) = results.iterdir()
    report = json.loads(report_path.read_text())
    assert source["results_file"] == report_path.name
    assert source["counts"] == report["counts"]
    assert source["folder_hash"] == report["folder_hash"]
    assert source["commit"] == report["commit"]
    assert saved == original


def test_train_threshold_second_write_keeps_original(cutoff_run):
    import json

    from zen_glasses.evaluate.camera_cutoff import main

    args, folder, pictures, _ = cutoff_run
    main([*args, "--write"])
    picture(pictures, "calibrate/first/001.png", colour=(255, 70, 0))
    main([*args, "--write"])
    saved = json.loads((folder / "manifest.json").read_text())
    assert saved["threshold"] < 1
    assert saved["package_threshold"] == 0.75


def test_train_threshold_reset(cutoff_run):
    import json

    from zen_glasses.evaluate.camera_cutoff import main

    args, folder, _, results = cutoff_run
    with pytest.raises(SystemExit, match="package_threshold"):
        main([*args, "--reset"])
    assert not results.exists()
    main([*args, "--write"])
    main([*args, "--reset"])
    saved = json.loads((folder / "manifest.json").read_text())
    assert saved["threshold"] == saved["package_threshold"] == 0.75
    assert saved["threshold_rule"] == "max_f1_precision_0.95"
    assert "threshold_source" not in saved


def test_train_threshold_reset_without_pictures(tmp_path, monkeypatch, capsys):
    import json

    from zen_glasses.evaluate import camera_cutoff

    def reject_calibration(*args, **kwargs):
        pytest.fail("Reset should only read the manifest.")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(camera_cutoff, "load_matcher", reject_calibration)
    monkeypatch.setattr(camera_cutoff, "pick_device", reject_calibration)
    manifest = tmp_path / "manifest.json"
    original = {
        "threshold": 0.6,
        "package_threshold": 0.75,
        "threshold_rule": "camera_max_f1_precision_0.95",
        "threshold_source": {"folder_hash": "test"},
        "weights_sha256": "unchanged",
    }
    manifest.write_text(json.dumps(original))

    camera_cutoff.main(["--config", "missing.yaml", "--package", str(tmp_path), "--reset"])

    assert json.loads(manifest.read_text()) == {
        "threshold": 0.75,
        "package_threshold": 0.75,
        "threshold_rule": "max_f1_precision_0.95",
        "weights_sha256": "unchanged",
    }
    assert list(tmp_path.iterdir()) == [manifest]
    assert capsys.readouterr().out.splitlines() == ["Restored the package cutoff to 0.7500."]


def test_camera_cutoff_checks_query_labels_against_teach_when_listing_queries_only(tmp_path):
    from zen_glasses.evaluate.camera_cutoff import read_labelled_folder

    picture(tmp_path, "teach/first/001.png")
    query = picture(tmp_path, "calibrate/first/001.png")
    untaught = picture(tmp_path, "calibrate/untaught/001.png")
    assert read_labelled_folder(tmp_path, ["calibrate"]) == [
        ("calibrate", "first", query),
        ("calibrate", "untaught", untaught),
    ]
