"""Check the SOP command with tiny product pictures and no network."""

import hashlib
import socket
import urllib.request
from itertools import combinations
from pathlib import Path
from shutil import copytree
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
import yaml
from PIL import Image

from zen_glasses.common import ROOT
from zen_glasses.data.splits import read_split_file

HEADER = "image_id class_id super_class_id path\n"
SPLITS = ("train", "val", "test")


@pytest.fixture(autouse=True)
def block_network(monkeypatch):
    def reject_connection(*args, **kwargs):
        raise AssertionError("SOP tests must run without a network connection.")

    monkeypatch.setattr(socket.socket, "connect", reject_connection)


@pytest.fixture
def fake_sop(tmp_path):
    source = tmp_path / "Stanford_Online_Products"
    folders = ("bicycle_final", "chair_final")
    for folder in folders:
        (source / folder).mkdir(parents=True)

    image = Image.new("RGB", (2, 2), "blue")
    image_id = 0
    for split, products in (("train", range(20, 0, -1)), ("test", range(21, 31))):
        rows = [HEADER]
        for product in products:
            category = product % 2
            for number in range(2):
                image_id += 1
                picture = f"{folders[category]}/{1000 + product}_{number}.JPG"
                image.save(source / picture)
                rows.append(f"{image_id} {product} {category + 1} {picture}\n")
        (source / f"Ebay_{split}.txt").write_text("".join(rows), encoding="utf-8")

    archive = tmp_path / "fake-sop.zip"
    with ZipFile(archive, "w") as zipped:
        for path in sorted(source.rglob("*")):
            zipped.write(path, path.relative_to(tmp_path))
    config = {
        "url": archive.as_uri(),
        "size_bytes": archive.stat().st_size,
        "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(),
        "data_dir": str(tmp_path / "datasets" / "sop"),
        "download_dir": str(tmp_path / "datasets"),
        "splits_dir": str(tmp_path / "splits"),
        "version": "sop_v1",
        "val_share": 0.1,
        "seed": 0,
    }
    return source, archive, config


def _run(tmp_path, config, *args):
    from zen_glasses.data.sop import main

    path = tmp_path / "data_sop.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    main(["--config", str(path), *args])


def _split_dir(config):
    return Path(config["splits_dir"]) / config["version"]


def _official_paths(data_dir, split):
    lines = (data_dir / f"Ebay_{split}.txt").read_text(encoding="utf-8").splitlines()
    return [line.split()[3] for line in lines[1:]]


def _product(path):
    return Path(path).stem.split("_", 1)[0]


@pytest.mark.parametrize("keep_zip", [False, True])
def test_data_sop_download_writes_splits(tmp_path, fake_sop, keep_zip):
    source, _, config = fake_sop
    _run(tmp_path, config, *(["--keep-zip"] if keep_zip else []))

    data_dir = Path(config["data_dir"])
    splits = {}
    for name in SPLITS:
        split_file = _split_dir(config) / f"{name}.txt"
        crops = read_split_file(split_file, data_dir, "sop_product")
        splits[name] = [crop.path.relative_to(data_dir.resolve()).as_posix() for crop in crops]
        assert splits[name] == split_file.read_text(encoding="utf-8").splitlines()

    # Seed 0 selects classes 11 and 19 from the sorted training class IDs.
    val_products = {"1011", "1019"}
    assert {_product(path) for path in splits["val"]} == val_products
    official_train = _official_paths(source, "train")
    assert splits["train"] == [path for path in official_train if _product(path) not in val_products]
    assert splits["val"] == [path for path in official_train if _product(path) in val_products]
    assert splits["test"] == _official_paths(source, "test")
    assert bool(list(Path(config["download_dir"]).glob("*.zip"))) == keep_zip


def test_data_sop_download_prints_sha256_when_missing(tmp_path, fake_sop, capsys):
    _, _, config = fake_sop
    checksum = config["sha256"]
    _run(tmp_path, dict(config, sha256=None), "--trust-first-download")

    assert checksum in capsys.readouterr().out
    assert (_split_dir(config) / "test.txt").is_file()


def test_security_upload_checks_sha256_missing_fails_closed(tmp_path, fake_sop, capsys):
    _, archive, config = fake_sop
    with pytest.raises(SystemExit, match="trust-first-download"):
        _run(tmp_path, dict(config, sha256=None))

    assert config["sha256"] in capsys.readouterr().out
    assert not Path(config["data_dir"]).exists()
    assert not _split_dir(config).exists()


def test_security_upload_checks_zip_bomb(tmp_path, fake_sop):
    _, archive, config = fake_sop
    with ZipFile(archive, "a", compression=ZIP_DEFLATED) as zipped:
        zipped.writestr("Stanford_Online_Products/bomb.bin", b"\0" * (8 * archive.stat().st_size))
    config.update(size_bytes=archive.stat().st_size, sha256=hashlib.sha256(archive.read_bytes()).hexdigest())

    with pytest.raises(SystemExit, match="unpack"):
        _run(tmp_path, config)

    assert not Path(config["data_dir"]).exists()
    assert not list(tmp_path.rglob("bomb.bin"))


def test_data_sop_download_checks_sha256(tmp_path, fake_sop):
    _, _, config = fake_sop
    with pytest.raises(SystemExit, match="sha256"):
        _run(tmp_path, dict(config, sha256="0" * 64))

    assert not _split_dir(config).exists()
    assert not Path(config["data_dir"]).exists()


def test_data_sop_download_checks_size(tmp_path, fake_sop):
    _, _, config = fake_sop
    with pytest.raises(SystemExit, match="size"):
        _run(tmp_path, dict(config, size_bytes=config["size_bytes"] + 1))

    assert not Path(config["data_dir"]).exists()
    assert not _split_dir(config).exists()
    assert list(Path(config["download_dir"]).iterdir()) == []


@pytest.mark.parametrize("member", ["../evil.txt", "{tmp}/evil.txt", "Stanford_Online_Products/C:/evil.txt"])
def test_security_upload_checks_hostile_zip(tmp_path, fake_sop, member):
    _, archive, config = fake_sop
    with ZipFile(archive, "a") as zipped:
        zipped.writestr(member.format(tmp=tmp_path), "outside the dataset")
    config.update(size_bytes=archive.stat().st_size, sha256=hashlib.sha256(archive.read_bytes()).hexdigest())

    with pytest.raises(SystemExit, match="evil.txt"):
        _run(tmp_path, config)

    assert not list(tmp_path.rglob("evil.txt"))
    assert not Path(config["data_dir"]).exists()
    assert not _split_dir(config).exists()


def test_data_no_leaks_sop_v1_is_frozen(tmp_path, fake_sop):
    _, _, config = fake_sop
    _run(tmp_path, config)
    files = [_split_dir(config) / f"{name}.txt" for name in SPLITS]
    original = [file.read_bytes() for file in files]

    _run(tmp_path, config)
    assert [file.read_bytes() for file in files] == original

    with pytest.raises(SystemExit, match="sop_v2"):
        _run(tmp_path, dict(config, seed=1))
    assert [file.read_bytes() for file in files] == original


def test_data_sop_download_reuses_existing_data(tmp_path, fake_sop, monkeypatch):
    source, _, config = fake_sop
    copytree(source, config["data_dir"])

    def reject_url(*args, **kwargs):
        pytest.fail("SOP is already unpacked")

    monkeypatch.setattr(urllib.request, "urlopen", reject_url)
    _run(tmp_path, config)

    assert all((_split_dir(config) / f"{name}.txt").is_file() for name in SPLITS)


@pytest.mark.parametrize("old,new", [("1020_0", "2020_0"), ("1 20 1", "1 31 1")])
def test_data_sop_labels_match_products(tmp_path, fake_sop, old, new):
    source, _, config = fake_sop
    copytree(source, config["data_dir"])
    data_dir = Path(config["data_dir"])
    picture = data_dir / "bicycle_final" / "1020_0.JPG"
    picture.with_name("2020_0.JPG").write_bytes(picture.read_bytes())
    train_list = data_dir / "Ebay_train.txt"
    train_list.write_text(train_list.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    with pytest.raises(SystemExit, match="class.*prefix|prefix.*class"):
        _run(tmp_path, config)
    assert not _split_dir(config).exists()


def test_data_no_leaks_sop():
    split_dir = ROOT / "splits" / "sop_v1"
    if not split_dir.exists():
        pytest.skip("split files not committed yet")
    splits = {name: (split_dir / f"{name}.txt").read_text(encoding="utf-8").splitlines() for name in SPLITS}
    products = {name: {_product(path) for path in paths if path.strip()} for name, paths in splits.items()}
    assert all(products.values()), "Each split must have products"
    for left, right in combinations(SPLITS, 2):
        assert products[left].isdisjoint(products[right]), f"{left} and {right} share products"

    data_dir = ROOT / "datasets" / "sop"
    if all((data_dir / f"Ebay_{name}.txt").is_file() for name in ("train", "test")):
        official_train = _official_paths(data_dir, "train")
        val_paths = set(splits["val"])
        assert splits["train"] == [path for path in official_train if path not in val_paths]
        assert splits["val"] == [path for path in official_train if path in val_paths]
        assert splits["test"] == _official_paths(data_dir, "test")
