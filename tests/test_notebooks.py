import json
import re
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOKS = ROOT / "notebooks"
TRAINING_PACKAGES = {"timm", "optuna", "pytorch-metric-learning", "safetensors"}


def _read_notebook(name):
    path = NOTEBOOKS / name
    assert path.is_file(), f"Missing notebook: {path.name}"
    return json.loads(path.read_text(encoding="utf-8"))


def _code_cells(notebook):
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            yield "".join(cell["source"])


@pytest.mark.parametrize("name", ["timing.ipynb", "train_rung.ipynb"])
def test_privacy_nothing_in_git_notebooks_have_no_outputs_or_tokens(name):
    notebook = _read_notebook(name)
    assert notebook["nbformat"] == 4
    assert isinstance(notebook["metadata"], dict)
    assert isinstance(notebook["cells"], list)
    assert notebook["cells"]
    assert not re.search(r"ghp_|github_pat_|x-access-token:[^{]", json.dumps(notebook))

    for cell in notebook["cells"]:
        assert cell["cell_type"] in {"code", "markdown"}
        assert isinstance(cell["metadata"], dict)
        assert isinstance(cell["source"], list)
        assert all(isinstance(line, str) for line in cell["source"])
        assert not cell.get("outputs")
        assert cell.get("execution_count") is None
        if cell["cell_type"] == "code":
            assert cell["outputs"] == []
            assert cell["execution_count"] is None


@pytest.mark.parametrize("name", ["timing.ipynb", "train_rung.ipynb"])
def test_train_ladder_notebook_code_compiles(name):
    cells = list(_code_cells(_read_notebook(name)))
    assert cells
    for index, cell in enumerate(cells, start=1):
        source = "\n".join(line for line in cell.splitlines() if not line.lstrip().startswith(("%", "!")))
        compile(source, f"{name} code cell {index}", "exec")


def test_train_ladder_notebook_pins_match_uv_lock_python_312_linux():
    source = "\n".join(_code_cells(_read_notebook("train_rung.ipynb")))
    pins = re.findall(r'["\']([a-z-]+)==([^"\']+)["\']', source)
    with (ROOT / "uv.lock").open("rb") as lock:
        packages = tomllib.load(lock)["package"]
    linux_312 = "python_full_version >= '3.12' and sys_platform == 'linux'"
    expected = {
        (package["name"], package["version"])
        for package in packages
        if package["name"] in TRAINING_PACKAGES
        and linux_312 in package.get("resolution-markers", [linux_312])
    }

    assert {name for name, _ in expected} == TRAINING_PACKAGES
    assert sorted(pins) == sorted(expected)


def test_train_ladder_timing_notebook_names_dinov3_small():
    source = "\n".join(_code_cells(_read_notebook("timing.ipynb")))

    assert "vit_small_patch16_dinov3.lvd1689m" in source
