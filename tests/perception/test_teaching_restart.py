from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from test_teaching import MID, begin, set_view

from zen_glasses.memory.store import MemoryStore


@pytest.mark.parametrize("replacement", ["same", "changed", "added", "corrupt", "unreadable", "all missing"])
def test_reliable_demo_twice_teaching_restores_current_fingerprints(
    tmp_path, teaching_pipeline, sharp_picture, replacement, capsys
):
    from zen_glasses.api.startup import restore_items
    from zen_glasses.perception.gallery import Gallery

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    begin(pipeline, "bottle")
    examples = []
    for view in range(2):
        set_view(pipeline, view)
        examples.append(pipeline.process(sharp_picture).teaching.example)
    set_view(pipeline, 0)
    trained = pipeline.models["trained"]
    frozen = pipeline.models["untrained"]
    old_key = trained.model_key
    exceptional = "private bottle name"
    if replacement == "added":
        examples = [(jpeg, {old_key: vectors[old_key]}) for jpeg, vectors in examples]

    start = datetime(2026, 11, 29, tzinfo=UTC)
    with MemoryStore(tmp_path, clock=lambda: start) as store:
        entity = store.save_examples(exceptional, "bottle", None, examples)
        original_rows = store.example_rows(entity.id)
        paths = sorted({row["closeup_path"] for row in original_rows})
        if replacement == "corrupt":
            damaged = [b"short", np.array([0, 0], dtype="<f4").tobytes()]
            for path, blob in zip(paths, damaged, strict=True):
                store._db.execute(
                    "UPDATE example SET fingerprint = ? WHERE closeup_path = ? AND model_key = ?",
                    (blob, path, old_key),
                )
        if replacement in {"changed", "unreadable", "all missing"}:
            trained.model_key = "new trained model"
        if replacement in {"unreadable", "all missing"}:
            (tmp_path / paths[0]).write_bytes(b"damaged JPEG")
        if replacement == "all missing":
            (tmp_path / paths[1]).unlink()

    for model in pipeline.models.values():
        model.gallery = Gallery(2)
        model.embedder.crops.clear()
    restarted = type(pipeline)(detector, pipeline.models)
    with MemoryStore(tmp_path, clock=lambda: start + timedelta(days=100)) as store:
        restore_items(store, restarted)
        rows = store.example_rows(entity.id)
        assert store.get_entity(entity.id).name == exceptional
        if replacement == "same":
            assert not trained.embedder.crops and not frozen.embedder.crops
        if replacement in {"changed", "corrupt"}:
            assert len(trained.embedder.crops) == 2
            assert all(
                row["fingerprint"] == bytes.fromhex("0000803f00000000")
                for row in rows
                if row["model_key"] == trained.model_key
            )
        if replacement == "changed":
            assert old_key not in {row["model_key"] for row in rows}
        if replacement == "added":
            assert len(frozen.embedder.crops) == 2
            assert len(rows) == 4
        if replacement in {"unreadable", "all missing"}:
            assert sum(row["model_key"] == old_key for row in rows) == 2
            assert len(trained.embedder.crops) == (0 if replacement == "all missing" else 1)
        if replacement == "all missing":
            assert all(not len(model.gallery._entities) for model in pipeline.models.values())
        else:
            matches = [restarted.process(sharp_picture).items[0].label for _ in range(3)]
            assert matches == [None, None, exceptional]
    out = capsys.readouterr().out
    assert "close-up" in out
    assert exceptional not in out
    assert "damaged JPEG" not in out


def test_mine_model_switch_startup_damaged_row_and_write_failure_do_not_hide_other_items(
    tmp_path, teaching_pipeline, sharp_picture, monkeypatch
):
    from zen_glasses.api.startup import restore_items

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    begin(pipeline, "bottle")
    example = pipeline.process(sharp_picture).teaching.example
    with MemoryStore(tmp_path) as store:
        first = store.save_examples("Bottle 1", "bottle", None, [example])
        second = store.save_examples("Bottle 2", "bottle", None, [example])
        trained = pipeline.models["trained"]
        trained.model_key = "new weights"

        def fail_save(*args, **kwargs):
            raise OSError("private close-up name")

        monkeypatch.setattr(store, "save_rebuilt_examples", fail_save)
        restore_items(store, pipeline)
        assert set(trained.gallery._entities) == {first.id, second.id}
        assert {row["model_key"] for row in store.example_rows(first.id)} == {"trained-key", "frozen-key"}


def test_mine_model_switch_startup_rejects_empty_model_key(tmp_path, teaching_pipeline, sharp_picture):
    from zen_glasses.api.startup import restore_items

    pipeline, detector = teaching_pipeline
    detector.boxes = [("bottle", MID)]
    begin(pipeline, "bottle")
    with MemoryStore(tmp_path) as store:
        store.save_examples("Bottle", "bottle", None, [pipeline.process(sharp_picture).teaching.example])
        model = pipeline.models["trained"]
        model.model_key = ""
        model.embedder.crops.clear()
        restore_items(store, pipeline)
        assert not model.embedder.crops
        assert not len(model.gallery._entities)
