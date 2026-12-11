# Implementation Plan: Helmet look

**Branch**: `task/408-helmet-look` (from task 407) | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

## In short

```text
/pair  ── data-view: typing | scanning | paired | failed ──> /headset/
/headset  ── detections ──> pickCards() ──> mine | unsure | everyday | stranger cards in both eyes
          ── enrolment {status, message, collected, wanted} ──> teaching panel "7/10"
```

## Technical Context

Plain HTML, CSS and JavaScript (Decisions 15–17); no new package, download or online file. One small brain change: `collected` and `wanted` in the enrolment message (already counted in `enrolment/items.py` `Status`).

## Who writes what

Design work is Claude's; all other code is Codex's (the team lead's rule, 2026-12-04).

| Part | Written by |
|---|---|
| Headset look: `headset/index.html`, `headset.css`, card drawing in `cards.js`, card choice in `maths.js` (commit ab3ce15) | Claude (the parent session) |
| Pairing page look: `pair/index.html`, `pair.css` | Claude |
| `pair.js` view switching; `collected`/`wanted` in `api/messages.py` and `api/live.py`; their tests | Codex |
| Review of all Claude-written parts | Codex (read-only) |

## Design

### Pairing page

`pair.js` sets `document.body.dataset.view`:
- a valid `#code=`: `scanning` (and `#scan-code` shows the code as "123 456"), then `paired` after success, then opens `/headset/` after about 600 ms so "Paired" is seen;
- a failed scan: `failed`; the `#show-form` button switches to `typing` and focuses `#pair-code`;
- no code: `typing`; a typed code that pairs shows `paired` too, then opens the next page.

The `#` part is still cleared before anything else (task 407). Existing ids, the form, the two feedback icons and their rules stay.

### Teaching count

`Enrolment` gains `collected: int` and `wanted: int`; `live.py`'s `notify` fills them from `Status`. The page already draws ten ticks and "collected/wanted" when both are whole numbers.

## What can be checked where

| Where | What |
|---|---|
| Automatic tests | Pair page markup and ids; `pair.js` sets each view and still clears `#` first; enrolment message fields; existing helmet-look tests (colours, every card kind, text ≥ 13 px) |
| Laptop browser | Pair page views at phone size; headset states with a fake brain and fake camera; screenshots against stills 04–13 |
| Real iPhone and VR box | Readability through the lenses, steadiness, heat, the font fallback |

## Constitution Check

- **Tests:** first, and seen failing, for the new code.
- **Privacy:** unchanged; the scanned code is shown only on the phone that scanned it, with `textContent`.
- **Experiments:** none. **Speed:** none (drawing only).
- **Review:** enrolment message change touches enrolment, so the PR asks a teammate to look. No merging during the rung 5 freeze.

## Complexity Tracking

None.
