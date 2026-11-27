"""Find the most recent sighting of an item."""


def last_seen(sightings: list[dict], object_id: str) -> dict | None:
    """Latest sighting of this object; among frames at that moment, the most confident one."""
    hits = [s for s in sightings if s["object_id"] == object_id]
    if not hits:
        return None
    latest = max(h["time"] for h in hits)
    return max((h for h in hits if h["time"] == latest), key=lambda h: h["score"])
