# Implementation Plan: Download Stanford Online Products and write its split files

**Branch**: `task/201-sop-splits` | **Date**: 2026-11-28 | **Spec**: [spec.md](spec.md)

## In short

One new module, `data/sop.py`, with a command; one config, `configs/data_sop.yaml`; one test file. The real download (3.08 GB) runs once on the team lead's laptop after the code is merged-ready, and its checksum and the three split files are committed in the same pull request.

## Technical Context

**Language**: Python 3.12, standard library only (`urllib.request` handles `ftp://` and `file://`, `zipfile`, `hashlib`, `random`). **No new dependency.**

**Source** (checked 2026-11-28): the official page <https://cvgl.stanford.edu/projects/lifted_struct/> links `ftp://cs.stanford.edu/cs/cvgl/Stanford_Online_Products.zip`, 3,083,860,082 bytes, last modified 6 December 2016. The page states no licence; the dataset is for research and is cited as Song et al., CVPR 2016. We use it, never redistribute pictures, and commit only path lists.

**Zip layout**: `Stanford_Online_Products/Ebay_train.txt`, `Ebay_test.txt` (header `image_id class_id super_class_id path`; `path` like `bicycle_final/111085122871_0.JPG`) and one folder per super-class. Unpacked so that `datasets/sop/Ebay_train.txt` exists; split lines are the `path` column, which `data/splits.py` already reads (relative paths, product = file-name part before the first underscore).

**Testing**: pytest with a fake SOP zip built in `tmp_path` (a few products, a few tiny JPEGs) and a `file://` URL; network blocked in the test module.

## Constitution Check

| Principle | Check | Status |
|---|---|---|
| II. Tests first | New tests seen failing first | Pass |
| III. Honest experiments | Splits made once, committed, frozen as `sop_v1`; leak test on the committed files | Pass |
| IV. Privacy | SOP holds product photos only; `datasets/` is ignored by git | Pass |
| VI. Simple | Standard library; one module | Pass |

## Privacy and security: rules touched

| Rule (RULES.md) | Touch | Response | Test |
|---|---|---|---|
| Downloads and licences | New dataset download | Official URL only (in the config), size and sha256 checked; licence status written above | `test_data_sop_download_checks_sha256` |
| Hostile files (think like an attacker) | A zip can carry `../` or absolute paths | `safe_extract` refuses any entry that would land outside `datasets/sop/` | `test_security_upload_checks_hostile_zip` |
| Nothing personal in git | Split files are committed | Paths only, no pictures; `datasets/` ignored | `test_repo_hygiene` (unchanged) |

## Experiment integrity

| Question | Answer |
|---|---|
| Splits | Official train/test kept; validation = 10% of training products, seed 0 |
| Leak | `test_data_no_leaks_sop` on the committed files: no product in two splits; train ∪ val = official train; test = official test |
| Changing it | v1 is frozen: different content goes to `sop_v2` |

## Project Structure

```text
configs/data_sop.yaml            # new
src/zen_glasses/data/sop.py      # new: download, sha256_of, safe_extract, read_ebay_list, split_validation, write_splits, main
tests/test_sop_splits.py         # new
splits/sop_v1/{train,val,test}.txt   # written by the real run, committed
docs/README.md                   # how to run it
```

## Who does what

Spec, plan, tasks, docs, the real download and the commit: orchestrator. Code and tests: Codex (`gpt-6.2-sol`, high).
