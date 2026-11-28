"""The "sure enough to say a name" threshold (train-threshold).

A wrong name is worse than no name. For each validation picture we know the model's best
score and whether that best guess was right. A threshold t says the name only when the score
is at least t:

    precision = right names said / names said
    recall    = right names said / pictures whose best guess is right
    coverage  = names said / all pictures

We keep thresholds with precision >= 0.95 and take the one with the best F1 (the balance of
precision and recall). Ties go to the lower threshold, so the glasses name more often.
"""

import numpy as np


def _row(scores: np.ndarray, correct: np.ndarray, threshold: float) -> dict:
    named = scores >= threshold
    said = int(named.sum())
    right = int((correct & named).sum())
    precision = right / said if said else None
    recall = right / max(1, int(correct.sum()))
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else 0.0
    return {
        "threshold": float(threshold),
        "precision": precision,
        "coverage": said / len(scores) if len(scores) else 0.0,
        "f1": f1,
        "chosen": False,
    }


def pick_threshold(scores, correct, min_precision: float = 0.95) -> tuple[float, list[dict]]:
    """Return the chosen threshold and a table at every 0.05 plus the chosen one."""
    scores = np.asarray(scores, dtype=float)
    correct = np.asarray(correct, dtype=bool)
    best = None
    for threshold in np.unique(scores):  # ascending, so the first of equal F1s is the lowest
        row = _row(scores, correct, threshold)
        if row["precision"] is not None and row["precision"] >= min_precision:
            if best is None or row["f1"] > best["f1"]:
                best = row
    if best is None:
        raise ValueError(f"No threshold reaches precision {min_precision} on validation.")

    grid = [_row(scores, correct, round(step * 0.05, 2)) for step in range(21)]
    rows = [row for row in grid if abs(row["threshold"] - best["threshold"]) > 1e-12]
    rows.append({**best, "chosen": True})
    rows.sort(key=lambda row: row["threshold"])
    return best["threshold"], rows
