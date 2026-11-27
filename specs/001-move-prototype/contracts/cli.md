# Commands: Move the prototype in

> **In short.** The commands this task provides. Later tasks build on these names, so they are a contract.

| Command | What it does | Options |
|---|---|---|
| `uv run python scripts/make_fake_data.py` | Makes fake recordings for sessions s1–s4 and a walk-through video | `--out DIR` (default `data_fake/raw`) |
| `uv run python -m zen_glasses.data.crop --config C` | Recordings → crops | `--no-detect` (centre crop), `--min-conf F` (default 0.05) |
| `uv run python -m zen_glasses.train --config C` | Trains the prototype model; writes the run folder | — |
| `uv run python -m zen_glasses.evaluate --config C` | Scores baselines A, B and ours | `--split {val,test}` (default `val`) |
| `uv run python -m zen_glasses.train.animation --config C` | Writes the "watch it learn" animation | — |
| `uv run python -m zen_glasses.perception.video_memory VIDEO OBJECT_ID --config C` | "Where did I last see it?" in one video (needs the detector) | — |
| `uv run streamlit run app/app.py` | The lab app; open `http://localhost:8501/?config=configs/fake.yaml` | `?config=` query parameter, as in the prototype |
| `make smoke` | make fake data → crop `--no-detect` → train → evaluate, with `configs/fake.yaml` | — |

Exit code 0 on success. A failure ends with a non-zero code and a plain message.
