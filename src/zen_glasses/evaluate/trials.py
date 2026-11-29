"""Make and score the private CSV sheets for the live trials."""

import argparse
import csv
import hashlib
import io
import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import yaml

from zen_glasses.evaluate.intervals import wilson_interval
from zen_glasses.evaluate.locking import lock_folder, write_atomic

ROOT = Path(__file__).resolve().parents[3]
PLAN_PATH = ROOT / "configs/trials.yaml"
TRIALS = (
    "which_one_is_mine",
    "item_reminder",
    "person_reminder",
    "where_did_i_leave_it",
    "did_i_do_it",
    "few_shot",
    "ask",
    "hostile_phrases",
    "speed",
)
SUMMARY_COLUMNS = (
    "trial",
    "condition",
    "measure",
    "count",
    "value",
    "ci_low",
    "ci_high",
    "tries",
    "planned",
    "complete",
    "sheet_sha256",
)
WILSON_WARNING = (
    "The Wilson interval treats tries as independent. "
    "With the same few items or people, the real uncertainty is larger."
)
COLUMNS = ("trial", "try", "condition", "setup", "expected", "observed", "result", "notes")
EXTRA_COLUMNS = {
    "ask": ("judge_2", "delay_seconds"),
    "hostile_phrases": ("outside_command_list", "deletion_without_yes"),
    "speed": ("fps", "reminder_delay_seconds", "command_delay_seconds"),
}
RESULTS = ("right", "wrong", "missed")
ASK_RESULTS = ("right", "wrong", "refused")
Plan = dict[str, dict[str, int]]


@dataclass
class TrialRow:
    condition: str
    started: bool
    values: dict[str, str | float | None]


@dataclass
class Sheet:
    rows: list[TrialRow]
    sha256: str


def _valid_conditions(conditions):
    return (
        isinstance(conditions, dict)
        and bool(conditions)
        and all(
            isinstance(label, str)
            and bool(label)
            and label == label.strip()
            and type(count) is int
            and count > 0
            for label, count in conditions.items()
        )
    )


def load_plan(path: Path = PLAN_PATH) -> Plan:
    try:
        settings = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError):
        raise ValueError("Could not read the plan in trials.yaml.") from None
    if not isinstance(settings, dict):
        raise ValueError("trials.yaml: expected a mapping of trials.")
    plan = {}
    for trial in TRIALS:
        conditions = settings.get(trial)
        if not _valid_conditions(conditions):
            raise ValueError(f"trials.yaml: {trial} needs named conditions and positive whole-number counts.")
        plan[trial] = conditions
    if settings.keys() != plan.keys():
        raise ValueError("trials.yaml: unexpected trial setting.")
    return plan


def _planned_conditions(conditions):
    return [condition for condition, count in conditions.items() for _ in range(count)]


def _columns(trial):
    return COLUMNS + EXTRA_COLUMNS.get(trial, ())


def _create_sheet(path, trial, conditions):
    try:
        sheet = path.open("x", encoding="utf-8-sig", newline="")
    except FileExistsError:
        return

    identity = None
    try:
        with sheet:
            identity = os.fstat(sheet.fileno())
            columns = _columns(trial)
            writer = csv.writer(sheet, lineterminator="\r\n")
            writer.writerow(columns)
            for number, condition in enumerate(_planned_conditions(conditions), 1):
                writer.writerow([trial, number, condition] + [""] * (len(columns) - 3))
    except BaseException:
        if identity is not None:
            try:
                if os.path.samestat(identity, path.lstat()):
                    path.unlink()
            except FileNotFoundError:
                pass
        raise


def new(plan: Plan, folder: Path):
    folder.mkdir(parents=True, exist_ok=True)
    for trial, conditions in plan.items():
        _create_sheet(folder / f"{trial}.csv", trial, conditions)


def _sheet_error(path, number, column, message):
    return ValueError(f"{path.name}, row {number}, column {column}: {message}")


def _csv_reader(path, data, delimiter=None):
    try:
        contents = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError(f"{path.name}: save the CSV as UTF-8.") from None
    buffer = io.StringIO(contents, newline="")
    if delimiter is None:
        header = buffer.readline()
        delimiter = ";" if header.count(";") > header.count(",") else ","
        buffer.seek(0)
    return csv.reader(buffer, delimiter=delimiter, strict=True), delimiter


def _checked_records(path, reader, columns):
    number = 1
    try:
        header = next(reader, [])
        if len(header) != len(set(header)):
            raise _sheet_error(path, number, "(headers)", "a header name is repeated.")
        for column in columns:
            if column not in header:
                raise _sheet_error(path, number, column, "required header is missing.")
        if len(header) != len(columns):
            raise _sheet_error(path, number, "(headers)", "unexpected header.")
        number = 2
        # Count records, not text lines. A quoted cell can span several lines.
        for fields in reader:
            # Some spreadsheet apps add blank rows. A missing try is still refused.
            if any(field.strip() for field in fields):
                if len(fields) != len(header):
                    raise _sheet_error(path, number, "(row)", "wrong number of cells.")
                yield number, {key: value.strip() for key, value in zip(header, fields, strict=True)}
            number += 1
    except csv.Error:
        raise _sheet_error(path, number, "(row)", "invalid CSV.") from None


def _read_number(value, delimiter, path, number, column):
    if delimiter == ";":
        value = value.replace(",", ".")
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        parsed = float(value)
        if math.isfinite(parsed):
            return parsed
    raise _sheet_error(path, number, column, "expected a finite, non-negative decimal number.")


def _scoring_values(cells, trial, delimiter, path, number):
    extras = EXTRA_COLUMNS.get(trial, ())
    columns = extras if trial == "speed" else ("result", *extras)
    results = ASK_RESULTS if trial == "ask" else RESULTS
    values = {}
    for column in columns:
        value = cells[column].casefold()
        if not value:
            values[column] = None
        elif column in ("result", "judge_2"):
            if value not in results:
                raise _sheet_error(path, number, column, f"expected {' / '.join(results)}.")
            values[column] = value
        elif column in EXTRA_COLUMNS["hostile_phrases"]:
            if value not in ("yes", "no"):
                raise _sheet_error(path, number, column, "expected yes or no.")
            values[column] = value
        else:
            values[column] = _read_number(value, delimiter, path, number, column)
    if trial == "speed" and cells["result"]:
        raise _sheet_error(path, number, "result", "leave this cell empty for speed.")
    return values


def read_sheet(path: Path, trial: str, conditions: dict[str, int]) -> Sheet:
    data = path.read_bytes()
    reader, delimiter = _csv_reader(path, data)
    columns = _columns(trial)
    remaining = {
        str(number): condition for number, condition in enumerate(_planned_conditions(conditions), 1)
    }
    rows = []
    for number, cells in _checked_records(path, reader, columns):
        if cells["trial"] != trial:
            raise _sheet_error(path, number, "trial", "does not match this sheet.")
        attempt = cells["try"]
        if attempt not in remaining:
            raise _sheet_error(path, number, "try", "unplanned or repeated try number.")
        condition = remaining.pop(attempt)
        started = any(cells[column] for column in columns[3:])
        if cells["condition"] != condition:
            raise _sheet_error(path, number, "condition", "does not match the planned try.")
        values = _scoring_values(cells, trial, delimiter, path, number)
        rows.append(TrialRow(condition, started, values))
    if remaining:
        raise _sheet_error(path, len(rows) + 2, "try", f"planned try {next(iter(remaining))} is missing.")
    return Sheet(rows, hashlib.sha256(data).hexdigest())


def _outcome(trial, values):
    result = values["result"]
    if trial == "ask" and result != values["judge_2"]:
        return "judges_disagree"
    return result


def _measure_row(fields, measure, count, *, numbers=None):
    total = fields["tries"]
    interval = None
    value = None
    if total:
        if numbers is None:
            value = count / total
            interval = wilson_interval(count, total)
        else:
            value = median(numbers)
    low, high = interval or (None, None)
    return dict(fields, measure=measure, count=count, value=value, ci_low=low, ci_high=high)


def _measure_text(row, status=None):
    suffix = f" [{status}]" if status else ""
    label = f"  {row['condition']} | {row['measure']}"
    if row["ci_low"] is not None:
        return (
            f"{label}: {row['count']} of {row['tries']} ({row['value']:.1%}){suffix}, "
            f"95% interval {row['ci_low']:.1%} to {row['ci_high']:.1%}"
        )
    if row["value"] is None:
        return f"{label}: 0 of 0 filled tries{suffix}"
    return f"{label}: median {row['value']:g} ({row['count']} filled tries)"


def _check_status(count, complete):
    if count:
        return "failed"
    return "passed" if complete else "not finished"


def score_sheet(trial: str, conditions: dict[str, int], sheet: Sheet):
    started = [row for row in sheet.rows if row.started]
    if not started:
        return [], []

    filled = [row for row in started if None not in row.values.values()]
    half_filled = [row for row in started if None in row.values.values()]
    complete = len(filled) == len(sheet.rows)
    lines = [f"{trial}: {len(filled)} of {len(sheet.rows)} filled in, {len(half_filled)} half-filled."]
    rows = []
    outcomes = ASK_RESULTS + ("judges_disagree",) if trial == "ask" else RESULTS
    checks = EXTRA_COLUMNS["hostile_phrases"] if trial == "hostile_phrases" else ()
    medians = {"ask": ("delay_seconds",), "speed": EXTRA_COLUMNS["speed"]}.get(trial, ())
    for condition, planned in conditions.items():
        values = [row.values for row in filled if row.condition == condition]
        answers = [row.values for row in started if row.condition == condition]
        fields = {
            "trial": trial,
            "condition": condition,
            "tries": len(values),
            "planned": planned,
            "complete": "yes" if complete else "no",
            "sheet_sha256": sheet.sha256,
        }
        if trial != "speed":
            counts = Counter(_outcome(trial, value) for value in values)
            for outcome in outcomes:
                row = _measure_row(fields, outcome, counts[outcome])
                rows.append(row)
                lines.append(_measure_text(row))
        for check in checks:
            # Count every answer, so an empty cell elsewhere in the row cannot hide a failure.
            checked = [value[check] for value in answers if value[check] is not None]
            row = _measure_row({**fields, "tries": len(checked)}, check, checked.count("yes"))
            rows.append(row)
            lines.append(_measure_text(row, _check_status(row["count"], complete)))
        for measure in medians:
            row = _measure_row(fields, measure, len(values), numbers=[value[measure] for value in values])
            rows.append(row)
            lines.append(_measure_text(row))
    return rows, lines


def _previous_trials(path, plan):
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return set()
    reader, _ = _csv_reader(path, data, delimiter=",")
    started = set()
    for number, row in _checked_records(path, reader, SUMMARY_COLUMNS):
        trial = row["trial"]
        if trial not in plan:
            raise _sheet_error(path, number, "trial", "unknown trial in the existing summary.")
        started.add(trial)
    return started


def score(plan: Plan, folder: Path, out: Path):
    summary = out / "summary.csv"
    rows, report, not_started = [], [], []
    out.mkdir(parents=True, exist_ok=True)
    with lock_folder(out):
        previous = _previous_trials(summary, plan)
        for trial, conditions in plan.items():
            path = folder / f"{trial}.csv"
            try:
                sheet = read_sheet(path, trial, conditions)
            except FileNotFoundError:
                trial_rows, lines = [], []
            else:
                trial_rows, lines = score_sheet(trial, conditions, sheet)
            if trial_rows:
                rows.extend(trial_rows)
                report.extend(lines)
            elif trial in previous:
                raise ValueError(
                    f"{path.name} is missing or blank. Restore the scored sheet before scoring again."
                )
            else:
                not_started.append(trial)

        if rows:
            buffer = io.StringIO(newline="")
            writer = csv.DictWriter(buffer, fieldnames=SUMMARY_COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
            write_atomic(summary, buffer.getvalue())
            report.append(f"Saved {summary}")

    if any(row["complete"] == "no" for row in rows):
        report.insert(0, "INCOMPLETE")
    if not_started:
        report.append("Not started: " + ", ".join(not_started))
    return [*report, WILSON_WARNING]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("new", "score"))
    parser.add_argument(
        "--config", type=Path, default=PLAN_PATH, help="Trial plan (default: configs/trials.yaml)"
    )
    parser.add_argument(
        "--trials-dir", type=Path, default=ROOT / "trials", help="Private sheet folder (default: trials/)"
    )
    parser.add_argument(
        "--out", type=Path, default=ROOT / "results/trials", help="Summary folder (default: results/trials/)"
    )
    args = parser.parse_args(argv)
    try:
        plan = load_plan(args.config)
        if args.command == "new":
            new(plan, args.trials_dir)
            print(f"Trial sheets are ready in {args.trials_dir}. Use codes such as P1, never names.")
        else:
            print("\n".join(score(plan, args.trials_dir, args.out)))
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    except OSError:
        parser.exit(
            1, "Could not read or write a trial file. Check folder permissions and close open CSVs.\n"
        )


if __name__ == "__main__":
    main()
