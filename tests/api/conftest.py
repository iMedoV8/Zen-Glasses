"""Synthetic fixtures for reminder requests and live delivery."""

from datetime import UTC, datetime

import httpx
import pytest
from test_recognition import Socket

from zen_glasses.api import live
from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore
from zen_glasses.perception.pipeline import FrameResult, ItemDetection


class ReminderPipeline:
    models = {}
    detector = None

    def __init__(self, entity_id):
        self.entity_id = entity_id
        self.name = "Private item"
        self.started_at = 0.0

    def reset_tracks(self):
        pass

    def forget(self, entity_id):
        if entity_id is None or self.entity_id == entity_id:
            self.entity_id = None

    def refresh_prompts(self):
        pass

    def process(self, frame, *, arrived_at):
        items = []
        if self.entity_id is not None:
            items.append(ItemDetection(1, self.entity_id, self.name, 0.95, (0, 0, 1, 1), self.started_at))
        return FrameResult(items, "synthetic", "us")


@pytest.fixture(autouse=True)
def use_clip_mode_without_a_fake_voice_worker(monkeypatch):
    # Existing API tests should never start the models even on a laptop that has them.
    monkeypatch.setenv("ZEN_VOICE_STACK", "clips")


@pytest.fixture
def reminder_brain(tmp_path, monkeypatch):
    class Brain:
        def __init__(self):
            self.data = tmp_path
            self.wall = datetime(2026, 11, 29, 8, 12, tzinfo=UTC)
            self.now = 0.0
            self.store = MemoryStore(tmp_path, clock=lambda: self.wall)
            self.item = self.store.add_entity("Private item", "item")
            self.pipeline = ReminderPipeline(self.item.id)
            monkeypatch.setattr(live, "monotonic", lambda: self.now)

        def build(self, *, recognition=True, mode="real"):
            codes = []
            pairing = Pairing(announce=codes.append)
            settings = load_settings().model_copy(update={"detections": mode})
            self.app = create_app(
                settings,
                pairing,
                store=self.store,
                pipeline=self.pipeline if recognition else None,
                reminder_clock=lambda: self.now,
            )
            self.token = pairing.pair(codes[0])
            self.auth = {"Authorization": f"Bearer {self.token}"}

        def socket(self, role="glasses", app=None):
            return Socket(app if app is not None else self.app, self.token, role)

        def client(self):
            transport = httpx.ASGITransport(app=self.app, client=("127.0.0.1", 12345))
            return httpx.AsyncClient(transport=transport, base_url="https://testserver")

    brain = Brain()
    try:
        yield brain
    finally:
        brain.store.close()
