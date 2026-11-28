"""Export a model package from the command line.

# the untrained model (from a rung 1 run):
uv run python -m zen_glasses.export --config configs/rung1.yaml
# the model we trained (zen-ft), checked against rung 1's validation score:
uv run python -m zen_glasses.export --config configs/rung8.yaml --name zen-ft --baseline runs/rung1
"""

import argparse
from pathlib import Path

from zen_glasses.common import load_config
from zen_glasses.export.package import export_frozen, export_trained


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--config", required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--name", help="package name for a trained model, for example zen-ft")
    parser.add_argument("--baseline", type=Path, help="the rung 1 run folder a trained model must beat")
    args = parser.parse_args()
    if (args.name is None) != (args.baseline is None):
        raise SystemExit("A trained export needs both --name and --baseline.")
    try:
        cfg = load_config(args.config)
        if args.name:
            folder = export_trained(cfg, name=args.name, baseline_run=args.baseline, out=args.out)
        else:
            folder = export_frozen(cfg, out=args.out)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None
    print(f"Exported model package to {folder}")


if __name__ == "__main__":
    main()
