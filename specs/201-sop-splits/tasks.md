# Tasks: Download Stanford Online Products and write its split files

## Phase 1: Tests (see them fail)

All in `tests/test_sop_splits.py`, with the network blocked (patch `socket.socket.connect` as `tests/unit/test_backbones.py` does). A fixture builds a fake SOP zip in `tmp_path`: folder `Stanford_Online_Products/` with `Ebay_train.txt` (header line, then `image_id class_id super_class_id path`) for 20 training products × 2 pictures and `Ebay_test.txt` for 10 other products × 2 pictures, each picture a tiny real JPEG, file names `<product_number>_<n>.JPG` under two super-class folders. A fake config points `url` at `file://<zip>` with its real size, `data_dir` and `splits_dir` inside `tmp_path`.

- [ ] T001 `test_data_sop_download_writes_splits`: running `main` on the fake config writes `train.txt`, `val.txt`, `test.txt`; val has exactly `int(20 × 0.1) = 2` products; train ∪ val equals the official train paths, in the official order; test equals the official test paths; every line resolves with `zen_glasses.data.splits.read_split_file`.
- [ ] T002 `test_data_sop_download_prints_sha256_when_missing` (config `sha256: null`: it runs and prints the sha256) and `test_data_sop_download_checks_sha256` (wrong `sha256`: stops with a message naming sha256, writes no split files).
- [ ] T003 `test_data_sop_download_checks_size`: wrong `size_bytes` stops before unpacking.
- [ ] T004 `test_security_upload_checks_hostile_zip`: a zip with `../evil.txt` or an absolute path is refused and nothing is written outside `data_dir`.
- [ ] T005 `test_data_no_leaks_sop_v1_is_frozen`: a second run with the same inputs leaves the files byte-identical; a run whose result differs (for example a different `seed`) refuses and names `sop_v2`.
- [ ] T006 `test_data_sop_download_reuses_existing_data`: when `data_dir/Ebay_train.txt` exists, the command does not open the URL (patch `urllib.request.urlopen` to fail) and still writes the splits.
- [ ] T007 `test_data_sop_labels_match_products`: a list where one class id has two file-name prefixes stops with a clear message.
- [ ] T008 `test_data_no_leaks_sop`: reads the committed `splits/sop_v1/*.txt` (skip only if the folder does not exist yet, with reason "split files not committed yet"); no product (file-name part before the first underscore) is in two splits.

## Phase 2: Code

- [ ] T009 `configs/data_sop.yaml`: `url: ftp://cs.stanford.edu/cs/cvgl/Stanford_Online_Products.zip`, `size_bytes: 3083860082`, `sha256: null`, `data_dir: datasets/sop`, `download_dir: datasets`, `splits_dir: splits`, `version: sop_v1`, `val_share: 0.1`, `seed: 0`. Paths are relative to the repository root.
- [ ] T010 `src/zen_glasses/data/sop.py`: `sha256_of(path)` (1 MB chunks); `download(url, target, size_bytes)` (to `target.part`, then rename; prints progress every 5%; checks the size); `safe_extract(zip_path, data_dir)` (refuse absolute or escaping members; strip the top `Stanford_Online_Products/` folder so `data_dir/Ebay_train.txt` exists); `read_ebay_list(path) -> list[tuple[str, int]]` (path, class id); `split_validation(train_rows, share, seed)` (whole products: `sorted` class ids, `random.Random(seed).shuffle`, first `int(n × share)`); `write_splits(out_dir, splits)` (frozen-version rule); `main()` with `--config`. Check that class ids and file-name prefixes match one to one. Keep the zip after unpacking only if `--keep-zip` is given; otherwise delete it after the splits are written.

## Phase 3: Real run and documents (orchestrator)

- [ ] T011 Run the command once for real; write the printed sha256 into `configs/data_sop.yaml`; commit `splits/sop_v1/`.
- [ ] T012 README: how to get SOP; `docs/training-and-data.md` SOP row points to the command.

## Phase 4: Gate

- [ ] T013 `make check`, `make smoke`, `make security`.
