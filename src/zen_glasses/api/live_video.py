"""Connect video jobs to the brain's models and single memory worker."""

from collections.abc import Callable
from datetime import datetime
from functools import partial

import numpy as np

from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.api.startup import PACKAGES, ROOT
from zen_glasses.enrolment.items import ItemEnrolments
from zen_glasses.memory.store import NewVideoSighting, SeenItem
from zen_glasses.perception.pipeline import PerceptionPipeline
from zen_glasses.video.jobs import VideoJobs
from zen_glasses.video.models import NoVideoItems, VideoModels
from zen_glasses.video.search import VideoPicture
from zen_glasses.video.uploads import remove_leftover_uploads

VIDEO_STOP_SECONDS = 2


def load_video_models(pipeline: PerceptionPipeline) -> VideoModels | None:
    from zen_glasses.models.embedder import TorchEmbedder

    # Load the packaged models already available for live use. Injected embedders have no package.
    packages = {
        slot: name
        for slot, name in PACKAGES.items()
        if slot in pipeline.models and isinstance(pipeline.models[slot].embedder, TorchEmbedder)
    }
    return VideoModels.load(ROOT / "artifacts", packages) if packages else None


def save_video_results(
    memory: LiveMemory,
    job_id: str,
    seen_at: datetime,
    model: str,
    pictures: dict[int, VideoPicture],
    check_running: Callable[[], None] | None = None,
) -> None:
    results = []
    for entity_id, picture in pictures.items():
        items = [SeenItem(item.entity_id, item.confidence, item.box) for item in picture.items]
        item = next(item for item in items if item.entity_id == entity_id)
        others = tuple(other for other in items if other.entity_id != entity_id)
        results.append(NewVideoSighting(item, picture.picture, picture.video_time, others))

    def save() -> None:
        if check_running is not None:
            check_running()
        memory.store.save_video_results(job_id, seen_at, model, results)

    # Forget's file sweep must not run between writing a snapshot and committing its row.
    memory.submit(save).result()


def start_video(
    memory: LiveMemory,
    pipeline: PerceptionPipeline | None,
    teaching: ItemEnrolments | None,
    load_models: Callable[[PerceptionPipeline], VideoModels | None],
) -> VideoJobs | None:
    store = memory.store
    # Use the data directory that this store has locked, including when a store is injected.
    directory = store._snapshots._root.with_name("videos")
    remove_leftover_uploads(directory)
    if pipeline is None or teaching is None:
        return None
    models = load_models(pipeline)
    if models is None:
        return None

    def try_pipeline() -> PerceptionPipeline | None:
        # Setting search words can take seconds. The store locks its own reads.
        return models.try_pipeline(store, teaching_busy=teaching.teaching_busy, slot=pipeline.active_slot)

    try:
        try_pipeline()
    except NoVideoItems:
        # The detector has no words to load yet.
        pass
    try:
        pipeline.process(np.zeros((32, 32, 3), dtype=np.uint8))
    finally:
        pipeline.reset_tracks()
    teaching.word_guard = models.word_guard
    return VideoJobs(
        directory,
        try_pipeline,
        save_results_checked=partial(save_video_results, memory),
        create_job=lambda job_id, name: memory.submit(lambda: store.create_video_job(job_id, name)).result(),
        finish_job=lambda job_id: memory.submit(lambda: store.finish_video_job(job_id)),
    )
