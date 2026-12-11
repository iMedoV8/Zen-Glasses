"""Live check of the pretrained face models (YuNet and SFace) with the laptop camera, for task 307.

It uses the app's own face code and the real teaching rules, but keeps everything in memory:
it saves no pictures, fingerprints or database rows, and forgets everyone when it closes.
Only test people who agree. Results go in docs/quick-tests/face-live-check.md, without names.

Usage (the two checked model files must be in artifacts/, see specs/307-faces/plan.md):
    uv run python scripts/face_live_check.py

Keys, pressed in the camera window (not the terminal):
  t  teach the largest face as "Person A" (10 clear pictures within 10 seconds)
  f  forget Person A
  1-4  label what you are testing now: 1 front, 2 side view, 3 dim light, 4 far away
  q  quit and print the summary
Only counts, times and the taught person's own match scores are printed. Never a stranger's score.
"""

import itertools
import statistics
import sys
import time
from pathlib import Path

import cv2

from zen_glasses.perception.faces import FaceCapture, FaceModels, FaceRecognition
from zen_glasses.perception.fingerprints import FACE_EXAMPLES, read_face_fingerprint

THRESHOLD = 0.363
ENTITY = 1
CONDITIONS = {ord("1"): "front", ord("2"): "side view", ord("3"): "dim light", ord("4"): "far away"}


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, round(p / 100 * (len(values) - 1)))] if values else None


def ms(value):
    return "-" if value is None else f"{value * 1000:.0f} ms"


def main(folder: Path) -> None:
    models = FaceModels.load(folder)
    faces = FaceRecognition(models, THRESHOLD, itertools.count(1))

    timings = {"find": [], "fingerprint": []}
    find, fingerprint = models.find, models.fingerprint

    def timed_find(picture):
        start = time.perf_counter()
        try:
            return find(picture)
        finally:
            timings["find"].append(time.perf_counter() - start)

    def timed_fingerprint(picture, face):
        start = time.perf_counter()
        try:
            return fingerprint(picture, face)
        finally:
            timings["fingerprint"].append(time.perf_counter() - start)

    models.find, models.fingerprint = timed_find, timed_fingerprint

    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        sys.exit("The camera did not open. Allow camera access for this app, then run again.")
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

    capture, collected = None, []
    taught, condition, events = False, "front", []
    per_frame = {}  # (taught?, faces in picture) -> whole recognition times
    named = {}  # condition -> [frames named Person A, frames with exactly one face]
    scores = {}  # condition -> Person A's own scores while named
    wrong_names = 0
    extra = {"pictures": 0, "named": 0, "smaller face named": 0}  # pictures with 2 or more faces

    while True:
        ok, picture = camera.read()
        if not ok:
            print("A camera picture failed; stopping.")
            break
        now = time.monotonic()
        start = time.perf_counter()
        people, update = faces.recognize(picture, now, capture)
        elapsed = time.perf_counter() - start
        per_frame.setdefault((taught, min(len(people), 5)), []).append(elapsed)

        if update is not None:
            if update.error:
                events.append(f"teaching stopped: {update.error}")
                print(events[-1])
                capture, collected = None, []
            elif update.fingerprint is not None:
                collected.append(read_face_fingerprint(update.fingerprint))
                if len(collected) == FACE_EXAMPLES:
                    prepared = faces.prepare_person("Person A", collected)
                    prepared.bind(ENTITY)
                    faces.publish_person(prepared)
                    taught, capture, collected = True, None, []
                    events.append("taught Person A from 10 pictures")
                    print(events[-1])

        if taught and len(people) == 1:
            counts = named.setdefault(condition, [0, 0])
            counts[1] += 1
            if people[0].entity_id == ENTITY and people[0].confirmed_since is not None:
                counts[0] += 1
                scores.setdefault(condition, []).append(people[0].confidence)
        if not taught and any(p.entity_id is not None for p in people):
            wrong_names += 1
        if taught and len(people) > 1:
            # Faces are sorted largest first. With one person in front of the camera, a name on a
            # smaller face means the wrong face was named.
            sure = [
                i for i, p in enumerate(people) if p.entity_id is not None and p.confirmed_since is not None
            ]
            extra["pictures"] += 1
            extra["named"] += bool(sure)
            extra["smaller face named"] += any(i > 0 for i in sure)

        height, width = picture.shape[:2]
        for person in people:
            x1, y1, x2, y2 = (
                int(person.box[0] * width),
                int(person.box[1] * height),
                int(person.box[2] * width),
                int(person.box[3] * height),
            )
            sure = person.entity_id is not None and person.confirmed_since is not None
            colour = (80, 200, 80) if sure else (160, 160, 160)
            cv2.rectangle(picture, (x1, y1), (x2, y2), colour, 3)
            cv2.putText(
                picture,
                f"{person.label} {person.confidence:.2f}" if sure else "unknown",
                (x1, max(30, y1 - 10)),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                colour,
                2,
            )
        status = (
            f"teaching {len(collected)}/10" if capture else ("Person A taught" if taught else "nobody taught")
        )
        cv2.putText(
            picture,
            f"{status} | testing: {condition} | {elapsed * 1000:.0f} ms",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (0, 200, 255),
            2,
        )
        cv2.putText(
            picture,
            "t teach  f forget  1 front 2 side 3 dim 4 far  q quit",
            (20, height - 20),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 200, 255),
            2,
        )
        cv2.imshow("Zen Glasses face check (saves nothing)", picture)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord("t") and capture is None and not taught:
            capture = FaceCapture(time.monotonic)
            capture.registered()
            collected = []
            events.append("teaching started")
            print(events[-1])
        if key == ord("f") and taught:
            faces.forget(ENTITY)
            taught = False
            events.append(
                f"forgot Person A; names left: {len(faces.names)}, "
                f"gallery rows: {len(faces.gallery._entities)}"
            )
            print(events[-1])
        if key in CONDITIONS:
            condition = CONDITIONS[key]
            print(f"now testing: {condition}")

    camera.release()
    cv2.destroyAllWindows()
    collected.clear()
    faces.forget(None)  # Nothing about anyone stays in memory.

    print("\n=== Summary (saved nowhere) ===")
    print(f"cutoff {THRESHOLD}; camera {width}x{height}")
    for event in events:
        print(" -", event)
    print(f"faces given a name while nobody was taught: {wrong_names} pictures")
    print(
        f"after teaching, pictures with 2 or more faces: {extra['pictures']}; with a name: {extra['named']}; "
        f"where a smaller face had the name: {extra['smaller face named']}"
    )
    print("Person A named, in pictures with exactly one face (after teaching):")
    for name, (hit, total) in named.items():
        s = scores.get(name, [])
        extra = f"; own score min {min(s):.2f}, median {statistics.median(s):.2f}" if s else ""
        print(f"  {name}: {hit} of {total}{extra}")
    print("Time per picture for face work (median / 95th percentile):")
    for (was_taught, count), values in sorted(per_frame.items()):
        print(
            f"  {'taught' if was_taught else 'nobody taught'}, {count} face(s): "
            f"{ms(statistics.median(values))} / {ms(pct(values, 95))} over {len(values)} pictures"
        )
    print(f"  YuNet find: {ms(statistics.median(timings['find']))} / {ms(pct(timings['find'], 95))}")
    if timings["fingerprint"]:
        print(
            f"  SFace fingerprint: {ms(statistics.median(timings['fingerprint']))} / "
            f"{ms(pct(timings['fingerprint'], 95))} each"
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "artifacts")
