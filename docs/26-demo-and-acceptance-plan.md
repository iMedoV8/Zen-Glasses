# 26 — Demo and Acceptance Plan

| Field | Value |
|---|---|
| Purpose | The course presentation script, the acceptance tests that say "ready", fallbacks and the rehearsal checklist |
| Requirements | All Must requirements; NFR-REL-001 |
| Owner | Member 2 (demo lead), Member 3 (headset, slides), team lead (acceptance) |

## 1. Demo goals

1. Show **what training adds** (the instructor's priority) — live and in numbers.
2. Show every core feature once, in under 8 minutes.
3. Be honest: what is trained by us, what is pretrained, where it fails.

## 2. Setting

- Laptop (brain) + projector showing `/audience`; headset phone on the laptop's private hotspot.
- Table with **four lookalike bottles**, keys, a bag, the medicine box.
- Participants: a teammate wears the headset; a TA volunteers (consent asked before the session, form signed).

## 3. Script (~8 minutes)

| # | Time | Segment | What happens | Shows | Requirements |
|---|---|---|---|---|---|
| 1 | 0:00 | Hook | "Four identical bottles. Which one is yours?" | Problem | — |
| 2 | 0:30 | Watch it learn | Animation: lookalike embeddings separate from epoch 0 to final; ladder chart with CIs | Training ladder | FR-ML-011, -012 |
| 3 | 1:30 | Which one is mine | TA marks their bottle, shuffles; wearer looks → only the TA's bottle gets the glass card; presenter switches to **untrained** → wrong/no card; switch back | Trained vs pretrained | FR-REC-003, -006, FR-UI-007 |
| 4 | 2:45 | Meet the TA | Wearer: "this is Dr. X" → consent question → TA says "yes" → name follows the face | Enrolment + consent | FR-FAC-001…003, FR-ENR |
| 5 | 3:30 | People reminder | "Remind me to ask Dr. X about the deadline" → TA steps out and back → reminder card + speech | People reminder | FR-REM-002…004 |
| 6 | 4:15 | Object reminder on a lookalike | Reminder on the TA's bottle ("refill me") → only that bottle triggers it | Lookalike reminder | FR-REM-007 |
| 7 | 5:00 | Teach a new item | "This is my charger" → learned in seconds → labelled | Few-shot enrolment | FR-ENR-001…004 |
| 8 | 5:30 | Did I do it today? | Earlier the wearer held the medicine up close; now asks → "seen held up close at …" + snapshot | Up-close rule | FR-DID-001…003 |
| 9 | 6:00 | Where did I leave it? / who did I see? | "Where are my keys?" → last seen + snapshot; "Who did I see today?" → Dr. X with time | Memory | FR-MEM-004/5, FR-FAC-005 |
| 10 | 6:45 | Forget | "Forget Dr. X" → confirm → name disappears; counts shown | Privacy | FR-FGT-001…004 |
| 11 | 7:15 | Honesty slide | Trained vs pretrained table; failure cases; privacy measures | Integrity | NFR-USE-005 |
| 12 | 7:45 | Close | One-line takeaway + results summary | — | — |

## 4. Acceptance tests (the demo is "ready" when all pass in two consecutive rehearsals)

| AT | Test | Pass criterion | Requirements |
|---|---|---|---|
| AT-01 | Lookalike identification | Correct card on the right bottle in ≥ 8 of 10 shuffles with the trained model | FR-REC-003 |
| AT-02 | Model switch | Switch takes effect within 1 s; audience shows which model | FR-REC-006, FR-UI-007 |
| AT-03 | Person enrolment with consent | Enrolled in ≤ 10 s; without "yes", nothing stored | FR-FAC-003, FR-ENR-003 |
| AT-04 | People reminder | Fires within 1.5 s of the person reappearing; read aloud | FR-REM-003, -004, NFR-PERF-002 |
| AT-05 | Lookalike object reminder | Fires only on the right bottle in 5 of 5 tries | FR-REM-007 |
| AT-06 | Teach a new item | Recognised from the next frames after "Learned" | FR-ENR-004 |
| AT-07 | Did I | Correct answer for a held-up item and for a glance decoy | FR-DID-002, -004 |
| AT-08 | Where/who | Correct last-seen place and snapshot; correct people list | FR-MEM-004, FR-FAC-005 |
| AT-09 | Forget | Label gone next frame; DB and files contain nothing about the person | FR-FGT-002, -003 |
| AT-10 | Voice robustness | All demo phrases work by voice; with Ollama stopped they work via fallback | FR-VOI-004, NFR-REL-002 |
| AT-11 | Stability | Whole script twice without restarting the brain | NFR-REL-001 |
| AT-12 | Privacy | Stranger walks through view: no name, no stored rows | FR-FAC-004 |

## 5. Fallbacks during the demo

| Problem | Immediate fallback |
|---|---|
| Phone stream fails | Switch camera to the laptop webcam ("glasses" held by the presenter) |
| Voice misheard | Type the command in the memory view |
| Ollama slow | Fallback answers automatically |
| Lighting breaks recognition | Move items under the prepared lamp; else show backup video for that segment |
| Brain crash | Restart (< 60 s, NFR-REL-005) while showing the results slides |
| Total failure | Play the backup video (records every segment) and walk through results |

## 6. Rehearsal checklist

- [ ] Rehearse in the presentation room (lighting, Wi-Fi, projector)
- [ ] Models cached; laptop offline test passed
- [ ] Phone charged + power bank; Do Not Disturb on
- [ ] Consent form signed by the TA volunteer (or use a teammate)
- [ ] Memory DB reset to the demo state (enrolled items, keys sighting, medicine event)
- [ ] Backup video on the laptop and a USB stick
- [ ] Slides: ladder results, honesty slide, privacy slide
- [ ] Timer: script ≤ 8 minutes
- [ ] Acceptance tests AT-01…AT-12 passed twice in a row

## 7. Backup video plan

Record each script segment separately as soon as the feature works (screen recording of `/audience` + phone view), then a final cut once all features work. Keep raw footage free of non-consenting people.
