"""Ranking scores for the object matcher."""

import numpy as np


def recall_at_k(scores: np.ndarray, true_idx: np.ndarray, k: int) -> float:
    topk = np.argsort(-scores, axis=1)[:, :k]
    return float(np.mean([t in row for t, row in zip(true_idx, topk, strict=False)]))
