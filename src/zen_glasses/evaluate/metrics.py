"""Ranking scores for the object matcher."""

import numpy as np


def recall_at_k(scores: np.ndarray, true_idx: np.ndarray, k: int) -> float:
    topk = np.argsort(-scores, axis=1)[:, :k]
    return float(np.mean([t in row for t, row in zip(true_idx, topk, strict=False)]))


def p5_correct_val(best_scores: np.ndarray, correct: np.ndarray) -> float:
    """Use the fifth percentile of correct validation scores, with the prototype's fallback."""
    return float(np.percentile(best_scores[correct], 5)) if correct.any() else 0.5


def recall_at_k_leave_one_out(emb: np.ndarray, labels, ks, *, calibrate=False) -> dict[str, float | int]:
    """Rank other crops by cosine similarity and skip queries with no same-product crop."""
    labels = np.asarray(labels)
    _, groups, counts = np.unique(labels, return_inverse=True, return_counts=True)
    queries = np.flatnonzero(counts[groups] > 1)
    hits = dict.fromkeys(ks, 0)
    max_k = min(max(hits), len(labels) - 1)
    correct_scores = []
    # Score one block of queries at a time to avoid allocating the full similarity matrix.
    for start in range(0, len(queries), 256):
        rows = queries[start : start + 256]
        similarities = emb[rows] @ emb.T
        similarities[np.arange(len(rows)), rows] = -np.inf
        order = np.argsort(-similarities, axis=1, kind="stable")[:, :max_k]
        matches = labels[order] == labels[rows, None]
        for k in hits:
            hits[k] += int(matches[:, :k].any(axis=1).sum())
        if calibrate:
            correct = matches[:, 0]
            correct_scores.extend(similarities[np.flatnonzero(correct), order[correct, 0]])
    result = {
        **{f"recall_at_{k}": count / len(queries) if len(queries) else 0.0 for k, count in hits.items()},
        "queries": len(queries),
        "dropped": len(labels) - len(queries),
    }
    if calibrate:
        result["threshold"] = float(np.percentile(correct_scores, 5)) if correct_scores else 0.5
    return result
