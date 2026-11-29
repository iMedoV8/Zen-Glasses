"""Per-query retrieval scores, with the same ranking used during training."""

from collections import Counter
from dataclasses import dataclass

import numpy as np

from zen_glasses.common import best_object_scores
from zen_glasses.evaluate.metrics import leave_one_out_blocks, leave_one_out_queries


@dataclass
class QueryScore:
    index: int
    hit_at_1: bool
    hit_at_5: bool
    average_precision: float
    group: str | None
    lookalike_hit: bool | None


@dataclass
class Retrieval:
    queries: list[QueryScore]
    dropped: int


def _average_precision(matches, r):
    if not r:
        return 0.0
    hits = np.flatnonzero(matches[:r]) + 1
    return float((np.arange(1, len(hits) + 1) / hits).sum() / r)


def _lookalike(label, labels, ranking, groups, group_sizes):
    group = groups.get(label)
    if group is None or group_sizes[group] < 2:
        return group, None
    first = next((labels[index] for index in ranking if groups.get(labels[index]) == group), None)
    return group, bool(first == label)


def leave_one_out(embeddings, labels, *, groups=None, block_size=256):
    """Each picture searches the others. Single-picture products are skipped as queries."""
    labels = np.asarray(labels)
    groups = groups or {}
    group_sizes = Counter(groups.values())
    indexes, relevant = leave_one_out_queries(labels)
    queries = []
    for rows, _, order in leave_one_out_blocks(embeddings, indexes, block_size):
        for index, ranking in zip(rows, order, strict=True):
            label = labels[index]
            r = relevant[index]
            matches = labels[ranking[: max(5, r)]] == label
            group, hit = _lookalike(label, labels, ranking, groups, group_sizes)
            queries.append(
                QueryScore(
                    int(index),
                    bool(matches[0]),
                    bool(matches[:5].any()),
                    _average_precision(matches, r),
                    group,
                    hit,
                )
            )
    return Retrieval(queries, len(labels) - len(indexes))


def gallery(embeddings, labels, memory, gallery_labels, *, groups=None, item_logits=None, block_size=256):
    """Recall ranks items by best example (or probe logits). AP@R ranks gallery pictures."""
    gallery_labels = np.asarray(gallery_labels)
    items, item_indexes, counts = np.unique(gallery_labels, return_inverse=True, return_counts=True)
    relevant = dict(zip(items, counts, strict=True))
    groups = groups or {}
    group_sizes = Counter(groups.values())
    queries = []
    for start in range(0, len(labels), block_size):
        block = slice(start, start + block_size)
        if item_logits is None:
            picture_scores = embeddings[block] @ memory.T
            item_scores = best_object_scores(picture_scores, gallery_labels, items)
        else:
            item_scores = item_logits[block]
            # Every example of an item shares the classifier's score for that item.
            picture_scores = item_scores[:, item_indexes]
        item_order = np.argsort(-item_scores, axis=1)
        picture_order = np.argsort(-picture_scores, axis=1, kind="stable")
        for offset, (label, order, pictures) in enumerate(
            zip(labels[block], item_order, picture_order, strict=True)
        ):
            if item_logits is not None:
                order = order[np.isfinite(item_scores[offset, order])]
                pictures = pictures[np.isfinite(picture_scores[offset, pictures])]
            ranked_labels = items[order]
            group, hit = _lookalike(label, items, order, groups, group_sizes)
            r = relevant.get(label, 0)
            queries.append(
                QueryScore(
                    start + offset,
                    bool(len(order) and ranked_labels[0] == label),
                    bool((ranked_labels[:5] == label).any()),
                    _average_precision(gallery_labels[pictures[:r]] == label, r),
                    group,
                    hit,
                )
            )
    return Retrieval(queries, 0)
