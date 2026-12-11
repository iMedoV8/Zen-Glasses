from datetime import UTC, datetime, timedelta
from io import BytesIO

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from zen_glasses.api.app import create_app
from zen_glasses.api.pairing import Pairing
from zen_glasses.config import load_settings
from zen_glasses.memory.store import MemoryStore, NewSession, SeenItem

NOW = datetime(2026, 11, 29, 8, 12, 30, tzinfo=UTC)


def make_client(store=None, *, fake=False):
    codes = []
    pairing = Pairing(announce=codes.append)
    settings = load_settings().model_copy(update={"detections": "fake" if fake else "real"})
    options = {"store": store} if store is not None else {}
    app = create_app(settings, pairing, **options)
    client = TestClient(app, client=("127.0.0.1", 50000))
    token = pairing.pair(codes[0])
    return client, {"Authorization": f"Bearer {token}"}


@pytest.fixture
def records(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: NOW, local_tz=UTC) as store:
        item = store.add_entity("charger", "item")
        empty = store.add_entity("laptop", "item")
        session = NewSession("headset", "headset", NOW - timedelta(seconds=30))
        frame = np.zeros((14, 10, 3), dtype=np.uint8)
        seen = [
            store.save_sighting(
                SeenItem(item.id, 0.9, (0, 0, 1, 1)),
                frame=frame,
                seen_at=NOW - timedelta(seconds=seconds),
                session=session,
                model="zen-ft",
            )
            for seconds in (30, 20, 10)
        ]
        yield store, item, empty, seen


def test_where_last_seen_http_returns_answer_and_evidence_without_lifespan(records):
    store, item, empty, seen = records
    client, auth = make_client(store)
    route = f"/api/entities/{item.id}/last-seen"
    missing_token = client.get(route)
    assert missing_token.status_code == 401
    assert missing_token.headers["cache-control"] == "no-store"

    response = client.get(route, headers=auth)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["entity_id"] == item.id
    assert body["answer"] == "Last seen at 08:12."
    evidence = body["sighting"]
    assert evidence == {
        "id": seen[-1].id,
        "entity_id": item.id,
        "session_id": seen[-1].session_id,
        "seen_at": "2026-11-29T08:12:20.000000Z",
        "confidence": 0.9,
        "box": [0, 0, 1, 1],
        "snapshot_url": f"/api/{seen[-1].snapshot_path}",
        "model": "zen-ft",
        "video_offset": None,
        "other_entity_ids": [],
    }
    unseen = client.get(f"/api/entities/{empty.id}/last-seen", headers=auth).json()
    assert unseen == {
        "entity_id": empty.id,
        "answer": "I haven't seen the laptop in the last 7 days.",
        "sighting": None,
    }


def test_where_log_sightings_http_filters_sort_order_and_limits(records):
    store, item, empty, seen = records
    client, auth = make_client(store)
    args = {
        "entity_id": item.id,
        "type": "item",
        "since": "2026-11-29T10:12:00+02:00",
        "until": "2026-11-29T10:12:20+02:00",
        "limit": 2,
    }
    response = client.get("/api/sightings", headers=auth, params=args)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert [row["id"] for row in response.json()["sightings"]] == [seen[2].id, seen[1].id]
    for params in (
        {"type": "person"},
        {"entity_id": empty.id},
        {"until": "2026-11-29T08:11:59.999999Z"},
        {"since": "2026-11-29T08:12:21Z"},
    ):
        response = client.get("/api/sightings", headers=auth, params=params)
        assert response.json() == {"sightings": []}

    missing_token = client.get("/api/sightings")
    assert missing_token.status_code == 401
    assert missing_token.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "args",
    [
        {"type": "vehicle"},
        {"entity_id": -1},
        {"limit": 0},
        {"limit": 501},
        {"since": "2026-11-29T08:12:00"},
        {"until": "2026-11-29"},
        {"since": "1795939200"},
        {"since": "2026-11-29T08:12:30Z", "until": "2026-11-29T08:12:00Z"},
    ],
)
def test_where_log_sightings_http_rejects_bad_filters(records, args):
    client, auth = make_client(records[0])
    response = client.get("/api/sightings", headers=auth, params=args)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert response.headers["cache-control"] == "no-store"


def test_where_last_seen_http_maps_only_memory_missing_resources(records):
    client, auth = make_client(records[0])
    for route in ("/api/entities/999/last-seen", "/api/sightings?entity_id=999"):
        response = client.get(route, headers=auth)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "ENTITY_NOT_FOUND"
        assert response.headers["cache-control"] == "no-store"
    generic = client.get("/api/no-such-route", headers=auth)
    assert generic.status_code == 404
    assert generic.json()["error"]["code"] == "VALIDATION_ERROR"
    assert generic.headers["cache-control"] == "no-store"


def test_security_upload_checks_snapshot_requires_token_row_and_jpeg(records, tmp_path):
    store, _, _, seen = records
    client, auth = make_client(store)
    route = f"/api/{seen[0].snapshot_path}"
    response = client.get(route)
    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"

    response = client.get(route, headers=auth)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    with Image.open(BytesIO(response.content)) as picture:
        assert picture.format == "JPEG"
        assert picture.size == (10, 14)

    saved = tmp_path / seen[0].snapshot_path
    orphan = saved.with_name("a" * 32 + ".jpg")
    orphan.write_bytes(saved.read_bytes())
    saved.write_bytes(b"not a jpeg")
    for path in (route, f"/api/snapshots/{orphan.parent.name}/{orphan.name}"):
        response = client.get(path, headers=auth)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "ENTITY_NOT_FOUND"
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "path",
    [
        "{date}%2F{file}",
        "{date}/%2f{file}",
        "{date}/%2e%2e/{date}/{file}",
        "{date}/%5c{file}",
        "%2f{date}/{file}",
        "{date}/%2FUsers%2F{file}",
        "2026-02-30/{file}",
        "2026-1-01/{file}",
        "{date}/{uppercase}",
        "{date}/a.jpg",
        "{date}/{file}%00",
        "../{date}/{file}",
    ],
)
def test_security_upload_checks_snapshot_rejects_malformed_paths(records, path):
    store, _, _, seen = records
    client, auth = make_client(store)
    _, day, file = seen[0].snapshot_path.split("/")
    path = path.format(date=day, file=file, uppercase=file.upper())
    response = client.get(f"/api/snapshots/{path}", headers=auth)
    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"
    if not path.startswith("../"):  # The HTTP client collapses a literal parent path before sending.
        assert response.json()["error"]["code"] == "ENTITY_NOT_FOUND"


@pytest.mark.parametrize("component", ["file", "date", "snapshots"])
def test_security_upload_checks_snapshot_rejects_symlink_at_any_level(records, tmp_path, component):
    store, _, _, seen = records
    client, auth = make_client(store)
    file = tmp_path / seen[0].snapshot_path
    linked = {"file": file, "date": file.parent, "snapshots": file.parent.parent}[component]
    outside = tmp_path / "outside"
    linked.rename(outside)
    linked.symlink_to(outside, target_is_directory=component != "file")
    response = client.get(f"/api/{seen[0].snapshot_path}", headers=auth)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "ENTITY_NOT_FOUND"


@pytest.mark.parametrize("fake", [False, True])
def test_reliable_demo_twice_memory_routes_return_503_when_unavailable(fake):
    client, auth = make_client(fake=fake)
    for route in (
        "/api/entities/1/last-seen",
        "/api/sightings",
        "/api/snapshots/2026-11-29/" + "a" * 32 + ".jpg",
    ):
        response = client.get(route, headers=auth)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "MODEL_NOT_READY"
        assert response.headers["cache-control"] == "no-store"


def test_security_upload_checks_snapshot_quietly_refuses_oversize_image_header(records, tmp_path, recwarn):
    import struct

    store, _, _, seen = records
    client, auth = make_client(store)
    file = tmp_path / seen[0].snapshot_path
    oversized = bytearray(file.read_bytes())
    marker = oversized.index(b"\xff\xc0")
    struct.pack_into(">HH", oversized, marker + 5, 10_000, 10_000)
    file.write_bytes(oversized)
    response = client.get(f"/api/{seen[0].snapshot_path}", headers=auth)
    assert response.status_code == 404
    assert not recwarn.list


def test_forget_delete_all_removed_picture_has_null_snapshot_url_and_old_url_is_refused(records):
    store, item, _, seen = records
    original = seen[-1]
    store._db.execute(
        "UPDATE sighting SET snapshot_path = ? WHERE id = ?", (f"removed/{original.id}", original.id)
    )
    client, auth = make_client(store)
    with client:
        response = client.get(f"/api/entities/{item.id}/last-seen", headers=auth)
        assert response.status_code == 200
        assert response.json()["sighting"]["snapshot_url"] is None
        rows = client.get("/api/sightings", headers=auth).json()["sightings"]
        assert rows[0]["id"] == original.id and rows[0]["snapshot_url"] is None
        assert client.get(f"/api/{original.snapshot_path}", headers=auth).status_code == 404
