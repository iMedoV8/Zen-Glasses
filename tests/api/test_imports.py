import subprocess
import sys
import textwrap


def test_reliable_demo_twice_brain_imports_no_training_modules_in_fresh_process(tmp_path):
    program = textwrap.dedent("""
        import importlib.abc
        import sys

        blocked = {"data", "train", "evaluate", "export"}

        class BlockTraining(importlib.abc.MetaPathFinder):
            def find_spec(self, fullname, path=None, target=None):
                parts = fullname.split(".")
                if parts[0] == "zen_glasses" and len(parts) > 1 and parts[1] in blocked:
                    raise AssertionError(fullname)
                if parts[0] in {"ultralytics", "clip"}:
                    raise AssertionError("Model library loaded at import time: " + fullname)

        sys.meta_path.insert(0, BlockTraining())
        from zen_glasses.api.__main__ import create_app
        from zen_glasses.config import load_settings
        create_app(load_settings())
        """)
    result = subprocess.run(
        [sys.executable, "-c", program], cwd=tmp_path, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr
