"""Download the trained Zen Glasses model package (zen-ft) from Hugging Face with SHA-256 verification."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPO = "iMedoV8/Zen"
DEFAULT_REVISION = "main"
DEFAULT_OUT = ROOT / "artifacts" / "zen-ft"
HUGGINGFACE_HOST = "huggingface.co"
EXPECTED_WEIGHTS_SHA256 = "295a211d1be32cd0a979d4be1071e160a5710208bdb9f63d9690f3fb8f950108"
PACKAGE_FILES = ("manifest.json", "model.safetensors", "threshold_table.csv")
MAX_WEIGHTS_BYTES = 200 * 1024 * 1024
MAX_META_BYTES = 1 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024
REQUEST_TIMEOUT_SECONDS = 60

_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
_REVISION_RE = re.compile(r"^[A-Za-z0-9._/-]+$")


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Strip auth headers on cross-host redirects and allow HTTPS only."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme != "https":
            raise ValueError(f"Refusing non-HTTPS redirect to {parsed.scheme!r}")
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and parsed.hostname != HUGGINGFACE_HOST:
            redirected.remove_header("Authorization")
            redirected.unredirected_hdrs.pop("Authorization", None)
        return redirected


_OPENER = urllib.request.build_opener(_SafeRedirectHandler)


def _open_url(request: urllib.request.Request, timeout: float = REQUEST_TIMEOUT_SECONDS):
    parsed = urllib.parse.urlparse(request.full_url)
    if parsed.scheme != "https" or parsed.hostname != HUGGINGFACE_HOST:
        raise ValueError(f"Refusing download from unexpected URL: {request.full_url}")
    return _OPENER.open(request, timeout=timeout)


def _file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _read_hf_token() -> str | None:
    if token := os.environ.get("HF_TOKEN", "").strip():
        return token
    token_file = Path.home() / ".cache" / "huggingface" / "token"
    if token_file.is_file():
        if token := token_file.read_text(encoding="utf-8").strip():
            return token
    return None


def _validate_repo_and_revision(repo: str, revision: str) -> None:
    if not _REPO_RE.fullmatch(repo) or ".." in repo:
        raise ValueError(f"Invalid Hugging Face repo ID {repo!r}. Expected '<owner>/<name>'.")
    if not _REVISION_RE.fullmatch(revision) or ".." in revision.split("/"):
        raise ValueError(f"Invalid Hugging Face revision {revision!r}.")


def _download_file(url: str, destination: Path, *, max_bytes: int, token: str | None) -> str:
    headers = {"User-Agent": "zen-glasses-download/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)  # noqa: S310 — scheme/host checked in _open_url
    digest = hashlib.sha256()
    total = 0
    with _open_url(request, timeout=REQUEST_TIMEOUT_SECONDS) as response, destination.open("wb") as out:
        while chunk := response.read(CHUNK_BYTES):
            total += len(chunk)
            if total > max_bytes:
                raise ValueError(f"{destination.name} is too large (exceeds {max_bytes} bytes).")
            out.write(chunk)
            digest.update(chunk)
    return digest.hexdigest()


def _already_verified(out_dir: Path, expected_sha256: str) -> bool:
    weights = out_dir / "model.safetensors"
    manifest = out_dir / "manifest.json"
    return weights.is_file() and manifest.is_file() and _file_sha256(weights) == expected_sha256


def download_package(
    *,
    repo: str = DEFAULT_REPO,
    revision: str = DEFAULT_REVISION,
    out_dir: Path = DEFAULT_OUT,
    force: bool = False,
) -> Path:
    """Download zen-ft from Hugging Face, verify its checksum, and install it atomically."""
    _validate_repo_and_revision(repo, revision)
    out_dir = Path(out_dir)

    if not force and _already_verified(out_dir, EXPECTED_WEIGHTS_SHA256):
        print(f"Model already installed and verified in {out_dir}")
        return out_dir

    token = _read_hf_token()
    base_url = f"https://{HUGGINGFACE_HOST}/{repo}/resolve/{revision}"
    out_dir.mkdir(parents=True, exist_ok=True)

    with TemporaryDirectory(dir=out_dir) as stage_name:
        stage = Path(stage_name)
        digests: dict[str, str] = {}
        for filename in PACKAGE_FILES:
            limit = MAX_WEIGHTS_BYTES if filename == "model.safetensors" else MAX_META_BYTES
            print(f"Downloading {filename} from https://{HUGGINGFACE_HOST}/{repo} ...", flush=True)
            digests[filename] = _download_file(
                f"{base_url}/{filename}",
                stage / filename,
                max_bytes=limit,
                token=token,
            )

        manifest = json.loads((stage / "manifest.json").read_text(encoding="utf-8"))
        if manifest.get("weights") != "model.safetensors":
            raise ValueError(f"Unexpected manifest weights field: {manifest.get('weights')!r}")
        if manifest.get("weights_sha256") != EXPECTED_WEIGHTS_SHA256:
            raise ValueError(
                "Manifest checksum does not match the pinned release checksum: "
                f"got {manifest.get('weights_sha256')!r}, expected {EXPECTED_WEIGHTS_SHA256!r}."
            )
        if digests["model.safetensors"] != EXPECTED_WEIGHTS_SHA256:
            raise ValueError(
                "Downloaded model.safetensors checksum mismatch: "
                f"got {digests['model.safetensors']!r}, expected {EXPECTED_WEIGHTS_SHA256!r}."
            )

        for filename in PACKAGE_FILES:
            (stage / filename).replace(out_dir / filename)

    print(f"Downloaded and verified {repo} into {out_dir} (sha256: {EXPECTED_WEIGHTS_SHA256[:12]}...)")
    return out_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo", default=DEFAULT_REPO, help=f"Hugging Face repo ID (default: {DEFAULT_REPO})"
    )
    parser.add_argument(
        "--revision", default=DEFAULT_REVISION, help=f"Git revision/tag (default: {DEFAULT_REVISION})"
    )
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT, help=f"Target folder (default: {DEFAULT_OUT})"
    )
    parser.add_argument(
        "--force", action="store_true", help="Re-download even if weights are already verified"
    )
    args = parser.parse_args(argv)

    try:
        download_package(repo=args.repo, revision=args.revision, out_dir=args.out, force=args.force)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            print(
                f"Access denied ({exc.code}) for https://{HUGGINGFACE_HOST}/{args.repo}.\n"
                f"If the model is gated under Meta's DINOv3 License, accept the terms at "
                f"https://{HUGGINGFACE_HOST}/{args.repo}, then set HF_TOKEN (or run "
                "`uvx --from huggingface_hub hf auth login`) and try again.",
                file=sys.stderr,
            )
        else:
            print(f"Download failed (HTTP {exc.code}): {exc.reason}", file=sys.stderr)
        return 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Download failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
