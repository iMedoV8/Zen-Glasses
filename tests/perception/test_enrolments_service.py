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
