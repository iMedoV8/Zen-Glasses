import asyncio
import json
from datetime import timedelta
from threading import Event

import pytest
from test_enrolment import PATH as ENROLMENTS
from test_enrolment import picture, until
from test_live_people import (
    KNOWN,
    NOW,
    OTHER,
    _expect_person_reminder,
    _PeopleLive,
    _pipeline,
    _save_item,
    _save_person,
    _store,
)

from zen_glasses.enrolment.items import FORGOTTEN
from zen_glasses.memory.store import MemoryStore
from zen_glasses.perception.faces import Face

RESET = "/api/admin/forget-everything"


def _rows(store, table):
    assert table in {"entity", "face_example", "sighting", "reminder"}
    return [tuple(row) for row in store._db.execute(f"SELECT * FROM {table} ORDER BY id")]  # noqa: S608


def _files(folder):
    return {
        path.relative_to(folder).as_posix(): path.read_bytes()
        for root in ("examples", "snapshots")
        for path in (folder / root).rglob("*.jpg")
    }


def _face_ids(pipeline):
    gallery = pipeline.faces.gallery
    assert len(gallery._vectors) == len(gallery._entities)
    return set(gallery._entities)


async def _three_pictures(brain, headset, jpeg):
    for _ in range(3):
        result = await brain.picture(headset, jpeg)
        await brain.drain_memory()
    return result["items"]


def test_forget_by_name_person_removes_fingerprints_and_pictures(tmp_path, monkeypatch):
    jpeg = picture()
    when = [NOW]

    async def run(store, patch):
        person = _save_person(store, "Fern")
        other = _save_person(store, "Lake", OTHER)
        item = _save_item(store)
        store.create_reminder(person.id, "Ask about the notes")
        pipeline = _pipeline()
        models = pipeline.faces.models
        find = models.find
        models.find = lambda _: ()
        brain = _PeopleLive(store, pipeline, patch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            assert [row["entity_id"] for row in await _three_pictures(brain, headset, jpeg)] == [item.id]
            (earlier,) = store.list_sightings()
            assert earlier.other_entity_ids == ()
            models.find = find
            for _ in range(2):
                await brain.picture(headset, jpeg)
                await brain.drain_memory()
            when[0] += timedelta(seconds=10)
            items = (await brain.picture(headset, jpeg))["items"]
            await brain.drain_memory()
            assert [row["entity_id"] for row in items] == [item.id, person.id, other.id]
            track_id = items[1]["track_id"]
            assert pipeline.faces.tracker._tracks[track_id].candidate == person.id
            assert track_id in pipeline.faces.latest
            assert _face_ids(pipeline) == {person.id, other.id}

            rows = {row.entity_id: row for row in store.list_sightings() if row.seen_at == when[0]}
            assert set(rows) == {item.id, person.id, other.id}
            assert {entity_id: set(row.other_entity_ids) for entity_id, row in rows.items()} == {
                entity_id: set(rows) - {entity_id} for entity_id in rows
            }
            before_files = _files(tmp_path)
            closeup = store.example_rows(item.id)[0]["closeup_path"]
            assert set(before_files) == {
                closeup,
                earlier.snapshot_path,
                *(r.snapshot_path for r in rows.values()),
            }
            stored_faces = _rows(store, "face_example")
            own_count = sum(row[1] == person.id for row in stored_faces)
            assert own_count == 10
            kept_examples = store.example_rows(item.id)

            url = f"/api/entities/{person.id}"
            preview = await brain.client.delete(url)
            assert preview.status_code == 409
            details = preview.json()["error"]["details"]
            assert (details["name"], details["type"]) == (person.name, "person")
            counts = {
                "entities": 1,
                "fingerprints": own_count,
                "sightings": 1,
                "reminders": 1,
                "other_sightings_without_picture": 2,
            }
            assert details["counts"] == {**counts, "files": 3}
            response = await brain.client.delete(url, params={"confirm": "true"})
            assert response.status_code == 200
            report = response.json()
            assert report["status"] == "finished"
            assert report["counts"] == {**counts, "sessions": 0}
            assert report["files"] == {"deleted": 3, "missing": 0, "left": 0}
            assert store.get_entity_by_name(person.name) is None
            assert store.get_entity(item.id) == item and store.get_entity(other.id) == other
            assert store.list_reminders() == []
            assert _rows(store, "face_example") == [row for row in stored_faces if row[1] == other.id]
            assert store.example_rows(item.id) == kept_examples
            kept_sightings = {row.id: row for row in store.list_sightings()}
            assert set(kept_sightings) == {earlier.id, rows[item.id].id, rows[other.id].id}
            assert kept_sightings[earlier.id] == earlier
            for entity in (item, other):
                kept = kept_sightings[rows[entity.id].id]
                assert kept.snapshot_path == f"removed/{kept.id}"
                assert person.id not in kept.other_entity_ids
            assert _files(tmp_path) == {path: before_files[path] for path in (closeup, earlier.snapshot_path)}

            assert pipeline.faces.names == {other.id: other.name}
            assert _face_ids(pipeline) == {other.id}
            assert pipeline.faces.gallery.best_match(KNOWN)[1] < pipeline.faces.threshold
            assert pipeline.faces.tracker._tracks[track_id].candidate is None
            assert pipeline.faces.tracker.confirmed_since(track_id) is None
            assert pipeline.faces.latest == {}
            fresh = (await brain.picture(headset, jpeg))["items"]
            assert [row["entity_id"] for row in fresh] == [item.id, None, other.id]
            assert fresh[1]["label"] is None and fresh[1]["state"] == "unknown"
            return person, other, item

    async def after_restart(store, patch, person, other, item):
        pipeline = _pipeline()
        brain = _PeopleLive(store, pipeline, patch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            assert store.get_entity_by_name(person.name) is None
            assert pipeline.faces.names == {other.id: other.name} and _face_ids(pipeline) == {other.id}
            items = await _three_pictures(brain, headset, jpeg)
            assert [row["entity_id"] for row in items] == [item.id, None, other.id]

    with monkeypatch.context() as patch, MemoryStore(tmp_path, clock=lambda: when[0]) as store:
        entities = asyncio.run(run(store, patch))
    with monkeypatch.context() as patch, MemoryStore(tmp_path, clock=lambda: when[0]) as store:
        asyncio.run(after_restart(store, patch, *entities))


@pytest.mark.parametrize("existing", [False, True], ids=["new", "existing"])
@pytest.mark.parametrize(
    "stage", ["before fingerprint", "after fingerprint", "before may_commit", "after may_commit", "publish"]
)
def test_forget_delete_all_person_teaching_cannot_restore_a_person(tmp_path, monkeypatch, existing, stage):
    jpeg = picture()
    face = Face((16, 16, 112, 112), ((32, 32),) * 5, 0.9)
    name = "Vale"
    reached, release = Event(), Event()
    votes, published = [], []
    fingerprint_stage = stage.endswith("fingerprint")
    commits = stage in ("after may_commit", "publish")

    def pause():
        reached.set()
        assert release.wait(5)

    def fingerprint(*_):
        if stage == "before fingerprint":
            pause()
        vector = KNOWN.copy()
        if stage == "after fingerprint":
            pause()
        return vector

    async def run(store, patch):
        old = _save_person(store, name, OTHER) if existing else None
        save = store.save_person
        pipeline = _pipeline()
        pipeline.faces.models.find = lambda _: (face,)
        pipeline.faces.models.fingerprint = fingerprint
        publish = pipeline.publish_person

        def pause_save(*args, may_commit, **kwargs):
            def check():
                if stage == "before may_commit":
                    pause()
                allowed = may_commit()
                votes.append(allowed)
                if stage == "after may_commit":
                    pause()
                return allowed

            return save(*args, may_commit=check, **kwargs)

        def pause_publish(prepared):
            if stage == "publish":
                assert len(_rows(store, "face_example")) == (20 if existing else 10)
                assert _face_ids(pipeline) == ({old.id} if existing else set())
                pause()
            publish(prepared)
            published.append(_face_ids(pipeline))

        patch.setattr(store, "save_person", pause_save)
        patch.setattr(pipeline, "publish_person", pause_publish)
        brain = _PeopleLive(store, pipeline, patch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            response = await brain.client.post(
                ENROLMENTS, json={"type": "person", "name": name, "add_to_existing": existing}
            )
            assert response.status_code == 202
            status_url = f"{ENROLMENTS}/{response.json()['id']}"
            await until(headset, "enrolment", status="collecting")
            capture = pipeline._capture
            if fingerprint_stage:
                brain.send_frame(headset, jpeg)
            else:
                for _ in range(10):
                    await brain.picture(headset, jpeg)
            try:
                assert await asyncio.to_thread(reached.wait, 3)
                if existing:
                    request = brain.client.delete(f"/api/entities/{old.id}", params={"confirm": "true"})
                else:
                    request = brain.client.post(RESET, params={"confirm": "true"})
                forgetting = asyncio.create_task(request)
                assert await asyncio.to_thread(capture.cancelled.wait, 3)
                assert not forgetting.done()
                stopped = await until(headset, "enrolment", status="failed")
                assert stopped["message"] == FORGOTTEN
            finally:
                release.set()
            response = await asyncio.wait_for(forgetting, 3)
            assert response.status_code == 200
            report = response.json()
            assert report["status"] == "finished"
            assert report["counts"]["fingerprints"] == (10 if existing else 0) + (10 if commits else 0)
            assert report["counts"]["entities"] == int(existing or commits)
            assert votes == ([] if fingerprint_stage else [commits])
            assert len(published) == int(commits)
            if commits:
                assert len(published[0]) == 1
            assert (await brain.client.get(status_url)).status_code == 404
            await asyncio.wait_for(brain.worker.job, 3)
            if fingerprint_stage:
                answer = await until(headset, "detections")
                assert answer["items"] == []
            assert _rows(store, "entity") == _rows(store, "face_example") == []
            assert pipeline.faces.names == {} and _face_ids(pipeline) == set()
            assert all(track.candidate is None for track in pipeline.faces.tracker._tracks.values())
            assert pipeline.faces.latest == {}
            assert _files(tmp_path) == {}

    async def after_restart(store, patch):
        pipeline = _pipeline()
        brain = _PeopleLive(store, pipeline, patch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            assert store.get_entity_by_name(name) is None and _rows(store, "face_example") == []
            assert pipeline.faces.names == {} and _face_ids(pipeline) == set()
            items = await _three_pictures(brain, headset, jpeg)
            assert items and all(face["state"] == "unknown" for face in items)

    with monkeypatch.context() as patch, _store(tmp_path) as store:
        asyncio.run(run(store, patch))
    with monkeypatch.context() as patch, _store(tmp_path) as store:
        asyncio.run(after_restart(store, patch))


def test_forget_by_name_person_drops_old_picture_and_queued_audience_messages(tmp_path, monkeypatch):
    jpeg = picture()

    async def run(store):
        person = _save_person(store, "Fern")
        reminder = store.create_reminder(person.id, "Ask about the notes")
        pipeline = _pipeline()
        brain = _PeopleLive(store, pipeline, monkeypatch)
        page = brain.socket("audience")
        page_blocked, release_page = asyncio.Event(), asyncio.Event()
        hold, picture_ready, release_picture = Event(), Event(), Event()
        process = pipeline.process

        async def slow_audience(scope, receive, send):
            async def deliver(message):
                if message["type"] == "websocket.send":
                    payload = json.loads(message["text"])
                    if payload["type"] == "detections" and payload["frame_id"] == 1:
                        page_blocked.set()
                        await asyncio.wait_for(release_page.wait(), 5)
                await send(message)

            await brain.app(scope, receive, deliver)

        def hold_result(frame, **kwargs):
            result = process(frame, **kwargs)
            if hold.is_set():
                assert result.people[0].entity_id == person.id
                picture_ready.set()
                assert release_picture.wait(5)
            return result

        page.app = slow_audience
        monkeypatch.setattr(pipeline, "process", hold_result)
        async with (
            brain.app.router.lifespan_context(brain.app),
            brain.client,
            page,
            brain.socket() as headset,
        ):
            try:
                await brain.picture(headset, jpeg)
                await asyncio.wait_for(page_blocked.wait(), 3)
                for _ in range(4):
                    named = await brain.picture(headset, jpeg)
                assert named["items"][0]["entity_id"] == person.id
                await _expect_person_reminder(headset, reminder, person)
                await brain.drain_memory()

                hold.set()
                brain.send_frame(headset, jpeg)
                assert await asyncio.to_thread(picture_ready.wait, 3)
                response = await brain.client.delete(f"/api/entities/{person.id}", params={"confirm": "true"})
                assert response.status_code == 200 and response.json()["counts"]["reminders"] == 1
                hold.clear()
                release_picture.set()
                stale = await until(headset, "detections")
                assert stale["frame_id"] == brain.frame_id and stale["items"] == []
                await asyncio.wait_for(brain.worker.job, 3)
                assert store.list_sightings() == [] and store.list_reminders() == []
                assert brain.app.state.reminders.engine._last_confirmed == {}

                release_page.set()
                in_flight = await page.receive()
                assert in_flight["frame_id"] == 1
                assert all(face["entity_id"] is None for face in in_flight["items"])
                fresh = await brain.picture(headset, jpeg)
                assert all(face["state"] == "unknown" for face in fresh["items"])
                assert await page.receive() == fresh
                preview = await page.receive()
                assert (preview["type"], preview["frame_id"]) == ("frame_preview", fresh["frame_id"])
                assert page.outgoing.empty()
                await brain.drain_memory()
                assert _rows(store, "entity") == _rows(store, "face_example") == []
                assert _files(tmp_path) == {}
            finally:
                release_page.set()
                release_picture.set()

    with _store(tmp_path) as store:
        asyncio.run(run(store))


def test_forget_by_name_failed_database_delete_preserves_a_learned_person(tmp_path, monkeypatch):
    jpeg = picture()

    async def run(store):
        person = _save_person(store, "Fern")
        reminder = store.create_reminder(person.id, "Ask about the notes")
        pipeline = _pipeline()
        brain = _PeopleLive(store, pipeline, monkeypatch)
        async with brain.app.router.lifespan_context(brain.app), brain.client, brain.socket() as headset:
            named = (await _three_pictures(brain, headset, jpeg))[0]
            assert named["entity_id"] == person.id
            assert store.last_sighting(person.id) is not None
            store._db.execute(
                "CREATE TRIGGER fail_forget BEFORE DELETE ON capture_session BEGIN "
                "SELECT RAISE(ABORT, 'failed to delete session'); END"
            )
            saved_rows = tuple(store._db.iterdump())
            saved_files = _files(tmp_path)
            boxes = pipeline.faces.latest.copy()
            vectors = pipeline.faces.gallery._vectors.copy()
            response = await brain.client.delete(f"/api/entities/{person.id}", params={"confirm": "true"})
            assert response.status_code == 503
            assert tuple(store._db.iterdump()) == saved_rows
            assert _files(tmp_path) == saved_files
            assert store.list_reminders() == [reminder]
            assert pipeline.faces.names == {person.id: person.name}
            assert _face_ids(pipeline) == {person.id}
            assert (pipeline.faces.gallery._vectors == vectors).all()
            assert pipeline.faces.latest == boxes
            assert pipeline.faces.tracker._tracks[named["track_id"]].candidate == person.id
            assert (await brain.picture(headset, jpeg))["items"][0] == named

    with _store(tmp_path) as store:
        asyncio.run(run(store))
