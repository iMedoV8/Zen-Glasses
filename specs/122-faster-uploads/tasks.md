# Tasks: Faster uploads with progress

- [x] T001 Tests, shown failing first: up to 4 archives at once, the manifest last, no new files after a failure or Ctrl+C, and progress (scenarios 1 to 3).
- [x] T002 The change in `sagemaker/launch.py`. Compare 4 at once with 1 at a time, using the real AWS tool and a fake server (SC-002).
- [x] T003 The upload part of the guide in `docs/README.md`.
- [x] T004 Gate: `make check`, `make smoke`, `make security`.
