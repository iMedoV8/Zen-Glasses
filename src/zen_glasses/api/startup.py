"""Load the brain's local recognition assets at startup."""

from zen_glasses.common import ROOT, pick_device
from zen_glasses.perception.detect import Detector
from zen_glasses.perception.matcher import ModelSlot, ObjectMatcher
from zen_glasses.perception.pipeline import PerceptionPipeline

PACKAGES: dict[ModelSlot, str] = {"trained": "zen-ft", "untrained": "dinov3-frozen"}


def load_recognition() -> PerceptionPipeline:
    device = pick_device()
    models = {}
    # Show each reason only in the laptop's terminal: it can hold local paths, so /api/health leaves it out.
    for slot, name in PACKAGES.items():
        try:
            models[slot] = ObjectMatcher.load(ROOT / "artifacts" / name, slot, device)
        except Exception as error:
            print(f"{slot} object model not loaded: {error}", flush=True)
    detector = None
    try:
        detector = Detector([])
    except Exception as error:
        print(f"object detector not loaded: {error}", flush=True)
    return PerceptionPipeline(detector, models)
