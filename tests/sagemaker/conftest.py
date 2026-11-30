import subprocess
import sys

import pytest
from PIL import Image

# Packages are built on macOS or Linux, and jobs run on Linux. Run records are still tested on Windows.
collect_ignore = ["test_bootstrap.py", "test_packages.py"] if sys.platform == "win32" else []


@pytest.fixture
def commit_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True, timeout=20).strip()

    git("init", "--quiet", "--initial-branch=main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgsign", "false")
    git("config", "core.hooksPath", str(repo / "no-hooks"))
    return repo, git


@pytest.fixture
def fake_pictures(tmp_path):
    data = tmp_path / "pictures"
    (data / "items").mkdir(parents=True)
    paths = ["items/a.png", "items/b.png", "items/c.png"]
    for index, path in enumerate(paths):
        Image.new("RGB", (16, 16), (index, 0, 0)).save(data / path)
    train, val = tmp_path / "train.txt", tmp_path / "val.txt"
    train.write_text(paths[1] + "\n" + paths[0] + "\n")
    val.write_text(paths[2] + "\n")
    return data, train, val


@pytest.fixture
def cloud_record():
    return {
        "image": "image.example.invalid/training@sha256:" + "a" * 64,
        "instance_type": "ml.g6.2xlarge",
        "gpu_name": "Fake GPU",
        "gpu_memory_bytes": 1024,
        "cuda_version": "13.0",
        "native_bf16": True,
        "starting_weights": {
            "repository": "timm/fake",
            "filename": "model.safetensors",
            "sha256": "b" * 64,
        },
        "code_sha256": "c" * 64,
        "pictures_sha256": "d" * 64,
    }


@pytest.fixture
def job_repo(tmp_path, monkeypatch):
    import yaml

    from zen_glasses import common
    from zen_glasses.train import records, search

    source = common.ROOT
    code = tmp_path / "code"
    sop = code / "datasets/sop"
    sop.mkdir(parents=True)
    split_dir = code / "splits/sop_v1"
    split_dir.mkdir(parents=True)
    for name, products in (("train", range(6)), ("val", range(6, 8))):
        pictures = []
        for product in products:
            for index in range(2):
                picture = f"{product}_{index}.png"
                Image.new("RGB", (32, 32), (20 * product, index * 50, 0)).save(sop / picture)
                pictures.append(picture)
        (split_dir / f"{name}.txt").write_text("\n".join(pictures) + "\n")
    for config in ("rung4_tuned.yaml", "rung5/triplet.yaml", "rung5/supcon.yaml", "rung6/full.yaml"):
        cfg = yaml.safe_load((source / "configs" / config).read_text())
        cfg["image_size"] = 32
        cfg["model"]["embed_dim"] = 8
        cfg["training"].update(epochs=1, batches_per_epoch=1, batch={"p": 2, "k": 2})
        cfg["search"].update(trials=1, subset=1.0, epochs=1, seed=7)
        cfg["search"]["space"] = {"training.batch.p": {"type": "choice", "values": [3]}}
        dest = code / "configs" / config
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(yaml.safe_dump(cfg))
    (code / "COMMIT").write_text("a" * 40 + "\n")
    monkeypatch.setattr(common, "ROOT", code)
    monkeypatch.setattr(records, "ROOT", code)
    monkeypatch.setattr(search, "ROOT", code)
    monkeypatch.setenv("ZEN_DEVICE", "cpu")
    return code


@pytest.fixture
def stand_in_model(monkeypatch):
    import torch
    from torch import nn

    from zen_glasses.models import embedding

    class TinyBackbone(nn.Module):
        num_features = 8

        def __init__(self):
            super().__init__()
            self.blocks = nn.Sequential(nn.Linear(3, 8), nn.Linear(8, 8))
            self.norm = nn.LayerNorm(8)

        def forward(self, images):
            return self.norm(self.blocks(images.mean(dim=(-1, -2))))

    monkeypatch.setattr(embedding, "build_backbone", lambda *_args, **_options: TinyBackbone())
    before = torch.get_num_threads()
    torch.set_num_threads(1)
    yield
    torch.set_num_threads(before)
