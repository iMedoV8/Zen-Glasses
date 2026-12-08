"""Score finished runs on the moved-item check (Decision 24, training for moved items).

The gallery is CORe50's teaching list (10 pictures of each of the 50 objects, all from one
session); the queries are the same objects in the check session, a different place. Rungs 6, 7
and 8 choose their winner by the average of SOP validation Recall@1 and this Recall@1.

    uv run python -m zen_glasses.evaluate.moved_item --run runs/<name> [--run runs/<other>]

For each run it writes ``moved_item.json`` next to the run. SOP validation Recall@1 comes from
the run's ``scores.json``; for a blended model (``blend.json``, no training record) or with
``--score-sop-val`` it is computed again from the run's own SOP validation list. This is a
validation score: it never opens a test list.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from zen_glasses import common
from zen_glasses.data.core50 import DATA_DIR, SPLIT_DIR, TEST_SESSIONS, draw_sessions
from zen_glasses.data.splits import read_split_file
from zen_glasses.evaluate.intervals import bootstrap_intervals
from zen_glasses.evaluate.metrics import recall_at_k_leave_one_out
from zen_glasses.evaluate.retrieval import gallery
from zen_glasses.models.embedding import load_trained
from zen_glasses.train.records import git_commit

TEACH = SPLIT_DIR / "teach.txt"
SOP_DIR = common.ROOT / "datasets/sop"
CHECK = SPLIT_DIR / "check.txt"


def _sha256(path: Path) -> str:
    with Path(path).open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def check_lists(*lists: Path) -> None:
    """Refuse a test list by name or by a picture from a test session."""
    for path in lists:
        path = Path(path)
        if path.name == "test.txt":
            raise ValueError(f"{path}: the moved-item check never opens a test list")
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and line.strip().split("/", 1)[0] in TEST_SESSIONS:
                raise ValueError(f"{path}: lists a picture from test session {line.split('/', 1)[0]}")


def score_moved_item(model, image_size, device, *, data_dir=DATA_DIR, teach=TEACH, check=CHECK) -> dict:
    """Recall@1, Recall@5, MAP@R and the object interval of Recall@1 on the moved-item check."""
    check_lists(teach, check)
    gallery_crops = read_split_file(teach, data_dir, "core50_object")
    queries = read_split_file(check, data_dir, "core50_object")
    if {c.path for c in gallery_crops} & {c.path for c in queries}:
        raise ValueError("The gallery contains query pictures.")
    draw = draw_sessions(0)
    if {c.session for c in gallery_crops} != set(draw["teach"]) or {c.session for c in queries} != set(
        draw["check"]
    ):
        raise ValueError(
            "The gallery must come from the teaching session and the queries from the check session."
        )
    memory = common.embed_images(model, [c.path for c in gallery_crops], image_size, device)
    embeddings = common.embed_images(model, [c.path for c in queries], image_size, device)
    labels = [c.object_id for c in queries]
    result = gallery(embeddings, np.asarray(labels), memory, [c.object_id for c in gallery_crops])
    hits = [q.hit_at_1 for q in result.queries]
    interval = bootstrap_intervals(hits, labels).products
    return {
        "recall_at_1": float(np.mean(hits)),
        "recall_at_5": float(np.mean([q.hit_at_5 for q in result.queries])),
        "map_at_r": float(np.mean([q.average_precision for q in result.queries])),
        "recall_at_1_object_interval": list(interval) if interval else None,
        "queries": len(queries),
        "gallery_pictures": len(gallery_crops),
        "teach_sha256": _sha256(teach),
        "check_sha256": _sha256(check),
    }


def _run_config(run: Path) -> dict:
    cfg = json.loads((run / "metadata.json").read_text(encoding="utf-8"))["config"]
    return {
        **cfg,
        "data_dir": str((common.ROOT / cfg["data_dir"]).resolve()),
        "objects_by_id": {o["id"]: o for o in cfg.get("objects", [])},
    }


def _sop_source(cfg: dict) -> dict:
    """The run's SOP validation settings: its own val split, or its extra_val (rung 8)."""
    if cfg.get("label_rule") == "sop_product":
        return cfg
    extra = common.extra_val_config(cfg)
    if extra is not None and extra.get("label_rule") == "sop_product":
        return extra
    raise ValueError("The run has no SOP validation list to score.")


def sop_val_recall_at_1(
    run: Path, cfg: dict, model, device, *, recompute: bool, sop_dir: Path = SOP_DIR
) -> tuple[float, str]:
    """SOP validation Recall@1 from scores.json, or computed again (blends and on request).

    A downloaded run records the training computer's folders, so the SOP pictures are read from
    sop_dir on this laptop, and the validation list must match the one the run recorded.
    """
    scores_path = run / "scores.json"
    if not recompute and not (run / "blend.json").exists() and scores_path.is_file():
        scores = json.loads(scores_path.read_text(encoding="utf-8"))
        if cfg.get("label_rule") == "sop_product":
            return float(scores["recall_at_1"]), "scores.json"
        if scores.get("extra_val_name") and _sop_source(cfg) is not cfg:
            return float(scores["extra_val_after"]), "scores.json"
    source = {**_sop_source(cfg), "data_dir": str(Path(sop_dir).resolve())}
    val = source["splits"]["val"]
    if not isinstance(val, str) or Path(val).name == "test.txt":
        raise ValueError("SOP validation must be a list file other than test.txt.")
    metadata = json.loads((run / "metadata.json").read_text(encoding="utf-8"))
    recorded = (
        metadata.get("splits", {}).get("val", {}).get("sha256") if source.get("_extra") is None else None
    )
    if recorded and _sha256(common.ROOT / val) != recorded:
        raise ValueError("The SOP validation list differs from the one the run recorded.")
    crops = common.list_split(source, "val")
    embeddings = common.embed_images(model, [c.path for c in crops], cfg["image_size"], device)
    result = recall_at_k_leave_one_out(embeddings, [c.object_id for c in crops], (1,))
    return float(result["recall_at_1"]), "recomputed"


def score_run(
    run, *, data_dir=DATA_DIR, teach=TEACH, check=CHECK, recompute_sop=False, sop_dir=SOP_DIR
) -> dict:
    run = Path(run).resolve()
    cfg = _run_config(run)
    device = common.pick_device()
    model, checkpoint = load_trained(run, device)
    moved = score_moved_item(
        model, checkpoint["image_size"], device, data_dir=data_dir, teach=teach, check=check
    )
    sop, source = sop_val_recall_at_1(run, cfg, model, device, recompute=recompute_sop, sop_dir=sop_dir)
    record = {
        "run": run.name,
        **moved,
        "sop_val_recall_at_1": sop,
        "sop_val_source": source,
        "mean": (moved["recall_at_1"] + sop) / 2,
        "blend": json.loads((run / "blend.json").read_text()) if (run / "blend.json").exists() else None,
        "commit": git_commit(common.ROOT),
    }
    (run / "moved_item.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return record


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", action="append", required=True, type=Path)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--teach", type=Path, default=TEACH)
    parser.add_argument("--check", type=Path, default=CHECK)
    parser.add_argument("--score-sop-val", action="store_true", help="compute SOP validation again")
    parser.add_argument("--sop-dir", type=Path, default=SOP_DIR, help="the SOP pictures on this laptop")
    args = parser.parse_args(argv)
    rows = [
        score_run(
            run,
            data_dir=args.data_dir,
            teach=args.teach,
            check=args.check,
            recompute_sop=args.score_sop_val,
            sop_dir=args.sop_dir,
        )
        for run in args.run
    ]
    print(f"{'Run':40s} {'Moved R@1':>9s} {'SOP val R@1':>11s} {'Mean':>6s}")
    for row in rows:
        print(
            f"{row['run']:40s} {row['recall_at_1']:9.3f} "
            f"{row['sop_val_recall_at_1']:11.3f} {row['mean']:6.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
