"""Fake models and pictures shared by the teaching tests."""

import numpy as np
import pytest

from zen_glasses.perception.matcher import ObjectMatcher
from zen_glasses.perception.pipeline import PerceptionPipeline


class Boxes:
    def __init__(self):
        self.boxes = []
        self.prompts = []
        self.on_prompts = lambda: None

    def set_prompts(self, prompts):
        self.on_prompts()
        self.prompts = prompts

    def detect(self, _frame):
        return [{"box": box, "prompt": kind, "conf": 0.9} for kind, box in self.boxes if kind in self.prompts]


class Fingerprints:
    dim = 2

    def __init__(self, name, values):
        self.name = name
        self.values = values
        self.crops = []

    def embed(self, crops):
        self.crops.extend(crops)
        return np.tile(self.values, (len(crops), 1))


@pytest.fixture
def teaching_pipeline():
    detector = Boxes()
    models = {
        "trained": ObjectMatcher(Fingerprints("trained", [1, 0]), 0.7, "us", "cpu", "trained-key"),
        "untrained": ObjectMatcher(Fingerprints("frozen", [0, 1]), 0.7, "pretrained", "cpu", "frozen-key"),
    }
    return PerceptionPipeline(detector, models), detector


@pytest.fixture
def sharp_picture():
    return np.random.default_rng(304).integers(0, 256, (248, 248, 3), dtype=np.uint8)
