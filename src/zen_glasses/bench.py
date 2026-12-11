"""Measure the local brain on a repeatable set of object pictures."""

import asyncio
import csv
import json
import random
import subprocess
import sys
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from statistics import median
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import cv2
import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field

from zen_glasses.api.live_forget import LiveForget
from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.api.messages import Reminder, Trigger
from zen_glasses.api.startup import PACKAGES, load_faces, load_recognition
from zen_glasses.assistant.cloud import NoCloud
from zen_glasses.assistant.service import Assistant
from zen_glasses.common import ROOT, set_seed
from zen_glasses.config import load_settings
from zen_glasses.data.splits import read_split_file
from zen_glasses.memory.store import Entity, MemoryStore, NewSession, SeenItem
from zen_glasses.perception.detect import square_crop
from zen_glasses.perception.pipeline import PerceptionPipeline
from zen_glasses.perception.tracker import visible_box
from zen_glasses.reminders.engine import ReminderEngine
from zen_glasses.reminders.records import ReminderRecord

COMMAND_LABEL = "typed command, word rules, cloud off"
COLUMNS = ("measure", "value", "unit", "target", "meets_target", "n", "device", "commit", "config")


class BenchConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    seed: int = Field(ge=0, lt=2**32)
    warmup_pictures: int = Field(ge=0)
    timed_pictures: int = Field(gt=0)
    picture_dir: str
    check_split: str
    teach_split: str
    live_objects: list[str] = Field(min_length=1)
    trigger_object: str
    item_kind: str = Field(min_length=1)
    reminder_trials: int = Field(gt=0)
    command_repeats: int = Field(gt=0)


def _picture(path: Path) -> np.ndarray:
    frame = cv2.imread(str(path))
    if frame is None:
        raise ValueError(f"Cannot read the benchmark picture: {path}")
    height, width = frame.shape[:2]
    scale = 640 / max(height, width)
    return cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))))


def _teach(pipeline: PerceptionPipeline, examples: list[Path], item: Entity, kind: str):
    # Use the detector's real crop as the teaching example. Reuse that frame for reminder timing.
    for path in examples:
        frame = _picture(path)
        height, width = frame.shape[:2]
        for detection in pipeline.detector.detect(frame):
            if detection["prompt"] == kind and (box := visible_box(detection["box"], width, height)):
                pipeline.add_item(item.id, item.name, kind, [np.asarray(square_crop(frame, box))])
                return path, frame
    raise ValueError(f"The detector found no {kind} in the configured teaching pictures.")


def _reminder_trial(
    pipeline: PerceptionPipeline, frame: np.ndarray, row: ReminderRecord, item: Entity, fps: int
) -> tuple[float, dict]:
    pipeline.reset_tracks()
    engine = ReminderEngine(monotonic())
    engine.load([row])
    started = arrived = monotonic()
    while arrived - started < 10:
        picture = pipeline.process(frame, arrived_at=arrived)
        confirmed = (
            (hit.entity_id, hit.confirmed_since)
            for hit in picture.items
            if not hit.everyday and hit.entity_id is not None and hit.confirmed_since is not None
        )
        for due in engine.picture(arrived, confirmed):
            message = Reminder(
                reminder_id=due.id,
                text=due.text,
                trigger=Trigger(id=item.id, name=item.name),
                speak=True,
            ).model_dump()
            return monotonic() - started, message
        sleep(max(0.0, arrived + 1 / fps - monotonic()))
        arrived = monotonic()
    raise ValueError("The taught item did not produce a reminder within 10 seconds.")


async def _typed_commands(memory: LiveMemory, item: Entity, repeats: int) -> tuple[list[float], list[dict]]:
    reminders = LiveReminders(memory, monotonic())
    assistant = Assistant(
        memory.store,
        reminders,
        None,
        LiveForget(memory, reminders),
        lambda: None,
        cloud=NoCloud(),
        cloud_enabled=False,
    )
    timings, replies = [], []
    for _ in range(repeats):
        for text in (f"where is my {item.name}", "who did I see today"):
            start = monotonic()
            reply = await assistant.handle_text(text)
            timings.append(monotonic() - start)
            if reply.path != "rules" or reply.command is None or reply.source is not None:
                raise ValueError("A benchmark command was not answered by the word rules.")
            replies.append({"text": text, "command": reply.command, "path": reply.path, "reply": reply.reply})
    return timings, replies


def speed_rows(
    live: list[float], reminders: tuple[float, ...], commands: list[float], memory_mb: float
) -> list[dict]:
    fps = median(1 / seconds for seconds in live)
    reminder = median(reminders)
    command = median(commands)
    measures = (
        ("live_fps", fps, "pictures/s", 4, fps >= 4, len(live)),
        ("reminder_delay_s", reminder, "s", 1.5, reminder < 1.5, len(reminders)),
        (COMMAND_LABEL, command, "s", 1.5, command < 1.5, len(commands)),
        ("memory_mb", memory_mb, "MB", 6000, memory_mb <= 6000, 1),
    )
    return [dict(zip(COLUMNS[:6], measure, strict=True)) for measure in measures]


def _commit() -> str:
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()  # noqa: S603, S607


def _peak_memory_mb() -> float:
    rss = getrusage(RUSAGE_SELF).ru_maxrss
    # macOS reports bytes. Linux reports KiB.
    return rss * (1 if sys.platform == "darwin" else 1024) / 1_000_000


def run(config_path: Path, output_dir: Path) -> None:
    config_path = ROOT / config_path
    config = BenchConfig.model_validate(yaml.safe_load(config_path.read_text(encoding="utf-8")))
    picture_dir = (ROOT / config.picture_dir).resolve()
    check_split, teach_split = ROOT / config.check_split, ROOT / config.teach_split
    if check_split.name != "check.txt" or teach_split.name != "teach.txt":
        raise ValueError("Use the face-checked CORe50 check.txt and teach.txt splits.")
    check = read_split_file(check_split, picture_dir, "core50_object")
    teach = read_split_file(teach_split, picture_dir, "core50_object")
    candidates = sorted({row.path for row in check if row.object_id in config.live_objects})
    examples = sorted(row.path for row in teach if row.object_id == config.trigger_object)
    count = config.warmup_pictures + config.timed_pictures
    if len(candidates) < count or not examples:
        raise ValueError("The configured split lists do not contain enough benchmark pictures.")
    set_seed(config.seed)
    # This draw is for repeatable measurement.
    pictures = random.Random(config.seed).sample(candidates, count)  # noqa: S311
    warmup = pictures[: config.warmup_pictures]
    timed = pictures[config.warmup_pictures :]
    commit = _commit()
    settings = load_settings()
    pipeline = load_recognition(
        everyday_kinds=settings.everyday_kinds, everyday_min_confidence=settings.everyday_min_confidence
    )
    if pipeline.detector is None or pipeline.models.keys() != PACKAGES.keys():
        raise ValueError("The benchmark needs the detector and both the trained and pretrained packages.")
    pipeline.set_object_model("trained")
    load_faces(pipeline, settings.face_threshold)
    pipeline.detector.set_prompts(sorted(set(settings.everyday_kinds) | {config.item_kind}))

    with TemporaryDirectory(prefix="zen-bench-") as directory, MemoryStore(Path(directory)) as store:
        item = store.add_entity(f"Benchmark {config.item_kind}", "item", kind=config.item_kind)
        trigger_path, trigger_frame = _teach(pipeline, examples, item, config.item_kind)
        for path in warmup:
            pipeline.process(_picture(path))
        live, match_frames = [], 0
        for path in timed:
            frame = _picture(path)
            start = monotonic()
            result = pipeline.process(frame, arrived_at=start)
            live.append(monotonic() - start)
            match_frames += any(hit.kind == config.item_kind for hit in result.items)
        if not match_frames:
            raise ValueError("No timed picture reached the trained matcher. Check the configured pictures.")

        row = store.create_reminder(item.id, "Pack the benchmark item")
        if row is None:
            raise RuntimeError("Could not create the benchmark reminder.")
        trials = [
            _reminder_trial(pipeline, trigger_frame, row, item, settings.max_frames_per_second)
            for _ in range(config.reminder_trials)
        ]
        reminders, messages = zip(*trials, strict=True)
        seen_at = store.clock()
        store.save_sighting(
            SeenItem(item.id, 1.0, (0.0, 0.0, 1.0, 1.0)),
            frame=trigger_frame,
            seen_at=seen_at,
            session=NewSession("benchmark", "headset", seen_at),
            model=pipeline.models["trained"].name,
        )
        memory = LiveMemory(store)
        try:
            commands, replies = asyncio.run(_typed_commands(memory, item, config.command_repeats))
        finally:
            memory.close()

    memory_mb = _peak_memory_mb()
    device = pipeline.models["trained"].device
    raw = {
        "commit": commit,
        "config": config.model_dump(),
        "device": device,
        "models": {
            slot: {
                "name": package,
                "trained_by": pipeline.models[slot].trained_by,
                "package_sha256": pipeline.models[slot].model_key,
            }
            for slot, package in PACKAGES.items()
        },
        "faces_loaded": pipeline.faces is not None,
        "everyday_kinds": settings.everyday_kinds,
        "everyday_min_confidence": settings.everyday_min_confidence,
        "face_threshold": settings.face_threshold,
        "reminder_replay_fps": settings.max_frames_per_second,
        "warmup_pictures": [path.relative_to(picture_dir).as_posix() for path in warmup],
        "timed_pictures": [path.relative_to(picture_dir).as_posix() for path in timed],
        "trigger_picture": trigger_path.relative_to(picture_dir).as_posix(),
        "live_frames_reaching_matcher": match_frames,
        "timings_s": {"live_fps": live, "reminder_delay_s": reminders, "command_delay_s": commands},
        "command_label": COMMAND_LABEL,
        "command_replies": replies,
        "reminder_message": messages[0],
        "memory_mb": memory_mb,
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "speed.json").write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    config_name = config_path.relative_to(ROOT) if config_path.is_relative_to(ROOT) else config_path
    with (output_dir / "speed.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in speed_rows(live, reminders, commands, memory_mb):
            writer.writerow(dict(row, device=device, commit=commit, config=config_name))


if __name__ == "__main__":
    run(ROOT / "configs/bench.yaml", ROOT / "results")
