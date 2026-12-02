"""Guided live check of items and faces together, through the app's real picture pipeline. Saves NOTHING.

Two item models are loaded side by side. Teaching saves the same 10 pictures for both; then the same
three tests run first with "trained" (a model we trained) and then with "untrained" (the pretrained
DINOv3 frozen). The item detector (YOLO-World) and the face models are pretrained.
Only item scores are printed, never a face score. Results go in docs/quick-tests/item-live-check.md.

Usage (packages in artifacts/, detector weights in weights/; see that note for how they were made):
    uv run python scripts/item_live_check.py artifacts/zen-rung4-seed0 artifacts/dinov3-frozen \
        weights/yolov8s-worldv2.pt artifacts bottle

Press SPACE in the camera window (not the terminal) to teach "Item A", then follow the bar at the top.
Each test gives 3 seconds to get ready, then measures for 15 seconds. q stops early.
"""

import statistics
import sys
import time
from pathlib import Path

import cv2
import numpy as np

import zen_glasses.perception.detect as detect
from zen_glasses.common import pick_device
from zen_glasses.perception.faces import FaceCapture, FaceModels
from zen_glasses.perception.fingerprints import read_face_fingerprint, read_fingerprint
from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.pipeline import PerceptionPipeline
from zen_glasses.perception.teaching import Capture

STEPS = [
    ("Hold BOTTLE 1 alone in the middle. Then press SPACE to teach it.", None, "trained"),
    ("Keep BOTTLE 1 still... learning", None, "trained"),
    ("OUR MODEL: hold BOTTLE 1 STILL in the middle.", "bottle 1 still", "trained"),
    ("OUR MODEL: MOVE BOTTLE 1 slowly, near and far.", "bottle 1 moving", "trained"),
    ("OUR MODEL: hide BOTTLE 1. Hold only BOTTLE 2.", "bottle 2", "trained"),
    ("PRETRAINED: hide BOTTLE 2. Hold BOTTLE 1 STILL in the middle.", "bottle 1 still", "untrained"),
    ("PRETRAINED: MOVE BOTTLE 1 slowly, near and far.", "bottle 1 moving", "untrained"),
    ("PRETRAINED: hide BOTTLE 1. Hold only BOTTLE 2.", "bottle 2", "untrained"),
    ("Done! Press SPACE to see the results.", None, "untrained"),
]
LABELS = {ord("1"): "taught item", ord("2"): "different item", ord("3"): "hard angle or far"}
SLOT_NAMES = {"trained": "ours (rung 4)", "untrained": "pretrained"}


def ms(values, p=50):
    if not values:
        return "-"
    values = sorted(values)
    return f"{values[min(len(values) - 1, round(p / 100 * (len(values) - 1)))] * 1000:.0f} ms"


def main(rung4: Path, frozen: Path, weights: Path, face_folder: Path, kind: str) -> None:
    device = pick_device()
    detect.DETECTOR_WEIGHTS = weights  # The verified copy in the main folder; its SHA-256 is checked.
    detector = detect.Detector([])
    models = {
        "trained": ObjectMatcher.load(rung4, "trained", device),
        "untrained": ObjectMatcher.load(frozen, "untrained", device),
    }
    pipeline = PerceptionPipeline(detector, models)
    pipeline.enable_faces(FaceModels.load(face_folder), 0.363)
    print(
        f"device {device}; item word '{kind}'; cutoffs: ours {models['trained'].threshold:.3f}, "
        f"pretrained {models['untrained'].threshold:.3f}, faces 0.363"
    )

    timings = {"detector": [], "item model": [], "faces": [], "whole picture": []}

    def timed(name, function):
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            try:
                return function(*args, **kwargs)
            finally:
                timings[name].append(time.perf_counter() - start)

        return wrapper

    detector.detect = timed("detector", detector.detect)
    for model in models.values():
        model.embedder.embed = timed("item model", model.embedder.embed)
    pipeline.faces.recognize = timed("faces", pipeline.faces.recognize)

    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        sys.exit("The camera did not open. Allow camera access for this app, then run again.")
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    capture, examples, fingerprints = None, [], []
    next_item, label, events = 0, "taught item", []
    scores = {}  # (model, label) -> best item score per picture (items only)
    counts = {}  # (model, label) -> [pictures with a named item, pictures with an item of the kind]
    width = height = 0
    step, detector_calls, elapsed, note = 0, 0, 0.0, ""
    step_started, GET_READY, MEASURE = time.monotonic(), 3.0, 15.0  # seconds

    while True:
        ok, picture = camera.read()
        if not ok:
            print("A camera picture failed; stopping.")
            break
        start = time.perf_counter()
        label = STEPS[step][1] or label
        result = pipeline.process(picture, arrived_at=time.monotonic())
        elapsed = time.perf_counter() - start
        detector_ran = len(timings["detector"]) > detector_calls
        detector_calls = len(timings["detector"])
        if detector_ran:
            timings["whole picture"].append(elapsed)

        update = result.teaching
        if update is not None and capture is not None and update.capture is capture:
            if update.error:
                events.append(f"teaching stopped: {update.error}")
                print(events[-1])
                pipeline.clear_capture(capture)
                capture = None
                if step == 1:
                    step, note = 0, "That did not work. Only BOTTLE 1 in view, hold it still, and try again."
            elif isinstance(capture, FaceCapture) and getattr(update, "fingerprint", None):
                fingerprints.append(read_face_fingerprint(update.fingerprint))
                if len(fingerprints) == 10:
                    capture.complete.set()
                    prepared = pipeline.prepare_person("Person A", fingerprints)
                    prepared.bind(1000)
                    pipeline.publish_person(prepared)
                    pipeline.clear_capture(capture)
                    capture, fingerprints = None, []
                    events.append("taught Person A")
                    print(events[-1])
            elif update.example is not None:
                examples.append(update.example)
                if len(examples) == 10:
                    capture.complete.set()
                    keyed = pipeline.models_by_key()
                    vectors = {
                        key: np.stack(
                            [read_fingerprint(found[key][1], model.gallery.dim) for _, found in examples]
                        )
                        for key, model in keyed.items()
                    }
                    name = f"Item {chr(ord('A') + next_item)}"
                    prepared = pipeline.prepare_item(name, kind, vectors)
                    prepared.bind(next_item + 1)
                    pipeline.publish_item(prepared)
                    pipeline.clear_capture(capture)
                    capture, examples = None, []
                    next_item += 1
                    events.append(f"taught {name}")
                    print(events[-1])
                    if step == 1:
                        step, note, step_started = 2, "", time.monotonic()

        in_step = time.monotonic() - step_started
        if next_item and result.items and STEPS[step][1] and in_step >= GET_READY:
            entry = counts.setdefault((pipeline.active_slot, label), [0, 0])
            entry[1] += 1
            entry[0] += any(i.entity_id is not None and i.confirmed_since is not None for i in result.items)
            scores.setdefault((pipeline.active_slot, label), []).append(
                max(i.confidence for i in result.items)
            )

        height, width = picture.shape[:2]
        for found in [*result.items, *result.people]:
            x1, y1, x2, y2 = (
                int(found.box[0] * width),
                int(found.box[1] * height),
                int(found.box[2] * width),
                int(found.box[3] * height),
            )
            sure = found.entity_id is not None and found.confirmed_since is not None
            colour = (80, 200, 80) if sure else (160, 160, 160)
            cv2.rectangle(picture, (x1, y1), (x2, y2), colour, 3)
            text = f"{found.label} {found.confidence:.2f}" if sure else "not sure"
            cv2.putText(picture, text, (x1, max(30, y1 - 10)), cv2.FONT_HERSHEY_SIMPLEX, 1, colour, 2)
        instruction = STEPS[step][0] + (f" ({len(examples)}/10)" if step == 1 else "")
        if STEPS[step][1]:
            if in_step < GET_READY:
                instruction += f"  Get ready... {GET_READY - in_step:.0f}"
            else:
                instruction += f"  Measuring... {GET_READY + MEASURE - in_step:.0f} s"
            if in_step >= GET_READY + MEASURE:
                step += 1
                step_started = time.monotonic()
                if pipeline.active_slot != STEPS[step][2]:
                    pipeline.set_object_model(STEPS[step][2])
                    events.append(f"switched to {SLOT_NAMES[pipeline.active_slot]}")
                print(f"step {step + 1}: {STEPS[step][0]}")
        cv2.rectangle(picture, (0, 0), (width, 110), (0, 0, 0), -1)
        cv2.putText(
            picture,
            f"Step {step + 1} of {len(STEPS)}: {instruction}",
            (20, 45),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (255, 255, 255),
            2,
        )
        if note:
            cv2.putText(picture, note, (20, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (80, 80, 255), 2)
        status = "teaching" if capture else f"{next_item} item(s) taught"
        cv2.putText(
            picture,
            f"model: {SLOT_NAMES[pipeline.active_slot]} | {status} | showing: {label} | "
            f"{elapsed * 1000:.0f} ms",
            (20, 150),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 200, 255),
            2,
        )
        cv2.putText(
            picture,
            "SPACE = start / finish    q = stop",
            (20, height - 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 200, 255),
            2,
        )
        cv2.imshow("Zen Glasses item check (saves nothing)", picture)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord(" "):
            if step == 0 and capture is None:
                capture = Capture(time.monotonic)
                pipeline.start_capture(capture, None, kind, None)
                examples, step, note = [], 1, ""
                events.append("item teaching started")
                print(events[-1])
            elif step == len(STEPS) - 1:
                break
        if key == ord("i") and capture is None and next_item < 5:
            capture = Capture(time.monotonic)
            pipeline.start_capture(capture, None, kind, None)
            examples = []
            events.append("item teaching started")
            print(events[-1])
        if key == ord("t") and capture is None:
            capture = FaceCapture(time.monotonic)
            pipeline.start_face_capture(capture, None, None)
            fingerprints = []
            events.append("face teaching started")
            print(events[-1])
        if key == ord("m"):
            pipeline.set_object_model("untrained" if pipeline.active_slot == "trained" else "trained")
            events.append(f"switched to {SLOT_NAMES[pipeline.active_slot]}")
            print(events[-1])
        if key in LABELS:
            label = LABELS[key]
            print(f"now showing: {label}")
        if key == ord("f"):
            if capture is not None:
                capture.cancelled.set()
                pipeline.clear_capture(capture)
                capture = None
            pipeline.forget(None)
            next_item = 0
            events.append("forgot everything")
            print(events[-1])

    camera.release()
    cv2.destroyAllWindows()
    pipeline.forget(None)  # Nothing about any item or person stays in memory.

    print("\n=== Summary (saved nowhere) ===")
    print(f"camera {width}x{height}, device {device}")
    for event in events:
        print(" -", event)
    print("(whole picture = pictures where the item detector ran)")
    print("Pictures where an item was NAMED, of pictures where the detector found a '" + kind + "':")
    for (slot, shown), (named, total) in sorted(
        counts.items(), key=lambda kv: (kv[0][0] == "untrained", kv[0][1])
    ):
        values = sorted(scores[(slot, shown)])
        cutoff = models[slot].threshold
        above = sum(v >= cutoff for v in values)
        print(
            f"  {SLOT_NAMES[slot]}, {shown}: named in {named} of {total}; best score "
            f"10th pct {values[len(values) // 10]:.2f}, median {statistics.median(values):.2f}, "
            f"90th pct {values[len(values) * 9 // 10]:.2f}; "
            f"at or above cutoff {cutoff:.2f}: {above} of {len(values)}"
        )
    print("Time (median / 95th percentile):")
    for name, values in timings.items():
        unit = "per call" if name == "item model" else "per picture"
        print(f"  {name}: {ms(values)} / {ms(values, 95)} {unit} over {len(values)}")
    if timings["whole picture"]:
        print(f"  pictures per second possible: {1 / statistics.median(timings['whole picture']):.1f}")


if __name__ == "__main__":
    args = [Path(a) for a in sys.argv[1:5]]
    main(*args, sys.argv[5] if len(sys.argv) > 5 else "bottle")
