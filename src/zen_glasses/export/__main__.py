"""Export a frozen rung 1 run from the command line."""

import argparse
from pathlib import Path

from zen_glasses.common import load_config
from zen_glasses.export.package import export_frozen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        folder = export_frozen(load_config(args.config), out=args.out)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None
    print(f"Exported frozen model to {folder}")


if __name__ == "__main__":
    main()
