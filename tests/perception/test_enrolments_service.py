import asyncio
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import numpy as np
import pytest
from test_teaching import MID

from zen_glasses.memory.store import MemoryStore


def test_teach_no_retraining_publishes_every_gallery_before_learned(
    tmp_path, teaching_pipeline, sharp_picture, monkeypatch
):
    from zen_glasses.enrolment.items import ItemEnrolments

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    saving, release = Event(), Event()
    statuses = []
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
                statuses.append(status.status)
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
            assert statuses == ["collecting", "saving", "learned"]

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
                for _ in range(9):
                    service.picture(pipeline.process(sharp_picture).teaching)
            else:
                now[0] += 10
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
                now[0] += 10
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
                for _ in range(10):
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
                    for _ in range(10):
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
                for _ in range(10):
                    service.picture(pipeline.process(sharp_picture).teaching)
                assert await asyncio.to_thread(writing.wait, 3)
                assert service.get(status.id).status == "saving"
                service.forget(None)
                assert service.get(status.id) is None
            finally:
                release.set()
                await service.close()
            assert store.get_entity_by_name("Bottle") is None
            assert [entry.status for entry in updates] == ["collecting", "saving", "failed"]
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
                    replace(status, status="failed", message=FORGOTTEN, entity_id=None),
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
