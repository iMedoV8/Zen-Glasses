# Tasks: Headset page

**Input**: [spec.md](spec.md) and [plan.md](plan.md) · **Needs**: task 402's code and the approved pictures

## In short

There are 12 steps. **The team lead approved the eye-spacing method on 2026-12-01. T011 builds it after T010, then T012 follows.** See automatic tests fail before writing code. Browser checks are by hand. Codex starts after the team lead has seen all three files.

`[P]` steps can run together. `[US1]`–`[US4]` are the spec's stories. Page files are in `src/zen_glasses/api/static/`. For each new one, first update the expected list in `tests/api/test_pages.py`, then `PAGE_FILES` in `src/zen_glasses/api/pages.py`. If harmless code triggers a safe-code check, rename something in that code; never loosen the check.

## Phase 1: User Story 1 - Open the page (P1)

**Goal and test**: only its own files become public; `tests/api/test_pages.py` passes.

- [x] T001 [US1] Add failing tests in `tests/api/test_pages.py`, named `test_screen_stereo_view_…`:
  - The existing file tests also cover `/headset`, `/headset/`, `headset.css`, `headset.js` and `manifest.webmanifest` (`application/manifest+json`). Both page addresses return the same page.
  - The manifest has the name "Zen Glasses", `start_url` `/headset/`, `scope` `/`, `display` `standalone` and a black background.
  - The page has `viewport-fit=cover`, both Apple web-app tags from the build plan, the manifest link, a **Start** button, a hidden "camera on" sign and an announced message area.
- [x] T002 [US1] Add those files in `headset/`. Follow the approved pictures, without their mock-up or "example" labels. In `headset.js`, fix the page address and check the token on load. T001 passes.

## Phase 2: User Story 2 - See steady labels (P1)

**Goal and test**: one camera feeds both eyes, with steady cards; T003's examples and T010 pass.

- [x] T003 [US2] Put these examples in a comment at the top of `headset/maths.js`. Then write `eyeLayout`, `nextDelay`, `pickCards` and `OneEuro`:
  - `eyeLayout(852, 60)`: spacing 348, width 323.76, centres 252 and 600. For 54: spacing 313, centres 269.5 and 582.5. For 70: spacing 406, centres 223 and 629.
  - `nextDelay(1000, 1100)` is 150; `nextDelay(1000, 1300)` is 0 (last send, now).
  - `pickCards` keeps confirmed items that have names, and only the unsure item nearest the centre. It removes people and unknown results.
  - A `OneEuro` filter with minimum cutoff 1 and `beta` 0 gives 0 for (value 0, time 0 ms), then about 0.611 for (1, 250 ms). A constant value stays the same.

  Run them in T010's browser console with `import("/headset/maths.js")`.
- [x] T004 [P] [US2] In `headset/camera.js`, choose and check the camera, make the JPEGs, allow one waiting picture, and count answers. Stopping must also stop a camera that opens late. Take a `send` function instead of importing the connection.
- [x] T005 [P] [US2] In `headset/cards.js` and `headset/headset.css`, build both eyes, the dot, boxes, gliding cards, the sign and chips, and the mono view. Hide cards as soon as a fast turn starts, and follow the plan's return rule.

## Phase 3: User Story 3 - Recover and stop (P1)

**Goal and test**: it reconnects and stops safely; T006 and T010 pass.

- [x] T006 [US3] In `tests/api/test_main.py`, add a failing `test_screen_reconnect_…` test that uvicorn gets `ws_ping_interval=2.0` and `ws_ping_timeout=2.0`. Then add only those settings in `src/zen_glasses/api/__main__.py`. T012 checks a real Wi-Fi drop.
- [x] T007 [US3] Write `js/live.js`, following the plan's connection rules.
- [x] T008 [US3] Connect the parts in `headset/headset.js`: start and stop, motion refused, every page state, staying awake, the 10-minute break message, and all error rules. Use 60 mm, and do not read or save a spacing. Ignore reminder, learning, assistant and cloud messages until task 404.

## Phase 4: Checks without a phone

- [x] T009 Update these documents, except their eye-spacing text (T011):
  - `docs/system.md`: public files (§3.1), ping settings (§3.4) and the headset (§5.1).
  - `docs/README.md`: the Home Screen app, **Start** and the reminder warning.
  - `docs/implementation-plan.md`: T012 replaces Phase 4.1's throwaway page. Correct Phase 4.3's examples for the manifest, pictures, cards, head turns and reconnecting.

  Run `make check`, `make smoke` and `make security`; record the results.
- [ ] T010 With the existing HTTPS certificate, run `ZEN_DETECTIONS=fake make brain` and open Chrome with its fake camera. Check T003's examples, stereo at 852 × 393, mono, portrait, and every state with screenshots. Also check:
  - opening with and without a token, a brain restart, a stopped brain, and a second headset;
  - no answer, an error answer, one waiting picture, and at least 250 ms between sends;
  - cards that keep gliding, a simulated fast turn, and a late answer to an old picture;
  - hiding, showing and closing the page (also while the camera opens), a refused or missing camera, and a camera sign that is always right.

  Without a certificate, leave this step open.

## Phase 5: User Story 4 - Set the eye spacing (P1)

**Goal and test**: the approved method works and cannot start talking; every case in the spec passes by hand.

- [ ] T011 [US4] Build the approved method:
  - See the expected-file test fail first. Write console examples: 60 → 61, 70 → 54, and saved values `abc`, `53`, `60.5` and `71` → 60.
  - Build `headset/eye-spacing.js`, then connect it in `headset/headset.js`.
  - By hand, check the first start, a reload, taps too close together, Enter, hiding the page, failed storage, the camera sign and mono. Check that no pictures are sent before the view starts, and set-up taps never reach it.
  - Update the eye-spacing text in `docs/system.md` §5.1, `docs/README.md`, `docs/implementation-plan.md` (Phase 4.3 and A1) and `docs/demo-and-report.md`. Repeat T009's three commands and the affected T010 checks.

## Phase 6: Real phone

- [ ] T012 After T011, use the real iPhone and VR box with the trusted certificate. Start with the fake brain, then use real recognition, with only objects in view. Write measured results, including failures, in `docs/quick-tests/phone-streaming.md`:
  - phone model and iOS version, Home Screen app, pairing, permissions, rear camera, staying awake, and the box button or clicker;
  - ten minutes from a cool phone that is not charging: pictures per second at the start and end, middle and slowest round trip (phone → laptop → phone), and when it gets warm;
  - eye spacing, one clear image, comfort, readable text, head turns, and whether lens correction is needed. Stop if the wearer feels unwell;
  - the time to reconnect after Wi-Fi returns, and any disconnections while teaching or during slow pictures;
  - teaching one object through the existing API, while the dot is on it. Its name must appear.

## Dependencies

- **First:** T001 → T002 → T003 → T004 and T005 (update the two shared lists one at a time) → T006 → T007 → T008 → T009 → T010.
- **After T010:** T011 → T012. T010–T012 need the certificate; T012 also needs the phone and box.

## Implementation strategy

Work in order. Phases 1–3 give a testable page fixed at 60 mm. Keep the PR a draft until T012, follow the plan's review rule, and do not merge during the rung 5 freeze.
