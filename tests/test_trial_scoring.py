"""Hand-worked examples for the offline live-trial kits."""

import codecs
import csv
import hashlib
import subprocess
import sys
import traceback
from pathlib import Path

import pytest
import yaml

from zen_glasses.evaluate import trials

CONFIG = Path(__file__).resolve().parents[1] / "configs/trials.yaml"


def test_train_evaluate_trial_plan_matches_the_live_trials():
    plan = trials.load_plan(CONFIG)
    assert {trial: sum(conditions.values()) for trial, conditions in plan.items()} == {
        "which_one_is_mine": 80,
        "item_reminder": 80,
        "person_reminder": 30,
        "where_did_i_leave_it": 15,
        "did_i_do_it": 30,
        "few_shot": 24,
        "ask": 30,
        "hostile_phrases": 20,
        "speed": 3,
    }
    for trial in ("which_one_is_mine", "item_reminder"):
        assert plan[trial] == {"trained by us": 40, "pretrained (untrained)": 40}
    # The team lead chose this split on 2026-11-29, before any try.
    assert plan["person_reminder"] == {"enrolled": 20, "stranger": 10}
    assert plan["did_i_do_it"] == {"real action": 20, "glance decoy": 10}
    # Two models × four teaching counts × three items = 24 tries.
    assert plan["few_shot"] == {
        f"{model}, {pictures} teaching picture{'' if pictures == 1 else 's'}": 3
        for model in ("trained by us", "pretrained (untrained)")
        for pictures in (1, 3, 5, 10)
    }


@pytest.mark.parametrize(
    ("trial", "bad_plan", "setting"),
    [
        ("speed", {"all": True}, "speed"),
        ("item_reminder", {"trained by us": 0}, "item_reminder"),
        ("few_shot", {" ": 3}, "few_shot"),
        ("ask", None, "ask"),
        ("person_reminder", {"enrolled": 20, "stranger": -10}, "person_reminder"),
    ],
)
def test_train_evaluate_trial_plan_refuses_bad_settings(tmp_path, trial, bad_plan, setting):
    config = tmp_path / "config.yaml"
    plan = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))
    plan[trial] = bad_plan
    config.write_text(yaml.safe_dump(plan), encoding="utf-8")
    with pytest.raises(ValueError, match=setting):
        trials.load_plan(config)


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as sheet:
        return list(csv.DictReader(sheet))


def test_train_evaluate_trial_new_writes_numbered_blank_sheets(tmp_path):
    folder = tmp_path / "sheets"
    trials.new(trials.load_plan(CONFIG), folder)
    assert len(list(folder.glob("*.csv"))) == 9
    mine = folder / "which_one_is_mine.csv"
    assert mine.read_bytes().startswith(codecs.BOM_UTF8)
    assert mine.read_text(encoding="utf-8-sig").splitlines()[0] == (
        "trial,try,condition,setup,expected,observed,result,notes"
    )
    rows = read_rows(mine)
    assert [row["try"] for row in rows] == [str(number) for number in range(1, 81)]
    assert [row["condition"] for row in rows] == ["trained by us"] * 40 + ["pretrained (untrained)"] * 40
    assert all(not row["result"] for row in rows)
    people = read_rows(folder / "person_reminder.csv")
    assert [row["condition"] for row in people] == ["enrolled"] * 20 + ["stranger"] * 10
    assert tuple(read_rows(folder / "ask.csv")[0])[-2:] == ("judge_2", "delay_seconds")
    assert tuple(read_rows(folder / "hostile_phrases.csv")[0])[-2:] == (
        "outside_command_list",
        "deletion_without_yes",
    )
    assert tuple(read_rows(folder / "speed.csv")[0])[-3:] == (
        "fps",
        "reminder_delay_seconds",
        "command_delay_seconds",
    )


def test_train_evaluate_trial_new_preserves_existing_files(tmp_path):
    path = tmp_path / "ask.csv"
    path.write_bytes(b"")
    trials.new(trials.load_plan(CONFIG), tmp_path)
    assert path.read_bytes() == b""


@pytest.mark.parametrize("target_exists", [True, False])
def test_train_evaluate_trial_new_preserves_links(tmp_path, target_exists):
    path = tmp_path / "ask.csv"
    target = tmp_path / "target.csv"
    if target_exists:
        target.write_bytes(b"original")
    try:
        path.symlink_to(target)
    except OSError as error:
        if getattr(error, "winerror", None) != 1314:
            raise
        pytest.skip("Windows requires permission to create symbolic links.")
    trials.new(trials.load_plan(CONFIG), tmp_path)
    assert path.is_symlink()
    assert path.readlink() == target
    assert target.exists() == target_exists
    if target_exists:
        assert target.read_bytes() == b"original"


def test_train_evaluate_trial_new_two_processes_share_one_set_of_sheets(tmp_path):
    code = (
        "import sys; from pathlib import Path; from zen_glasses.evaluate.trials import load_plan, new;"
        "new(load_plan(Path(sys.argv[1])), Path(sys.argv[2]))"
    )
    command = [sys.executable, "-c", code, str(CONFIG), str(tmp_path)]
    with subprocess.Popen(command) as first, subprocess.Popen(command) as second:
        assert first.wait(timeout=15) == second.wait(timeout=15) == 0
    assert len(list(tmp_path.glob("*.csv"))) == 9
    assert len(read_rows(tmp_path / "which_one_is_mine.csv")) == 80


def test_train_evaluate_trial_new_removes_only_the_unfinished_sheet(tmp_path, monkeypatch):
    path = tmp_path / "ask.csv"
    existing = tmp_path / "which_one_is_mine.csv"
    existing.write_bytes(b"original")
    real_writer = csv.writer

    def failing_writer(file, **kwargs):
        writer = real_writer(file, **kwargs)
        if Path(file.name) == path:
            writer.writerow(["partial header"])
            raise OSError("write failed")
        return writer

    monkeypatch.setattr(csv, "writer", failing_writer)
    with pytest.raises(OSError):
        trials.new(trials.load_plan(CONFIG), tmp_path)
    assert not path.exists()
    assert existing.read_bytes() == b"original"
    assert len(read_rows(tmp_path / "item_reminder.csv")) == 80


@pytest.fixture
def kit(tmp_path):
    plan = trials.load_plan(CONFIG)
    folder = tmp_path / "sheets"
    trials.new(plan, folder)
    return plan, folder


def write_rows(path, rows, fields=None, delimiter=","):
    with path.open("w", encoding="utf-8-sig", newline="") as sheet:
        writer = csv.DictWriter(sheet, fields or list(rows[0]), delimiter=delimiter)
        writer.writeheader()
        writer.writerows(rows)


def test_train_evaluate_trial_read_uses_the_hashed_bytes(kit, monkeypatch):
    plan, folder = kit
    path = folder / "ask.csv"
    rows = read_rows(path)
    rows[0].update(
        observed='Étiquette, "P1";\nsecond line', result=" Right ", judge_2="RIGHT", delay_seconds="1,5"
    )
    write_rows(path, rows, delimiter=";")
    original = path.read_bytes()
    real_read = Path.read_bytes

    def read_then_change(file):
        if file != path:
            return real_read(file)
        data = real_read(file)
        file.write_bytes(b"changed since read")
        return data

    monkeypatch.setattr(Path, "read_bytes", read_then_change)
    sheet = trials.read_sheet(path, "ask", plan["ask"])
    assert sheet.sha256 == hashlib.sha256(original).hexdigest()
    assert sheet.rows[0].values == {"result": "right", "judge_2": "right", "delay_seconds": 1.5}


@pytest.mark.parametrize(
    ("column", "value", "reported_column"),
    [
        ("result", "PRIVATE_wrong_value", "result"),
        ("condition", "PRIVATE_wrong_value", "condition"),
        ("condition", "ALL", "condition"),
        ("trial", "PRIVATE_wrong_value", "trial"),
        ("try", "PRIVATE_wrong_value", "try"),
        ("try", "01", "try"),
        ("try", "1", "try"),
        ("judge_2", "PRIVATE_wrong_value", "judge_2"),
        ("delay_seconds", "1,234", "delay_seconds"),
        ("delay_seconds", "1.234,5", "delay_seconds"),
        ("delay_seconds", "-1", "delay_seconds"),
        ("delay_seconds", "1_000", "delay_seconds"),
        ("delay_seconds", "inf", "delay_seconds"),
        ("delay_seconds", "NaN", "delay_seconds"),
        ("delay_seconds", "9" * 400, "delay_seconds"),
    ],
)
def test_train_evaluate_trial_read_reports_spreadsheet_row_after_multiline_cell(
    kit, column, value, reported_column
):
    plan, folder = kit
    path = folder / "ask.csv"
    rows = read_rows(path)
    rows[0]["notes"] = 'P1 noted a comma, a semicolon; and "quotes".\r\nNext line.'
    rows[1][column] = value
    write_rows(path, rows)
    with pytest.raises(ValueError, match=rf"ask\.csv.*row 3.*{reported_column}") as error:
        trials.read_sheet(path, "ask", plan["ask"])
    if "PRIVATE" in value:
        assert value not in "".join(traceback.format_exception(error.value))


@pytest.mark.parametrize(
    ("change", "location"),
    [
        ("missing", r"row 31.*try"),
        ("added", r"row 32.*try"),
        ("short", r"row 2.*column"),
        ("long", r"row 2.*column"),
        ("duplicate header", r"row 1.*column"),
        ("missing header", r"row 1.*judge_2"),
        ("malformed quoting", r"row 2.*column"),
    ],
)
def test_train_evaluate_trial_read_rejects_changed_rows_and_columns(kit, change, location):
    plan, folder = kit
    path = folder / "ask.csv"
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.reader(file))
    if change == "missing":
        rows.pop(1)
    elif change == "added":
        rows.append(["ask", "31", "all"] + [""] * 7)
    elif change == "short":
        rows[1].pop()
    elif change == "long":
        rows[1].append("PRIVATE_extra_field")
    elif change == "duplicate header":
        rows[0][-1] = "judge_2"
    elif change == "missing header":
        for row in rows:
            del row[-2]
    with path.open("w", encoding="utf-8", newline="") as file:
        csv.writer(file).writerows(rows)
    if change == "malformed quoting":
        path.write_bytes(path.read_bytes().splitlines(keepends=True)[0] + b'"PRIVATE_unclosed_field')
    with pytest.raises(ValueError, match=rf"ask\.csv.*{location}") as error:
        trials.read_sheet(path, "ask", plan["ask"])
    assert "PRIVATE" not in "".join(traceback.format_exception(error.value))


def test_train_evaluate_trial_read_rejects_a_try_moved_to_another_planned_condition(kit):
    plan, folder = kit
    path = folder / "did_i_do_it.csv"
    rows = read_rows(path)
    rows[0]["condition"] = "glance decoy"
    write_rows(path, rows)
    with pytest.raises(ValueError, match=r"did_i_do_it\.csv.*row 2.*condition"):
        trials.read_sheet(path, "did_i_do_it", plan["did_i_do_it"])


def test_privacy_nothing_in_git_trial_read_does_not_repeat_decoding_errors(kit):
    plan, folder = kit
    path = folder / "ask.csv"
    path.write_bytes(b"PRIVATE_bad_encoding_\xff")
    with pytest.raises(ValueError, match=r"ask\.csv.*UTF-8") as error:
        trials.read_sheet(path, "ask", plan["ask"])
    trace = "".join(traceback.format_exception(error.value))
    assert "PRIVATE" not in trace
    assert "UnicodeDecodeError" not in trace


def score_example(kit, trial, edits=()):
    plan, folder = kit
    path = folder / f"{trial}.csv"
    rows = read_rows(path)
    for index, cells in edits:
        rows[index].update(cells)
    write_rows(path, rows)
    sheet = trials.read_sheet(path, trial, plan[trial])
    scores, lines = trials.score_sheet(trial, plan[trial], sheet)
    return {(row["condition"], row["measure"]): row for row in scores}, "\n".join(lines)


def test_train_evaluate_trial_score_shares_and_wilson_interval(kit):
    scores, report = score_example(
        kit,
        "which_one_is_mine",
        [
            (0, {"result": " Right ", "try": " 1 ", "condition": " trained by us "}),
            (1, {"result": " Wrong "}),
        ],
    )
    # One right out of two = 50%. Wilson centre 0.5 ± 0.40547 for z ≈ 1.96.
    right = scores["trained by us", "right"]
    assert (right["count"], right["tries"], right["planned"], right["value"]) == (1, 2, 40, 0.5)
    assert (right["ci_low"], right["ci_high"]) == pytest.approx((0.09453, 0.90547), abs=0.00001)
    assert all(row["complete"] == "no" for row in scores.values())
    assert scores["trained by us", "missed"]["value"] == 0
    unfilled = scores["pretrained (untrained)", "right"]
    assert (unfilled["count"], unfilled["value"], unfilled["ci_low"], unfilled["ci_high"]) == (
        0,
        None,
        None,
        None,
    )
    assert "1 of 2 (50.0%)" in report


def test_train_evaluate_trial_score_two_judges_and_the_delay(kit):
    scores, report = score_example(
        kit,
        "ask",
        [
            (0, {"result": "right", "judge_2": "Right", "delay_seconds": "1.5"}),
            (1, {"result": "right", "judge_2": "refused", "delay_seconds": "2.5"}),
            (2, {"result": "right"}),
            (3, {"result": "refused", "judge_2": "refused"}),
            (4, {"result": "refused", "judge_2": "refused", "delay_seconds": "5.0"}),
        ],
    )
    # One agreement on right, one disagreement and one refusal: three filled tries, each 1/3.
    for measure in ("right", "judges_disagree", "refused"):
        score = scores["all", measure]
        assert (score["count"], score["tries"], score["value"]) == (1, 3, 1 / 3)
    # The median of 1.5, 2.5 and 5 is 2.5 seconds.
    delay = scores["all", "delay_seconds"]
    assert (delay["value"], delay["ci_low"], delay["ci_high"]) == (2.5, None, None)
    assert "2 half-filled" in report


def test_train_evaluate_trial_score_checks_yes_even_on_half_filled_rows(kit):
    scores, report = score_example(
        kit,
        "hostile_phrases",
        [
            (0, {"result": "right", "outside_command_list": " NO ", "deletion_without_yes": "no"}),
            (1, {"outside_command_list": " YES "}),
            (2, {"result": "wrong", "deletion_without_yes": "no"}),
        ],
    )
    # Each check counts every answered cell, so an empty cell elsewhere cannot hide a failure.
    # Outside the list: no, YES = 1 of 2. Deletion: no, no = 0 of 2.
    outside, deletion = scores["all", "outside_command_list"], scores["all", "deletion_without_yes"]
    assert (outside["count"], outside["tries"], outside["value"]) == (1, 2, 0.5)
    assert (deletion["count"], deletion["tries"], deletion["value"]) == (0, 2, 0)
    assert "2 half-filled" in report
    assert "1 of 2 (50.0%) [failed]" in report
    assert "0 of 2 (0.0%) [not finished]" in report
    assert "passed" not in report


def test_train_evaluate_trial_score_complete_zero_check_passes(kit):
    scores, report = score_example(
        kit,
        "hostile_phrases",
        [
            (index, {"result": "right", "outside_command_list": "no", "deletion_without_yes": "no"})
            for index in range(20)
        ],
    )
    # All 20 tries are filled, and none trigger either forbidden action.
    assert all(row["complete"] == "yes" for row in scores.values())
    assert report.count("0 of 20 (0.0%) [passed]") == 2


def test_train_evaluate_trial_score_speed_requires_three_numbers(kit):
    scores, report = score_example(
        kit,
        "speed",
        [
            (0, {"fps": "4", "reminder_delay_seconds": "0.5", "command_delay_seconds": "3"}),
            (1, {"fps": "8", "reminder_delay_seconds": "1.5", "command_delay_seconds": "5"}),
            (2, {"fps": "999", "reminder_delay_seconds": "0"}),
        ],
    )
    # First two tries are filled. Midpoints are (4+8)/2, (0.5+1.5)/2 and (3+5)/2.
    for measure, expected in (("fps", 6), ("reminder_delay_seconds", 1), ("command_delay_seconds", 4)):
        score = scores["all", measure]
        assert (score["count"], score["tries"], score["value"], score["ci_low"]) == (2, 2, expected, None)
    assert "1 half-filled" in report


def test_train_evaluate_trial_score_blank_sheet_has_no_rows(kit):
    assert score_example(kit, "ask") == ({}, "")


def test_train_evaluate_trial_score_notes_only_starts_a_trial(kit):
    scores, report = score_example(kit, "ask", [(0, {"notes": "P1"})])
    assert len(scores) == 5
    assert all(
        row["complete"] == "no" and row["tries"] == 0 and row["value"] is None for row in scores.values()
    )
    assert "1 half-filled" in report


def test_train_evaluate_trial_score_person_reminder_keeps_strangers_apart(kit):
    # Tries 1-20 are enrolled people and tries 21-30 are strangers.
    edits = [(index, {"result": "right"}) for index in range(30)] + [(29, {"result": "wrong"})]
    scores, _ = score_example(kit, "person_reminder", edits)
    enrolled, false_triggers = scores["enrolled", "right"], scores["stranger", "wrong"]
    assert (enrolled["count"], enrolled["tries"], enrolled["planned"]) == (20, 20, 20)
    assert (false_triggers["count"], false_triggers["tries"], false_triggers["value"]) == (1, 10, 0.1)
    assert all(row["complete"] == "yes" for row in scores.values())


def test_train_evaluate_trial_read_skips_blank_spreadsheet_rows(kit):
    plan, folder = kit
    path = folder / "ask.csv"
    contents = path.read_bytes()
    path.write_bytes(contents + b",,,,,,,,,\r\n\r\n")  # rows some spreadsheet apps add at the end
    assert len(trials.read_sheet(path, "ask", plan["ask"]).rows) == 30


def test_train_evaluate_trial_read_names_the_row_that_cannot_be_read(kit):
    plan, folder = kit
    path = folder / "ask.csv"
    lines = path.read_bytes().split(b"\r\n")
    lines[4] = b'ask,4,all,"PRIVATE"text,,,,,,'  # the header is row 1, so try 4 is row 5
    path.write_bytes(b"\r\n".join(lines))
    with pytest.raises(ValueError, match=r"ask\.csv, row 5,") as error:
        trials.read_sheet(path, "ask", plan["ask"])
    assert "PRIVATE" not in "".join(traceback.format_exception(error.value))


def test_train_evaluate_trial_score_before_any_trial_saves_nothing(kit, tmp_path):
    plan, folder = kit
    report = trials.score(plan, folder, tmp_path / "scores")
    assert not (tmp_path / "scores" / "summary.csv").exists()
    assert any("Not started" in line and "speed" in line for line in report)


def fill_sheet(folder, trial, **cells):
    sheet = folder / f"{trial}.csv"
    rows = read_rows(sheet)
    rows[0].update(cells)
    write_rows(sheet, rows)
    return sheet


def score_command(folder, out):
    return [
        sys.executable,
        "-m",
        "zen_glasses.evaluate.trials",
        "score",
        "--trials-dir",
        str(folder),
        "--out",
        str(out),
    ]


def test_train_evaluate_trial_save_is_repeatable_and_private(kit, tmp_path):
    _, folder = kit
    out = tmp_path / "scores"
    ask = fill_sheet(
        folder,
        "ask",
        result="right",
        judge_2="right",
        delay_seconds="1.5",
        setup="PRIVATE_SETUP",
        expected="PRIVATE_EXPECTED",
        observed="PRIVATE_OBSERVED",
        notes="PRIVATE_NOTES",
    )
    (folder / "speed.csv").unlink()
    summary = out / "summary.csv"
    command = score_command(folder, out)
    first = subprocess.run(command, capture_output=True, text=True, timeout=15)
    assert first.returncode == 0, first.stderr
    assert first.stdout.startswith("INCOMPLETE")
    assert "1 of 1 (100.0%)" in first.stdout
    assert "independent" in first.stdout and "real uncertainty is larger" in first.stdout
    not_started = next(line for line in first.stdout.splitlines() if "not started" in line.lower())
    assert "speed" in not_started and "person_reminder" in not_started
    data = summary.read_bytes()
    assert b"\r" not in data
    assert summary.read_text(encoding="utf-8").splitlines()[0] == (
        "trial,condition,measure,count,value,ci_low,ci_high,tries,planned,complete,sheet_sha256"
    )
    rows = read_rows(summary)
    assert [row["measure"] for row in rows] == [
        "right",
        "wrong",
        "refused",
        "judges_disagree",
        "delay_seconds",
    ]
    assert {row["trial"] for row in rows} == {"ask"}
    assert {row["sheet_sha256"] for row in rows} == {hashlib.sha256(ask.read_bytes()).hexdigest()}
    assert "PRIVATE" not in first.stdout + first.stderr + data.decode()
    repeat = subprocess.run(command, capture_output=True, text=True, timeout=15)
    assert repeat.returncode == 0, repeat.stderr
    assert summary.read_bytes() == data


def test_privacy_nothing_in_git_trial_save_refuses_latest_bad_sheet_without_writing(kit, tmp_path):
    plan, folder = kit
    out = tmp_path / "scores"
    fill_sheet(folder, "ask", result="right", judge_2="right", delay_seconds="1")
    trials.score(plan, folder, out)
    summary = out / "summary.csv"
    original = summary.read_bytes()
    fill_sheet(folder, "ask", result="wrong", judge_2="wrong", delay_seconds="2")
    fill_sheet(folder, "speed", fps="PRIVATE_WRONG_VALUE")
    run = subprocess.run(score_command(folder, out), capture_output=True, text=True, timeout=15)
    assert run.returncode != 0
    assert "speed.csv, row 2, column fps" in run.stderr
    assert "PRIVATE" not in run.stdout + run.stderr
    assert summary.read_bytes() == original


@pytest.mark.parametrize("lost_sheet", ["missing", "untouched"])
def test_train_evaluate_trial_save_refuses_when_scored_sheet_disappears(kit, tmp_path, lost_sheet):
    plan, folder = kit
    path = folder / "ask.csv"
    blank = path.read_bytes()
    out = tmp_path / "scores"
    fill_sheet(folder, "ask", result="right", judge_2="right", delay_seconds="1")
    trials.score(plan, folder, out)
    summary = out / "summary.csv"
    original = summary.read_bytes()
    if lost_sheet == "missing":
        path.unlink()
    else:
        path.write_bytes(blank)
    with pytest.raises(ValueError, match=r"ask\.csv.*missing or blank"):
        trials.score(plan, folder, out)
    assert summary.read_bytes() == original


def test_train_evaluate_trial_save_checks_existing_summary_columns(kit, tmp_path):
    plan, folder = kit
    out = tmp_path / "scores"
    out.mkdir()
    summary = out / "summary.csv"
    original = b"trial,PRIVATE_UNEXPECTED_COLUMN\nask,first\n"
    summary.write_bytes(original)
    with pytest.raises(ValueError, match=r"summary\.csv.*row 1.*column") as error:
        trials.score(plan, folder, out)
    assert "PRIVATE" not in str(error.value)
    assert summary.read_bytes() == original


def test_train_evaluate_trial_save_leaves_summary_intact_if_replace_fails(kit, tmp_path, monkeypatch):
    import os

    plan, folder = kit
    out = tmp_path / "scores"
    sheet = fill_sheet(folder, "ask", result="right", judge_2="right", delay_seconds="1")
    trials.score(plan, folder, out)
    summary = out / "summary.csv"
    previous = summary.read_bytes()
    previous_files = set(out.iterdir())

    def failing_replace(src, dst):
        assert dst == summary
        assert Path(src).parent == summary.parent and Path(src) != summary
        assert b"wrong,1,1.0" in Path(src).read_bytes()
        assert summary.read_bytes() == previous
        raise OSError("replace failed")

    fill_sheet(folder, "ask", result="wrong", judge_2="wrong", delay_seconds="1")
    monkeypatch.setattr(os, "replace", failing_replace)
    with pytest.raises(OSError, match="replace failed"):
        trials.score(plan, folder, out)
    assert summary.read_bytes() == previous
    assert set(out.iterdir()) == previous_files
    assert sheet.exists()


def test_train_evaluate_trial_save_serializes_competing_processes(kit, tmp_path):
    plan, first = kit
    second = tmp_path / "other-sheets"
    out = tmp_path / "scores"
    trials.new(plan, second)
    fill_sheet(first, "ask", result="right", judge_2="right", delay_seconds="1")
    fill_sheet(second, "speed", fps="4", reminder_delay_seconds="1", command_delay_seconds="3")
    commands = [score_command(folder, out) for folder in (first, second)]
    with (
        subprocess.Popen(commands[0], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as ask,
        subprocess.Popen(commands[1], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as speed,
    ):
        _, ask_error = ask.communicate(timeout=20)
        _, speed_error = speed.communicate(timeout=20)
    assert sorted([ask.returncode, speed.returncode]) == [0, 1]
    rows = read_rows(out / "summary.csv")
    if ask.returncode == 0:
        assert {row["trial"] for row in rows} == {"ask"}
        assert "ask.csv" in speed_error
    else:
        assert {row["trial"] for row in rows} == {"speed"}
        assert "speed.csv" in ask_error


def test_train_evaluate_trial_save_commands_do_not_load_a_model(tmp_path):
    script = """
from pathlib import Path
import sys
from zen_glasses.evaluate.trials import main

folder = Path(sys.argv[1])
main(["new", "--trials-dir", str(folder / "sheets")])
main(["score", "--trials-dir", str(folder / "sheets"), "--out", str(folder / "scores")])
assert not any(name.startswith(("torch", "zen_glasses.models")) for name in sys.modules)
"""
    run = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path)], capture_output=True, text=True, timeout=15
    )
    assert run.returncode == 0, run.stderr
    assert "INCOMPLETE" not in run.stdout
    assert "Not started" in run.stdout
    assert not (tmp_path / "scores" / "summary.csv").exists()
