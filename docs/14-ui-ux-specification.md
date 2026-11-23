# 14 — UI/UX Specification

| Field | Value |
|---|---|
| Scope | Headset view, audience view, memory view, lab app |
| Status | Low-fidelity specification. Visual stills are made later with the `impeccable` skill and approved by the team lead before code (RULES §9) |
| Requirements | FR-UI-001…011, FR-REC-006, FR-VOI-005/006, NFR-USE-001…005 |
| Decisions | [ADR-0006](adr/0006-nextjs-screens.md), [ADR-0012](adr/0012-phone-browser-headset.md) |

## 1. Design principles

1. **Calm, glanceable, honest.** Show only what matters now; never show a name the system is not sure about.
2. **Vision-style glass.** Frosted translucent cards with soft depth, rounded corners, white text, anchored to the thing they describe.
3. **Readable in a VR box.** Large type, high contrast against any background (card backdrop blur + dark tint).
4. **Explain the AI to the audience.** The audience view shows scores, which model is active, and what is pretrained vs trained by us.
5. **Every voice action has a visible twin.** Replies are text and speech; every command can be typed.

## 2. Screen inventory

| Screen | Route | Device | Users | Requirements |
|---|---|---|---|---|
| Headset view | `/headset` | Phone in VR box | Wearer | FR-UI-001…005, -009…011 |
| Audience view | `/audience` | Projector / laptop | Presenter, TA | FR-UI-006, -007, NFR-USE-005 |
| Memory view | `/memory` | Laptop browser | Wearer, presenter | FR-UI-008, FR-VID-001, FR-FGT-001 |
| Pairing screen | `/pair` | Any | All | NFR-SEC-002 |
| Lab app | Streamlit `:8501` | Laptop | ML engineer | FR-ML-012, experiments |

## 3. Navigation and flows

```mermaid
flowchart LR
    pair[/pair<br/>enter 6-digit code/] --> headset[/headset/]
    pair --> audience[/audience/]
    pair --> memory[/memory/]
    headset -->|hold talk / tap box| cmd{{command}}
    cmd -->|reply card| headset
    memory -->|forget, edit, upload video| memory
    audience -->|switch model| audience
```

### 3.1 Enrolment flow (headset)

```mermaid
flowchart TD
    a["Wearer: 'this is Omar'"] --> b{person?}
    b -- yes --> c["Card: 'Does Omar agree to be recognised?' · Yes / No"]
    c -- Yes --> d["Card: 'Learning Omar… hold still' + progress ring 0→10"]
    c -- No / 10 s --> x["Card: 'Okay, I won't remember Omar.'"]
    b -- item --> d
    d -- done --> e["Card: 'Learned Omar ✓'"]
    d -- failed --> f["Card: 'Hold it closer and try again'"]
```

## 4. Headset view (`/headset`)

### 4.1 Layout (landscape, two eye views)

```text
┌──────────────────────────────┬──────────────────────────────┐
│ ● camera on        4.1 fps   │ ● camera on        4.1 fps   │
│                              │                              │
│        ╭───────────────╮     │        ╭───────────────╮     │
│        │ Sara's bottle │     │        │ Sara's bottle │     │
│        ╰───────┬───────╯     │        ╰───────┬───────╯     │
│            ┌───┴───┐         │            ┌───┴───┐         │
│            │ 🍶    │         │            │ 🍶    │         │
│            └───────┘         │            └───────┘         │
│  ╭─────────────────────────╮ │  ╭─────────────────────────╮ │
│  │ 🔔 Pack the charger     │ │  │ 🔔 Pack the charger     │ │
│  ╰─────────────────────────╯ │  ╰─────────────────────────╯ │
└──────────────────────────────┴──────────────────────────────┘
        left eye                        right eye
```

- The camera feed fills each half; the same overlay is drawn in both halves (ADR-0012).
- **Label card:** above the box, connected by a thin line; name only (scores are for the audience view).
- **Unsure card (optional setting):** small grey card "not sure", no name.
- **Unknown face:** no card, or a faint outline only.
- **Reminder card:** bottom centre, bell icon, stays 6 s, read aloud.
- **Assistant reply card:** bottom centre, with a small snapshot thumbnail when there is evidence.
- **Status chip:** top left "● camera on" (always visible, FR-UI-009), connection state, FPS.
- **Session timer:** after 10 minutes, card "Time for a break" (NFR-USE-004).

### 4.2 Controls

Inside the VR box the screen cannot be touched, so:

| Control | Primary | Fallback |
|---|---|---|
| Talk | Bluetooth clicker / headphone button → push-to-talk | Presenter triggers from the audience view |
| Yes / No (consent, confirmation) | Spoken "yes"/"no" | Audience view buttons |
| Tap a box | Not available in the box | Memory view or audience view click |
| Start/stop streaming | Before inserting the phone | — |

### 4.3 States

| State | What the wearer sees |
|---|---|
| Connecting | Centre card "Connecting to Zen…" |
| Models loading | "Getting ready…" with progress |
| Streaming | Camera + overlays |
| Reconnecting | Top chip "Reconnecting…"; overlays fade |
| Listening | Pulsing mic ring at the bottom |
| Thinking | Three-dot card |
| Error | Card with plain words: "Lost the laptop. Check Wi-Fi." |

## 5. Audience view (`/audience`)

```text
┌──────────────────────────────────────────────┬─────────────────────────────┐
│  WEARER'S VIEW (mirror)                       │ MODEL                        │
│  ┌──────────────────────────────────────┐    │ ◉ Trained by us (zen-ft)     │
│  │  [Sara's bottle 0.93]                 │    │ ○ Pretrained DINOv2 (frozen) │
│  │  [— 0.41 not sure]   [— 0.38]         │    │ threshold 0.62               │
│  │  [Omar 0.71]                          │    ├─────────────────────────────┤
│  └──────────────────────────────────────┘    │ LIVE LOG                     │
│  fps 4.2 · latency p50 230 ms                 │ 10:05:10 Sighting Sara's     │
├──────────────────────────────────────────────┤   bottle (0.93) near laptop  │
│ REMINDERS            │ ASSISTANT              │ 10:05:12 Reminder → Omar     │
│ pending 2 · fired 1  │ "where are my keys?"   │ 10:05:20 Command where (llm) │
│                      │ → Last seen 08:12 …    ├─────────────────────────────┤
│                      │ (handled by: fallback) │ LADDER RESULTS (Recall@1)    │
│                      │ [Yes] [No] (confirm)   │ ▇▇▇▇▇▇▇▇ rung 0…8            │
└──────────────────────┴────────────────────────┴─────────────────────────────┘
```

- Every detection shows its score; unsure detections show "—" and the score.
- The model panel always states **trained by us** or **pretrained** (NFR-USE-005).
- The model switch shows a confirmation toast and the label changes from the next frame.
- The ladder chart reads `results/ladder_summary.csv` through `/api/training/summary`.

## 6. Memory view (`/memory`)

```text
┌───────────────┬────────────────────────────────────────────────────────┐
│ ITEMS         │  Sara's bottle                         [Rename] [Forget]│
│  Sara's bottle│  Lookalike group: steel-bottles · 12 examples           │
│  Keys         │  Last seen: 08:12 near laptop  [snapshot]               │
│  Charger      │  ───────────────────────────────────────────────────── │
│ PEOPLE        │  Timeline  [today ▾] [items ▾]                          │
│  Omar ✓consent│   08:12  Keys       near laptop      [img]              │
│               │   09:40  Omar       —                [img]              │
│ REMINDERS     │  ───────────────────────────────────────────────────── │
│  + New        │  Reminders: "Pack the charger" on Bag · pending [✎][🗑] │
│ VIDEO SEARCH  │  ───────────────────────────────────────────────────── │
│  Upload…      │  Ask: [ where are my keys?              ] [🎤] [Send]   │
└───────────────┴────────────────────────────────────────────────────────┘
```

Forget opens a dialog: "Delete everything about Omar? This cannot be undone." with the counts that will be deleted, and a red **Delete** button.

## 7. Visual language (input to the stills)

| Token | Proposal |
|---|---|
| Card background | White at ~18% opacity, backdrop blur 24 px, 1 px white border at 30% |
| Text | White, semibold; headset label ≥ 28 px equivalent per eye |
| Accent | One calm accent (soft teal) for "confirmed"; amber for reminders; grey for unsure |
| Corners | 20–24 px radius |
| Motion | Cards fade and scale in over 150 ms; no bouncing |
| Font | System UI font (SF Pro on iOS, Roboto on Android) |
| Contrast | Card tint ensures ≥ 4.5:1 for text over any camera background |

Final colours, type and layout are decided in the stills (`impeccable`) and recorded in a `DESIGN.md` later.

## 8. Copy (wording)

| Situation | Text |
|---|---|
| Where, found | "Last seen at 08:12 near the laptop." |
| Where, never | "I haven't seen your passport yet." |
| Did I, found | "I saw your medicine held up close at 08:14." |
| Did I, not found | "I didn't see your medicine held up close today." |
| Who | "Today you saw Omar at 10:05 and Sara at 13:40." |
| Consent | "Does Omar agree to be recognised?" |
| Forget confirm | "Delete everything about Omar? This can't be undone." |
| Not understood | "Sorry, I can: learn something, remind you, find something, tell you who you saw, check if you did something, list reminders, or forget." |
| Unsure | "not sure" |

## 9. Accessibility

- All replies are text and speech (NFR-USE-003).
- Memory and audience views: keyboard navigable, labelled controls, WCAG 2.1 AA contrast.
- Headset: large type, no information conveyed by colour alone (icons + text).

## 10. Usability evaluation

Three first-time wearers perform: find keys, identify own bottle, set a reminder (NFR-USE-002). Record success, time and comments; fix the top issues before the demo.
