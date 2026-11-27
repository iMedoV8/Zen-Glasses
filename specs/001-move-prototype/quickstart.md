# Quickstart: check the move by hand

> **In short.** The steps a reviewer runs to see that the move works. The commands are in [contracts/cli.md](contracts/cli.md).

1. `make setup`: installs everything from `uv.lock`.
2. `make check`: lint, formatting and all tests pass, including the new unit tests and `test_data_fake_set`.
3. `time make smoke`: finishes in under 5 minutes and prints a score table whose methods are labelled "stand-in". Then `git status` shows no changed or new tracked files.
4. `ls runs/fake/`: shows `metadata.json`, `best.pt`, `log.csv`, `summary.csv` and the galleries. `metadata.json` holds the commit and seed 42.
5. `uv run python -m zen_glasses.train.animation --config configs/fake.yaml` writes `runs/fake/watch_it_learn.gif`.
6. `uv run streamlit run app/app.py`, then open `http://localhost:8501/?config=configs/fake.yaml`: the page loads, with three tabs and no error.
7. `make security`: no leaks found.
8. Run steps 1–3 again with the network off after step 1: smoke still passes (nothing is downloaded).
