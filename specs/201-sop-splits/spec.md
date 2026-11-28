# Feature Specification: Download Stanford Online Products and write its split files

**Feature Branch**: `task/201-sop-splits` · **Feature folder**: `specs/201-sop-splits` · **Created**: 2026-11-28 · **Status**: Draft

**Input**: Phase 2.2, task 201 (`sop-splits`), started by the team lead on 2026-11-28 ("go to phase two"): "Download and split Stanford Online Products (`data-sop-download`, `data-no-leaks`, `security-upload-checks`): a command `uv run python -m zen_glasses.data.sop --config configs/data_sop.yaml` that downloads from the official source into `datasets/sop/` (ignored by git), checks the sha256 written in the config (recorded on the first download), keeps the official class-disjoint train/test split, takes 10% of training products as validation with a fixed seed, and writes `splits/sop_v1/train.txt`, `val.txt` and `test.txt`. A test proves no product appears in two splits. Tests use a tiny fake SOP folder, never the real download. A changed split is saved as `sop_v2`, never by editing `v1`."

## In short

One command gets SOP from Stanford, proves the download is the right file, unpacks it safely, and writes three split files that every rung reads. The split files go in git (they list picture paths, no pictures), so everyone trains and tests on exactly the same products. Done means the command works on a tiny fake SOP in tests, has run once for real, the checksum is in the config, and `splits/sop_v1/` is committed with a test that no product is in two splits.

**Words used here**:
- **Product**: one SOP class, many photos of the same item for sale. SOP has 22,634 products (11,318 train, 11,316 test).
- **Split file**: a text file with one picture path per line, relative to `datasets/sop/`, for example `bicycle_final/111085122871_0.JPG`.
- **Checksum (sha256)**: a fingerprint of the downloaded file; a different file gives a different fingerprint.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Get SOP and its splits with one command (Priority: P1)

1. **Given** `configs/data_sop.yaml` with the official URL and no checksum yet, **When** the command runs, **Then** it downloads the zip to `datasets/`, checks its size, prints its sha256 and stops without unpacking (fail closed). With `--trust-first-download` (first download only) it unpacks into `datasets/sop/` and writes `splits/sop_v1/{train,val,test}.txt`; the printed sha256 then goes into the config.
2. **Given** a checksum in the config, **When** the downloaded file's sha256 differs, **Then** it stops, deletes nothing else, and says the download is wrong or was tampered with.
3. **Given** `datasets/sop/` already holds SOP, **When** it runs again, **Then** it does not download again and writes the same split files byte for byte.

### User Story 2 - The splits never leak (Priority: P1)

1. **Given** the split files, **When** the tests run, **Then** no product (the part of the file name before the first underscore, which is what training uses as the label) is in two splits; train and validation together are exactly SOP's official training list; test is exactly the official test list.
2. **Given** `splits/sop_v1/` exists with different content, **When** the command would write different splits, **Then** it refuses and tells you to use a new version (`sop_v2`) instead of editing v1.

### Edge Cases

- A zip that would unpack to more than twice its download size, or to more than 300,000 files, is refused (a zip bomb).
- A zip entry with an absolute path or `..` is refused (a hostile zip cannot write outside `datasets/sop/`).
- If one product (class id) maps to two file-name prefixes, or two products share one, the command stops: the label rule would be wrong.
- Tests never download: they build a tiny fake SOP zip and read it from a `file://` address.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `data-sop-download` | [docs/requirements.md](../../docs/requirements.md) | User Story 1 |
| `data-no-leaks` | [docs/requirements.md](../../docs/requirements.md) | User Story 2 |
| `security-upload-checks` | [docs/requirements.md](../../docs/requirements.md) | Checksum, size and safe unzip |

- **FR-001**: `configs/data_sop.yaml`: `url`, `size_bytes`, `sha256` (null until the first download), `data_dir: datasets/sop`, `version: sop_v1`, `val_share: 0.1`, `seed: 0`.
- **FR-002**: `src/zen_glasses/data/sop.py` with a `main()` for the command and small functions: `download`, `sha256_of`, `safe_extract`, `read_ebay_list`, `split_validation`, `write_splits`.
- **FR-003**: Validation takes whole products: sort the training class ids, shuffle with `random.Random(seed)`, take the first `int(n × val_share)`. Lines in each split file keep the official list's order.
- **FR-004**: `tests/test_sop_splits.py`: the fake-SOP command test, the hostile-zip test, the checksum test, the v1-is-frozen test, and `test_data_no_leaks_sop` on the committed `splits/sop_v1/`.

## Success Criteria *(mandatory)*

- **SC-001**: All tests pass offline; existing tests unchanged.
- **SC-002**: The real run writes 59,551 train + val lines and 60,502 test lines, about 1,131 validation products.
