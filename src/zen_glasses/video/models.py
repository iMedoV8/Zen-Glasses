"""Use separate video models and start each search with fresh tracks and examples."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from threading import Lock
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    import numpy as np

    from zen_glasses.memory.store import MemoryStore
    from zen_glasses.models.embedder import Embedder
    from zen_glasses.perception.detect import Detector
    from zen_glasses.perception.matcher import ModelSlot, ObjectMatcher
    from zen_glasses.perception.pipeline import PerceptionPipeline


class NoVideoItems(ValueError):
    """No taught items have saved fingerprints for the search model."""


class _OneCropEmbedder:
    def __init__(self, embedder: Embedder):
        self.embedder = embedder
        self.name = embedder.name
        self.dim = embedder.dim

    def embed(self, crops: list[np.ndarray]) -> np.ndarray:
        import numpy as np

        if not crops:
            return np.empty((0, self.dim), dtype=np.float32)
        # Use one place at a time in the shared picture thread pool.
        return np.concatenate([self.embedder.embed([crop]) for crop in crops])


class VideoModels:
    def __init__(self, detector: Detector, models: dict[ModelSlot, ObjectMatcher]):
        self.detector = detector
        self._models = models
        self.word_guard = Lock()

    @classmethod
    def load(cls, artifacts: Path, packages: Mapping[ModelSlot, str]) -> VideoModels:
        """Load separate assets with the existing checksum checks, before connections."""
        from zen_glasses.perception.detect import Detector
        from zen_glasses.perception.matcher import ObjectMatcher

        models = {slot: ObjectMatcher.load(artifacts / name, slot, "cpu") for slot, name in packages.items()}
        return cls(Detector([]), models)

    def try_pipeline(
        self,
        store: MemoryStore,
        *,
        teaching_busy: Callable[[], bool],
        slot: ModelSlot | None = None,
    ) -> PerceptionPipeline | None:
        """Prepare a search pipeline, or let the caller retry when teaching releases the guard."""
        if not self.word_guard.acquire(blocking=False):
            return None
        try:
            if teaching_busy():
                return None
            return self._prepare_pipeline(store, slot)
        finally:
            self.word_guard.release()

    def _prepare_pipeline(self, store: MemoryStore, slot: ModelSlot | None) -> PerceptionPipeline:
        import numpy as np

        from zen_glasses.perception.matcher import ObjectMatcher
        from zen_glasses.perception.pipeline import ModelNotReady, PerceptionPipeline
        from zen_glasses.perception.teaching import read_fingerprint

        models = {
            key: ObjectMatcher(
                _OneCropEmbedder(model.embedder),
                model.threshold,
                model.trained_by,
                model.device,
                model.model_key,
            )
            for key, model in self._models.items()
        }
        pipeline = PerceptionPipeline(self.detector, models)
        if slot is not None:
            pipeline.set_object_model(slot)
        if pipeline.active_slot is None:
            raise ModelNotReady
        active_key = models[pipeline.active_slot].model_key
        by_key = pipeline.models_by_key()
        has_items = False
        words = set()
        for item in store.items_with_examples():
            if not item.kind:
                continue
            saved = {}
            for row in store.example_rows(item.id):
                key = row["model_key"]
                if key not in by_key:
                    continue
                try:
                    vector = read_fingerprint(row["fingerprint"], by_key[key].gallery.dim)
                except ValueError:
                    continue
                saved.setdefault(key, []).append(vector)
            if saved:
                prepared = pipeline.prepare_item(
                    item.name, item.kind, {k: np.stack(v) for k, v in saved.items()}
                )
                prepared.bind(item.id)
                pipeline.publish_item(prepared)
                words.add(item.kind)
                has_items |= active_key in saved
        if not has_items:
            raise NoVideoItems("No taught items are ready for this video search.")
        # Update the detector and this fresh pipeline's word cache before any picture is processed.
        pipeline._set_prompts(sorted(words))
        return pipeline
