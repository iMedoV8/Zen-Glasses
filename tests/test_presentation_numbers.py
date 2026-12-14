import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "presentation/tools/export_numbers.py"
HEADER = (
    "rung,test_set,metric,value,ci_low,ci_high,run,"
    "ci_low_pictures,ci_high_pictures,trained_by,products,queries"
)
VALIDATION_HEADER = (
    "rung,settings,backbone,trained_by,val_split,val_recall_at_1,val_recall_at_5,queries,config,run,commit,"
    "device,note"
)


def export(out, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--out", str(out), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )


def read_numbers(out):
    raw = out.read_bytes()
    assert b"\r" not in raw
    prefix = b"window.ZEN_NUMBERS = "
    assert raw.startswith(prefix) and raw.endswith(b";\n")
    data = json.loads(raw[len(prefix) : -2])
    assert raw == prefix + json.dumps(data, indent=2, sort_keys=True).encode() + b";\n"
    return data


def test_train_evaluate_exports_csv_values_and_provenance(tmp_path):
    results = tmp_path / "input"
    results.mkdir()
    (results / "ladder_summary.csv").write_text(
        HEADER + "\n"
        "1,sop_v1/val,recall_at_1,0.2,0.1,0.3,rung1-dinov2,,,pretrained,4,10\n"
        "1,sop_v1/val,recall_at_1,0.762042062,0.745819644,0.777380015,rung1,,,pretrained,4,10\n"
        "1,sop_v1/val,recall_at_1_difference,0.562042062,0.5,0.6,rung1 vs rung1-dinov2,"
        ",,pretrained vs pretrained,4,10\n"
        "1,sop_v1/val,map_at_r,0.6543219,,,rung1,,,pretrained,4,10\n"
        "2,sop_v1/val,recall_at_1,0.2,0.1,0.3,rung2-dinov2,,,pretrained,4,10\n"
        "9,sop_v1/val,recall_at_1,1,1,1,rung9,,,pretrained,4,10\n"
        "foo,sop_v1/val,recall_at_1,1,1,1,rungfoo,,,pretrained,4,10\n",
        encoding="utf-8",
    )
    (results / "ladder_validation.csv").write_text("rung,val_recall_at_1\n0,0.9\n", encoding="utf-8")
    (results / "moved.csv").write_text(
        HEADER + "\n6,core50_v1/check,recall_at_1,0.6789541,0.6,0.7,rung6,,,trained by us,5,20\n",
        encoding="utf-8",
    )
    out = tmp_path / "deck/data/numbers.js"
    run = export(out, "--results", str(results))
    warning = (run.stdout + run.stderr).lower()
    assert "duplicate" in warning and "rung1" in warning
    assert "9" in warning and "foo" in warning
    data = read_numbers(out)
    assert data["sources"] == [
        "results/ladder_summary.csv",
        "results/ladder_validation.csv",
        "results/moved.csv",
    ]
    assert set(data["rungs"]) == set("012345678")
    for rung in "0234578":
        assert data["rungs"][rung] == {"measured": False, "trained_by": None, "scores": {}, "differences": {}}
    rung1 = data["rungs"]["1"]
    assert rung1["measured"] and rung1["trained_by"] == "pretrained"
    assert set(rung1["scores"]["sop_v1/val"]) == {"recall_at_1", "map_at_r"}
    assert rung1["scores"]["sop_v1/val"]["recall_at_1"]["row"] == 3
    assert rung1["differences"]["sop_v1/val"]["recall_at_1_difference"]["row"] == 4
    rung6 = data["rungs"]["6"]
    assert rung6["measured"] and rung6["trained_by"] == "trained by us"
    assert rung6["scores"]["core50_v1/check"]["recall_at_1"]["row"] == 2

    for rung, record in data["rungs"].items():
        for table in ("scores", "differences"):
            for test_set, metrics in record[table].items():
                for metric, entry in metrics.items():
                    path = results / Path(entry["source"]).name
                    lines = path.read_text(encoding="utf-8").splitlines()
                    row = next(csv.DictReader([lines[0], lines[entry["row"] - 1]]))
                    assert (row["rung"], row["test_set"], row["metric"]) == (rung, test_set, metric)
                    for key in ("value", "ci_low", "ci_high"):
                        assert entry[key] == (round(float(row[key]), 6) if row[key] else None)
                    assert entry["queries"] == int(row["queries"])
                    assert entry["run"] == row["run"]

    first = out.read_bytes()
    export(out, "--results", str(results))
    assert out.read_bytes() == first


def test_train_evaluate_exports_real_rung1_result(tmp_path):
    out = tmp_path / "numbers.js"
    export(out)
    result = read_numbers(out)["rungs"]["1"]["scores"]["sop_v1/val"]["recall_at_1"]
    assert result["value"] == 0.762042
    assert result["source"] == "results/ladder_summary.csv"
    assert result["row"] == 3


def test_train_evaluate_exports_validation_gaps_with_provenance(tmp_path):
    results = tmp_path / "input"
    results.mkdir()
    (results / "ladder_summary.csv").write_text(
        HEADER + "\n1,sop_v1/val,recall_at_1,0.762042062,0.74,0.78,rung1,,,pretrained,4,10\n",
        encoding="utf-8",
    )
    (results / "ladder_validation.csv").write_text(
        VALIDATION_HEADER + "\n"
        "1,frozen,dinov3_small,validation,sop_v1/val,0.76,0.85,10,config,runs/rung1,commit,cpu,main row\n"
        "1,frozen,dinov2_small,compare,sop_v1/val,0.6,0.7,10,config,runs/rung1-DINOv2,commit,cpu,other\n"
        "2,probe,dinov3_small,compare,sop_v1/val,0.8,0.9,10,config,runs/rung2,commit,cpu,Comparison\n"
        "3,trained,dinov3_small,trained by us,sop_v1/val,0.82,,10,config,runs/rung3,commit,cpu,"
        '"Validation note, with a comma\nand a second line"\n'
        "4,trained,dinov3_small,comparison label,sop_v1/val,0.8,0.9,10,config,runs/rung4,commit,cpu,DINOv2\n",
        encoding="utf-8",
    )
    out = tmp_path / "numbers.js"
    export(out, "--results", str(results))
    first = out.read_bytes()
    rungs = read_numbers(out)["rungs"]

    assert rungs["1"]["trained_by"] == "pretrained"
    rung1_scores = rungs["1"]["scores"]["sop_v1/val"]
    assert rung1_scores["recall_at_1"]["value"] == 0.762042
    assert rung1_scores["recall_at_1"]["ci_low"] == 0.74
    assert rung1_scores["recall_at_1"]["source"] == "results/ladder_summary.csv"
    assert rung1_scores["recall_at_5"]["value"] == 0.85
    assert rung1_scores["recall_at_5"]["source"] == "results/ladder_validation.csv"
    assert rungs["2"]["measured"] is False and rungs["4"]["measured"] is False

    assert rungs["3"]["measured"] is True
    assert rungs["3"]["trained_by"] == "trained by us"
    assert rungs["3"]["scores"]["sop_v1/val"] == {
        "recall_at_1": {
            "value": 0.82,
            "ci_low": None,
            "ci_high": None,
            "queries": 10,
            "run": "runs/rung3",
            "source": "results/ladder_validation.csv",
            "row": 5,
            "note": "Validation note, with a comma\nand a second line",
        },
    }
    export(out, "--results", str(results))
    assert out.read_bytes() == first


def test_train_evaluate_leaves_out_ambiguous_validation_metrics(tmp_path):
    (tmp_path / "ladder_validation.csv").write_text(
        VALIDATION_HEADER + "\n"
        "6,trained,dinov3_small,trained by us,sop_v1/val,0.8,0.9,10,config,runs/rung6,commit,cpu,first\n"
        "6,trained,dinov3_small,trained by us,sop_v1/val,0.7,,10,config,runs/rung6_other,commit,cpu,second\n",
        encoding="utf-8",
    )
    out = tmp_path / "numbers.js"
    result = export(out, "--results", str(tmp_path))
    assert "ambiguous" in result.stderr.lower() and "recall_at_1" in result.stderr
    assert "runs/rung6" in result.stderr and "runs/rung6_other" in result.stderr
    record = read_numbers(out)["rungs"]["6"]
    assert record["measured"] is True
    assert set(record["scores"]["sop_v1/val"]) == {"recall_at_5"}


def test_train_evaluate_exports_real_validation_scores(tmp_path):
    out = tmp_path / "numbers.js"
    export(out)
    rungs = read_numbers(out)["rungs"]
    for rung, split, expected in (("4", "sop_v1/val", 0.9141), ("6", "core50_v1/moved", 0.5957)):
        result = rungs[rung]["scores"][split]["recall_at_1"]
        assert result["value"] == expected
        assert result["source"] == "results/ladder_validation.csv"
        assert result["ci_low"] is None and result["ci_high"] is None


@pytest.mark.parametrize(
    ("rung", "runs", "winner", "ambiguous"),
    [
        pytest.param(
            6, ["rung6_last2_tuned_wise050", "rung6-dinov2", "rung6 vs rung5"], 0, False, id="sole-winner"
        ),
        pytest.param(6, ["rung6_last2_tuned_wise050", "rung6_full"], None, True, id="ambiguous"),
        pytest.param(1, ["rung1-dinov2", "rung1 vs rung0"], None, False, id="comparison-only"),
        pytest.param(1, ["rung1-dinov2", "rung1_main", "rung1"], 2, False, id="exact-wins"),
    ],
)
def test_train_evaluate_chooses_only_unambiguous_main_scores(tmp_path, rung, runs, winner, ambiguous):
    results = tmp_path / "input"
    results.mkdir()
    for index, run in enumerate(runs):
        (results / f"scores-{index}.csv").write_text(
            HEADER + f"\n{rung},core50_v1/check,recall_at_1,0.{index + 1},0,1,{run},,,trained by us,5,10\n",
            encoding="utf-8",
        )
    out = tmp_path / "numbers.js"
    result = export(out, "--results", str(results))
    record = read_numbers(out)["rungs"][str(rung)]
    if winner is None:
        assert record["measured"] is False and record["scores"] == {}
    else:
        assert record["measured"] is True
        score = record["scores"]["core50_v1/check"]["recall_at_1"]
        assert score["run"] == runs[winner]
        assert score["source"] == f"results/scores-{winner}.csv" and score["row"] == 2
        assert score["value"] == (winner + 1) / 10
    if ambiguous:
        assert "ambiguous" in result.stderr.lower()
        assert all(run in result.stderr for run in runs)


DETAIL_HEADER = (
    "rung,version,kind,val_recall_at_1,moved_recall_at_1,best_epoch,seed,run,commit,trained_by,note"
)


def test_presentation_exports_rung_details_with_provenance(tmp_path):
    results = tmp_path / "input"
    results.mkdir()
    (results / "ladder_validation.csv").write_text(VALIDATION_HEADER + "\n", encoding="utf-8")
    (results / "rung5_losses.csv").write_text(
        DETAIL_HEADER + "\n"
        "5,triplet,loss,0.9118,,8,0,rung5_triplet_tuned,e836563,pretrained backbone; trained by us,winner\n"
        "5,arcface,loss,0.8078,,19,0,rung5_arcface_tuned,e836563,pretrained backbone; trained by us,one\n",
        encoding="utf-8",
    )
    (results / "rung6_styles.csv").write_text(
        DETAIL_HEADER + "\n"
        "6,full + LLRD,style,0.92876526,0.45463744,,0,rung6_full_llrd_tuned,aeba432,trained by us,one run\n",
        encoding="utf-8",
    )
    (results / "rung0_log.csv").write_text(
        "epoch,loss,val_recall_at_1,val_recall_at_5,lr_head,epoch_seconds\n0,,0.2096,0.33,0.001,\n1,0.06,0.2944,0.45,0.001,3\n",
        encoding="utf-8",
    )
    out = tmp_path / "numbers.js"
    export(out, "--results", str(results))
    first = out.read_bytes()
    details = read_numbers(out)["details"]

    assert [row["version"] for row in details["rung5"]] == ["triplet", "arcface"]
    triplet = details["rung5"][0]
    assert triplet["val_recall_at_1"] == 0.9118 and triplet["moved_recall_at_1"] is None
    assert triplet["best_epoch"] == 8 and triplet["kind"] == "loss"
    assert triplet["source"] == "results/rung5_losses.csv" and triplet["row"] == 2
    assert triplet["trained_by"] == "pretrained backbone; trained by us"
    style = details["rung6"][0]
    assert (style["val_recall_at_1"], style["moved_recall_at_1"]) == (0.928765, 0.454637)
    assert style["best_epoch"] is None and style["row"] == 2
    assert details["curves"]["0"] == {"source": "results/rung0_log.csv", "points": [[0, 0.2096], [1, 0.2944]]}
    export(out, "--results", str(results))
    assert out.read_bytes() == first


def test_presentation_exports_real_rung_details(tmp_path):
    out = tmp_path / "numbers.js"
    export(out)
    details = read_numbers(out)["details"]
    losses = {row["version"]: row for row in details["rung5"]}
    assert set(losses) == {"contrastive", "triplet", "multi-similarity", "ArcFace", "SupCon"}
    assert losses["triplet"]["val_recall_at_1"] == 0.9118
    styles = {row["version"]: row for row in details["rung6"]}
    assert styles["full + LLRD"]["val_recall_at_1"] == 0.928765
    assert styles["full + LLRD"]["moved_recall_at_1"] == 0.454637
    assert {row["kind"] for row in details["rung6"]} == {"style", "blend"}
    for row in details["rung5"] + details["rung6"]:
        assert "trained by us" in row["trained_by"] or "pretrained" in row["trained_by"]
    assert details["curves"]["0"]["points"][-1][1] > 0 and details["curves"]["3"]["points"]


def test_presentation_exports_rung_recipes_from_configs(tmp_path):
    out = tmp_path / "numbers.js"
    export(out)
    data = read_numbers(out)
    recipes, configs = data["recipes"], data["configs"]
    assert set(recipes) == {str(n) for n in range(9)}
    assert recipes["4"] == "configs/rung4_tuned.yaml"
    assert recipes["5"] == "configs/rung5/triplet_tuned.yaml"
    assert recipes["6"] == "configs/rung6/last2_tuned.yaml"
    for path in recipes.values():
        assert configs[path] == yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
    assert configs["configs/rung0.yaml"]["backbone"] == {"name": "resnet18", "pretrained": False}
    assert configs["configs/rung4_tuned.yaml"]["training"]["miner"] == "batch_hard"
    llrd = configs["configs/rung6/full_llrd_tuned.yaml"]["training"]["llrd"]
    assert llrd == pytest.approx(0.6822315744137133)
    assert configs["configs/rung7.yaml"]["training"]["epochs"] == 8
    assert configs["configs/rung8.yaml"]["init_from"] == "runs/rung7"
    rung4 = data["runs"]["4:sop_v1/val"]
    assert rung4["config"] == "configs/rung4_tuned.yaml" and rung4["commit"] and rung4["device"]
    assert rung4["source"] == "results/ladder_validation.csv" and rung4["row"] > 1
    assert {path for path in configs if path.startswith("configs/rung5/")} == {
        f"configs/rung5/{name}_tuned.yaml"
        for name in ("arcface", "contrastive", "multi_similarity", "supcon", "triplet")
    }
    assert len([path for path in configs if path.startswith("configs/rung6/")]) == 10


def test_presentation_exports_split_sizes(tmp_path):
    out = tmp_path / "numbers.js"
    export(out)
    splits = read_numbers(out)["splits"]
    for split in ("train", "val", "test"):
        lines = (ROOT / f"splits/sop_v1/{split}.txt").read_text(encoding="utf-8").split()
        entry = splits[f"splits/sop_v1/{split}.txt"]
        assert entry["pictures"] == len(lines)
        assert entry["products"] == len({Path(line).stem.rsplit("_", 1)[0] for line in lines})
    test = (ROOT / "splits/core50_v1/test.txt").read_text(encoding="utf-8").split()
    entry = splits["splits/core50_v1/test.txt"]
    assert entry["pictures"] == len(test)
    assert entry["sessions"] == sorted({line.split("/")[0] for line in test}, key=lambda s: int(s[1:]))
    assert entry["objects"] == len({line.split("/")[1] for line in test})
    check = (ROOT / "splits/core50_v1/check.txt").read_text(encoding="utf-8").split()
    assert splits["splits/core50_v1/check.txt"]["sessions"] == sorted({line.split("/")[0] for line in check})
    assert splits["splits/backgrounds_v1/kept.txt"]["pictures"] == len(
        (ROOT / "splits/backgrounds_v1/kept.txt").read_text(encoding="utf-8").split()
    )
    assert splits["splits/pods_v1/objects.txt"]["pictures"] > 0
    counts = json.loads((ROOT / "splits/backgrounds_v1/counts.json").read_text(encoding="utf-8"))
    assert splits["splits/backgrounds_v1/counts.json"] == counts
