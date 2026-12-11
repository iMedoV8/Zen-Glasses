# Feature Specification: Find an item after it moves (app fixes)

**Feature Branch**: `task/315-moved-item-app-fixes` (made from `task/314-everyday-objects`, which holds the teaching code)

**Feature folder**: `specs/315-moved-item-app-fixes`

**Created**: 2026-12-06

**Status**: Approved by the team lead on 2026-12-06, with the cap of 50 views (refused when full). The approval covers the recommendations under "Gaps found": build before Decision 23 merges, and the two requirement wording changes.

**Input**: Decision 9 of the moved-item plan the team lead approved on 6 December 2026: "App fixes as a separate small task: teaching again in a new place adds views, and the cutoff is set from camera pictures. Measured on the same moved-item check."

## In short

After teaching, the app finds an item well in the same place but worse after the item moves to a new background, light or clutter. This task makes two app changes that need no new training. **Teaching an item again in a new place adds views** to it, up to a cap, and never replaces the old ones. **The live cutoff is set from labelled camera pictures** with the same rule the package uses, instead of by hand. Done means both changes are built with tests, and a moved-item check (teach on a desk, find in another room) reports the numbers before and after.

**Words used here**:
- **View**: one saved teaching close-up of an item, with its fingerprints. Teaching once saves 10 views.
- **Cutoff**: the score an item match must reach before the app says the name (the "confidence threshold" in the word list).
- **Package cutoff** (`package_threshold`): the cutoff the model package chose on SOP validation photos (0.681 for rung 4, 0.675 for rung 5's triplet package).
- **Camera cutoff**: a cutoff chosen from our own labelled camera pictures, with the same rule.
- **Untaught item**: an object in the camera pictures that was never taught. If the app names it, that is a wrong name.
- **Moved-item check**: teach in one place, find in another. The live version uses our camera; the public version uses CORe50, where each recording session is a place.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Teach an item again in a new place (Priority: P1)

The wearer taught "my keys" on the desk. In the kitchen the app does not find them well. The wearer says "this is my keys" again. The glasses answer that the name is already taught and ask whether to add views from here. On "yes", teaching runs as usual, and the 10 new close-ups are **added** to "my keys". The old views stay. From the next picture the app compares each object with all of the item's views.

**Why this priority**: it is the simplest way for the wearer to make one item work in more places, and `teach-start` already asks for the question.

**Independent Test**: with fake models, teach an item, teach it again with "yes", and check that the item has 20 views, the first 10 unchanged, and that a picture close to only the new views now matches.

**Acceptance Scenarios**:

1. **Given** an item "my keys" with 10 views, **When** the wearer says "this is my keys", **Then** the glasses ask "You already taught my keys. Add views from here? Say yes or no." and start nothing yet.
2. **Given** that question, **When** the wearer says "yes" within 30 seconds, **Then** teaching starts for "my keys" with its saved kind, and on success it has 20 views. The first 10 are byte for byte the same.
3. **Given** that question, **When** the wearer says "no", anything else, or nothing for 30 seconds, **Then** nothing changes and the glasses say "OK, I kept my keys as it was. Use another name to teach something new."
4. **Given** an item at the cap, **When** the wearer asks to add views, **Then** the glasses say "my keys already has 50 views, the most it can keep. Forget it and teach it again to start fresh." and nothing starts.
5. **Given** adding views fails or is cancelled, **Then** the item keeps exactly its old views, as for any failed teaching.
6. **Given** a brain restart, **Then** the item comes back with all its views from every teaching.
7. **Given** the name belongs to a person, **Then** the glasses still say the name is in use; an item never takes views under a person's name.
8. **Given** an item with no detector kind (it cannot take views), **Then** the glasses answer as today, "That name is already in use.", and ask nothing.

---

### User Story 2 - Set the live cutoff from camera pictures (Priority: P1)

The team lead has a folder of labelled camera pictures: close-ups of taught items from a teaching place, close-ups of the same items from a second place, and close-ups of untaught objects. One command reads a model package and that folder. It teaches the items from the teaching pictures, scores the other pictures, and picks the cutoff with the packaging rule: the best F1 among cutoffs where at least 95% of the names said are right. It writes a small results table. With a "write" option it sets the package's live cutoff to the camera cutoff and keeps the package's own number as `package_threshold`.

**Why this priority**: today the live cutoff is 0.60, chosen by hand; the 2 December live check showed the package cutoff names the taught bottle in only 2 of 151 still pictures. A cutoff chosen by a rule from our own pictures is repeatable and honest.

**Independent Test**: with a tiny fake model and a temporary folder of generated pictures, the command picks the same cutoff as the packaging rule on the same scores, writes the table, and with "write" changes only `threshold` and the new note fields.

**Acceptance Scenarios**:

1. **Given** a package and a picture folder, **When** the command runs, **Then** it prints and saves the chosen cutoff, the share of names right and the share of taught pictures named at it, and the same table at every 0.05 as the package export.
2. **Given** "write", **Then** the package's `threshold` becomes the camera cutoff, `package_threshold` keeps the package's own number (set once, never overwritten), and the package records the rule, the picture folder's fingerprint (a hash of its file list and contents), the counts and the date. The fingerprint check of the weights still passes, and the app uses the new cutoff at its next start.
3. **Given** a "reset" option, **Then** `threshold` goes back to `package_threshold`.
4. **Given** too few pictures (fewer than 30 pictures of taught items or fewer than 10 of untaught objects), or no cutoff reaching 95% right, **Then** the command says so and changes nothing.
5. **Given** a place marked as the find test, **Then** the command refuses to use its pictures. The cutoff never sees the room it is tested in.

---

### User Story 3 - Measure the moved-item check before and after (Priority: P2)

The team lead runs a guided camera recording on the laptop. It saves item close-ups cut exactly as the live app cuts them, labelled by place and item, into the git-ignored `datasets/` folder: teach on the desk, teach again and record calibration pictures in a second place, and record find pictures in another room. A scoring command then reads these pictures offline, so the numbers can be made again from the same files with any model.

**Why this priority**: the task must report before and after numbers. Saved pictures make them repeatable and let rungs 6 to 8 be measured on the same check later.

**Independent Test**: on a generated picture folder with a fake model, the scoring command gives the hand-worked counts for each row.

**Acceptance Scenarios**:

1. **Given** a recorded folder, **When** the scoring command runs, **Then** it reports four rows for each model: before (desk views, package cutoff), views only (desk and second-place views, package cutoff), cutoff only (desk views, camera cutoff), and after (both). Each row shows Recall@1 among the taught items, named right, named wrong, not named, and untaught objects named, with Wilson 95% intervals. It saves them as a CSV in `results/`.
2. **Given** the pretrained frozen DINOv3 package as a second model, **Then** its rows appear too, labelled "pretrained", and ours are labelled "trained by us".
3. **Given** the camera cutoff, **Then** it is chosen only from the desk and second-place pictures, never from the find room.

---

### User Story 4 - A hook for the CORe50 moved-item check (Priority: P3)

When CORe50 is downloaded (its own approval), the same scoring command reads its folder: sessions are places and objects are items, so the other 4 objects of each kind act as lookalikes. The caller names the teach, teach-again, calibration and find sessions and which objects count as untaught. CORe50's test sessions (3, 7 and 10) are refused, because the ladder uses them once at the end.

**Why this priority**: the plan asks for the same check on public data; the dataset does not exist on disk yet.

**Independent Test**: a tiny fake folder in CORe50's layout gives the expected places and labels, and naming session 3, 7 or 10 is refused.

**Acceptance Scenarios**:

1. **Given** a folder in CORe50's layout, **When** the command runs with sessions named, **Then** it reports the same four rows as the live check.
2. **Given** session 3, 7 or 10 in any role, **Then** it stops with a message saying these are test sessions.
3. **Given** no CORe50 folder, **Then** it says where it expected it and how to get approval; it downloads nothing.

### Edge Cases

- The wearer says "this is my keys" while another teaching runs: the usual "one at a time" answer; no question.
- "yes" arrives after the item was forgotten: nothing starts; the glasses say the item is gone.
- Two questions are waiting (a forget question and an add-views question): the newest question wins, as now.
- An item with 45 views (from before the cap, by API) is treated as full, because a teaching adds 10.
- The cap is checked again at save time, so two adds cannot pass it together.
- Camera pictures where a single picture scores the same for two items count as "not named", as in the live app.
- A picture folder with a label that is not a known item or `untaught`: the command stops and names the folder.
- Picture files are read with the existing safe picture checks (size limits, real JPEG or PNG).

## Requirements *(mandatory)*

### Requirements covered

| Requirement | Defined in | Shown to be met by |
|---|---|---|
| `teach-start` (the "ask whether to add pictures" part) | [docs/requirements.md §3](../../docs/requirements.md) | Story 1, scenarios 1–3 and 7 |
| `teach-no-retraining` | [docs/requirements.md §3](../../docs/requirements.md) | Story 1, scenarios 2, 5 and 6 |
| `mine-name-only-if-sure` | [docs/requirements.md §1](../../docs/requirements.md) | Story 2; the live app reads the cutoff as before |
| `mine-model-switch` (each model its own examples and cutoff) | [docs/requirements.md §1](../../docs/requirements.md) | Story 1 adds views to every loaded model; Story 2 sets one package at a time |
| `train-threshold` | [docs/requirements.md §13](../../docs/requirements.md) | Story 2 (same rule, same table) |
| `forget-delete-all` | [docs/requirements.md §9](../../docs/requirements.md) | Existing forget tests, plus one with an item taught twice |
| `privacy-no-video-stored`, `privacy-stays-on-laptop` | [docs/requirements.md §15](../../docs/requirements.md) | Story 3 saves close-ups only, on the laptop, in a git-ignored folder |

**Decisions relied on**:
- The moved-item plan, decision 9 (team lead, 6 December 2026). **Not yet in `docs/design.md`**: the docs task for it (task 128, Decision 23) is not merged. See "Gaps found".
- [Decision 20](../../docs/design.md#decisions): teaching close-ups are kept until the item is forgotten; added views follow the same rule.
- The packaging rule in [training and data §3.4](../../docs/training-and-data.md): best F1 with precision 0.95 or more.

**Build-order step**: step 3 of the build order (teach a new item) — serves the demo milestone and the moved-item results in the report.

### Functional requirements

- **FR-001 Add views by voice and typing.** "This is <name>" for an existing item asks the add-views question; "yes" starts teaching with "add to existing"; any other answer or 30 seconds of silence cancels it. The request `POST /api/enrolments` keeps its `add_to_existing` field as it is.
- **FR-002 Never replace.** Adding views keeps every earlier view and fingerprint. All or nothing, as today.
- **FR-003 Cap.** An item keeps at most **50 views** (5 teachings of 10). A start is refused when the item's views plus 10 would pass 50. The save checks again inside its transaction.
- **FR-004 Camera cutoff command.** It reads a package and a labelled picture folder (`<place>/<label>/<picture>`), uses the same choosing code as the package export, and writes a numbers-only results file. "write" and "reset" change only the package's `manifest.json`.
- **FR-005 What the package records.** `threshold` (what the app uses), `package_threshold` (the package's own, kept once), and a `threshold_source` note: rule, picture-folder hash, counts and date.
- **FR-006 Recording tool.** A guided laptop-camera script saves close-ups cut by the app's own detector and crop code, labelled by place and item. It saves no whole pictures and no video.
- **FR-007 Scoring command.** It reads a recorded folder, or a CORe50 folder, and writes the four-row table for each model. Find places are never used to choose a cutoff.
- **FR-008 Privacy.** Names, kinds and pictures never appear in logs. The recorded pictures stay on the laptop under `datasets/`, which git ignores. If a person appears in a close-up, the recorder deletes it.

### Gaps found

- **The moved-item decisions are not in the documents yet.** The team lead approved them on 6 December 2026, but the docs task (task 128, Decision 23) is not merged. This spec relies on that approval. Recommended: build now, and link Decision 23 once task 128 merges.
- **Two requirement texts need small updates, in this task's pull request** (constitution, principle I). Recommended wording, for the team lead to approve:
  - `teach-start`: add "An item keeps at most 50 views (5 teachings); when full, the glasses say so and suggest forgetting it and teaching again."
  - `train-threshold`: add "The package keeps its own threshold as `package_threshold`. The live threshold may instead be set from labelled camera pictures with the same rule, from places other than the one it is tested in."

### Key Entities

- **Item view**: an existing saved close-up and its fingerprint rows. No new table; a view count is the number of distinct close-ups for the item.
- **Labelled camera picture set**: folders of close-ups by place and label, under `datasets/`. Labels are item labels or `untaught`.
- **Camera cutoff record**: the fields added to a package's `manifest.json` (FR-005), and a results file.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Tests cover every scenario above with fake models, no network, no real weights and no pictures of people.
- **SC-002**: The live moved-item check reports the four rows for our model and the pretrained model, before and after, from saved pictures; running the scoring command again gives the same numbers.
- **SC-003**: The camera cutoff for the installed package is set by the command, not by hand, and both numbers are shown in the result note.
- **SC-004**: Live speed stays at 4 pictures a second or more with 50 views per taught item (measured: item-matching time per picture before and after).
- **SC-005**: `make check`, `make smoke` and `make security` pass.

No accuracy target is promised. The numbers are reported as they come, including a change for the worse.

## Assumptions

- The cap is 50 views per item (the team lead approved it on 2026-12-06). Gallery search compares a fingerprint with every view, which stays far below a millisecond at this size.
- The rule for "names right" is the existing `pick_threshold` code, unchanged. Untaught pictures are never "right", so a name for them lowers the share of names right.
- The live check uses the laptop camera, one person, and the team's own everyday objects (for example two lookalike bottles and one untaught object). It is a check of the app, not a reported result of the ladder.
- The test copy (`test/full-app`) is not touched; its brain is run by another session.
- The headset and memory pages are not changed. An add-views button on the pages would be a pages task.
