import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

VIDEO_PACKAGE = Path(__file__).resolve().parents[2] / "src/zen_glasses/video"
VIDEO_MODULES = ["zen_glasses.video"]
for path in sorted(VIDEO_PACKAGE.rglob("*.py")):
    parts = path.relative_to(VIDEO_PACKAGE).with_suffix("").parts
    if parts[-1] == "__init__":
        parts = parts[:-1]
    if parts:
        VIDEO_MODULES.append(".".join(("zen_glasses.video", *parts)))


@pytest.mark.parametrize("module", VIDEO_MODULES)
def test_reliable_demo_twice_video_imports_no_training_modules(module, tmp_path):
    program = textwrap.dedent("""
        import importlib
        import importlib.abc
        import sys

        blocked = {
            "zen_glasses.api", "zen_glasses.data", "zen_glasses.train", "zen_glasses.evaluate",
            "zen_glasses.export", "zen_glasses.sagemaker", "zen_glasses.perception.video_memory",
            "ultralytics", "clip",
        }

        class BlockImports(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                if any(fullname == name or fullname.startswith(name + ".") for name in blocked):
                    raise AssertionError("Forbidden import: " + fullname)

        sys.meta_path.insert(0, BlockImports())
        importlib.import_module(sys.argv[1])
        """)
    result = subprocess.run(
        [sys.executable, "-c", program, module], cwd=tmp_path, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr
