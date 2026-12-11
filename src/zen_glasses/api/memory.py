"""The paired REST endpoints that read local memory."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response

from zen_glasses.memory.store import MemoryStore, Sighting, utc_text

router = APIRouter()
MAX_ENTITY_ID = 2**63 - 1  # SQLite INTEGER
SNAPSHOT_ROUTE = "/api/snapshots"


def is_snapshot_path(path: str) -> bool:
    return path == SNAPSHOT_ROUTE or path.startswith(SNAPSHOT_ROUTE + "/")


def is_memory_path(path: str) -> bool:
    parts = path.split("/")
    return (
        is_snapshot_path(path)
        or path == "/api/sightings"
        or (len(parts) == 5 and parts[:3] == ["", "api", "entities"] and parts[-1] == "last-seen")
    )


def _require_store(request: Request) -> MemoryStore:
    store = request.app.state.memory_store
    if store is None or not store.is_open:
        raise HTTPException(503, "The memory database is not ready.")
    return store


Store = Annotated[MemoryStore, Depends(_require_store)]


def _snapshot_url(sighting: Sighting) -> str | None:
    path = sighting.snapshot_path
    return None if path.startswith("removed/") else f"/api/{path}"


def _sighting_json(sighting: Sighting) -> dict:
    return {
        "id": sighting.id,
        "entity_id": sighting.entity_id,
        "session_id": sighting.session_id,
        "seen_at": utc_text(sighting.seen_at),
        "confidence": sighting.confidence,
        "box": list(sighting.box),
        "snapshot_url": _snapshot_url(sighting),
        "other_entity_ids": list(sighting.other_entity_ids),
        "model": sighting.model,
        "video_offset": sighting.video_offset,
    }


def _query_time(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.utcoffset() is None:
            raise ValueError
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        raise HTTPException(422, "Use a date and time with a time zone for since and until.") from None


@router.get("/api/entities")
def list_entities(
    store: Store, entity_type: Annotated[Literal["item", "person"] | None, Query(alias="type")] = None
):
    entities = []
    for entity in store.list_entities(entity_type):
        sighting = store.last_sighting(entity.id)
        latest = None
        if sighting is not None:
            latest = {"seen_at": utc_text(sighting.seen_at)}
            if entity.type == "item" and store.has_snapshot(sighting.snapshot_path):
                latest["snapshot_url"] = _snapshot_url(sighting)
        entities.append(
            {
                "id": entity.id,
                "kind": entity.type,
                "name": entity.name,
                "item_kind": entity.kind if entity.type == "item" else None,
                "last_seen": latest,
            }
        )
    return {"entities": entities}


@router.get("/api/entities/{entity_id}/last-seen")
def last_seen(entity_id: Annotated[int, Path(ge=1, le=MAX_ENTITY_ID)], store: Store):
    found = store.last_seen(entity_id)
    if found is None:
        raise HTTPException(404, "No item or person has that ID.")
    return {
        "entity_id": found.entity.id,
        "answer": found.answer,
        "sighting": _sighting_json(found.sighting) if found.sighting is not None else None,
    }


@router.get("/api/sightings")
def sightings(
    store: Store,
    entity_id: Annotated[int | None, Query(ge=1, le=MAX_ENTITY_ID)] = None,
    entity_type: Annotated[Literal["item", "person"] | None, Query(alias="type")] = None,
    since: str | None = None,
    until: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
):
    start, end = _query_time(since), _query_time(until)
    if start is not None and end is not None and start > end:
        raise HTTPException(422, "Since must be on or before until.")
    if entity_id is not None and store.get_entity(entity_id) is None:
        raise HTTPException(404, "No item or person has that ID.")
    rows = store.list_sightings(
        entity_id=entity_id, entity_type=entity_type, since=start, until=end, limit=limit
    )
    return {"sightings": [_sighting_json(row) for row in rows]}


@router.get(SNAPSHOT_ROUTE + "/{date}/{file}")
def snapshot(date: str, file: str, request: Request, store: Store):
    # A percent-encoded separator can look like a normal path after the server decodes it.
    expected = f"{SNAPSHOT_ROUTE}/{date}/{file}".encode()
    if request.scope.get("raw_path") == expected:
        picture = store.read_snapshot(date, file)
        if picture is not None:
            return Response(picture, media_type="image/jpeg")
    raise HTTPException(404, "No snapshot has that path.")
