# Feature Specification: Presentation deck

**Feature Branch**: `task/410-presentation` · **Feature folder**: `specs/410-presentation` · **Created**: 2026-12-10 · **Status**: Draft

**Input**: "An animated presentation deck for the Zen Glasses talk on Saturday 12 December 2026 (about 15 minutes), with outstanding animations and a strong theme, that does not depend on the live demo."

**The team lead's decisions, 2026-12-10** (from the planning interview, recorded before any code):
1. The deck opens the talk (about 4 minutes), the demo sits in the middle (about 7 minutes) and the deck closes it (about 3 minutes).
2. The look is "Through the Glass": the deck is what you see through the Zen Glasses. The final style is picked from a six-style sampler.
3. Four set pieces, built in this order, which is also the cut order: the four-bottles opener, Watch it learn with real fingerprints, the ladder building, then the glasses assembling plus the privacy flow. If time runs short, the last one gets a flat version.
4. **The talk must not depend on the live demo.** Each demo step has a re-enactment inside the deck, labelled "replay". If screen recordings of the real app are made in time, they replace the re-enactments. A key dives into the live audience page whenever the presenter wants.
5. Six demo steps get a re-enactment: which one is mine, meet the TA plus the person reminder, teach a new item, where are my keys, ask anything, and forget.
6. Watch it learn uses CORe50 lookalike groups from validation sessions. It shows the pretrained start, then each rung winner that exists (6, then 7 and 8 when they finish).
7. The speakers split by role. Screens worker: the hook, the glasses, privacy and the close. Data worker: the data and the evaluation. Team lead: the training ladder, the results and the demo.
8. Sound is off when the deck opens. There is a bright-room switch and a PDF backup, and the deck must run on a second laptop.
9. Claude writes the deck. Codex writes the two export scripts and reviews the deck.
10. **Style chosen (10 Dec):** "Vision Mix", about 80% Vision Clear and 20% Mission Control, over the "Glass light" background made in pen.dev.

## In short

An animated deck the team presents from one laptop, offline. It tells the story of the trained model (the 40% of the grade), plays its own demos, and shows only numbers that exist in `results/`. Done means the whole talk can be given twice in a row from the deck alone, in about 15 minutes, with live mode as an extra.

**Words used here**: **set piece**: one large animated moment. **Re-enactment**: an animated copy of a demo step, made from the app's own look and labelled "replay". **Live mode**: the deck shows the running audience page inside itself. **Fingerprint map**: the model's fingerprints of many photos, squeezed into 3-D so they can be drawn as dots.

## User Scenarios & Testing *(mandatory)*

### Story 1: give the whole talk from the deck (P1)
The presenter opens the deck offline and steps through 18 slides with one key. Each slide plays its animation in beats. Act 2 plays the six re-enactments.

**Independent test**: a full run-through on the demo laptop with Wi-Fi off. All 18 slides play, and the talk lasts 13 to 16 minutes.

1. **Given** the deck is open, **When** the presenter presses next, **Then** the next beat or slide plays, and back returns to the previous one.
2. **Given** a demo slide, **When** it opens, **Then** its re-enactment plays with a visible "replay" label.

### Story 2: the training story in true numbers (P1)
Watch it learn shows real fingerprints separating, and the ladder shows each rung's Recall@1 with its 95% interval.

**Independent test**: delete one rung's rows from a copy of `results/` and rebuild. That rung shows no number: its row reads "training now".

1. **Given** a rung has no result, **When** the ladder builds, **Then** its row reads "training now", never a number.
2. **Given** any chart, **Then** each model is labelled "pretrained" or "trained by us".
3. **Given** a rung did worse than the one before (rung 2 vs rung 1), **Then** the drop is shown, not hidden.

### Story 3: go live when it works (P2)
On any demo slide, the live key dives into the glasses' lens and shows the live audience page.

**Independent test**: press live with the brain running, then again with it stopped.

1. **Given** the brain is not reachable within 4 seconds, **When** live is pressed, **Then** the slide falls back to its recording or re-enactment and says so quietly.

### Story 4: presenter tools (P2)
The deck has a presenter window with notes, the next slide, a timer and whose turn it is. It also has notes, an overview, fullscreen, replay, a bright-room switch and sound.

### Story 5: backups (P3)
A PDF with one page per slide, and a run on a second laptop with the heavy effects scaled down.

### Edge cases
- Window resized or projector at 1280×720: the 16:9 stage scales and nothing is cut off.
- Reduced motion set on the laptop: each slide shows its final frame, with no movement.
- A slow laptop: the 3-D effects step down, and the deck never freezes.
- Fonts or libraries missing on the network: none are fetched, because everything ships in the folder.

## Requirements *(mandatory)*

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `train-learning-animation` (the deck's version, from real fingerprints) | [docs/requirements.md](../../docs/requirements.md) | Slide 5; export test |
| `train-evaluate` (every number links to `results/`) | [docs/requirements.md](../../docs/requirements.md) | Export test: every number in the deck exists in `results/` |
| `screen-audience-mirror` (trained vs pretrained always visible) | [docs/requirements.md](../../docs/requirements.md) | Screenshots |
| `privacy-nothing-in-git` | [docs/requirements.md](../../docs/requirements.md) | Hygiene test; `presentation/media/` is ignored |
| `reliable-demo-twice` (the talk survives a failed demo) | [docs/requirements.md](../../docs/requirements.md) | Two run-throughs from the deck alone |

- **FR-001** 18 slides in three acts (the bottles opener was dropped in the polish round; three slides explaining the ladder three rungs at a time were added on 11 Dec, and the moved-item slide was folded into the rungs 6–8 slide; the deck opens on the title), as listed in the plan. Text and speaker notes live in one content file.
- **FR-002** Each demo slide's re-enactment is labelled "replay". A person appears only as a drawn avatar, never a real face.
- **FR-003** Numbers come only from `results/*.csv` through an export step. A missing value is never guessed or predicted: a rung with no row reads "training now", a set with no number is left out, and a missing test score is replaced by the measured validation score, labelled as validation (team lead, 10 Dec).
- **FR-004** The fingerprint map uses CORe50 validation sessions only. No test-set picture is read. The map never changes shape for any reason other than the model: either one map fitted over all model states (backbone fingerprints), or, for each model's own recognition fingerprint (the default, since the sizes differ), one map per model rigidly aligned to the pretrained map (rotate, reflect, one scale).
- **FR-005** Keys: next/back, S presenter window, N notes, O overview, F fullscreen, R replay, L live, B bright room, M sound (off at start).
- **FR-006** Opens with no network. Every library and font ships in the folder, from official sources, at pinned versions, with licences checked.
- **FR-007** A print view and a script make a one-page-per-slide PDF.

### Gaps found
- **Documents that differ:** `docs/demo-and-report.md` plans an 8.5-minute live demo with three slide moments. Decision 4 makes re-enactments the default and live an option. This PR updates `docs/demo-and-report.md` (§1 and the rehearsal checklist) to match. No requirement tag changes.

## Success Criteria *(mandatory)*

- **SC-001** Two run-throughs in a row from the deck alone, Wi-Fi off, each 13 to 16 minutes, with no stalls or console errors.
- **SC-002** Every number shown appears in `results/`, and each pretrained or trained-by-us label is right (checked by the export test and by the data worker).
- **SC-003** Each slide reads from the back of the room in a test in the presentation room, in normal or bright-room mode.
- **SC-004** The PDF has 18 pages. The deck also runs on a second laptop.
- **SC-005** `make check`, `make smoke` and `make security` pass.

## Assumptions
- The presentation laptop is the M5 MacBook Air with Chrome. The projector is 16:9 or 16:10.
- The live audience page comes from the unmerged branch `task/405-mission-control`. The deck needs only its address.
- Final rung 7 and 8 scores may land on Saturday morning. The deck shows them only after the export is run again.

## Out of scope
The report, new app features, merging the screens branches, and recording the backup video of the app (the screens worker's job; the deck only plays it if it exists).
