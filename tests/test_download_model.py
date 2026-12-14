"""Tests for scripts/download_model.py (checksum-verified Hugging Face download)."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import urllib.error
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "download_model.py"


def _load_script():
    assert SCRIPT.is_file(), "scripts/download_model.py has not been implemented yet"
    spec = importlib.util.spec_from_file_location("download_model_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def _make_package(weights_bytes: bytes = b"fake-safetensors-payload") -> tuple[dict[str, bytes], str]:
    sha = hashlib.sha256(weights_bytes).hexdigest()
    manifest = {
        "name": "zen-ft",
        "kind": "embedding_model",
        "trained_by": "us",
        "dim": 128,
        "image_size": 224,
        "threshold": 0.673,
        "threshold_rule": "max_f1_precision_0.95",
        "weights": "model.safetensors",
        "weights_sha256": sha,
    }
    files = {
        "manifest.json": json.dumps(manifest).encode("utf-8"),
        "model.safetensors": weights_bytes,
        "threshold_table.csv": b"threshold,precision,coverage,f1,chosen\n0.673,0.97,0.99,0.98,True\n",
    }
    return files, sha


def test_download_model_fetches_and_verifies_package(monkeypatch, tmp_path, capsys):
    module = _load_script()
    files, sha = _make_package()
    seen_requests = []

    def fake_open(request, timeout=None):
        seen_requests.append(request)
        name = request.full_url.rsplit("/", 1)[-1]
        return _FakeResponse(files[name])

    monkeypatch.setattr(module, "EXPECTED_WEIGHTS_SHA256", sha)
    monkeypatch.setattr(module, "_open_url", fake_open)
    monkeypatch.setenv("HF_TOKEN", "hf_test_token")

    out_dir = tmp_path / "artifacts" / "zen-ft"
    assert module.main(["--out", str(out_dir)]) == 0

    assert (out_dir / "model.safetensors").read_bytes() == files["model.safetensors"]
    assert (out_dir / "manifest.json").read_bytes() == files["manifest.json"]
    assert (out_dir / "threshold_table.csv").read_bytes() == files["threshold_table.csv"]
    assert len(seen_requests) == 3
    assert all(
        req.full_url.startswith("https://huggingface.co/iMedoV8/Zen/resolve/main/") for req in seen_requests
    )
    assert all(req.get_header("Authorization") == "Bearer hf_test_token" for req in seen_requests)
    assert "verified" in capsys.readouterr().out.lower()


def test_download_model_skips_when_already_verified(monkeypatch, tmp_path, capsys):
    module = _load_script()
    files, sha = _make_package()
    out_dir = tmp_path / "zen-ft"
    out_dir.mkdir()
    for name, data in files.items():
        (out_dir / name).write_bytes(data)

    called = False

    def fail_open(request, timeout=None):
        nonlocal called
        called = True
        raise AssertionError("Should not download when weights are already verified")

    monkeypatch.setattr(module, "EXPECTED_WEIGHTS_SHA256", sha)
    monkeypatch.setattr(module, "_open_url", fail_open)

    assert module.main(["--out", str(out_dir)]) == 0
    assert not called
    assert "already" in capsys.readouterr().out.lower()


def test_download_model_force_redownloads(monkeypatch, tmp_path):
    module = _load_script()
    files, sha = _make_package()
    out_dir = tmp_path / "zen-ft"
    out_dir.mkdir()
    for name, data in files.items():
        (out_dir / name).write_bytes(data)

    calls = 0

    def fake_open(request, timeout=None):
        nonlocal calls
        calls += 1
        name = request.full_url.rsplit("/", 1)[-1]
        return _FakeResponse(files[name])

    monkeypatch.setattr(module, "EXPECTED_WEIGHTS_SHA256", sha)
    monkeypatch.setattr(module, "_open_url", fake_open)

    assert module.main(["--out", str(out_dir), "--force"]) == 0
    assert calls == 3


def test_download_model_rejects_bad_weights_checksum(monkeypatch, tmp_path, capsys):
    module = _load_script()
    files, sha = _make_package(b"good-weights")
    files["model.safetensors"] = b"tampered-weights"

    def fake_open(request, timeout=None):
        name = request.full_url.rsplit("/", 1)[-1]
        return _FakeResponse(files[name])

    monkeypatch.setattr(module, "EXPECTED_WEIGHTS_SHA256", sha)
    monkeypatch.setattr(module, "_open_url", fake_open)

    out_dir = tmp_path / "zen-ft"
    assert module.main(["--out", str(out_dir)]) == 1
    assert not (out_dir / "model.safetensors").exists()
    assert "checksum" in capsys.readouterr().err.lower()


def test_download_model_rejects_manifest_path_traversal(monkeypatch, tmp_path, capsys):
    module = _load_script()
    files, sha = _make_package()
    bad_manifest = json.loads(files["manifest.json"])
    bad_manifest["weights"] = "../evil.safetensors"
    files["manifest.json"] = json.dumps(bad_manifest).encode("utf-8")

    def fake_open(request, timeout=None):
        name = request.full_url.rsplit("/", 1)[-1]
        return _FakeResponse(files[name])

    monkeypatch.setattr(module, "EXPECTED_WEIGHTS_SHA256", sha)
    monkeypatch.setattr(module, "_open_url", fake_open)

    out_dir = tmp_path / "zen-ft"
    assert module.main(["--out", str(out_dir)]) == 1
    assert not (out_dir / "model.safetensors").exists()
    assert "manifest" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("bad_repo", ["../evil", "https://evil.com/a/b", "onlyonepart", "a/b/c"])
def test_download_model_rejects_invalid_repo_id(tmp_path, capsys, bad_repo):
    module = _load_script()
    assert module.main(["--repo", bad_repo, "--out", str(tmp_path / "zen-ft")]) == 1
    assert "repo" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("bad_revision", ["../main", "main?foo=bar", "a b"])
def test_download_model_rejects_invalid_revision(tmp_path, capsys, bad_revision):
    module = _load_script()
    assert module.main(["--revision", bad_revision, "--out", str(tmp_path / "zen-ft")]) == 1
    assert "revision" in capsys.readouterr().err.lower()


@pytest.mark.parametrize("status", [401, 403])
def test_download_model_explains_gated_access_on_auth_error(monkeypatch, tmp_path, capsys, status):
    module = _load_script()

    def raise_auth(request, timeout=None):
        raise urllib.error.HTTPError(request.full_url, status, "Forbidden", hdrs=None, fp=None)

    monkeypatch.setattr(module, "_open_url", raise_auth)

    assert module.main(["--out", str(tmp_path / "zen-ft")]) == 1
    err = capsys.readouterr().err
    assert "HF_TOKEN" in err
    assert "https://huggingface.co/iMedoV8/Zen" in err


def test_download_model_rejects_oversized_response(monkeypatch, tmp_path, capsys):
    module = _load_script()
    files, sha = _make_package(b"x" * 64)

    def fake_open(request, timeout=None):
        name = request.full_url.rsplit("/", 1)[-1]
        return _FakeResponse(files[name])

    monkeypatch.setattr(module, "EXPECTED_WEIGHTS_SHA256", sha)
    monkeypatch.setattr(module, "MAX_WEIGHTS_BYTES", 32)
    monkeypatch.setattr(module, "_open_url", fake_open)

    out_dir = tmp_path / "zen-ft"
    assert module.main(["--out", str(out_dir)]) == 1
    assert not (out_dir / "model.safetensors").exists()
    assert "large" in capsys.readouterr().err.lower()
