# Quickstart: check task 101 by hand

1. `make check`: all tests pass, including `test_config_check`, `test_backbones`, `test_embedder` and `test_repeat_run_records`.
2. `make smoke`: still passes, under 5 minutes.
3. `cat runs/fake/metadata.json`: shows the config, seed 42, the commit, `versions`, the device and `splits` with three fingerprints.
4. Copy `configs/fake.yaml` to a scratch file and change `miner: batch_hard` to `miner: random`. Running `uv run python -m zen_glasses.train --config <that file>` stops at once with "not built yet (task 103)".
5. Change `margin` to `marign` in the scratch file: it stops at once and names `marign`.
