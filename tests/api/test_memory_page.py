from datetime import UTC, datetime, timedelta

import numpy as np
from test_memory import make_client

from zen_glasses.memory.store import MemoryStore, NewSession, SeenItem


def test_screen_memory_page_served():
    client, _ = make_client(fake=True)
    for path, media_type in (
        ("/memory", "text/html"),
        ("/memory/", "text/html"),
        ("/memory/memory.css", "text/css"),
        ("/memory/memory.js", "text/javascript"),
    ):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 200, path
        assert response.headers["content-type"].split(";")[0] == media_type
        assert response.headers["x-content-type-options"] == "nosniff"
    assert client.get("/memory").content == client.get("/memory/").content
    assert 'href="/memory/"' in client.get("/audience/").text


def test_screen_memory_page_lists_entities(tmp_path):
    now = datetime(2026, 12, 9, 14, 2, tzinfo=UTC)
    with MemoryStore(tmp_path, clock=lambda: now) as store:
        item = store.add_entity("Travel mug", "item", kind="mug")
        person = store.add_entity("Example person", "person")
        unseen = store.add_entity("Charger", "item")
        session = NewSession("headset", "headset", now - timedelta(minutes=1))
        frame = np.zeros((14, 10, 3), dtype=np.uint8)
        for entity, seen_at in ((item, session.started_at), (person, now), (item, now)):
            picture = store.save_sighting(
                SeenItem(entity.id, 0.9, (0, 0, 1, 1)),
                frame=frame,
                seen_at=seen_at,
                session=session,
                model="test",
            )
        client, auth = make_client(store)
        assert client.get("/api/entities").status_code == 401
        result = client.get("/api/entities", headers=auth)
        assert result.status_code == 200
        assert result.headers["cache-control"] == "no-store"
        url = f"/api/{picture.snapshot_path}"
        assert result.json() == {
            "entities": [
                {
                    "id": item.id,
                    "name": "Travel mug",
                    "kind": "item",
                    "item_kind": "mug",
                    "last_seen": {"seen_at": "2026-12-09T14:02:00.000000Z", "snapshot_url": url},
                },
                {
                    "id": person.id,
                    "name": "Example person",
                    "kind": "person",
                    "item_kind": None,
                    "last_seen": {"seen_at": "2026-12-09T14:02:00.000000Z"},
                },
                {"id": unseen.id, "name": "Charger", "kind": "item", "item_kind": None, "last_seen": None},
            ]
        }
        assert client.get(url, headers=auth).headers["content-type"] == "image/jpeg"
        people = client.get("/api/entities?type=person", headers=auth)
        assert people.json()["entities"] == [result.json()["entities"][1]]
        (tmp_path / picture.snapshot_path).unlink()
        item_row = client.get("/api/entities?type=item", headers=auth).json()["entities"][0]
        assert item_row["last_seen"] == {"seen_at": "2026-12-09T14:02:00.000000Z"}


def test_forget_by_name_from_memory_list(tmp_path):
    with MemoryStore(tmp_path) as store:
        item = store.add_entity("Desk lamp", "item")
        client, auth = make_client(store)
        before = client.get("/api/entities", headers=auth)
        assert before.status_code == 200
        (row,) = before.json()["entities"]
        assert row["name"] == "Desk lamp"
        path = f"/api/entities/{row['id']}"

        preview = client.delete(path, headers=auth)
        assert preview.status_code == 409
        assert preview.json()["error"]["details"]["name"] == "Desk lamp"
        assert store.get_entity(item.id) is not None
        report = client.delete(path, params={"confirm": "true"}, headers=auth)
        assert report.status_code == 200
        assert report.json()["counts"]["entities"] == 1
        assert client.get("/api/entities", headers=auth).json() == {"entities": []}
