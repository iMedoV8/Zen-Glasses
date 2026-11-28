"""Download Stanford Online Products and write its fixed product splits."""

import argparse
import hashlib
import random
import re
import stat
import urllib.request
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZipFile

import yaml

from zen_glasses.common import ROOT

ARCHIVE_DIR = "Stanford_Online_Products"
CHUNK_SIZE = 1 << 20
MAX_MEMBERS = 300_000  # SOP has about 120,000 pictures plus a few folders
EBAY_HEADER = "image_id class_id super_class_id path".split()
CONFIG_KEYS = (
    "url",
    "size_bytes",
    "sha256",
    "data_dir",
    "download_dir",
    "splits_dir",
    "version",
    "val_share",
    "seed",
)


def sha256_of(path: Path) -> str:
    """Hash a file in 1 MB chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _check_size(actual: int, expected: int) -> None:
    if actual != expected:
        raise ValueError(f"SOP download size: expected {expected} bytes, got {actual}")


def download(url: str, target: Path, size_bytes: int) -> None:
    """Download to a .part file and publish it only when the size matches."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.unlink(missing_ok=True)  # a run that was killed may have left half a file
    file = partial.open("xb")
    try:
        received = progress = 0
        with file, urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 - Configured FTP or file URL.
            for chunk in iter(lambda: response.read(CHUNK_SIZE), b""):
                received += len(chunk)
                if received > size_bytes:
                    raise ValueError(f"SOP download size exceeds the expected {size_bytes} bytes")
                file.write(chunk)
                for percent in range(progress + 5, received * 100 // size_bytes + 1, 5):
                    print(f"SOP download: {percent}%", flush=True)
                    progress = percent
        _check_size(received, size_bytes)
        partial.replace(target)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise


def _relative_path(name: str) -> PurePosixPath:
    path = PurePosixPath(name)
    # Reject Windows drive names and path aliases as well as POSIX escapes.
    if (
        path.is_absolute()
        or any(char in name for char in "\\:\x00")
        or any(part.endswith((".", " ")) for part in path.parts)
    ):
        raise ValueError(f"Expected a relative path inside the dataset, got {name!r}")
    return path


def safe_extract(zip_path: Path, data_dir: Path, max_bytes: int) -> None:
    """Unpack into a temporary directory and strip the SOP wrapper folder.

    A hostile zip can claim small sizes and unpack to far more (a "zip bomb"), so the
    number of entries and the bytes actually written are both capped.
    """
    data_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=data_dir.parent) as temp, ZipFile(zip_path) as zipped:
        unpacked = Path(temp) / "sop"
        unpacked.mkdir()
        members = zipped.infolist()
        if len(members) > MAX_MEMBERS or sum(member.file_size for member in members) > max_bytes:
            raise ValueError(f"SOP ZIP would unpack to more than {max_bytes} bytes or {MAX_MEMBERS} files")
        written = 0
        for member in members:
            parts = _relative_path(member.orig_filename).parts
            if stat.S_ISLNK(member.external_attr >> 16):
                raise ValueError(f"SOP ZIP cannot contain a symbolic link: {member.filename}")
            if parts[:1] == (ARCHIVE_DIR,):
                parts = parts[1:]
            destination = unpacked.joinpath(*parts)
            if member.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with zipped.open(member) as source, destination.open("xb") as output:
                    for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
                        written += len(chunk)
                        if written > max_bytes:
                            raise ValueError(f"SOP ZIP would unpack to more than {max_bytes} bytes")
                        output.write(chunk)
        for name in ("Ebay_train.txt", "Ebay_test.txt"):
            if not (unpacked / name).is_file():
                raise ValueError(f"SOP ZIP is missing {name}")
        unpacked.rename(data_dir)


def read_ebay_list(path: Path) -> list[tuple[str, int]]:
    """Read picture paths and class IDs in official list order."""
    rows = []
    with path.open(encoding="utf-8") as file:
        if file.readline().split() != EBAY_HEADER:
            raise ValueError(f"{path}: expected the eBay list header: {' '.join(EBAY_HEADER)}")
        for number, line in enumerate(file, start=2):
            if not line.strip():
                continue
            try:
                _, class_id, _, picture = line.split()
                _relative_path(picture)
                rows.append((picture, int(class_id)))
            except ValueError as error:
                raise ValueError(f"{path}:{number}: invalid eBay list row: {error}") from error
    return rows


def _check_products(train_rows: list[tuple[str, int]], test_rows: list[tuple[str, int]]) -> None:
    """Check that the reader's filename labels agree with the official classes."""
    prefixes = {}
    classes = {}
    for rows in (train_rows, test_rows):
        for picture, class_id in rows:
            prefix = Path(picture).stem.split("_", 1)[0]
            if prefixes.setdefault(class_id, prefix) != prefix:
                raise ValueError(f"SOP class {class_id} has more than one filename prefix: {picture}")
            other_class = classes.setdefault(prefix, class_id)
            if other_class != class_id:
                raise ValueError(
                    f"SOP filename prefix {prefix!r} is shared by class {other_class} and {class_id}"
                )
    overlap = {class_id for _, class_id in train_rows} & {class_id for _, class_id in test_rows}
    if overlap:
        raise ValueError(f"SOP class {min(overlap)} appears in both official train and test lists")


def split_validation(
    train_rows: list[tuple[str, int]], share: float = 0.1, seed: int = 0
) -> tuple[list[str], list[str]]:
    """Pick whole validation products and keep the original picture order."""
    products = sorted({class_id for _, class_id in train_rows})
    random.Random(seed).shuffle(products)  # noqa: S311 - Reproducible dataset split.
    validation = set(products[: int(len(products) * share)])
    train = [picture for picture, class_id in train_rows if class_id not in validation]
    val = [picture for picture, class_id in train_rows if class_id in validation]
    return train, val


def write_splits(out_dir: Path, splits: dict[str, list[str]]) -> None:
    """Publish a new version or check that a frozen version is byte-identical."""
    files = {
        f"{name}.txt": "".join(f"{picture}\n" for picture in rows).encode() for name, rows in splits.items()
    }
    if not out_dir.exists():
        out_dir.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=out_dir.parent) as temp:
            staged = Path(temp)
            for name, content in files.items():
                (staged / name).write_bytes(content)
            try:
                staged.rename(out_dir)
                return
            except OSError:
                if not out_dir.exists():
                    raise
    for name, content in files.items():
        path = out_dir / name
        if not path.is_file() or path.read_bytes() != content:
            _, _, number = out_dir.name.rpartition("_v")
            next_version = int(number) + 1 if number.isdecimal() else 2
            raise ValueError(
                f"{out_dir} is frozen and {name} differs. Use a new version such as sop_v{next_version}"
            )


def _read_config(path: Path) -> dict:
    """Read and check the SOP data settings."""
    config = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("SOP config: expected a mapping of settings")
    for key in CONFIG_KEYS:
        if key not in config:
            raise ValueError(f"SOP config: missing {key}")
    for key in config:
        if key not in CONFIG_KEYS:
            raise ValueError(f"SOP config: unknown key {key}")
    for key in ("url", "version", "data_dir", "download_dir", "splits_dir"):
        if not isinstance(config[key], str) or not config[key].strip():
            raise ValueError(f"{key}: expected non-empty text")
    if not re.fullmatch(r"sop_v[1-9][0-9]*", config["version"]):
        raise ValueError("version: expected a name like sop_v1 or sop_v2")
    if type(config["size_bytes"]) is not int or config["size_bytes"] <= 0:
        raise ValueError("size_bytes: expected a positive integer")
    checksum = config["sha256"]
    if checksum is not None and (
        not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", checksum)
    ):
        raise ValueError("sha256: expected 64 hexadecimal characters or null")
    if type(config["val_share"]) not in (int, float) or not 0 < config["val_share"] < 1:
        raise ValueError("val_share: expected a number between 0 and 1")
    if type(config["seed"]) is not int:
        raise ValueError("seed: expected an integer")
    return config


def main(argv: list[str] | None = None) -> None:
    """Get SOP from the configured source and save its train, val and test lists."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--keep-zip", action="store_true", help="Keep the ZIP after writing splits.")
    parser.add_argument(
        "--trust-first-download",
        action="store_true",
        help="Unpack although the config has no sha256 yet (first download only).",
    )
    args = parser.parse_args(argv)
    try:
        config = _read_config(args.config)
        data_dir = ROOT / config["data_dir"]
        archive = ROOT / config["download_dir"] / f"{ARCHIVE_DIR}.zip"
        out_dir = ROOT / config["splits_dir"] / config["version"]
        if not (data_dir / "Ebay_train.txt").is_file():
            if not archive.exists():
                download(config["url"], archive, config["size_bytes"])
            _check_size(archive.stat().st_size, config["size_bytes"])
            checksum = sha256_of(archive)
            expected = config["sha256"]
            if expected is None:
                print(f"SOP sha256: {checksum}\nWrite this sha256 into {args.config}.")
                if not args.trust_first_download:
                    raise ValueError(
                        "no sha256 in the config yet, so nothing was unpacked. Write the sha256 above into "
                        "the config, or rerun with --trust-first-download for the very first download"
                    )
            elif checksum != expected.lower():
                raise ValueError(f"SOP sha256 mismatch: {archive} is the wrong download or was tampered with")
            safe_extract(archive, data_dir, max_bytes=2 * config["size_bytes"])

        train_rows = read_ebay_list(data_dir / "Ebay_train.txt")
        test_rows = read_ebay_list(data_dir / "Ebay_test.txt")
        _check_products(train_rows, test_rows)
        train, val = split_validation(train_rows, config["val_share"], config["seed"])
        if not train or not val or not test_rows:
            raise ValueError("SOP needs non-empty train, val and test splits. Check the lists and val_share.")
        write_splits(out_dir, {"train": train, "val": val, "test": [picture for picture, _ in test_rows]})
        if not args.keep_zip:
            archive.unlink(missing_ok=True)
    except (OSError, ValueError, BadZipFile, yaml.YAMLError) as error:
        raise SystemExit(f"SOP: {error}") from error
    print(f"SOP splits are ready in {out_dir}")


if __name__ == "__main__":
    main()
