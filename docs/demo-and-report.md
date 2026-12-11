# Demo and report: the presentation script, the "ready" checks and the report outline

> **In short.** The talk is about 15 minutes and runs from the presentation deck in `presentation/` (task 410): the deck opens (about 4 minutes), the demo sits in the middle (about 7 minutes) and the deck closes (about 3 minutes). Each demo step has a replay inside the deck, so the talk never depends on the live demo; **L** switches any demo step to the live app. Below: the live demo script, step by step; the 15 **demo checks** that must all pass in two rehearsals in a row before we call the demo ready; what to do when something breaks on the day; the rehearsal checklist; and the chapters of the final report.
>
> **Who reads it:** everyone before rehearsals. The team lead runs the demo; the screens worker owns the headset, slides, backup video and report editing; the team lead says when it is ready.

## 1. The demo

**How it fits in the talk ([Decision 4 of the deck spec](../specs/410-presentation/spec.md)).** The deck in `presentation/` carries the whole talk: 16 slides in three acts (why and how we trained; the demo; evaluation and honesty). Its six demo slides (which one is mine, meet the TA and the person reminder, teach a new item, where are my keys, ask anything, forget) each play a replay labelled "Replay" by default. Pressing **L** dives into the live audience page; if the brain does not answer, the deck plays the recording in `presentation/media/` or the replay. How to use the deck: [presentation/README.md](../presentation/README.md). The live script below is what the team lead does when going live.

**What it must show**
1. **What training adds** (what the instructor cares about most), live and in numbers.
2. Every main feature once, in under 9 minutes.
3. Honesty: what we trained, what is pretrained, what runs in the cloud, and where it fails.

**The setting**
- The laptop runs the brain; the projector shows the audience page; the headset phone uses the laptop's private Wi-Fi hotspot.
- On the table: **four identical bottles**, keys, a bag, a medicine box.
- A teammate wears the headset. A TA volunteers, or a teammate plays the part.

**The script (about 8.5 minutes)**

| # | Time | Part | What happens | What it shows | Requirements |
|---|---|---|---|---|---|
| 1 | 0:00 | Hook | "Four identical bottles. Which one is yours?" | The problem | — |
| 2 | 0:30 | Watch it learn | Animation: the lookalikes' fingerprints move apart as training goes on; the ladder chart with error ranges | The training ladder | `train-evaluate`, `train-learning-animation` |
| 3 | 1:30 | Which one is mine | The TA marks their bottle and shuffles; the wearer looks → only the TA's bottle gets a label. The presenter switches to the **untrained** model → wrong or no label. Switch back | Trained vs untrained | `mine-name-only-if-sure`, `mine-model-switch` |
| 4 | 2:45 | Meet the TA | Wearer: "this is Dr. X" → the glasses learn the face → the name follows the face | Learning a person | `faces-learn-on-naming`, `faces-name-if-sure`, `teach-start` |
| 5 | 3:30 | Person reminder | The TA steps out → "Remind me to ask Dr. X about the deadline" → the TA comes back → the reminder pops up and is read aloud (the TA steps out first, because a reminder about someone already in view appears right away) | Person reminder | `remind-on-person`, `remind-fire` |
| 6 | 4:15 | Reminder on a lookalike | A reminder on the TA's bottle ("refill me") → only that bottle triggers it | The right lookalike | `remind-right-lookalike` |
| 7 | 5:00 | Teach a new item | "This is my charger" → learned in seconds → labelled | Learning from a few pictures | `teach-start`, `teach-no-retraining` |
| 8 | 5:30 | Did I do it today? | Earlier the wearer held the medicine up close; now asks → "seen held up close at …" + snapshot | The up-close rule | `did-i-log-up-close`, `did-i-answer` |
| 9 | 6:00 | Where and who | "Where are my keys?" → last seen + snapshot; "Who did I see today?" → Dr. X and the time (the cloud language model writes the answer from the matching sightings) | Memory | `where-last-seen`, `faces-who-today`, `ask-memory-context` |
| 10 | 6:45 | Ask anything | The wearer holds an unfamiliar object or a menu in another language: "Zen, what is this?" → an answer card labelled "cloud model (pretrained)". The audience page shows the exact picture that was sent | Cloud only when asked | `ask-question`, `ask-one-picture` |
| 11 | 7:15 | Forget | "Forget Dr. X" → the name disappears immediately and Zen says what was removed (and what may remain in older pictures) | Privacy | `forget-by-name`, `forget-delete-all` |
| 12 | 7:45 | Honesty slide | Table of trained by us / pretrained / cloud; failure cases; privacy measures | Honesty | `screen-audience-mirror` |
| 13 | 8:15 | Close | "Ask it anything, and it knows **your** things" + results summary | — | — |

## 2. Demo checks

The demo is **ready** when all 15 checks pass in two rehearsals in a row.

| Demo check | Passes when | Requirements |
|---|---|---|
| Which one is mine | The right bottle gets the label in at least 8 of 10 shuffles, with the trained model | `mine-name-only-if-sure` |
| Model switch | The switch takes effect within 1 second, and the audience page shows which model is active | `mine-model-switch` |
| Enrol a person | Learned in 10 seconds or less after "this is Dr. X" | `faces-learn-on-naming`, `teach-no-retraining` |
| Person reminder | Fires within 1.5 seconds of the person coming back, and is read aloud | `remind-fire`, `speed-reminder` |
| Lookalike item reminder | Fires only on the right bottle, 5 times out of 5 | `remind-right-lookalike` |
| Teach a new item | The name appears on the third matching picture in a row after "Learned" | `teach-no-retraining` |
| Did I | Right answer for an item held up close, and for a quick glance (which must not count) | `did-i-answer`, `did-i-log-up-close` |
| Where and who | Right last-seen place and snapshot; right list of people | `where-last-seen`, `faces-who-today` |
| Forget | The label is gone from the next detection result. Everything that [Decision 22](design.md#decisions) lists is deleted, and the app says which pictures may still show the person | `forget-delete-all` |
| Voice works without the cloud | Every demo phrase works by voice; with the cloud off, they still work through the simple rules | `voice-fallback-parser` |
| Runs twice | The whole script runs twice without restarting the brain | `reliable-demo-twice` |
| Stranger stays unknown | A stranger walks through the view: no name, and no fingerprint, sighting or snapshot of their own (they may be in the background of an item's snapshot or teaching close-up) | `faces-strangers-unknown` |
| Ask with a person in view | Answer in under 5 seconds; one shrunk picture is sent; the sending sign shows; nothing stored | `ask-question`, `ask-one-picture`, `speed-ask` |
| Cards stay on the right thing | Turning the head fast hides every card; they come back on the right things with the next answer; the wearer sees one picture, not two | `screen-cards-steady`, `screen-stereo-view` |
| No internet | With the internet cut: "ask" says "I can't reach the cloud right now", and every other demo command still works | `ask-cloud-switch`, `voice-fallback-parser` |

## 3. If something breaks on the day

| Problem | What we do |
|---|---|
| The phone stream fails | Switch to the laptop webcam (the presenter holds the "glasses") |
| Voice is misheard | Type the command on the memory page |
| Cloud slow or no internet | Commands fall back to the simple rules by themselves; skip the "Ask anything" part |
| Bad lighting breaks recognition | Move the items under the prepared lamp; otherwise play the backup video for that part |
| The brain crashes | Restart it (under 60 seconds) while showing the results slides |
| Everything fails | Play the backup video (it records every part) and walk through the results |
| A live step is not ready or fails | Press **L** again (or let it time out): the deck plays that step's recording or replay |

## 4. Rehearsal checklist

- [ ] Rehearse in the presentation room (lighting, Wi-Fi, projector)
- [ ] Models downloaded; offline test passed (internet cut, cloud features fall back)
- [ ] Cloud API key set on the demo laptop; free limits checked; internet on the hotspot tested in the room
- [ ] Phone cool and charged before each run (charge between runs, not while streaming), power bank ready for breaks, Do Not Disturb on
- [ ] Eye spacing set for the wearer in the box (the two crosses merge)
- [ ] Memory reset to the demo state (taught items, a keys sighting, a medicine event)
- [ ] Backup video on the laptop and on a USB stick
- [ ] Deck numbers refreshed from `results/` (`uv run python presentation/tools/export_numbers.py`); PDF backup made (`presentation/tools/make_pdf.sh`)
- [ ] The whole talk run twice from the deck alone, Wi-Fi off: 13 to 16 minutes, no stalls
- [ ] **L** tried with the brain running and with it stopped; **B** (bright room) checked in the room
- [ ] Deck and PDF opened on a second laptop
- [ ] Timed: the live demo part under 7 minutes
- [ ] All 15 demo checks passed twice in a row

**Backup video:** record each part of the script separately as soon as the feature works (a screen recording of the audience page plus the phone view), then make a final cut once everything works. Keep people who did not agree out of all footage.

## 5. The final report

### 5.1 Chapters, matched to the grading

| Grading criterion (weight) | Chapters |
|---|---|
| Problem selection (10%) | 1, 2 |
| Data and preparation (20%) | 3 |
| Building models, tuning, cross-validation (40%) | 4, 5 |
| Evaluation and results (20%) | 6, 7 |
| Documentation and presentation (10%) | The whole report and appendices |

| # | Chapter (about how long) | What goes in | Written by |
|---|---|---|---|
| 1 | Introduction (1 page) | The lookalike problem, the glasses, our contributions (training ladder, a moved-item evaluation on public data, working system), a preview of results | Screens worker, with the team lead |
| 2 | Background (1.5 pages) | Instance retrieval and metric learning (contrastive, triplet, batch-hard, multi-similarity, ArcFace, SupCon); DINOv2; LoRA; fair evaluation (Musgrave et al. 2020); memory-aid glasses; phone-in-a-viewer headsets (Google Cardboard; the open-source CardboardXR project our headset view learned from; Orion Vision OS, whose fine-tuned head-camera hand model beat a general one, the same story as our ladder) | Team lead |
| 3 | Data (3 pages) | SOP; CORe50, PODS and the room backgrounds (licences, splits by session, the person and face filter); why we used public data instead of recording our own (Decision 24); headset clips; voice set; the cleaning pipeline with counts; splits and leak prevention; problems met | Data worker |
| 4 | The training ladder (5 pages) | The problem as metric learning; the model; rungs 0–8, one section each (what, why, settings, search space, cross-checks); the threshold; compute used. Code snippets: loss, sampler, mining, LoRA | Team lead |
| 5 | The system (3 pages) | The big picture, recognition, memory and forget, reminders, teaching, faces, voice with backup rules, ask and memory answers through the cloud, the screens; trained by us vs pretrained vs cloud | Team lead and screens worker |
| 6 | Evaluation and results (5 pages) | Opens with the headline comparison (untrained vs final on the headset clips); the targets and whether each was met; the protocol; ladder tables on the four test sets and the moved-item check with intervals, paired differences, trained weights and time per picture; results by condition (group, session, small or cut-off items); the threshold table; losses and styles; the domain gap; the few-shot curve; live trials; voice word error rate and right-command rate (cloud vs simple rules); ask answers; speed | Data worker |
| 7 | Discussion (2 pages) | Answers to the research questions; mistakes; limitations (small own data, one team, pretrained and cloud parts); ethics and privacy, including what goes to the cloud | Everyone |
| 8 | Conclusion (0.5 page) | Summary; future work | Screens worker |

**Appendices:** requirements summary; configs and settings per rung; extra results; what we tell people before recording them; dataset descriptions for SOP, CORe50, PODS and the backgrounds; the models table ([training and data §11](training-and-data.md#11-models-we-use-and-who-trained-them)); a statement of AI-assistant use and who did what.

### 5.2 Figures and tables checklist

- [ ] System overview diagram
- [ ] Data pipeline diagram + sample crops (objects only)
- [ ] Dataset statistics table
- [ ] Ladder table per test set, and the ladder bar chart with intervals
- [ ] Domain-gap chart
- [ ] Few-shot curve
- [ ] "Watch it learn" stills (first vs final epoch)
- [ ] Precision–coverage curve with the threshold, and the threshold table
- [ ] Results by condition table (group, session, small, cut off)
- [ ] Targets table: target, result, met or not
- [ ] Live trials table
- [ ] Mistakes: tag counts and examples
- [ ] Trained by us vs pretrained vs cloud table

### 5.3 Writing rules

- Every number comes from `results/` and names its run.
- Say plainly what was not measured or did not work, and which targets were missed and by how much.
- Cite every source, dataset, model and tool; state the use of AI assistants (the course's academic integrity rule).
- Short, plain sentences, as in all our documents.

Drafts, in order: the data chapter at the data milestone, the training chapters when the ladder is done, the evaluation chapters when the evaluation is done, then everything together. The screens worker edits and assembles.
