# Implementation Plan: Item reminders

**Branch**: `task/305-item-reminders` | **Date**: 2026-11-29 | **Spec**: [spec.md](spec.md)

## In short

```text
picture arrives (time t) → recognise → tracker: confirmed items + when each run of matches began
  → send detections → engine: run ≥ 1 s, reminder waiting, and (never fired, or item back after ≥ 5 min)?
  → send to the headset → each audience page's own list → memory worker saves the delivery
request → save in the store → update the engine → answer
start   → load waiting reminders; the 5 minutes starts now for those that have fired
```

## Decisions

- **The run's start time belongs to the tracker,** because it already decides when a run starts and ends. The time of the picture is passed in, with a default, so existing callers and tests do not change. It starts again exactly when the run does, including after a model switch and on a new connection.
- **The engine is used only on the event loop,** so it needs no lock. The request handlers are `async`. They use the database in a thread, then update the engine on the event loop before they answer. They do this one change at a time, so two changes cannot reach the engine in the wrong order.
- **Out of view:** the engine keeps the time of each item's last confirmed picture. When an item is confirmed again after 5 minutes or more, its repeating reminders may fire again. They stay ready until they fire, because the 1 second may not be over yet. Every processed picture updates this, even if its detections could not be sent.
- **Send first, save second.** For a reminder, showing it twice after a crash is better than never showing it. While the brain runs, the engine remembers what it has sent.
- **A revision number** on each row goes up with every change by a request. A delivery is saved only if the revision is still the one that was sent.
- **Deliveries use the memory worker,** like taught items (task 304), and are never skipped. The picture path does not wait for them. Closing the brain saves them before the database closes.

## Constitution Check

- Tests first, with fake models, fake clocks and events. No new dependency.
- Privacy: "cloud on request" (nothing is sent), "store little" (reminder text stays until it or its item is deleted), and "nothing personal in git" (`data/` is ignored). Faces, forget and what goes to the cloud do not change. The second-review difference is in the spec.
- Experiments: none. Speed: `speed-reminder`. Before: not built. After: measured as in SC-002.
