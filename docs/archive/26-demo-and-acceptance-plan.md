# 26 — Demo plan: the presentation script and the "ready" checks

> **In short.** The 8.5-minute live demo for the course presentation, step by step; the 14 **demo checks** that must all pass (in two rehearsals in a row) before we call the demo ready; what to do when something breaks on the day; and the rehearsal checklist.
>
> **Who reads it:** everyone before rehearsals; Member 2 leads the demo.

| Field | Value |
|---|---|
| Covers | All "Must" requirements; `reliable-demo-twice` |
| Owners | Member 2 (runs the demo), Member 3 (headset, slides), team lead (says when it is ready) |

## 1. What the demo must show

1. **What training adds** (what the instructor cares about most), live and in numbers.
2. Every main feature once, in under 9 minutes.
3. Honesty: what we trained, what is ready-made (pretrained), what runs in the cloud, and where it fails.

## 2. The setting

- The laptop runs the brain; the projector shows the audience page; the headset phone uses the laptop's private Wi-Fi hotspot.
- On the table: **four identical bottles**, keys, a bag, a medicine box.
- People: a teammate wears the headset; a TA volunteers (we ask for consent before the session and they sign the form).

## 3. The script (about 8.5 minutes)

| # | Time | Part | What happens | What it shows | Requirements |
|---|---|---|---|---|---|
| 1 | 0:00 | Hook | "Four identical bottles. Which one is yours?" | The problem | — |
| 2 | 0:30 | Watch it learn | Animation: the lookalikes' fingerprints move apart as training goes on; the ladder chart with error ranges | The training ladder | `train-evaluate`, `train-learning-animation` |
| 3 | 1:30 | Which one is mine | The TA marks their bottle and shuffles; the wearer looks → only the TA's bottle gets a label. The presenter switches to the **untrained** model → wrong or no label. Switch back | Trained vs untrained | `mine-name-only-if-sure`, `mine-model-switch`, `screen-model-switch-button` |
| 4 | 2:45 | Meet the TA | Wearer: "this is Dr. X" → the glasses ask for consent → the TA says "yes" → the name follows the face | Learning a person, with consent | `faces-detect`, `faces-name-if-sure`, `faces-consent-first`, `teach-start` |
| 5 | 3:30 | Person reminder | "Remind me to ask Dr. X about the deadline" → the TA steps out and back in → the reminder pops up and is read aloud | Person reminder | `remind-on-person`, `remind-fire`, `remind-show-and-say` |
| 6 | 4:15 | Reminder on a lookalike | A reminder on the TA's bottle ("refill me") → only that bottle triggers it | The right lookalike | `remind-right-lookalike` |
| 7 | 5:00 | Teach a new item | "This is my charger" → learned in seconds → labelled | Learning from a few pictures | `teach-start`, `teach-collect-pictures`, `teach-no-retraining` |
| 8 | 5:30 | Did I do it today? | Earlier the wearer held the medicine up close; now asks → "seen held up close at …" + snapshot | The up-close rule | `did-i-log-up-close`, `did-i-answer`, `did-i-honest-wording` |
| 9 | 6:00 | Where and who | "Where are my keys?" → last seen + snapshot; "Who did I see today?" → Dr. X and the time | Memory | `where-last-seen`, `where-honest-wording`, `faces-who-today` |
| 10 | 6:45 | Ask anything | The wearer holds an unfamiliar object or a menu in another language: "Zen, what is this?" → an answer card labelled "cloud model (pretrained)". The audience page shows the exact picture that was sent, with the TA's face blurred | Cloud only when asked, privacy | `ask-question`, `ask-blur-faces`, `ask-label-answer`, `ask-sending-sign` |
| 11 | 7:15 | Forget | "Forget Dr. X" → confirm → the name disappears; the deleted counts are shown | Privacy | `forget-by-name`, `forget-delete-all`, `forget-gone-from-view`, `forget-report` |
| 12 | 7:45 | Honesty slide | Table of trained by us / pretrained / cloud; failure cases; privacy measures | Honesty | `easy-trained-vs-pretrained` |
| 13 | 8:15 | Close | "Ask it anything, and it knows **your** things" + results summary | — | — |

## 4. Demo checks

The demo is **ready** when all 14 checks pass in two rehearsals in a row.

| Demo check | Passes when | Requirements |
|---|---|---|
| Which one is mine | The right bottle gets the label in at least 8 of 10 shuffles, with the trained model | `mine-name-only-if-sure` |
| Model switch | The switch takes effect within 1 second, and the audience page shows which model is active | `mine-model-switch`, `screen-model-switch-button` |
| Enrol a person with consent | Learned in 10 seconds or less; without a "yes", nothing is stored | `faces-consent-first`, `teach-collect-pictures` |
| Person reminder | Fires within 1.5 seconds of the person coming back, and is read aloud | `remind-fire`, `remind-show-and-say`, `speed-reminder` |
| Lookalike item reminder | Fires only on the right bottle, 5 times out of 5 | `remind-right-lookalike` |
| Teach a new item | Recognised from the next frames after "Learned" | `teach-no-retraining` |
| Did I | Right answer for an item held up close, and for a quick glance (which must not count) | `did-i-answer`, `did-i-ignore-glances` |
| Where and who | Right last-seen place and snapshot; right list of people | `where-last-seen`, `faces-who-today` |
| Forget | The label is gone from the next frame; the database and files hold nothing about the person | `forget-delete-all`, `forget-gone-from-view` |
| Voice works without models | Every demo phrase works by voice; with the cloud off and Ollama stopped, they still work through the backup rules | `voice-fallback-parser`, `reliable-fallback-commands` |
| Runs twice | The whole script runs twice without restarting the brain | `reliable-demo-twice` |
| Stranger stays unknown | A stranger walks through the view: no name, nothing stored | `faces-strangers-unknown` |
| Ask with a person in view | Answer in under 5 seconds; every face in the sent picture is blurred; the sending sign shows; nothing stored | `ask-question`, `ask-blur-faces`, `ask-no-send-if-unsure`, `ask-no-tools`, `ask-sending-sign`, `speed-ask` |
| No internet | With the internet cut: "ask" says "I can't reach the cloud right now", and every other demo command still works | `ask-offline-ok`, `reliable-fallback-commands` |

## 5. If something breaks on the day

| Problem | What we do |
|---|---|
| The phone stream fails | Switch to the laptop webcam (the presenter holds the "glasses") |
| Voice is misheard | Type the command on the memory page |
| Cloud slow or no internet | Commands fall back to Ollama, then the backup rules, by themselves; skip the "Ask anything" part |
| Ollama slow | The backup rules answer by themselves |
| Bad lighting breaks recognition | Move the items under the prepared lamp; otherwise play the backup video for that part |
| The brain crashes | Restart it (under 60 seconds, `reliable-start-60s`) while showing the results slides |
| Everything fails | Play the backup video (it records every part) and walk through the results |

## 6. Rehearsal checklist

- [ ] Rehearse in the presentation room (lighting, Wi-Fi, projector)
- [ ] Models downloaded; offline test passed (internet cut, cloud features fall back)
- [ ] Cloud API key set on the demo laptop; provider spending limit checked; internet on the hotspot tested in the room
- [ ] Phone charged, power bank ready, Do Not Disturb on
- [ ] Consent form signed by the TA volunteer (or use a teammate)
- [ ] Memory reset to the demo state (taught items, a keys sighting, a medicine event)
- [ ] Backup video on the laptop and on a USB stick
- [ ] Slides ready: ladder results, honesty slide, privacy slide
- [ ] Timed: script under 9 minutes
- [ ] All 14 demo checks passed twice in a row

## 7. Backup video

Record each part of the script separately as soon as the feature works (screen recording of the audience page plus the phone view), then make a final cut once everything works. Keep people who did not agree out of all footage.
