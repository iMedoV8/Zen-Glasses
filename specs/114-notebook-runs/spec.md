# Feature Specification: Run the ladder in Kaggle, Colab and on the Legion laptop

**Feature Branch**: `task/114-notebook-runs` · **Feature folder**: `specs/114-notebook-runs` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: The team lead, 2026-11-28: "write the Kaggle and the Colab [notebooks], any testing, any training code", and "we can test on my Legion laptop, which has 6 GB VRAM and 32 GB RAM". This finishes the notebook half of quick test "Training time" (Phase 1.1) and changes [Decision 11 (where training runs)](../../docs/design.md#decisions) to add the Legion laptop.

## In short

Two notebooks that run unchanged in Kaggle and in Colab: one times a training step on the notebook's GPU (no data, random pixels), the other trains one ladder rung from a chosen commit and config and packs the run folder for download. Plus a short guide for training on the team lead's Legion laptop (an NVIDIA GPU). One small code fix comes with it: bf16 mixed precision is used only on GPUs that support it natively; the free Kaggle and Colab GPUs (T4, P100) do not, so there the run trains in full precision and records that bf16 was skipped.

**Words used here**:
- **Notebook**: a page of Python cells that runs on a free cloud GPU for a few hours (Kaggle, Colab).
- **bf16**: a 16-bit number format that halves memory and speeds up training on newer NVIDIA GPUs (compute capability 8.0 or higher, such as RTX 30 and 40 series). Older GPUs only emulate it, slowly.
- **Secret**: a value (here a read-only GitHub token) stored by the notebook service and read by code, never typed into a cell.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Time one step in a notebook (Priority: P1)

1. **Given** a Kaggle or Colab notebook with a GPU, **When** the team lead opens `notebooks/timing.ipynb` and runs all cells, **Then** it prints the GPU name, and seconds per step and minutes per SOP epoch for DINOv3-small (last 2 blocks, and all of it), DINOv2-small (last 2 blocks) and ResNet-18 from scratch, in full precision and, if the GPU supports it natively, in bf16. A case that runs out of GPU memory prints "did not fit" instead of stopping the notebook.
2. **Given** no GPU is switched on, **When** it runs, **Then** the first code cell stops with a message saying how to switch the GPU on.

### User Story 2 - Train one rung in a notebook (Priority: P1)

1. **Given** a GPU notebook, a GitHub token saved as the secret `GITHUB_TOKEN`, and SOP available (Kaggle: an attached private dataset; Colab: Google Drive), **When** the team lead sets `COMMIT` and `CONFIG` in the first cell and runs all cells, **Then** the notebook clones the repository at that commit, removes the token from the clone, installs our package on top of the notebook's own GPU PyTorch at the versions in `uv.lock`, links SOP to `datasets/sop`, runs the rung (training, or a settings search when `MODE` is set), and writes `run-<run_name>.zip` with the run folder where it can be downloaded.
2. **Given** the clone, **When** it finishes, **Then** the commit actually checked out is printed, so it can be compared with `metadata.json`.

### User Story 3 - Train on the Legion laptop (Priority: P2)

1. **Given** the Legion laptop with an NVIDIA driver, **When** the team lead follows the guide in `docs/README.md`, **Then** PyTorch with CUDA is installed into the project environment and `uv run --no-sync python -m zen_glasses.train --config …` trains on `cuda` (the run's `metadata.json` says `cuda`).

### Edge Cases

- The committed notebooks hold no outputs and no tokens; a test checks it.
- Only random pixels (timing) or SOP (training) go to a notebook; never faces, voices or headset clips.
- A GPU without native bf16 trains in full precision and the run record says bf16 was skipped.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-ladder` | [docs/requirements.md §13](../../docs/requirements.md#13-training-and-evaluation) | User Stories 2 and 3 (where the rungs run) |
| `privacy-nothing-in-git` | [docs/requirements.md](../../docs/requirements.md) | Edge cases; `tests/test_notebooks.py` |

- **FR-001**: `notebooks/timing.ipynb` as in User Story 1.
- **FR-002**: `notebooks/train_rung.ipynb` as in User Story 2.
- **FR-003**: `autocast_context` uses bf16 only when `torch.cuda.is_bf16_supported(including_emulation=False)`.
- **FR-004**: A test checks both notebooks: valid notebook files, no outputs or execution counts, no token-like text, every code cell is valid Python (lines starting with `%` or `!` aside), and the training notebook's pinned versions equal `uv.lock`.
- **FR-005**: The README gets "Training in a notebook" and "Training on the Legion laptop"; Decision 11 adds the Legion laptop; `docs/system.md` §2 lists `notebooks/`.

## Success Criteria *(mandatory)*

- **SC-001**: New tests pass; existing tests unchanged; `make check`, `make smoke`, `make security` pass.
- **SC-002**: Not testable here, and said so in the pull request: the notebooks on a real Kaggle or Colab GPU, and the Legion guide on the Legion.
