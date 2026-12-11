> **In short.** First show the tests failing with tiny stand-ins. Then build and check the benchmark.

# Tasks

- [x] T001 Write `tests/test_bench.py` for the picture loop, reminder message, typed replies, report files and target boundaries. Run the tests before implementing.
- [x] T002 Add `configs/bench.yaml`, `src/zen_glasses/bench.py` and the `make bench` target.
- [ ] T003 Clear the full `UV_OFFLINE=1 make check` gate. The nine benchmark cases pass. The full run found seven failures in the existing forget tests and one localhost bind failure in the reconnect test.
- [ ] T004 The orchestrator runs `make bench` with the local assets and records the results.
