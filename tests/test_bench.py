import csv
import json
from types import SimpleNamespace

import numpy as np
import pytest
import yaml
from PIL import Image

from zen_glasses.assistant.cloud import FakeCloud
from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.pipeline import PerceptionPipeline

COMMAND_LABEL = "typed command, word rules, cloud off"


@pytest.fixture
def bench_inputs(tmp_path, monkeypatch):
    config = {
        "seed": 0,
        "warmup_pictures": 1,
        "timed_pictures": 3,
        "picture_dir": str(tmp_path / "pictures"),
        "check_split": str(tmp_path / "check.txt"),
        "teach_split": str(tmp_path / "teach.txt"),
        "live_objects": ["o41", "o42"],
        "trigger_object": "o41",
        "item_kind": "cup",
        "reminder_trials": 2,
        "command_repeats": 2,
    }
    pictures = ["s9/o41/a.png", "s9/o41/b.png", "s9/o42/c.png", "s9/o42/d.png"]
    example = "s11/o41/teach.png"
    for index, relative in enumerate([*pictures, example]):
        path = tmp_path / "pictures" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (32, 24), (index, 0, 0)).save(path)
    (tmp_path / "check.txt").write_text("\n".join(pictures), encoding="utf-8")
    (tmp_path / "teach.txt").write_text(example + "\n", encoding="utf-8")
    config_path = tmp_path / "bench.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    out = tmp_path / "results"
    state = SimpleNamespace(now=0.0, frames=[], trained=True, cloud=FakeCloud())

    def advance(seconds):
        state.now += seconds

    class Detector:
        def set_prompts(self, prompts):
            self.prompts = prompts

        def detect(self, frame):
            advance(0.125)
            state.frames.append((frame.shape, int(frame[0, 0, 2])))
            return [{"box": (1, 1, 40, 40), "prompt": "cup", "conf": 0.9}]

    class Embedder:
        dim = 2
        name = "tiny"

        def embed(self, crops):
            advance(0.125)
            return np.tile([1.0, 0.0], (len(crops), 1))

    def run():
        from zen_glasses import bench

        def load_recognition(**options):
            models = {"untrained": ObjectMatcher(Embedder(), 0.8, "pretrained", "cpu")}
            if state.trained:
                models["trained"] = ObjectMatcher(Embedder(), 0.8, "us", "cpu")
            return PerceptionPipeline(Detector(), models, **options)

        monkeypatch.setattr(bench, "load_recognition", load_recognition)
        monkeypatch.setattr(bench, "load_faces", lambda *args: None)
        monkeypatch.setattr(bench, "NoCloud", lambda: state.cloud)
        monkeypatch.setattr(bench, "_commit", lambda: "0123456789abcdef")
        monkeypatch.setattr(bench, "_peak_memory_mb", lambda: 256.0)
        monkeypatch.setattr(bench, "monotonic", lambda: state.now)
        monkeypatch.setattr(bench, "sleep", advance)
        bench.run(config_path, out)
        with (out / "speed.csv").open(newline="", encoding="utf-8") as handle:
            csv_rows = csv.DictReader(handle)
            columns, rows = csv_rows.fieldnames, {row["measure"]: row for row in csv_rows}
        raw = json.loads((out / "speed.json").read_text(encoding="utf-8"))
        return columns, rows, raw

    return run, state, out, config


def test_speed_4_fps_bench_row(bench_inputs):
    run, state, _, _ = bench_inputs
    _, rows, raw = run()
    assert {key: rows["live_fps"][key] for key in ["value", "unit", "n", "device"]} == {
        "value": "4.0",
        "unit": "pictures/s",
        "n": "3",
        "device": "cpu",
    }
    assert raw["timings_s"]["live_fps"] == [0.25, 0.25, 0.25]
    assert raw["warmup_pictures"] == ["s9/o42/d.png"]
    assert raw["timed_pictures"] == ["s9/o41/b.png", "s9/o41/a.png", "s9/o42/c.png"]
    assert [index for _, index in state.frames][:5] == [4, 3, 1, 0, 2]
    assert all(shape == (480, 640, 3) for shape, _ in state.frames)


def test_speed_reminder_bench_row(bench_inputs):
    run, _, _, _ = bench_inputs
    _, rows, raw = run()
    assert rows["reminder_delay_s"]["value"] == "1.25"
    assert rows["reminder_delay_s"]["n"] == "2"
    assert raw["timings_s"]["reminder_delay_s"] == [1.25, 1.25]
    assert raw["reminder_message"]["type"] == "reminder"
    assert raw["reminder_message"]["trigger"] == {"id": 1, "name": "Benchmark cup"}


def test_speed_command_bench_cloud_off(bench_inputs):
    run, state, _, _ = bench_inputs
    _, rows, raw = run()
    assert rows[COMMAND_LABEL]["n"] == "4"
    assert rows[COMMAND_LABEL]["target"] == "1.5"
    assert [entry["command"] for entry in raw["command_replies"]] == [
        "where_last_seen",
        "who_did_i_see",
    ] * 2
    assert all(entry["path"] == "rules" and entry["reply"] for entry in raw["command_replies"])
    assert state.cloud.calls == []


def test_bench_writes_csv_columns_and_repeat_run_records(bench_inputs):
    run, _, _, config = bench_inputs
    columns, rows, raw = run()
    assert columns == [
        "measure",
        "value",
        "unit",
        "target",
        "meets_target",
        "n",
        "device",
        "commit",
        "config",
    ]
    assert set(rows) == {"live_fps", "reminder_delay_s", COMMAND_LABEL, "memory_mb"}
    assert all(row["commit"] == "0123456789abcdef" for row in rows.values())
    assert all(row["config"].endswith("/bench.yaml") for row in rows.values())
    assert rows["memory_mb"]["value"] == "256.0"
    assert rows["memory_mb"]["n"] == "1"
    assert raw["commit"] == "0123456789abcdef"
    assert raw["config"] == config


@pytest.mark.parametrize(
    ("picture_s", "reminder_s", "command_s", "memory_mb", "meets"),
    [
        (0.25, 1.5, 1.5, 6000.0, [True, False, False, True]),
        (0.5, 1.25, 1.25, 6000.1, [False, True, True, False]),
    ],
)
def test_bench_meets_target_flag(picture_s, reminder_s, command_s, memory_mb, meets):
    from zen_glasses import bench

    rows = bench.speed_rows([0.125, picture_s, 1.0], (reminder_s,), [command_s], memory_mb)
    assert [row["meets_target"] for row in rows] == meets


@pytest.mark.parametrize(("platform", "rss"), [("darwin", 256_000_000), ("linux", 250_000)])
def test_speed_4_fps_bench_peak_resident_memory(monkeypatch, platform, rss):
    from zen_glasses import bench

    monkeypatch.setattr(bench, "getrusage", lambda _: SimpleNamespace(ru_maxrss=rss))
    monkeypatch.setattr(bench, "sys", SimpleNamespace(platform=platform))
    assert bench._peak_memory_mb() == 256.0


def test_speed_4_fps_bench_requires_our_trained_matcher(bench_inputs):
    run, state, out, _ = bench_inputs
    state.trained = False
    with pytest.raises(ValueError, match="trained"):
        run()
    assert not out.exists()
