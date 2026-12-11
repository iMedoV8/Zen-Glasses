"""Paired REST requests for people seen live."""

from fastapi import APIRouter

from zen_glasses.api.memory import Store, _query_time
from zen_glasses.memory.store import utc_text

router = APIRouter()


@router.get("/api/people/seen")
def people_seen(store: Store, since: str | None = None):
    start = _query_time(since) or store.start_of_today()
    return {
        "since": utc_text(start),
        "people": [
            {
                "entity_id": row.entity_id,
                "name": row.name,
                "first_seen": utc_text(row.first_seen),
                "last_seen": utc_text(row.last_seen),
            }
            for row in store.people_seen_since(start)
        ],
    }
