"""Build Word (.docx) exports of the key documents in docs/ (run with `make docs`).

Mermaid diagrams are rendered to PNG with a pinned mermaid-cli, then each document is
converted with pandoc. The Markdown in docs/ stays the source of truth; the exports in
docs/export/ are generated and must not be edited by hand.

Usage:
    uv run python scripts/build_docs.py            # build all key documents
    uv run python scripts/build_docs.py --check    # only render diagrams (fails on any error)
"""

from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
EXPORT = DOCS / "export"
MERMAID_CLI = "@mermaid-js/mermaid-cli@11.17.0"

# (output name, source documents concatenated in order)
EXPORTS: list[tuple[str, list[str]]] = [
    ("00-project-charter", ["00-project-charter.md"]),
    (
        "04-05-requirements",
        ["04-software-requirements-specification.md", "05-non-functional-requirements.md"],
    ),
    ("09-architecture", ["09-architecture.md"]),
    ("11-software-design-description", ["11-software-design-description.md"]),
    ("12-data-design-erd", ["12-data-design-erd.md"]),
    ("15-ml-system-design", ["15-ml-system-design.md"]),
    ("17-experiment-and-evaluation-protocol", ["17-experiment-and-evaluation-protocol.md"]),
    ("19-security-privacy-threat-model-dpia", ["19-security-privacy-threat-model-dpia.md"]),
    ("20-test-strategy-and-master-test-plan", ["20-test-strategy-and-master-test-plan.md"]),
    ("21-project-management-plan", ["21-project-management-plan.md"]),
]

MERMAID_BLOCK = re.compile(r"```mermaid\n(.*?)```", re.DOTALL)


def render_mermaid(source: str, out_dir: Path) -> Path:
    """Render one Mermaid diagram to PNG, cached by content hash."""
    digest = hashlib.sha256(source.encode()).hexdigest()[:16]
    png = out_dir / f"diagram-{digest}.png"
    if png.exists():
        return png
    mmd = out_dir / f"diagram-{digest}.mmd"
    mmd.write_text(source)
    cmd = ["npx", "-y", MERMAID_CLI, "-i", str(mmd), "-o", str(png), "-b", "white", "-s", "2", "-q"]
    result = subprocess.run(cmd, capture_output=True, text=True)  # noqa: S603
    if result.returncode != 0 or not png.exists():
        raise RuntimeError(f"Mermaid render failed for {mmd.name}:\n{result.stderr[-2000:]}")
    return png


def replace_diagrams(markdown: str, out_dir: Path) -> str:
    def repl(match: re.Match[str]) -> str:
        png = render_mermaid(match.group(1), out_dir)
        return f"![]({png.as_posix()})"

    return MERMAID_BLOCK.sub(repl, markdown)


def build(check_only: bool) -> int:
    if shutil.which("npx") is None:
        print("npx (Node.js) is required to render diagrams.", file=sys.stderr)
        return 1
    if not check_only and shutil.which("pandoc") is None:
        print("pandoc is required to build Word exports.", file=sys.stderr)
        return 1
    EXPORT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        if check_only:
            count, failures = 0, []
            for md in sorted(DOCS.rglob("*.md")):
                for block in MERMAID_BLOCK.findall(md.read_text()):
                    count += 1
                    try:
                        render_mermaid(block, tmp_dir)
                    except RuntimeError as err:
                        first_line = block.strip().splitlines()[0]
                        failures.append(f"{md.relative_to(ROOT)} ({first_line}): {str(err)[-600:]}")
            for failure in failures:
                print(f"FAILED {failure}", file=sys.stderr)
            print(f"Rendered {count - len(failures)} of {count} diagrams.")
            return 1 if failures else 0
        for name, sources in EXPORTS:
            text = "\n\n".join((DOCS / s).read_text() for s in sources)
            md = tmp_dir / f"{name}.md"
            md.write_text(replace_diagrams(text, tmp_dir))
            out = EXPORT / f"{name}.docx"
            cmd = [
                "pandoc",
                str(md),
                "--from=gfm",
                "--to=docx",
                "--toc",
                f"--resource-path={DOCS}",
                f"--metadata=title:Zen Glasses — {name}",
                "-o",
                str(out),
            ]
            subprocess.run(cmd, check=True)  # noqa: S603
            print(f"wrote {out.relative_to(ROOT)}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only render all diagrams")
    args = parser.parse_args()
    sys.exit(build(args.check))


if __name__ == "__main__":
    main()
