# Feature Specification: Helmet look

**Feature Branch**: `task/408-helmet-look` (from task 407) · **Feature folder**: `specs/408-helmet-look` · **Created**: 2026-12-04 · **Status**: Draft, no open questions

**Input**: Phase 4.3b, task 408, in the build plan, and the approved stills 04–13 (style "A · Monitor", kept outside Git). [Decision 22 (helmet look and one-scan connect)](../../docs/design.md#decisions). The team lead also asked for the phone pairing page in the new look (2026-12-04).

## In short

Everything on the phone gets the approved helmet look: the pairing page and the headset view. The wearer's own things are outlined in pink with a name and score; "not sure" gets amber dashed lines; everyday objects get thin corner brackets with their kind; a glass strip shows the link, speed and model.

**Depends on:** task 407 (this branch starts from it). Everyday-object cards need task 314's `kind` field and `everyday` state; without them the page simply shows no everyday cards.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Pair in the new look (P1)

**Independent test**: open `/pair#code=<right code>`, `/pair#code=<wrong code>` and `/pair`.

1. **Given** a scanned link, **When** the page opens, **Then** it shows the viewfinder with a turning mark, "Pairing with the laptop…" and the code, then "Paired" with a green check and opens the headset view by itself (a "Start helmet view" button is there too).
2. **Given** a wrong or old code, **Then** it shows amber corners, "That code didn't work", the reason, and "Type the code instead", which opens the typing form.
3. **Given** no code, **Then** the typing form shows straight away, in the new look, and works as before.

### User Story 2 - See the helmet view (P1)

**Independent test**: the fake brain and a browser's fake camera (no real person), plus the real iPhone in the box.

1. Both eyes show the glass strip (link, pictures per second, delay, model), the centre dot, and the cards in the same place.
2. A taught item the model is sure about: pink outline, name, score with five ticks, and "ours" or "pretrained".
3. A taught kind below the cutoff: amber dashed lines and "unknown <kind>", never a name.
4. An everyday object (task 314): white corner brackets and its kind, never a name.
5. A person nobody taught: "unknown person · nothing saved".
6. Teaching: a panel with the item's name and "7/10" while pictures are collected.
7. Connection lost and turning fast each have their own clear state; cards hide while the head turns fast (Decision 15).

### Edge Cases

- Many objects: only the nearest few everyday cards show, so the view never fills up.
- Small stereo eyes (about 320 px wide): text never goes below 13 px.
- No `kind` in the message (before task 314): no everyday cards; nothing breaks.

## Requirements *(mandatory)*

| Requirement | Checked by |
|---|---|
| [`screen-stereo-view`, `screen-cards-steady`, `easy-readable-cards`, `security-pairing-code`](../../docs/requirements.md) | Tests; laptop and phone checks |

- **FR-001** Colours each keep one meaning (Decision 22): pink only for the wearer's own things, amber for not sure, red for saving, green for ready.
- **FR-002** Every name shows whether our trained model or a pretrained one produced it; everyday objects are always marked as found by the pretrained detector.
- **FR-003** The enrolment live message carries the number of pictures collected and wanted, so the teaching panel can show "7/10".
- **FR-004** The pairing page keeps every rule of task 407: it clears the `#` part before pairing, pairs once, and text from the brain uses `textContent`.
- **FR-005** No outside files: fonts fall back to the system font until the team lead decides about the font file.

## Success Criteria *(mandatory)*

- **SC-001** Automatic tests and the browser checks pass; screenshots cover every state against the stills.
- **SC-002** The phone check is recorded honestly: what was tried in the VR box and what only in a browser.

## Out of scope

Talking and reply cards in use (404), reminders in use (404), people names (307), the everyday detector itself (314), the audience page (405), the font file.
