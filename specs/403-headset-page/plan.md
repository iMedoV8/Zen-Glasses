# Implementation Plan: Headset page

**Branch**: `task/403-headset-page` (from task 402) | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

## In short

```text
load → token check → Start (in the hand): motion, camera, screen awake
     → [T011: eye spacing in the box] → connect → send one picture → wait for its answer
                                                       ↑                    ↓
                                                       └──── show cards ────┘
hidden or closed → stop camera, pictures and connection
```

## Technical Context

Plain HTML, CSS and JavaScript (Decisions 15–17). No new package, Node, build step, online file, message or database change.

## Project Structure

```text
src/zen_glasses/api/
├── __main__.py             # find dead connections sooner
├── pages.py                # add each new file to the fixed list
└── static/
    ├── js/live.js          # connect and reconnect; the audience page can reuse it
    └── headset/
        ├── index.html, headset.css, manifest.webmanifest
        ├── headset.js      # start, stop and page states
        ├── camera.js       # camera and one picture at a time
        ├── cards.js        # both eyes, cards and head turns
        ├── maths.js        # calculations only
        └── eye-spacing.js  # T011 only
```

`/headset` and `/headset/` serve the same page. The script changes the address to `/headset/` and keeps `?mono=1`, so `goToPair()` can return. Pairing drops `?mono=1`; open it again afterwards. `api.js` does not change.

## Design

### Start and stop

- On load, `request("/api/models")` checks the token. A 401 opens `/pair` before the phone goes into the box.
- **Start** asks for motion first, because iPhone needs a tap for that. Then it starts the camera and, if possible, keeps the screen awake.
- Prefer the rear camera. Stereo refuses a front camera; mono also allows a laptop webcam. In portrait, stereo asks the user to turn the phone.
- `visibilitychange` (hidden) and `pagehide` stop everything. Restart on return only if the user had pressed **Start**. Number each start, so a camera that opens late for an old one is stopped.
- The manifest needs `"scope": "/"` as well as `"start_url": "/headset/"`. Otherwise `/pair` is outside the Home Screen app. There is no custom icon.

### Pictures

- Draw the whole camera picture on one reused canvas: JPEG quality 0.7, longer side at most 640 px, never enlarged. The brain's limits are 2 MB and 12 megapixels.
- Send `hello` first. Send the next picture only after the answer with the same `frame_id`, or any `error`, and at least 250 ms after the last send. `MODEL_NOT_READY` shows "Getting ready…". Use a timeout, not a repeating 250 ms timer: with 260 ms answers, that sends only 2 pictures a second.
- The chip shows the average number of answers per second over the last 3 seconds.

### Connection

- If a connection takes over 3 seconds to open, or an answer takes over 4, close it. Try again after 1 second, unless the page is stopped. Ignore messages from old connections.
- Browsers hide why a live connection was refused. After a refusal, call `request("/api/models")`, one check at a time and without delaying the next try. A 401 opens `/pair`. After 5 seconds, show "Another headset may be connected." if the brain answered, or "Lost the laptop. Check Wi-Fi." if not.
- **Brain change:** set uvicorn's `ws_ping_interval=2.0` and `ws_ping_timeout=2.0`. With the 20-second defaults, a silent Wi-Fi drop can hold the only headset place for about 40 seconds. `BrainWebSocket` in `api/__main__.py` also closes the connection at once after a missed answer. Without it, Python waits 30 more seconds for a TLS goodbye that a lost phone cannot send. These values are **not tested on a phone**; T012 checks for unwanted disconnections.

### Eyes and cards

- `eyeLayout(width, mm)`: spacing = `round(width × mm / 147)` px; picture width = 95% of the smaller of the spacing and 40% of the screen. The screen is narrower than the 147 mm phone, so mm are approximate. Each eye's box keeps the camera's shape, so answer boxes line up. Mono may crop the edges, but keeps the centre.
- Use each `track_id` to keep the same card in both eyes, and move it with `transform`. Replacing cards stops them gliding. Smooth each box edge with a One Euro filter. Remove missing cards; clear all cards and filters on reconnect.
- A turn faster than 60° per second (untested starting value) hides cards straight away. They return only with the answer to a picture taken after the last fast turn.

### Eye spacing (T011 only)

Use one whole-screen `<button>`, so touch and Enter both arrive as `click`. Ignore taps less than 250 ms apart. Save whole millimetres as `zen.eyeSpacingMm`; use 60 for anything outside 54–70. If the page is hidden, stop the timer, save nothing and return to "Tap to start." Show the result for 1 second, remove the button, then connect and start the view. No pictures are sent before that, and task 404 adds its tap listener only afterwards.

## What can be checked where

| Where | What |
|---|---|
| Automatic tests (no phone or certificate) | Public files, page parts, manifest, safe code, ping settings |
| Laptop with the HTTPS certificate | Calculations, states, layout, reconnecting and stopping, with the fake brain and Chrome's fake camera (no real person) |
| Real iPhone and VR box | Home Screen app, pairing, permissions, rear camera, button or clicker, spacing, comfort, heat, speed, delay, head turns, Wi-Fi loss, teaching |

Without Node, `maths.js` has no automatic tests. Run T003's worked examples in the browser console and record them as **hand checks**; a Python copy would not test the JavaScript. The phone check replaces Phase 4.1's throwaway page.

## Constitution Check

- **Tests:** automatic tests come first. Existing tests only gain new files in their fixed list.
- **Privacy:** local HTTPS, pairing, the live stream stays on the laptop, strangers stay unknown, and nothing personal goes in Git. Nothing is sent to the cloud. With real recognition, the **brain** can save snapshots (Decision 19) and teaching close-ups (Decision 20). Point the camera only at objects.
- **Experiments:** none.
- **Speed:** `speed-4-fps` (4 or more pictures a second; round trip under 400 ms). There is no earlier page to compare with.
- **Review:** Codex wrote T001–T005, and Claude reviewed them. Claude wrote T006–T009 and, on 2026-12-01, the team lead let Claude review that work itself, so **no different AI model has reviewed it**. The PR says that no teammate reviewed it. **No merging during the rung 5 freeze.**

## Complexity Tracking

None.
