"""Load the brain's local recognition assets at startup."""

import numpy as np

from zen_glasses.common import ROOT, pick_device
from zen_glasses.memory.store import Entity, MemoryStore
from zen_glasses.perception.detect import Detector
from zen_glasses.perception.faces import FaceModels
from zen_glasses.perception.matcher import ModelSlot, ObjectMatcher
from zen_glasses.perception.pipeline import PerceptionPipeline
from zen_glasses.perception.teaching import decode_closeup, make_fingerprint, read_fingerprint

PACKAGES: dict[ModelSlot, str] = {"trained": "zen-ft", "untrained": "dinov3-frozen"}


def load_recognition(
    *,
    everyday_kinds: tuple[str, ...] = (),
    everyday_min_confidence: float = 0.3,
    trained_object_threshold: float | None = None,
    match_top_k: int = 1,
    match_margin: float = 0.0,
) -> PerceptionPipeline:
    device = pick_device()
    models = {}
    # Show each reason only in the laptop's terminal: it can hold local paths, so /api/health leaves it out.
    for slot, name in PACKAGES.items():
        try:
            models[slot] = ObjectMatcher.load(ROOT / "artifacts" / name, slot, device)
        except Exception as error:
            print(f"{slot} object model not loaded: {error}", flush=True)
    if trained_object_threshold is not None and "trained" in models:
        models["trained"].threshold = trained_object_threshold
    detector = None
    try:
        detector = Detector([])
    except Exception as error:
        print(f"object detector not loaded: {error}", flush=True)
    return PerceptionPipeline(
        detector,
        models,
        everyday_kinds=everyday_kinds,
        everyday_min_confidence=everyday_min_confidence,
        match_top_k=match_top_k,
        match_margin=match_margin,
    )


def load_faces(pipeline: PerceptionPipeline, threshold: float) -> None:
    try:
        models = FaceModels.load(ROOT / "artifacts")
        pipeline.enable_faces(models, threshold)
    except ValueError as error:
        print(f"Face models not loaded: {error}", flush=True)
    except Exception as error:
        print(f"Face models not loaded: {type(error).__name__}", flush=True)


def restore_people(store: MemoryStore, pipeline: PerceptionPipeline) -> None:
    faces = pipeline.faces
    if faces is None:
        return
    people, unreadable, other_model = store.people_with_fingerprints(faces.models.model_key)
    restored = failed = 0
    for person, vectors in people:
        try:
            restored += pipeline.add_person(person.id, person.name, vectors)
        except Exception:
            failed += 1
    print(
        f"Restored {restored} people. Unreadable fingerprints: {unreadable}. "
        f"Fingerprints from another model: {other_model}. Failed people: {failed}.",
        flush=True,
    )


def restore_items(store: MemoryStore, pipeline: PerceptionPipeline) -> None:
    models = pipeline.models_by_key()
    if not models:
        return
    loaded, unreadable, failures = 0, 0, 0
    for item in store.items_with_examples():
        try:
            restored, bad_pictures, bad_updates = _restore_item(store, pipeline, item, models)
        except Exception:
            failures += 1
        else:
            loaded += restored
            unreadable += bad_pictures
            failures += bad_updates
    print(
        f"Restored {loaded} items. Unreadable close-ups: {unreadable}. Failed updates: {failures}.",
        flush=True,
    )


def _restore_item(
    store: MemoryStore, pipeline: PerceptionPipeline, item: Entity, models: dict[str, ObjectMatcher]
) -> tuple[bool, int, int]:
    if not item.kind:
        return False, 0, 1
    rows = store.example_rows(item.id)
    saved = {(row["closeup_path"], row["model_key"]): row["fingerprint"] for row in rows}
    paths = dict.fromkeys(path for path, _ in saved)
    good: dict[str, dict[str, bytes]] = {key: {} for key in models}
    rebuilt: dict[str, dict[str, bytes]] = {key: {} for key in models}
    unreadable, failures = 0, 0
    for path in paths:
        jpeg = store.read_closeup(item.id, path)
        if jpeg is None:
            unreadable += 1
            continue
        rgb = None
        for key, model in models.items():
            blob = saved.get((path, key))
            try:
                read_fingerprint(blob, model.gallery.dim)
            except ValueError:
                try:
                    if rgb is None:
                        rgb = decode_closeup(jpeg)
                    blob = make_fingerprint(model, rgb)
                except Exception:
                    failures += 1
                    continue
                rebuilt[key][path] = blob
            good[key][path] = blob

    vectors = {
        key: np.stack([read_fingerprint(blob, models[key].gallery.dim) for blob in blobs.values()])
        for key, blobs in good.items()
        if blobs
    }
    if not vectors:
        return False, unreadable, failures
    prepared = pipeline.prepare_item(item.name, item.kind, vectors)
    prepared.bind(item.id)
    for key, model in models.items():
        aliases = {slot.name for slot in pipeline.models.values() if slot.model_key == key}
        old_models = {
            (row["model_name"], row["model_key"])
            for row in rows
            if row["model_name"] in aliases and row["model_key"] not in models
        }
        complete = len(good[key]) == len(paths)
        if not rebuilt[key] and not (complete and old_models):
            continue
        try:
            store.save_rebuilt_examples(
                item.id,
                model.name,
                key,
                good[key] if complete else rebuilt[key],
                old_models if complete else set(),
            )
        except Exception:
            failures += 1
    pipeline.publish_item(prepared)
    return True, unreadable, failures
