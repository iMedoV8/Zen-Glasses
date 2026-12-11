"""Record labelled item close-ups with the laptop camera."""

import argparse
import time
from datetime import date
from pathlib import Path

import cv2
import yaml

from zen_glasses.perception import detect
from zen_glasses.perception.pipeline import _crop
from zen_glasses.perception.teaching import _centre_distance_squared, make_closeup

WINDOW = "Zen Glasses moved-item recorder"
RECORDING_STEPS = (
    ("teach", "Desk", 10),
    ("teach_again", "Second place", 10),
    ("calibrate", "Second place", 30),
    ("find", "Other room", 30),
)


def close_up_path(out_root, place: str, label: str, index: int) -> Path:
    for name in (place, label):
        if not name or name == "." or "/" in name or "\\" in name or ".." in name:
            raise ValueError("Use a plain folder name for each place and label.")
    path = Path(out_root).absolute() / place / label / f"{index:03d}.jpg"
    resolved = path.resolve()
    if not any(
        parent.name == "datasets" and not parent.is_symlink() and resolved.is_relative_to(parent.resolve())
        for parent in path.parents
    ):
        raise ValueError("Close-ups must stay inside a datasets folder.")
    return resolved


def _record_label(camera, detector, args, place, label, location, limit) -> bool:
    recording, count = False, 0
    next_save = 0.0
    while True:
        ok, frame = camera.read()
        if not ok:
            raise ValueError("The camera could not read a picture.")
        height, width = frame.shape[:2]
        if recording and count < limit and time.monotonic() >= next_save:
            boxes = (hit["box"] for hit in detector.detect(frame) if hit["prompt"] == args.kind)
            box = min(
                boxes, key=lambda box: _centre_distance_squared(box, width / 2, height / 2), default=None
            )
            if box is not None:
                jpeg, _ = make_closeup(_crop(frame, box))
                path = close_up_path(args.out, place, label, count + 1)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("xb") as file:
                    file.write(jpeg)
                count += 1
                next_save = time.monotonic() + 0.3
                x1, y1, x2, y2 = map(int, box)
                cv2.rectangle(frame, (x1, y1), (x2, y2), (80, 200, 80), 2)

        action = (
            "SPACE to start"
            if not recording
            else "SPACE for next item"
            if count == limit
            else "SPACE to stop"
        )
        cv2.rectangle(frame, (0, 0), (width, 108), (0, 0, 0), -1)
        cv2.putText(
            frame,
            f"{location} | {place} | Show {label}",
            (18, 38),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 255, 255),
            2,
        )
        cv2.putText(
            frame,
            f"{count}/{limit} saved   {action}   Q to quit",
            (18, 73),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 255),
            2,
        )
        cv2.imshow(WINDOW, frame)
        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            return False
        if key == ord(" "):
            if recording:
                return True
            recording = True
            next_save = time.monotonic() + 0.3


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--kind", required=True)
    parser.add_argument("--items", help="Comma-separated labels. Defaults to <kind>_a,<kind>_b.")
    parser.add_argument("--detector-weights", type=Path, default=Path("weights/yolov8s-worldv2.pt"))
    parser.add_argument("--out", type=Path, default=Path(f"datasets/moved_item_live/{date.today():%Y%m%d}"))
    args = parser.parse_args(argv)

    try:
        config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
        items = [label.strip() for label in (args.items or f"{args.kind}_a,{args.kind}_b").split(",")]
        if "untaught" in items or len(items) != len(set(items)):
            raise ValueError("Use distinct labels for taught items and keep untaught separate.")
        steps = []
        for role, location, limit in RECORDING_STEPS:
            place = config["places"][role]
            labels = [*items, "untaught"] if role in {"calibrate", "find"} else items
            for label in labels:
                close_up_path(args.out, place, label, 1)
                steps.append((place, label, location, limit))

        detect.DETECTOR_WEIGHTS = args.detector_weights
        detector = detect.Detector([args.kind])
        camera = cv2.VideoCapture(0)
        if not camera.isOpened():
            camera.release()
            raise ValueError("The camera did not open. Allow camera access and try again.")
        try:
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            for place, label, location, limit in steps:
                if not _record_label(camera, detector, args, place, label, location, limit):
                    break
        finally:
            camera.release()
            cv2.destroyAllWindows()
    except FileExistsError:
        raise SystemExit("A close-up already exists. Choose a fresh output folder.") from None
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None


if __name__ == "__main__":
    main()
