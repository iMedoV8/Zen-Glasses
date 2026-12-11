"""Keep examples for one model and compare them by cosine similarity."""

import numpy as np


def _unit_vectors(vectors: np.ndarray) -> np.ndarray:
    if not np.isfinite(vectors).all():
        raise ValueError("Fingerprints must be finite.")
    # Scale first so very large or very small finite inputs still have a usable norm.
    scale = np.max(np.abs(vectors), axis=-1, keepdims=True)
    if np.any(scale == 0):
        raise ValueError("Fingerprints must be nonzero.")
    scaled = vectors / scale
    return (scaled / np.linalg.norm(scaled, axis=-1, keepdims=True)).astype(np.float32)


class Gallery:
    def __init__(self, dim: int):
        self.dim = dim
        self.clear()

    def clear(self) -> None:
        self._vectors = np.empty((0, self.dim), dtype=np.float32)
        self._entities = np.empty(0, dtype=np.int64)

    def prepare_examples(self, vectors: np.ndarray) -> np.ndarray:
        vectors = np.asarray(vectors, dtype=np.float64)
        if vectors.ndim != 2 or vectors.shape[1] != self.dim or not len(vectors):
            raise ValueError("Expected one or more fingerprints of the gallery's dimension.")
        return _unit_vectors(vectors)

    def add(self, entity_id: int, vectors: np.ndarray) -> None:
        self._append(entity_id, self.prepare_examples(vectors))

    def _append(self, entity_id: int, prepared: np.ndarray) -> None:
        self._vectors, self._entities = self._with_examples(entity_id, prepared)

    def _with_examples(self, entity_id: int, prepared: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        vectors = np.concatenate((self._vectors, prepared))
        entities = np.concatenate((self._entities, np.full(len(prepared), entity_id, dtype=np.int64)))
        return vectors, entities

    def remove(self, entity_id: int) -> None:
        keep = self._entities != entity_id
        self._vectors = self._vectors[keep]
        self._entities = self._entities[keep]

    def best_match(
        self, query: np.ndarray, eligible: set[int] | None = None, *, top_k: int = 1
    ) -> tuple[int | None, float]:
        if type(top_k) is not int or top_k < 1:
            raise ValueError("top_k must be a positive integer.")
        query = np.asarray(query, dtype=np.float64)
        if query.shape != (self.dim,):
            raise ValueError("Expected a fingerprint of the gallery's dimension.")
        unit = _unit_vectors(query)
        vectors, entities = self._vectors, self._entities
        if eligible is not None:
            keep = np.isin(entities, list(eligible))
            vectors, entities = vectors[keep], entities[keep]
        if not len(entities):
            return None, 0.0

        scores = vectors @ unit
        if top_k == 1:
            best = scores.argmax()
            score = scores[best]
            entity = entities[best]
            if np.any((scores == score) & (entities != entity)):
                return None, float(score)
            return int(entity), float(score)

        best_entity: int | None = None
        best_score = -np.inf
        tied = False
        for entity_id in np.unique(entities):
            entity_scores = scores[entities == entity_id]
            k = min(top_k, len(entity_scores))
            agg = float(entity_scores.max() if k == 1 else np.partition(entity_scores, -k)[-k:].mean())
            if agg > best_score:
                best_entity, best_score, tied = int(entity_id), agg, False
            elif agg == best_score:
                tied = True
        return (None, float(best_score)) if tied else (best_entity, float(best_score))
