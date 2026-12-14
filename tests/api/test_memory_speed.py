import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from statistics import median
from time import perf_counter

from test_memory import NOW, make_client

from zen_glasses.memory.store import MemoryStore


def _timed(request):
    """The answer, and the middle of five times: one pause of a busy machine does not decide the result."""
    times = []
    for _ in range(5):
        started = perf_counter()
        answer = request()
        times.append((perf_counter() - started) * 1_000)
    return answer, median(times)


def test_where_last_seen_and_where_log_sightings_under_200_ms_with_10000_rows(tmp_path):
    with MemoryStore(tmp_path, clock=lambda: NOW, local_tz=UTC) as store:
        charger, bottle, bag, laptop = (
            store.add_entity(name, "item") for name in ("charger", "bottle", "bag", "laptop")
        )
        start = datetime(2026, 11, 27, tzinfo=UTC)
        rows = []
        for index in range(10_000):
            seen_at = start + timedelta(seconds=10 * index)
            stamp = seen_at.isoformat(timespec="microseconds").replace("+00:00", "Z")
            path = f"snapshots/{seen_at.date()}/{index:032x}.jpg"
            rows.append((charger.id if index % 2 else bottle.id, stamp, path))

        # The benchmark measures the HTTP answers. JPEG writing and reading have their own tests.
        with closing(sqlite3.connect(tmp_path / "zen.db", isolation_level=None)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT INTO capture_session VALUES (1, 'synthetic', 'headset', ?, ?)",
                (rows[0][1], rows[-1][1]),
            )
            db.executemany(
                """INSERT INTO sighting (
                       entity_id, seen_at, snapshot_path, session_id, confidence, x1, y1, x2, y2, model
                   ) VALUES (?, ?, ?, 1, 0.9, 0, 0, 1, 1, 'zen-ft')""",
                rows,
            )
            db.executemany(
                "INSERT INTO sighting_other VALUES (?, ?, ?)",
                (
                    (row, entity, position)
                    for row in range(1, 10_001)
                    for position, entity in enumerate((bag.id, laptop.id))
                ),
            )
            db.execute("COMMIT")
            assert db.execute("SELECT COUNT(*) FROM sighting").fetchone() == (10_000,)

        client, auth = make_client(store)
        last, last_ms = _timed(lambda: client.get(f"/api/entities/{charger.id}/last-seen", headers=auth))
        listed, list_ms = _timed(lambda: client.get("/api/sightings?limit=500", headers=auth))
        print(f"10,000 sightings: last seen {last_ms:.2f} ms, list (500) {list_ms:.2f} ms")

        assert last.status_code == listed.status_code == 200
        assert last.json()["sighting"]["id"] == 10_000
        assert last.json()["answer"] == "Last seen on 28 November at 03:46 near the bag and the laptop."
        assert [row["id"] for row in listed.json()["sightings"]] == list(range(10_000, 9_500, -1))
        assert last_ms < 200
        assert list_ms < 200
        default = client.get("/api/sightings", headers=auth)
        assert len(default.json()["sightings"]) == 100
