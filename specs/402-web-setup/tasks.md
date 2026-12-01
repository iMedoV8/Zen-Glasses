# Tasks: Web setup and pairing page

**Input**: [spec.md](spec.md) and [plan.md](plan.md) · **Needs**: task 301 (done) and the approved pictures

## In short

Ten steps: safe page files, shared files, the pairing page, then final checks. Run new tests and see them fail before writing the code. The unsafe-code checks in T003 use bad examples instead, because safe starter files already pass.

`[P]` steps can run at the same time. `[US1]`–`[US3]` are the spec's stories. Codex writes the code after the team lead has seen all three planning files.

## Phase 1: User Story 1 - Load the page safely (P1)

**Goal**: only the listed page files load without a token.
**Independent test**: run `tests/api/test_pages.py` with a client that has no token.

- [x] T001 [US1] Write failing tests in `tests/api/test_pages.py`, with names starting `test_security_pairing_code_`:
  - Each listed address returns 200, the right media type, `nosniff` and `no-cache`, without a token. `/pair` and `/pair/` return the same page without a redirect.
  - Each listed file exists inside `static/` and is not a symbolic link (a shortcut to another file). Every file in `static/` is listed, except `js/messages.js`.
  - Listed files return 403 outside the local network, or with another website's `Origin` header.
  - Without a token, every method and path from `app.openapi()["paths"]` returns 401, except `GET /api/health` and `POST /api/pair`. Use sample values in paths. `/docs`, `/openapi.json` and both live connections are also refused.
  - Without a token, these return 401: unlisted files, `/js/messages.js`, `/js/../app.py`, `/js/%2e%2e/app.py`, `//pair` and `POST /pair/`. Call the app directly (ASGI) for `/js/../app.py` and `//pair`, because `TestClient` changes those paths.
- [x] T002 [US1] Add `PAGE_FILES` and its `GET` routes in `src/zen_glasses/api/pages.py`. Include the routes in `src/zen_glasses/api/app.py`, and add only their `GET` requests to `PUBLIC_REQUESTS`. Keep `check_connection` first. Create a small starter file in `src/zen_glasses/api/static/` for each listed file. T001 passes, and all existing API tests pass unchanged.

## Phase 2: User Story 2 - Share one small base (P1)

**Goal**: later pages use the same look, request code and message descriptions.
**Independent test**: the message and page-file tests pass.

- [x] T003 [US2] Add tests in `tests/api/test_pages.py` (the first three fail now):
  - `static/js/messages.js` has one JSDoc type for each `Message` subclass in `src/zen_glasses/api/messages.py`. Names, fields, optional fields and fixed values match.
  - The shared styles contain every value in the plan's table.
  - `api.js` exports `BrainError`, `request`, `pair`, `goToPair`, `nextPage` and `liveUrl`.
  - Page files do not contain `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval(`, `new Function`, inline scripts, `on…=` attributes or links to other websites. Each rule must catch a small unsafe example.
- [x] T004 [P] [US2] Write the message types in `src/zen_glasses/api/static/js/messages.js` and the shared look in `src/zen_glasses/api/static/css/glass.css`.
- [x] T005 [P] [US2] Write the shared functions in `src/zen_glasses/api/static/js/api.js`, following every address, token, error and return rule in the plan. Together, T004 and T005 make T003 pass.

**Checkpoint**: the shared files are ready.

## Phase 3: User Story 3 - Pair a device (P1)

**Goal**: the normal, wrong-code, locked-out and no-connection states work.
**Independent test**: check all four states in a browser (T010).

- [x] T006 [US3] Write failing tests. In `tests/api/test_pairing.py`, check that the fifth wrong code and every try during the lockout return `Retry-After: 60`, with the same status and message as before. An ordinary wrong code has no `Retry-After`. In `tests/api/test_pages.py`, check that the page has a form, a labelled six-digit input, a button, a `role="alert"` message, and both icons.
- [x] T007 [US3] Add `Retry-After` to the lockout error in `src/zen_glasses/api/app.py`, using `WAIT_SECONDS`. Change nothing else in pairing.
- [x] T008 [US3] Build `src/zen_glasses/api/static/pair/index.html`, `pair.css` and `pair.js` from the plan and the approved `pair-01` to `pair-04` pictures. Leave out the mock-up and "example" labels. T006 and the page-file tests pass.

## Phase 4: Final checks

- [x] T009 Update `docs/system.md`: the public page files and `Retry-After` (§3.1), and the approved darker cards (§5.4). In `docs/README.md`, explain how to pair at `https://<laptop-ip>:8000/pair`. Run `make check`, `make smoke` and `make security`; read and record each result.
- [ ] T010 Run `ZEN_DETECTIONS=fake make brain` with the team's existing local HTTPS certificate. In a browser at 1440 × 900 and 393 × 852, check:
  - typing, pasting, Enter, keyboard focus and screen-reader labels;
  - a wrong code, five wrong codes, reloading during the lockout, trying again after 60 seconds, and the right code;
  - a stopped brain, blocked storage, and allowed and unsafe return addresses (allowed pages give a 401 until their own task);
  - in the browser console, `request` refuses other websites and paths outside `/api/`. `liveUrl` refuses other paths. A refused token opens `/pair/` with the right return address, but a 403 does not.

  Save screenshots of all four states at both sizes for the pull request, using codes that no longer work. Record anything not tested. Without a certificate, leave this step open.

## Dependencies

- T001 → T002 → T003 → T004 and T005 → T006 → T007 → T008 → T009 → T010.
- T001–T009 need no phone or certificate. T010 needs the certificate. Task 403 checks a real iPhone.

## Implementation strategy

Finish each phase before starting the next. Build nothing for later pages. If a step needs a new package or changes an existing test, stop and ask the team lead.
