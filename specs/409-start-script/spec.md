# Feature Specification: Start in one click

**Feature Branch**: `task/409-start-script` (from task 407, which adds the start page) · **Created**: 2026-12-05 · **Status**: Draft, no open questions

**Input**: the team lead, 2026-12-05: "a Python script or an exe file, for me to make it easier to start and test the project myself."

## In short

Double-click **Start Zen Glasses** in Finder. A Terminal window opens, checks that everything is in place, starts the brain, and opens the laptop start page (`https://localhost:<port>`) when the brain is ready. Then scan the QR code with the phone. Press Ctrl+C in that window to stop.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Start and try the app (P1)

1. **Given** the project is set up, **When** the team lead double-clicks `Start Zen Glasses.command`, **Then** the brain starts, its messages show in the window, and the browser opens the start page once the brain answers.
2. **Given** something is missing (the environment, the certificate files), **Then** the window says what is missing and the exact command that fixes it, and nothing starts.
3. **Given** the brain's port is already in use, **Then** the window says so (the brain may already be running), offers the start page address, and starts nothing.
4. **Given** the brain is running, **When** the team lead presses Ctrl+C, **Then** the brain stops cleanly and the window says so.

### User Story 2 - Quick modes (P2)

1. `--fake` starts the brain with example detections (no models needed), for checking the pages.
2. `--check` runs the local checks (`make check`) instead of starting the brain.
3. `--no-browser` starts without opening the browser.

### Edge Cases

- The brain stops by itself (for example a missing model): the window shows its last messages and says it stopped; no browser opens.
- The brain takes long to load the models: wait up to 3 minutes for the port, printing a short "still loading" line.

## Requirements *(mandatory)*

Tooling only; no app requirement changes. Uses the existing settings (`configs/app.yaml` and `ZEN_*` overrides) for the port and certificate files.

- **FR-001** Starts nothing extra and changes no file: no downloads, no installs, no certificate changes, no killing other programs.
- **FR-002** Works when started from any folder; the double-click file finds the project next to itself.
- **FR-003** Prints the pairing steps in plain words; it never prints the pairing code itself except as the brain already does.

## Success Criteria *(mandatory)*

- **SC-001** From double-click to the start page with no typing.
- **SC-002** Tests cover the checks, the port-busy case, waiting for the port and stopping, without a real brain or network.

## Out of scope

A Windows `.exe` or `.app` bundle (a `python scripts/start.py` command works on any system with the project set up).
