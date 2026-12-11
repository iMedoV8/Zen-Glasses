# Implementation Plan: Start in one click

**Branch**: `task/410-start-script` | **Date**: 2026-12-05 | **Spec**: [spec.md](spec.md)

## Design

```text
Start Zen Glasses.command      (double-click; cd to its own folder)
  └─ UV_OFFLINE=1 uv run --no-sync python scripts/start.py [args]
       ├─ checks: .venv, certificate files, port free      → friendly stop
       ├─ --check: run `make check`, exit with its code
       ├─ start: same Python, `-m zen_glasses.api` (child process; env ZEN_DETECTIONS=fake for --fake)
       ├─ wait: port accepts a TCP connection (≤ 180 s), or the child exits → stop
       ├─ open https://localhost:<port> (webbrowser), print the phone steps
       └─ Ctrl+C: terminate the child, wait up to 10 s, then kill; exit 0
```

- Settings come from `zen_glasses.config.load_settings()` (port, `ssl_certfile`, `ssl_keyfile`), so `ZEN_*` overrides work.
- Readiness is a plain TCP connect to `127.0.0.1:<port>`; no TLS check is needed and none is turned off.
- No new package. Python standard library only (`argparse`, `socket`, `subprocess`, `webbrowser`, `signal`).
- `README.md` "Run it" gets a short "Start in one click" part.

## Checked where

| Where | What |
|---|---|
| Automatic tests (`tests/test_start_script.py`) | Missing environment or certificates stop with the fix; busy port stops; waiting returns when the port opens, stops when the child exits, times out; Ctrl+C stops the child; `--fake` sets `ZEN_DETECTIONS=fake`; `--check` runs `make check`. Fakes for sockets and processes; no real brain, no network |
| By hand | Double-click on the Mac; the start page opens; Ctrl+C stops the brain |

## Constitution Check

Tests first. Privacy, experiments, speed: none (it only starts the existing brain). Not under the rung 5 freeze's training rules: it changes no `src/`, configs, splits or lock file, but the PR waits with the others.
