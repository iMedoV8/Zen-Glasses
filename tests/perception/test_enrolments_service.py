import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import numpy as np
import pytest
from test_teaching import MID, set_view

from zen_glasses.memory.store import MemoryStore

FULL_BOTTLE = (
    "Bottle already has 50 views, the most it can keep. Forget it and teach it again to start fresh."
)


def _saved_bottle(store, count):
    from zen_glasses.perception.teaching import make_closeup

    jpeg, _ = make_closeup(np.zeros((256, 256, 3), dtype=np.uint8))
    return store.save_examples(
        "Bottle", "bottle", None, [(jpeg, {"trained-key": ("trained", b"vector")})] * count
    )


def test_teach_start_item_full(tmp_path, teaching_pipeline, sharp_picture):
    from zen_glasses.enrolment.items import ItemEnrolments
    from zen_glasses.memory.store import ItemFull

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]

    async def run(store, submit):
        service = ItemEnrolments(pipeline, store, submit, clock=lambda: 0)
        service.notify = statuses.append
        try:
            with pytest.raises(ItemFull) as error:
                await service.start("bottle", "item", add_to_existing=True)
            assert str(error.value) == FULL_BOTTLE
            assert pipeline.process(sharp_picture).teaching is None
            assert service.snapshot() is None
            assert statuses == []
        finally:
            await service.close()

    statuses = []
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        item = _saved_bottle(store, 45)
        asyncio.run(run(store, executor.submit))
        assert store.view_count(item.id) == 45


def test_teach_start_reports_item_filled_while_collecting(tmp_path, teaching_pipeline, sharp_picture):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]

    async def run(store, submit):
        item = _saved_bottle(store, 40)
        service = ItemEnrolments(pipeline, store, submit, clock=lambda: 0)
        try:
            started = await service.start(item.name, "item", add_to_existing=True)
            jpeg = store.read_closeup(item.id, store.example_rows(item.id)[0]["closeup_path"])
            assert jpeg is not None
            store.save_examples(
                item.name, item.kind, item.id, [(jpeg, {"trained-key": ("trained", b"vector")})]
            )
            for view in range(10):
                set_view(pipeline, view)
                service.picture(pipeline.process(sharp_picture).teaching)
        finally:
            await service.close()
        result = service.get(started.id)
        assert (result.status, result.message) == ("failed", FULL_BOTTLE)
        assert store.view_count(item.id) == 41
        assert all(len(model.gallery._entities) == 0 for model in pipeline.models.values())

    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        asyncio.run(run(store, executor.submit))


def test_teach_no_retraining_new_views_match(tmp_path, teaching_pipeline, sharp_picture):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]

    async def run(store, submit):
        finished = asyncio.Queue()
        service = ItemEnrolments(pipeline, store, submit, clock=lambda: 0)
        service.notify = lambda status: (
            finished.put_nowait(status) if status.status in ("learned", "failed") else None
        )

        async def teach(views, *, add=False):
            await service.start("Bottle", "item", add_to_existing=add)
            for view in views:
                set_view(pipeline, view)
                service.picture(pipeline.process(sharp_picture).teaching)
            result = await asyncio.wait_for(finished.get(), 3)
            assert result.status == "learned"
            return result.entity_id

        try:
            item_id = await teach(range(10))
            set_view(pipeline, 12)
            old_vectors = {}
            for slot, model in pipeline.models.items():
                old_vectors[slot] = model.gallery._vectors.copy()
                _, score = model.gallery.best_match(model.embedder.values)
                assert score < model.threshold

            assert await teach(range(12, 22), add=True) == item_id
            set_view(pipeline, 12)
            for slot, model in pipeline.models.items():
                assert len(model.gallery._vectors) == 20
                np.testing.assert_array_equal(model.gallery._vectors[:10], old_vectors[slot])
                match, score = model.gallery.best_match(model.embedder.values)
                assert match == item_id and score > model.threshold
        finally:
            await service.close()

    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        asyncio.run(run(store, executor.submit))


def test_teach_no_retraining_publishes_every_gallery_before_learned(
    tmp_path, teaching_pipeline, sharp_picture, monkeypatch
):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    saving, release = Event(), Event()
    updates = []
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        original = store.save_examples

        def hold_save(*args, **kwargs):
            saving.set()
            assert release.wait(5)
            return original(*args, **kwargs)

        monkeypatch.setattr(store, "save_examples", hold_save)

        async def run():
            done = asyncio.Event()

            def observe(status):
                updates.append((status.status, status.collected))
                if status.status == "learned":
                    assert all(len(model.gallery._entities) == 10 for model in pipeline.models.values())
                    done.set()

            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)
            service.notify = observe
            connection = service.connected()
            pipeline.reset_tracks(connection)
            first = await service.start("  My  Bottle!  ", "item")
            try:
                for i in range(10):
                    set_view(pipeline, i)
                    if i == 4:
                        pipeline.set_object_model("untrained")
                    service.picture(pipeline.process(sharp_picture).teaching)
                assert await asyncio.to_thread(saving.wait, 3)
                assert service.get(first.id).status == "saving"
                assert all(len(model.gallery._entities) == 0 for model in pipeline.models.values())
                assert (await asyncio.wait_for(asyncio.to_thread(pipeline.process, sharp_picture), 3)).items
            finally:
                release.set()
                await service.close()
            assert done.is_set()
            result = service.get(first.id)
            assert (result.status, result.collected, result.wanted) == ("learned", 10, 10)
            assert len(store.example_rows(result.entity_id)) == 20
            matches = [pipeline.process(sharp_picture).items[0].label for _ in range(3)]
            assert matches == [None, None, "My  Bottle!"]
            assert updates == [("collecting", count) for count in range(10)] + [
                ("saving", 10),
                ("learned", 10),
            ]

        asyncio.run(run())


@pytest.mark.parametrize("mode", ["no pictures", "after one", "disconnect", "bad vector", "name race"])
def test_teach_start_failures_remove_detector_words_and_save_nothing(
    tmp_path, teaching_pipeline, sharp_picture, mode
):
    from zen_glasses.enrolment.items import ItemEnrolments, TeachingBusy

    pipeline, detector = teaching_pipeline
    now = [1.0]
    detector.boxes = [("bottle", MID)]
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:

        async def run():
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: now[0])
            connection = service.connected()
            pipeline.reset_tracks(connection)
            status = await service.start("Bottle", "item")
            with pytest.raises(TeachingBusy):
                await service.start("Cup", "item")
            if mode != "no pictures":
                now[0] = 5
                service.picture(pipeline.process(sharp_picture).teaching)
            if mode == "disconnect":
                service.disconnected(connection)
            elif mode == "bad vector":
                pipeline.models["untrained"].embedder.values = [np.nan, 0]
                service.picture(pipeline.process(sharp_picture).teaching)
            elif mode == "name race":
                store.add_entity("BOTTLE", "person")
                for view in range(1, 10):
                    set_view(pipeline, view)
                    service.picture(pipeline.process(sharp_picture).teaching)
            else:
                now[0] += 30
                assert service.get(status.id).status == "failed"

            await service.close()
            assert service.get(status.id).status == "failed"
            assert detector.prompts == []
            assert not list(tmp_path.glob("examples/*/*.jpg"))
            assert all(len(model.gallery._entities) == 0 for model in pipeline.models.values())

        asyncio.run(run())


def test_teach_start_names_kind_errors_and_history(tmp_path, teaching_pipeline):
    from zen_glasses.enrolment.items import ItemEnrolments
    from zen_glasses.memory.store import NameTaken

    pipeline, _ = teaching_pipeline
    now = [0]
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:

        async def run():
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: now[0])
            store.add_entity("Aℓex", "person")
            for add in (False, True):
                with pytest.raises(NameTaken):
                    await service.start("alex", "item", add_to_existing=add)
            for name, kind in [("!!!", None), ("Bottle", "\0"), ("Bottle", "A" * 61)]:
                with pytest.raises(ValueError):
                    await service.start(name, "item", kind=kind, track_id=None)

            statuses = []
            for _ in range(21):
                statuses.append(await service.start("My bottle!", "item", kind=" BOTTLE "))
                now[0] += 30
                assert service.get(statuses[-1].id).status == "failed"
            assert service.get(statuses[0].id) is None
            assert service.get(statuses[1].id).status == "failed"
            await service.close()

        asyncio.run(run())


def test_reliable_demo_twice_disconnect_before_commit_cancels_saving(
    tmp_path, teaching_pipeline, sharp_picture, monkeypatch
):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    saving, release = Event(), Event()
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        original = store._closeups.write

        def hold_write(*args):
            saving.set()
            assert release.wait(5)
            return original(*args)

        monkeypatch.setattr(store._closeups, "write", hold_write)

        async def run():
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)
            connection = service.connected()
            pipeline.reset_tracks(connection)
            first = await service.start("Bottle", "item")
            try:
                for view in range(10):
                    set_view(pipeline, view)
                    service.picture(pipeline.process(sharp_picture).teaching)
                assert await asyncio.to_thread(saving.wait, 3)
                service.disconnected(connection)
            finally:
                release.set()
                await service.close()
            assert service.get(first.id).status == "failed"
            assert store.get_entity_by_name("Bottle") is None
            assert not list(tmp_path.glob("examples/*/*.jpg"))

        asyncio.run(run())


def test_forget_delete_all_teaching_stops_selected_capture_and_clears_its_history(
    tmp_path, teaching_pipeline, sharp_picture
):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:

        async def run():
            learned = asyncio.Queue()
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)
            service.notify = lambda status: learned.put_nowait(status) if status.status == "learned" else None
            try:
                for name in ("First", "Second"):
                    await service.start(name, "item", kind="bottle")
                    for view in range(10):
                        set_view(pipeline, view)
                        service.picture(pipeline.process(sharp_picture).teaching)
                    await asyncio.wait_for(learned.get(), 3)
                first, second = list(service._results.values())
                keep = await service.start("Second", "item", add_to_existing=True)
                service.forget(first.entity_id)
                assert service.get(first.id) is None
                assert service.get(second.id) == second
                assert service.get(keep.id) == keep
                assert pipeline.process(sharp_picture).teaching.example
                service.forget(second.entity_id)
                assert service.get(second.id) is None and service.get(keep.id) is None
                assert pipeline.process(sharp_picture).teaching is None
            finally:
                await service.close()

        asyncio.run(run())


@pytest.mark.parametrize("target", ["selected", "other", "all"])
def test_forget_delete_all_teaching_handles_pending_registration(
    tmp_path, teaching_pipeline, monkeypatch, target
):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, _ = teaching_pipeline
    looked_up, release = Event(), Event()
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        item = store.add_entity("Bottle", "item", kind="bottle")
        other = store.add_entity("Cup", "item", kind="cup")
        lookup = store.get_entity_by_name

        def paused(name):
            found = lookup(name)
            looked_up.set()
            assert release.wait(5)
            return found

        monkeypatch.setattr(store, "get_entity_by_name", paused)

        async def run():
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)
            starting = asyncio.create_task(service.start(item.name, "item", add_to_existing=True))
            try:
                try:
                    assert await asyncio.to_thread(looked_up.wait, 3)
                    service.forget({"selected": item.id, "other": other.id, "all": None}[target])
                finally:
                    release.set()
                if target == "other":
                    assert service.get((await asyncio.wait_for(starting, 3)).id).status == "collecting"
                else:
                    with pytest.raises(ValueError, match="Teaching stopped"):
                        await asyncio.wait_for(starting, 3)
                    assert service._active is None
            finally:
                await asyncio.gather(starting, return_exceptions=True)
                await service.close()

        asyncio.run(run())


def test_forget_delete_all_teaching_reset_stops_a_save_and_its_result(
    tmp_path, teaching_pipeline, sharp_picture, monkeypatch
):
    from zen_glasses.enrolment.items import FORGOTTEN, ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    writing, release = Event(), Event()
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        write = store._closeups.write

        def hold(*args):
            writing.set()
            assert release.wait(5)
            return write(*args)

        monkeypatch.setattr(store._closeups, "write", hold)

        async def run():
            updates = []
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)
            service.notify = updates.append
            status = await service.start("Bottle", "item")
            try:
                for view in range(10):
                    set_view(pipeline, view)
                    service.picture(pipeline.process(sharp_picture).teaching)
                assert await asyncio.to_thread(writing.wait, 3)
                assert service.get(status.id).status == "saving"
                service.forget(None)
                assert service.get(status.id) is None
            finally:
                release.set()
                await service.close()
            assert store.get_entity_by_name("Bottle") is None
            # Each teaching picture sends its own count (408), then the save is stopped by forget.
            assert [(entry.status, entry.collected) for entry in updates] == [
                ("collecting", count) for count in range(10)
            ] + [("saving", 10), ("failed", 10)]
            final = updates[-1]
            assert (final.id, final.message, final.entity_id) == (status.id, FORGOTTEN, None)
            assert "Bottle" not in repr(final)
            assert service.get(status.id) is None
            assert not list(tmp_path.glob("examples/*/*.jpg"))

        asyncio.run(run())


@pytest.mark.parametrize("all_items", [False, True], ids=["item", "everything"])
def test_forget_notifies_active_teaching_once_without_retaining_its_result(
    tmp_path, teaching_pipeline, all_items
):
    from dataclasses import replace

    from zen_glasses.enrolment.items import FORGOTTEN, ItemEnrolments

    pipeline, _ = teaching_pipeline
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        item = store.add_entity("Private sample bottle", "item", kind="bottle")

        async def run():
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)
            updates = []
            service.notify = updates.append
            try:
                status = await service.start(item.name, "item", add_to_existing=True)
                target = None if all_items else item.id
                service.forget(target)
                assert updates == [
                    status,
                    replace(status, status="failed", message=FORGOTTEN, entity_id=None, version=2),
                ]
                assert service.get(status.id) is None
                # A second cleanup must not notify again, even when the database still has the item.
                assert store.get_entity(item.id) == item
                service.forget(target)
                assert len(updates) == 2
                assert service.get(status.id) is None
            finally:
                await service.close()

        asyncio.run(run())


@pytest.fixture
def person_pipeline(teaching_pipeline):
    from test_face_teaching import FaceModels

    pipeline, detector = teaching_pipeline
    models = FaceModels()
    pipeline.enable_faces(models, 0.363)
    return pipeline, detector


def _face_update(capture, vector=None):
    from test_face_teaching import FIRST

    from zen_glasses.perception.faces import FaceCaptureUpdate
    from zen_glasses.perception.fingerprints import fingerprint_bytes

    return FaceCaptureUpdate(capture, fingerprint=fingerprint_bytes(FIRST if vector is None else vector))


def _person_state(pipeline, folder):
    gallery = pipeline.faces.gallery
    return (
        (folder / "zen.db").read_bytes(),
        pipeline.faces.names.copy(),
        gallery._vectors.tobytes(),
        gallery._entities.tobytes(),
    )


@pytest.mark.parametrize("mode", ["faces", "detector", "active", "key", "memory", "resetting", "closed"])
def test_teach_start_person_checks_kind_before_readiness(tmp_path, person_pipeline, mode):
    from zen_glasses.enrolment.items import ItemEnrolments
    from zen_glasses.perception.pipeline import ModelNotReady

    pipeline, _ = person_pipeline
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as worker:

        async def run():
            service = ItemEnrolments(pipeline, store, worker.submit, clock=lambda: 0)
            if mode == "faces":
                pipeline.faces = None
            elif mode == "detector":
                pipeline.detector = None
            elif mode == "active":
                pipeline.active_slot = None
            elif mode == "key":
                pipeline.models["untrained"].model_key = ""
            elif mode == "memory":
                store.close()
            elif mode == "resetting":
                service.resetting = True
            else:
                await service.close()
            with pytest.raises(ValueError, match="kind"):
                await service.start("Person", "person", kind="private word")
            with pytest.raises(ModelNotReady):
                await service.start("Person", "person")
            with pytest.raises(ValueError):
                await service.start("Person", "unsupported")
            await service.close()

        asyncio.run(run())


@pytest.mark.parametrize("first, second", [("item", "person"), ("person", "item")])
def test_teach_start_items_and_people_share_a_slot_and_word_guard(
    tmp_path, person_pipeline, first, second, caplog
):
    from threading import Lock

    from zen_glasses.enrolment.items import ItemEnrolments, TeachingBusy
    from zen_glasses.perception.teaching import CaptureUpdate

    pipeline, detector = person_pipeline
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as worker:

        async def run():
            service = ItemEnrolments(pipeline, store, worker.submit, clock=lambda: 0)
            state = _person_state(pipeline, tmp_path)
            service.word_guard = Lock()
            with service.word_guard:
                with pytest.raises(TeachingBusy, match="search words"):
                    await service.start("Made-up", first)
            status = await service.start(" ...! " if first == "person" else "Bottle", first)
            try:
                assert service.teaching_busy() and not service.word_guard.locked()
                with pytest.raises(TeachingBusy):
                    await service.start("Other", second)
                capture = service._active.capture
                mismatched = (
                    CaptureUpdate(capture, (b"private example", {}), error="private error")
                    if first == "person"
                    else _face_update(capture)
                )
                service.picture(mismatched)
                assert service.get(status.id) == status
                if first == "person":
                    assert status.message == "Keep the face in view."
                    assert detector.prompts == []
                    service.picture(_face_update(capture))
                    assert service.get(status.id).collected == 1
            finally:
                await service.close()
            assert service.get(status.id).status == "failed"
            assert _person_state(pipeline, tmp_path) == state

        asyncio.run(run())
    assert "private error" not in caplog.text


@pytest.mark.parametrize("action", ["accept", "forget", "recognition failed", "disconnect", "close"])
def test_faces_learn_on_naming_handles_results_before_registration_returns(
    tmp_path, person_pipeline, monkeypatch, action
):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, _ = person_pipeline
    ready, release = Event(), Event()
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as worker:
        original = pipeline.start_face_capture

        def start(*args):
            original(*args)
            ready.set()
            assert release.wait(5)

        monkeypatch.setattr(pipeline, "start_face_capture", start)

        async def run():
            service = ItemEnrolments(pipeline, store, worker.submit, clock=lambda: 0)
            before = _person_state(pipeline, tmp_path)
            connection = service.connected()
            request = asyncio.create_task(service.start("Made-up person", "person"))
            closing = None
            try:
                started = await asyncio.to_thread(ready.wait, 2)
                if not started and request.done():
                    await request
                assert started
                capture = service._starting.capture
                service.picture(_face_update(capture))
                if action == "forget":
                    service.forget(None)
                elif action == "recognition failed":
                    service.recognition_failed(connection)
                elif action == "disconnect":
                    service.disconnected(connection)
                elif action == "close":
                    begun = asyncio.Event()

                    async def close():
                        begun.set()
                        await service.close()

                    closing = asyncio.create_task(close())
                    await asyncio.wait_for(begun.wait(), 2)
                    assert not closing.done()
            finally:
                release.set()
            try:
                if action in ("forget", "disconnect", "close"):
                    with pytest.raises(ValueError):
                        await asyncio.wait_for(request, 3)
                else:
                    status = service.get((await asyncio.wait_for(request, 3)).id)
                    assert status.collected == 1
                    if action == "recognition failed":
                        assert (status.status, status.message) == (
                            "failed",
                            "I could not learn the face. Try again.",
                        )
                    else:
                        assert status.status == "collecting"
                assert service._early == []
                assert _person_state(pipeline, tmp_path) == before
            finally:
                await service.close()
                if closing is not None:
                    await closing

        asyncio.run(run())


@pytest.mark.parametrize(
    "mode",
    [
        "failed save",
        "commit failed",
        "saved despite commit error",
        "name race",
        "renamed",
        "disconnect",
        "shutdown",
        "store closing",
        "timeout",
        "recognition failed",
    ],
)
def test_faces_learn_on_naming_saves_all_or_nothing_and_discards_collected_data(
    tmp_path, person_pipeline, monkeypatch, caplog, mode
):
    import sqlite3
    from contextlib import contextmanager

    from test_face_teaching import FIRST

    from zen_glasses.enrolment.items import ItemEnrolments
    from zen_glasses.memory import store as memory
    from zen_glasses.perception.fingerprints import fingerprint_bytes

    pipeline, _ = person_pipeline
    paused, release = Event(), Event()
    now = [0]
    name = "Made-up private name"
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as worker:
        if mode == "renamed":
            store.save_person(name, None, pipeline.faces.models.model_key, [fingerprint_bytes(FIRST)] * 10)
        original_save = store.save_person
        original_transaction = memory.write_transaction

        def save(*args, **kwargs):
            if mode == "failed save":
                raise sqlite3.OperationalError("private save error")
            if mode == "store closing":
                store.close()
            if mode in ("disconnect", "shutdown"):
                may_commit = kwargs["may_commit"]

                def check():
                    paused.set()
                    assert release.wait(5)
                    return may_commit()

                kwargs["may_commit"] = check
            return original_save(*args, **kwargs)

        @contextmanager
        def transaction(db):
            with original_transaction(db):
                yield
                if mode == "commit failed":
                    raise sqlite3.OperationalError("private commit error")
            if mode == "saved despite commit error":
                raise sqlite3.OperationalError("private commit error")

        def unexpected(*args, **kwargs):
            pytest.fail("Person teaching used item or picture storage")

        monkeypatch.setattr(store, "save_person", save)
        monkeypatch.setattr(store, "save_examples", unexpected)
        monkeypatch.setattr(store._closeups, "create_folder", unexpected)
        monkeypatch.setattr(store._snapshots, "write", unexpected)

        async def run():
            service = ItemEnrolments(pipeline, store, worker.submit, clock=lambda: now[0])
            connection = service.connected()
            status = await service.start(name, "person", add_to_existing=mode == "renamed")
            teaching = service._active
            capture = teaching.capture
            if mode == "name race":
                store.add_entity(name.upper(), "item")
            if mode == "renamed":
                store._db.execute("UPDATE entity SET name = 'Renamed', name_key = 'renamed'")
            before = _person_state(pipeline, tmp_path)
            if mode in ("commit failed", "saved despite commit error"):
                monkeypatch.setattr(memory, "write_transaction", transaction)

            final = asyncio.Event()
            service.notify = lambda status: final.set() if status.status in ("failed", "learned") else None
            closing = None
            try:
                for _ in range(9):
                    service.picture(_face_update(capture))
                if mode == "timeout":
                    late = _face_update(capture)
                    now[0] = 10
                    service.picture(late)
                elif mode == "recognition failed":
                    service.recognition_failed(connection)
                else:
                    service.picture(_face_update(capture))
                if mode in ("disconnect", "shutdown"):
                    assert await asyncio.to_thread(paused.wait, 3)
                    if mode == "disconnect":
                        service.disconnected(connection)
                    else:
                        begun = asyncio.Event()

                        async def close():
                            begun.set()
                            await service.close()

                        closing = asyncio.create_task(close())
                        await asyncio.wait_for(begun.wait(), 2)
                        assert not closing.done()
                release.set()
                await asyncio.wait_for(final.wait(), 3)
                outcome = service.get(status.id)
                if mode == "saved despite commit error":
                    assert (outcome.status, outcome.message) == ("learned", "The person is learned.")
                    assert pipeline.faces.names == {outcome.entity_id: name}
                    assert store.people_with_fingerprints(pipeline.faces.models.model_key)[0]
                else:
                    assert outcome.status == "failed"
                    if mode in ("failed save", "commit failed", "store closing"):
                        assert outcome.message == "I could not save the person. Try again."
                    if mode in ("name race", "renamed"):
                        assert outcome.message == "That name is already in use."
                    assert _person_state(pipeline, tmp_path) == before
                assert not teaching.fingerprints
            finally:
                release.set()
                await service.close()
                if closing is not None:
                    await asyncio.wait_for(closing, 3)

        asyncio.run(run())
    assert name not in caplog.text and "private save error" not in caplog.text
    assert "private commit error" not in caplog.text


@pytest.mark.parametrize(
    ("stage", "target"),
    [
        (stage, target)
        for stage in (
            "prepare",
            "bind",
            "before check",
            "after check",
            "after commit",
            "before publish",
            "after publish",
        )
        for target in ("person", "everything with existing person", "everything with a new person")
    ]
    + [("after commit", "new person by ID")],
)
def test_faces_learn_on_naming_forget_orders_face_save_and_publish(
    tmp_path, person_pipeline, sharp_picture, monkeypatch, stage, target
):
    from contextlib import contextmanager
    from threading import get_ident

    from test_face_teaching import FIRST

    from zen_glasses.api.live_forget import LiveForget
    from zen_glasses.api.live_memory import LiveMemory
    from zen_glasses.api.live_reminders import LiveReminders
    from zen_glasses.api.startup import restore_people
    from zen_glasses.enrolment.items import FORGOTTEN, ItemEnrolments
    from zen_glasses.memory import store as memory_module
    from zen_glasses.perception.fingerprints import fingerprint_bytes
    from zen_glasses.perception.pipeline import PerceptionPipeline

    pipeline, detector = person_pipeline
    key = pipeline.faces.models.model_key
    name = "Private person being erased"
    reached, release = Event(), Event()
    past_check = stage in ("after check", "after commit", "before publish", "after publish")
    existed = target in ("person", "everything with existing person")

    def pause():
        if not reached.is_set():
            reached.set()
            assert release.wait(5)

    with MemoryStore(tmp_path) as store:
        person = store.save_person(name, None, key, [fingerprint_bytes(FIRST)] * 10) if existed else None
        if person is not None:
            pipeline.add_person(person.id, person.name, [FIRST] * 10)
        for time in range(3):
            track = pipeline.process(sharp_picture, arrived_at=time).people[0].track_id
        assert (pipeline.faces.tracker.confirmed_since(track) is not None) == existed
        before = _person_state(pipeline, tmp_path)
        prepare = pipeline.prepare_person
        save = store.save_person
        transaction = memory_module.write_transaction
        publish = pipeline.publish_person
        writers = []
        bound_ids = []

        def prepare_person(*args):
            assert not store._lock.locked()
            writers.append(get_ident())
            result = prepare(*args)
            if stage == "prepare":
                pause()
            return result

        def save_person(*args, bind_entity, may_commit):
            def bind(entity_id):
                assert store._lock.locked() and not pipeline._lock.locked()
                bind_entity(entity_id)
                bound_ids.append(entity_id)
                if stage == "bind":
                    pause()

            def check():
                if stage == "before check":
                    pause()
                return may_commit()

            assert get_ident() == writers[0]
            return save(*args, bind_entity=bind, may_commit=check)

        @contextmanager
        def save_transaction(db):
            with transaction(db):
                yield
                if stage == "after check":
                    pause()
            if stage == "after commit":
                pause()

        def publish_person(prepared):
            assert get_ident() == writers[0]
            assert not store._lock.locked()
            if stage == "before publish":
                pause()
            publish(prepared)
            writers.append(get_ident())
            if stage == "after publish":
                pause()

        monkeypatch.setattr(pipeline, "prepare_person", prepare_person)
        monkeypatch.setattr(store, "save_person", save_person)
        monkeypatch.setattr(pipeline, "publish_person", publish_person)
        monkeypatch.setattr(memory_module, "write_transaction", save_transaction)

        async def run():
            memory = LiveMemory(store)
            reminders = LiveReminders(memory, 0)
            service = ItemEnrolments(pipeline, store, memory.save_enrolment, clock=lambda: 0)
            forget = LiveForget(memory, reminders, pipeline, service)
            cancelled = asyncio.Event()
            updates = []
            service.notify = updates.append
            cancel = service.forget
            erase = forget._save

            def signal(entity_id):
                cancel(entity_id)
                cancelled.set()

            def verify_before_erase(entity_id):
                if past_check:
                    assert len(writers) == 2
                    assert list(pipeline.faces.names.values()) == [name]
                else:
                    assert len(writers) == 1
                    assert _person_state(pipeline, tmp_path) == before
                return erase(entity_id)

            monkeypatch.setattr(service, "forget", signal)
            monkeypatch.setattr(forget, "_save", verify_before_erase)
            request = None
            try:
                status = await service.start(name, "person", add_to_existing=existed)
                capture = service._active.capture
                for _ in range(10):
                    service.picture(_face_update(capture))
                assert await asyncio.to_thread(reached.wait, 3)
                entity_id = person.id if target == "person" else None
                if target == "new person by ID":
                    entity_id = bound_ids[-1]
                request = asyncio.create_task(forget.forget(entity_id))
                await asyncio.wait_for(cancelled.wait(), 3)
                assert capture.cancelled.is_set() and not request.done()
                release.set()
                report = await asyncio.wait_for(request, 3)
                assert report.counts["fingerprints"] == 10 * (existed + past_check)
                assert store.people_with_fingerprints(key) == ([], 0, 0)
                assert store.get_entity_by_name(name) is None
                assert pipeline.faces.gallery.best_match(FIRST) == (None, 0)
                assert pipeline.faces.names == {} and pipeline.faces.latest == {}
                assert pipeline.faces.tracker.confirmed_since(track) is None
                assert service.get(status.id) is None
                assert [update.status for update in updates] == ["collecting", "saving", "failed"]
                assert updates[-1].message == FORGOTTEN
            finally:
                release.set()
                if request is not None:
                    await asyncio.gather(request, return_exceptions=True)
                await service.close()
                await reminders.close()
                await asyncio.to_thread(memory.close)

        asyncio.run(run())

    with MemoryStore(tmp_path) as restarted:
        fresh = PerceptionPipeline(detector, pipeline.models)
        fresh.enable_faces(pipeline.faces.models, 0.363)
        restore_people(restarted, fresh)
        assert restarted.get_entity_by_name(name) is None
        assert fresh.faces.names == {} and fresh.faces.gallery.best_match(FIRST) == (None, 0)


@pytest.mark.parametrize("outcome", ["learned", "idle", "cap"])
def test_teach_no_retraining_uses_item_deadlines(tmp_path, teaching_pipeline, sharp_picture, capsys, outcome):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    now = [0.0]
    name = "Private item name"
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:

        async def run():
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: now[0])
            done = asyncio.Event()
            service.notify = lambda status: done.set() if status.status in ("failed", "learned") else None
            first = await service.start(name, "item", kind="bottle")
            try:
                times = {"learned": range(0, 91, 10), "idle": [0, 20], "cap": range(0, 176, 25)}
                for view, timestamp in enumerate(times[outcome]):
                    # Keep the box in view between turns, using the last kept fingerprint.
                    while now[0] + 0.5 < timestamp:
                        now[0] += 0.5
                        service.picture(pipeline.process(sharp_picture).teaching)
                    now[0] = timestamp
                    set_view(pipeline, view)
                    service.picture(pipeline.process(sharp_picture).teaching)
                    assert service.get(first.id).collected == view + 1
                if outcome != "learned":
                    deadline = 50 if outcome == "idle" else 180
                    now[0] = deadline - 0.1
                    assert service.get(first.id).status == "collecting"
                    if outcome == "idle":
                        for frame in range(41, 100):
                            now[0] = frame * 0.5
                            service.picture(pipeline.process(sharp_picture).teaching)  # same view
                    now[0] = deadline
                    service._check_timeout()
                await asyncio.wait_for(done.wait(), 3)
                status = service.get(first.id)
                expected = {
                    "learned": ("learned", "The item is learned."),
                    "idle": ("failed", "I didn't get a new picture for 30 seconds. Try again."),
                    "cap": ("failed", "Teaching took too long. Try again."),
                }
                assert (status.status, status.message) == expected[outcome]
            finally:
                await service.close()

        asyncio.run(run())
    lines = [line for line in capsys.readouterr().out.splitlines() if line.startswith("teaching ended:")]
    assert len(lines) == 1
    line = lines[0]
    assert name not in line and "bottle" not in line and "en_" not in line
    assert "too_small=0 blurry=0" in line and "two_items=0" in line
    assert "no_box=0 match_failed=0 streak_broken=0 preparing=0" in line
    assert "median_frame_ms=" in line and "max_frame_ms=" in line
    if outcome == "idle":
        assert "seen=100 kept=2" in line and "same_view=98" in line
        assert "longest_gap=30.0s took=50.0s" in line


@pytest.mark.parametrize("saving", [False, True])
def test_teach_no_retraining_cancel_discards_late_picture_and_pending_save(
    tmp_path, teaching_pipeline, sharp_picture, monkeypatch, saving
):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    writing, release = Event(), Event()
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        original = store._closeups.write

        def held_write(*args):
            writing.set()
            assert release.wait(5)
            return original(*args)

        if saving:
            monkeypatch.setattr(store._closeups, "write", held_write)

        async def run():
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)
            registered = await service.start("Bottle", "item")
            try:
                for view in range(9):
                    set_view(pipeline, view)
                    service.picture(pipeline.process(sharp_picture).teaching)
                set_view(pipeline, 9)
                tenth = pipeline.process(sharp_picture).teaching
                assert tenth.example
                if saving:
                    service.picture(tenth)
                    assert await asyncio.to_thread(writing.wait, 3)
                assert service.cancel()
                cancelled = service.get(registered.id)
                assert (cancelled.status, cancelled.message) == ("failed", "Teaching cancelled.")
                service.picture(tenth)
                assert service.get(registered.id) == cancelled and not service.cancel()
            finally:
                release.set()
                await service.close()
            assert detector.prompts == []
            assert store.get_entity_by_name("Bottle") is None
            assert not list(tmp_path.glob("examples/*/*.jpg"))
            assert not any(model.gallery._entities.size for model in pipeline.models.values())

        asyncio.run(run())


def test_teach_no_retraining_disconnect_during_commit_can_finish(
    tmp_path, teaching_pipeline, sharp_picture, monkeypatch
):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    committing, release = Event(), Event()
    with MemoryStore(tmp_path) as store, ThreadPoolExecutor(max_workers=1) as executor:
        save = store.save_examples

        def hold_commit(*args, may_commit, **kwargs):
            def commit_guard():
                allowed = may_commit()
                committing.set()
                assert release.wait(5)
                return allowed

            return save(*args, may_commit=commit_guard, **kwargs)

        monkeypatch.setattr(store, "save_examples", hold_commit)

        async def run():
            service = ItemEnrolments(pipeline, store, executor.submit, clock=lambda: 0)
            connection = service.connected()
            pipeline.reset_tracks(connection)
            first = await service.start("Bottle", "item")
            try:
                for view in range(10):
                    set_view(pipeline, view)
                    service.picture(pipeline.process(sharp_picture).teaching)
                assert await asyncio.to_thread(committing.wait, 2)
                service.disconnected(connection)
                assert not service.cancel(first.id)
            finally:
                release.set()
                await service.close()
            result = service.snapshot()
            assert result.id == first.id and result.status == "learned"
            rows = store.example_rows(result.entity_id)
            assert len(rows) == 20 and len({row["closeup_path"] for row in rows}) == 10

        asyncio.run(run())
