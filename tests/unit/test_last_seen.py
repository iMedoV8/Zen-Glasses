from zen_glasses.memory.last_seen import last_seen


def test_last_seen_prefers_latest_time_and_breaks_ties_by_score():
    best = {"time": 4.0, "object_id": "keys", "score": 0.9}
    sightings = [
        {"time": 4.0, "object_id": "keys", "score": 0.8},
        best,
        {"time": 7.0, "object_id": "charger", "score": 0.99},
        {"time": 3.0, "object_id": "keys", "score": 0.99},
    ]

    assert last_seen(sightings, "keys") == best


def test_last_seen_returns_none_for_an_unknown_object():
    sightings = [{"time": 4.0, "object_id": "keys", "score": 0.9}]

    assert last_seen(sightings, "bottle") is None
