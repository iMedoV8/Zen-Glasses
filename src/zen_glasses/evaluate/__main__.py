"""Evaluate a saved run, or use the prototype's validation baselines."""

import argparse
from pathlib import Path

from zen_glasses.evaluate.baselines import evaluate_config
from zen_glasses.evaluate.final import evaluate_final
from zen_glasses.evaluate.reports import (
    check_can_save_test,
    compare_saved_test,
    output_directory,
    save_evaluation,
)
from zen_glasses.evaluate.runs import RecordedRun

METRIC_NAMES = {
    "recall_at_1": "Recall@1",
    "recall_at_5": "Recall@5",
    "map_at_r": "MAP@R",
    "lookalike_recall_at_1": "Lookalike Recall@1",
    "recall_at_1_difference": "Recall@1 difference",
}


def _interval(low, high):
    return "unavailable" if low is None else f"[{low:.4f}, {high:.4f}]"


def _print_report(report):
    split = "TEST SET" if report["is_test"] else "validation"
    print(f"{split} | {report['test_set']} | {report['run']} | trained_by: {report['trained_by']}")
    print(f"Protocol: {report['protocol']} | Dropped queries: {report['dropped']}")
    for row in report["metrics"]:
        metric = METRIC_NAMES[row["metric"]]
        value = "unavailable" if row["value"] is None else f"{row['value']:.4f}"
        products = _interval(row["ci_low"], row["ci_high"])
        pictures = _interval(row["ci_low_pictures"], row["ci_high_pictures"])
        print(
            f"{metric} {value} | {row['products']} products, {row['queries']} queries | "
            f"95% CI over products (decides): {products} | 95% CI over pictures: {pictures}"
        )
    if "verdict" in report:
        print(f"{report['metrics'][-1]['run']} | {report['verdict']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group()
    inputs.add_argument("--run", type=Path, help="folder with training metadata and scores")
    inputs.add_argument("--config", type=Path, help="run the prototype baselines on validation")
    parser.add_argument("--split", choices=("val", "test"), default="val")
    parser.add_argument("--final", action="store_true", help="record and score an allowed test-set use")
    parser.add_argument("--data-dir", type=Path, help="local copy of the run's dataset")
    parser.add_argument("--out", type=Path, help="folder for ladder_summary.csv")
    parser.add_argument("--against", type=Path, help="compare with another run's saved evaluation")
    args = parser.parse_args(argv)

    is_test = args.split == "test"
    if args.run is None and (is_test or args.final or any((args.data_dir, args.out, args.against))):
        parser.error("The config command only scores validation. Use --run for toolkit options.")
    if is_test and not args.final and not args.against:
        parser.error("The test split needs --final. To compare two saved test results, use --against.")
    if args.final and args.against:
        parser.error("Score first with --final. Then compare the saved results with --against alone.")
    if args.final and not is_test:
        parser.error("--final requires --split test.")
    if args.against and args.against.resolve() == args.run.resolve():
        parser.error("Cannot compare a run against the same run.")

    try:
        if args.run is None:
            evaluate_config(args.config or "configs/prototype.yaml")
            return
        run = RecordedRun(args.run, data_dir=args.data_dir)
        out = output_directory(run, args.out)
        if is_test and not args.final:
            _print_report(compare_saved_test(run, args.against, out=out))
            return
        if is_test:
            check_can_save_test(run, out=out)
            scored = evaluate_final(run)
        else:
            scored = run.reproduce_validation()
        report = save_evaluation(run, scored, out=out, is_test=is_test, against=args.against)
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(str(error)) from None

    _print_report(report)
    print(f"Saved evaluation in {run.path / 'eval' / scored.name}")
    print(f"Updated {out / 'ladder_summary.csv'}")


if __name__ == "__main__":
    main()
