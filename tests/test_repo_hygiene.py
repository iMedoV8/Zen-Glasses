"""Nothing personal or heavy is committed (RULES.md §3: "Nothing personal in git").

Datasets, recordings, snapshots, memory databases and model weights must stay out of the
repository. These tests check both what git tracks and that .gitignore keeps such files out.
"""

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_SUFFIXES = {
    # weights and arrays
    ".pt", ".pth", ".ckpt", ".safetensors", ".onnx", ".npz", ".npy",
    # video and audio
    ".mp4", ".mov", ".avi", ".mkv", ".wav", ".mp3", ".m4a", ".flac",
    ".webm", ".ogg", ".opus", ".aac",
    # memory databases
    ".db", ".sqlite", ".sqlite3",
}  # fmt: skip
MAX_TRACKED_BYTES = 5 * 1024 * 1024

MUST_BE_IGNORED = [
    "data/raw/s1/bottle/clip1.mov",
    "data_fake/crops/s1/item.jpg",
    "data_fake/walkthrough.mp4",
    "datasets/stanford_online_products/image.jpg",
    "weights/clip/ViT-B-32.pt",
    "weights/yolov8s-worldv2.pt",
    "runs/main/best.pt",
    "artifacts/dinov2-frozen/manifest.json",
    "artifacts/dinov3-frozen/manifest.json",
    "snapshots/2026-11-23/keys.jpg",
    "memory.db",
    "recording.wav",
    "recording.webm",
    "recording.ogg",
    "recording.opus",
    "recording.aac",
    ".env",
    "certs/brain.pem",
    "certs/brain-key.pem",
    "presentation/media/keys.mp4",
    "presentation/media/keys.webm",
    "presentation/clip.webm",
    "presentation/out/deck.pdf",
]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def _tracked_files() -> list[Path]:
    return [ROOT / line for line in _git("ls-files", "-z").split("\0") if line]


def test_no_weights_recordings_or_databases_are_tracked():
    bad = [p.relative_to(ROOT) for p in _tracked_files() if p.suffix.lower() in FORBIDDEN_SUFFIXES]
    assert not bad, f"These files must not be in git: {bad}"


def test_no_large_files_are_tracked():
    big = [
        p.relative_to(ROOT) for p in _tracked_files() if p.is_file() and p.stat().st_size > MAX_TRACKED_BYTES
    ]
    assert not big, f"Files over {MAX_TRACKED_BYTES} bytes must not be in git: {big}"


def test_repeat_run_records_split_files_use_lf_endings():
    paths = [
        path
        for path in _tracked_files()
        if path.is_relative_to(ROOT / "splits") or (path.parent == ROOT / "results" and path.suffix == ".csv")
    ]
    bad = [path.relative_to(ROOT) for path in paths if b"\r" in path.read_bytes()]
    assert not bad, f"These files must use LF line endings: {bad}"


@pytest.mark.parametrize("path", MUST_BE_IGNORED)
def test_gitignore_keeps_personal_and_heavy_files_out(path):
    result = subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=ROOT)
    assert result.returncode == 0, f"{path} is not ignored by .gitignore"


def test_privacy_nothing_in_git_filled_trial_sheets_are_ignored():
    result = subprocess.run(["git", "check-ignore", "--no-index", "-q", "trials/ask.csv"], cwd=ROOT)
    assert result.returncode == 0
