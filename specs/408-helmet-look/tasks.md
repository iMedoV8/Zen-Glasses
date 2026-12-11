# Tasks: Helmet look

**Input**: [spec.md](spec.md) and [plan.md](plan.md) · **Needs**: task 407's code and the approved stills

## In short

7 steps. T001 is done (commit ab3ce15). Tests first for new code; browser and phone checks by hand.

- [x] T001 Headset page in the helmet look, with tests `test_screen_stereo_view_draws_the_helmet_look` and `..._text_never_below_13px` (Claude, ab3ce15).
- [x] T002 Pairing page look: `pair/index.html` and `pair.css` from stills 04–06, keeping every id and rule (Claude).
- [x] T003 Failing tests in `tests/api/test_pages.py` for the pairing views (the `data-view` values, `#scan-code`, `#show-form`, `#start-link`; `#` cleared before pairing), then the `pair.js` changes in the plan (Codex).
- [x] T004 Failing test that an enrolment message carries `collected` and `wanted`, then the change in `api/messages.py` and `api/live.py`; update `docs/system.md`'s example message (Codex).
- [x] T005 Codex reviews the Claude-written look (ab3ce15 and T002), read-only; Claude fixes what is real.
- [x] T006 Browser check of every pairing view and headset state at phone size; screenshots against the stills; `make check`, `make smoke`, `make security`.
- [ ] T007 Phone check by the team lead in the VR box, recorded honestly in the PR.
