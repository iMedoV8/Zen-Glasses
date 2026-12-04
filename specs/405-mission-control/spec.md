# Spec: mission control page (405)

> **In short.** `/audience/` on the laptop mirrors the helmet camera with its boxes, lists what is in view, today's sightings, reminders and models, and has the A/B model switch, the cloud switch and a command box. This spec records the page and its first follow-up: making the mirror smooth.

Requirements: `screen-audience-mirror` and the screens in [docs/design.md](../../docs/design.md) (approved still for mission control). Privacy: the mirror stays on the laptop (`privacy-stays-on-laptop`).

## Follow-up: smooth mirror (team lead, 2026-12-04)

**Why.** In the live test the page felt laggy. Research found: the boxes are drawn before the new picture has decoded, so they fall out of step; every box and list is rebuilt for every picture; the side panels reload up to 8 requests every 15 seconds and refreshes can overlap; expensive blurs sit over the moving picture.

1. **Picture and boxes change together.** The page keeps only the newest complete frame (picture plus its boxes, matched by `frame_id`), decodes the picture off-screen, then shows picture and boxes in the same animation frame. A late decode never covers a newer frame. A failed decode keeps the last good pair.
2. **Less work per picture.** Box elements are reused by `track_id`. "In view now" and the status line change only when their content changes.
3. **Calmer panels.** At most one memory refresh runs at a time; a second request while one runs makes one more afterwards, not many. Lists are replaced only when their rows changed. Events (assistant reply, reminder, teaching finished) trigger a refresh; the timer is a 30-second fallback.
4. **Cheaper styles** (Claude, design): no backdrop blur over the moving picture; same colours with solid fills.
5. **Not in this follow-up:** changing the WebSocket format (one combined or binary message). That needs a measurement first and a decision on `docs/system.md` §3.2.

The look, text and layout stay as approved. No new data leaves the laptop.

## Success criteria

- A browser test holds frame 2's decode, sends frame 3, and never sees a picture with another frame's boxes.
- Identical rows keep the same elements; two refresh requests while one is running cause one extra request.
- `make check` passes; screenshots before and after match the approved look.
