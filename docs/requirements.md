# Requirements: what Zen Glasses must do

> **In short.** Every feature of Zen Glasses, written as a short list of plain requirements. Each one has a **tag** (a readable name such as `ask-one-picture`), a priority, and how we check it. Specs, tests and the build plan use these tags.
>
> **Who reads it:** everyone writing a spec or a test. Tests are named after the tag they check, for example `test_ask_one_picture`.

## How to read this

- **Tag:** the feature first, then what it does. The feature words are: `mine` (which one is mine), `where`, `teach`, `remind`, `faces`, `voice`, `ask`, `did-i`, `forget`, `video`, `screen`, `data`, `train`, `repeat`, `speed`, `privacy`, `security`, `reliable`, `easy`.
- **Priority:**
  - **Must**: the demo or the grade needs it.
  - **Should**: important, but can be cut if we are late (see the cut order in the [build plan](implementation-plan.md#12-if-we-fall-behind)).
- **Checked by:**
  - **Test**: an automated test.
  - **Demo check**: one of the 15 checks in the [demo plan](demo-and-report.md#2-demo-checks).
  - **Trial**: a live trial in [training and data §9](training-and-data.md#9-live-trials).
  - **Run log**: the training or benchmark output files.

A changed requirement is updated here, in the same pull request as the change.

## 1. Which one is mine?

Tell the wearer's own item apart from near-identical lookalikes, with **our trained model**.

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `mine-find-objects` | In every processed frame, the detector finds things of the kinds the wearer has taught (for example "bottle"), and the active model turns each one into a fingerprint (embedding). It also finds a fixed list of everyday kinds set in `configs/app.yaml` (Decision 22). An everyday object shows only its kind, marked as found by the pretrained detector: never an item's name, and it creates no sighting or reminder. | Must | Test |
| `mine-name-only-if-sure` | An object gets an item's name only when it matches that item better than any other **and** the match is above the confidence threshold. Within one lookalike group, only one object per frame can get a given name. A name appears only after the same match holds for 3 frames in a row. Otherwise, at most a grey "not sure" card is shown and no sighting is logged. | Must | Test; demo check "Which one is mine" |
| `mine-model-switch` | The presenter can switch, while running, between our trained model and the untrained pretrained model, from the audience page. Each model uses its own saved examples and threshold. The switch takes effect within 1 second. | Must | Demo check "Model switch" |

## 2. Where did I leave it?

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `where-log-sightings` | Every confidently recognised item or enrolled person is logged as a sighting, at most once every 10 seconds per thing. A sighting stores the time, the confidence, the box, a small snapshot of the whole picture (640 px at most, [Decision 19](design.md#decisions)), the other things in the frame, and the session (live or uploaded video). If a forgotten person was recognised in another thing's sighting, that sighting stays without its picture. | Must | Test |
| `where-last-seen` | Given a name, the glasses answer with the most recent sighting: "Last seen at 08:12 near the laptop", with the snapshot (unless forget removed it), or "I haven't seen it". They never claim the thing is there now. | Must | Test; demo check "Where and who" |

## 3. Teach a new item

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `teach-start` | The wearer starts teaching by saying or typing "this is <name>", or by tapping a box on the memory or audience page. What gets learned: the tapped box; otherwise the largest face (person) or the object nearest the centre (item). A new kind of thing (for example "charger") is added to the detector's words. If the name exists, the glasses ask whether to add pictures or pick another name. Adding pictures keeps every earlier one. An item keeps at most 50 views (5 teachings); when it is full, the glasses say so and suggest forgetting it and teaching it again. | Must | Test |
| `teach-no-retraining` | Teaching collects about 10 good pictures of an item from different views, skipping ones that are too small, blurry or almost the same as one already kept, and tells the wearer why with a short hint. It continues while good pictures keep arriving, waits when the item is out of view and checks it is the same item when it returns, and fails after 30 seconds without a new picture or 3 minutes in total. The wearer can cancel. (People keep the 10-second rule.) The glasses look for the new thing from the very next frame, without retraining any model. Its name appears on the third matching frame in a row, as `mine-name-only-if-sure` says. | Must | Test; demo check "Teach a new item" |

## 4. Reminders

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `remind-on-item` | The wearer can create an item reminder (which item + a note of 1–280 characters) by typing or voice. Reminders are waiting, delivered, dismissed or cancelled, and can be listed, edited and deleted. | Must | Test |
| `remind-on-person` | The wearer can create a person reminder that fires when an enrolled person is seen. | Must | Test; demo check "Person reminder" |
| `remind-fire` | A waiting reminder fires when its item or person has been recognised confidently for at least 1 second, counted from the first of the matches in a row, and never before the name is confirmed on the third. This includes a reminder created while its item or person is already in view. It appears as a glass card and is read aloud. It fires once and is marked delivered. If it is set to repeat, it stays waiting and fires again only after its item or person has been out of view (not recognised) for 5 minutes. | Must | Test; demo check "Person reminder" |
| `remind-right-lookalike` | An item reminder fires only on its own item, never on a lookalike. | Must | Trial; demo check "Lookalike item reminder" |

## 5. Faces

Faces use ready-made (pretrained) models: YuNet finds faces, SFace recognises them. We do not train them.

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `faces-learn-on-naming` | A person's face is learned when the wearer names it ("this is Dr. X"), with no consent step ([Decision 18](design.md#decisions)). The enrolment is saved with the date. Only enrolled people are named. | Must | Test; demo check "Enrol a person" |
| `faces-name-if-sure` | Faces are found in every processed frame. A face gets an enrolled person's name only above the face threshold, and the name follows the face as they move. | Must | Test; trial |
| `faces-strangers-unknown` | Unknown faces are shown as "unknown" at most. They never get a name, fingerprint, sighting or snapshot of their own. They may only appear in the background of a snapshot saved for an item or an enrolled person ([Decision 19](design.md#decisions)), or of an item's teaching close-up ([Decision 20](design.md#decisions)). | Must | Test; demo check "Stranger stays unknown" |
| `faces-who-today` | "Who did I see today?" lists the enrolled people seen since midnight, with the first and last time. | Must | Test; demo check "Where and who" |

## 6. Voice assistant

Speech becomes text with a cloud speech-to-text service (faster-whisper on the laptop is the backup). A cloud language model picks the command; if it is off, slow or wrong, simple rules do it instead. Typing always works.

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `voice-push-to-talk` | The headset and memory pages have a push-to-talk button (records up to 15 seconds) and a text box. On the headset, a tap anywhere on the screen (the VR box's button) or a Bluetooth clicker does the same. Every command can also be typed. Replies are shown as text and read aloud. | Must | Test |
| `voice-wake-phrase` | On the headset, saying "Hey Zen" starts a command, either in the same sentence ("Hey Zen, where are my keys?") or as the next thing said within 7 seconds. The phone streams its microphone sound live to the laptop over the local network; the laptop finds each stretch of speech (Silero VAD), writes it down with its fast speech model (Parakeet) and checks the opening for the wake phrase; when the opening only sounds close, the laptop's Whisper model checks it again with a "Hey Zen" hint (the earlier clip check stays as a fallback). Sound before the wake phrase stays only in a 1-second memory buffer and is never sent to the cloud, logged or kept. Changed to a live stream by task 409 (team lead, 2026-12-04). The status strip shows when the microphone listens. Team lead's choice, 2026-12-04. | Should | Test |
| `voice-speech-to-text` | Speech is turned into text on the laptop by a fast local model (Parakeet, task 409); faster-whisper is the backup when it is not loaded. The optional cloud speech-to-text service is used only when the cloud is on and the local model is missing; when it is off, unreachable or takes longer than 5 seconds, the laptop does it. The audio on the laptop is deleted right after, even when that fails. | Must | Test with a fake provider |
| `voice-fixed-commands` | The only commands are: name this, add reminder, where last seen, who did I see, did I, list reminders, forget, ask about what I see, and cancel teaching. Text from speech or a model is data: it can only pick one of these, with checked details. A small local language model on the laptop proposes the command (task 409, Decision 14 as changed); the brain checks it. Only when the optional cloud is on and the local model is missing do the command text, the command list and, for memory questions, the matching records go to the cloud language model. Forgetting a single named item or person by voice or typing runs immediately; "forget everything" is redirected to the memory page, where deletion still requires confirmation. A sentence with no command causes no action. | Must | Test (including 20 hostile phrases and 20 no-command sentences) |
| `voice-fallback-parser` | When the language model (local, or the optional cloud one) is missing, takes longer than its deadline (2 seconds local, 5 seconds cloud) or answers wrongly, simple fixed-phrase rules handle the message. Every demo phrase works this way. | Must | Test; demo check "Voice works without the cloud" |

## 7. Ask about what I see

The wearer asks a question about the view. A ready-made cloud vision model answers, from one picture.

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `ask-question` | The wearer can ask by voice or typing ("what is this?", "read this", "translate this"). The answer is shown as a card, read aloud and labelled "cloud model (pretrained)". The headset and audience pages show a "sending to cloud" sign while a picture is sent. The cloud vision model gets **no tools**: it cannot create, change or delete anything. | Should | Test with a fake provider; demo check "Ask with a person in view" |
| `ask-one-picture` | Before a picture leaves the laptop, it is shrunk to 1024 px at most and hidden metadata is removed. Faces are not blurred ([Decision 13](design.md#decisions)). One picture per question, at most one question every 3 seconds. Never a stream. | Must | Test; trial |
| `ask-memory-context` | For a memory question ("where are my keys?", "who did I see today?"), the matching sightings and snapshots are sent to the cloud language model so it can write the answer. When the cloud is off or slow, a fixed local answer is used ("Last seen on the shelf at 14:28"). | Should | Test with a fake provider |
| `ask-cloud-switch` | One setting (`cloud_enabled`) turns all cloud use off. If the cloud is off, unreachable, has no key, or takes longer than 8 seconds, the glasses say so plainly and everything else keeps working. | Must | Test; demo check "No internet" |

## 8. Did I do it today?

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `did-i-log-up-close` | An "up close" event is logged when a named item fills at least 15% of the frame for at least 2 seconds without a break. A shorter glance does not count. | Later (dropped for the talk on 11 Dec 2026 by the team lead) | Test; trial |
| `did-i-answer` | "Did I … <item> today?" is answered from today's up-close events: "I saw your medicine held up close at 08:14", with the snapshot. It never says the action was done. | Later (dropped for the talk on 11 Dec 2026 by the team lead) | Test; demo check "Did I" |

## 9. Forget

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `forget-by-name` | The wearer can forget a single person or item by name right away by voice or typing, or on the memory page after confirming. For "forget everything", voice and typing direct the wearer to the memory page, which asks twice, then sends one confirmed request. | Must | Test |
| `forget-delete-all` | Forgetting a person deletes their fingerprints, sightings, reminders and up-close events, plus every saved picture where the app recognised them and any other file it saved about them. They may still be visible in pictures where the app did not recognise them. Snapshots are deleted at the first brain start after 7 days. Teaching close-ups are kept until their item is forgotten. The app says this before deleting and in its report. A test proves that nothing else about them remains. Forgetting an item deletes its record, fingerprints, close-ups, sightings and their snapshots, reminders and up-close events. Other pictures may still show it. The name may stay inside other names and reminder text ([Decision 22](design.md#decisions)). The database changes are saved together or not at all, then the files are deleted. Files that cannot be deleted are reported, never shown, and tried again at each brain start. It disappears from the live view from the next detection result. The report gives the number of records and files deleted, and files left. | Must | Test scanning the database and files; demo check "Forget" |

## 10. Video search

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `video-last-seen` | The presenter can upload a recorded video (MP4 or MOV, 2 minutes and 200 MB at most). The laptop goes through it at 4 frames per second, logs sightings as a "video" session, and answers with the time and frame of an item's last confident appearance. | Later (dropped for the talk on 11 Dec 2026 by the team lead) | Test with a short synthetic video |

## 11. Screens

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `screen-stereo-view` | The headset page shows the rear camera twice, side by side, for a VR box, with a visible "camera on" sign. Both eyes show the same picture, each centred on its lens (an eye-spacing setting, 60 mm to start, saved on the phone), at about true size with a dark border rather than stretched to fill the eye. A small dot marks the centre of each eye. `?mono=1` shows one full-screen view for testing without the box. It sends up to 8 frames per second for recognition (configurable via `max_frames_per_second`) and waits for each answer before sending the next. It draws the helmet look (Decision 22): a pink outline with name, score and model on the wearer's own things, amber dashed lines for "not sure", thin corner brackets with the kind on everyday objects, a glass status strip, and reminder and reply cards, all in the same place in both eyes. It keeps the phone screen on, and works in current Chrome for Android and Safari for iPhone. | Must | Screenshots; demo |
| `screen-cards-steady` | Cards move smoothly between frames (One Euro filter) instead of jumping, and hide while the head turns quickly (phone motion sensor), so a card never sits on the wrong thing. They come back with the next answer once the head is still. | Should | Screenshots; demo check "Cards stay on the right thing" |
| `screen-audience-mirror` | The audience page mirrors the wearer's view using direct local-network WebRTC video (~30 fps, zero external servers) with an automatic binary-WebSocket canvas fallback (~15 fps), smoothed overlay boxes with confidence scores, a live log, frames per second and delay, the model switch, the picture sent during an ask, and the training results chart. A TA can always tell what is trained by us and what is pretrained. | Must | Screenshots; demo |
| `screen-memory-page` | The memory page lists people, items, sightings (filtered by name, type and time) and reminders, with forget and edit buttons and video upload. | Should | Screenshots |
| `screen-reconnect` | Pages show whether they are connected and reconnect by themselves within 5 seconds of the network coming back, without losing memory. The laptop webcam can replace the phone camera. | Should | Test; rehearsal |
| `screen-connect-page` | Opened on the laptop, the brain's main address shows a QR code and the 6-digit pairing code, only to the laptop itself, with short steps (phone on the same Wi-Fi, scan, connected). Scanning it with the phone pairs the phone by itself and opens the headset view, with no typing and no second link. The laptop page then shows "phone connected" and leads to the audience page. | Must | Test; screenshots |

## 12. Data

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `data-sop-download` | The pipeline downloads Stanford Online Products (SOP) from its official source, checks the files' checksum, uses the official train/test split, and keeps 10% of training products aside for validation. | Must | Test (fake folder) |
| `data-public-sets` | CORe50, PODS and the room backgrounds (ARKitScenes sample, Hypersim subset) are downloaded only from their official sources after the team lead's yes, with checksums and licences written down before first use ([training and data §4](training-and-data.md#4-data-for-moved-items-replaces-recording-zen-lookalikes), [Decision 24](design.md#decisions)). Background photos with a person or a face are removed before use. No set of their pictures is shared; the report may show a few credited examples where the dataset's licence allows it. Replaces `data-record-lookalikes`: Zen Lookalikes is not recorded, and no dataset of our own is released. | Must | Test (fake folders); data report |
| `data-headset-clips` | A small set of headset clips is recorded through the glasses, with teaching pictures of the same items taken in another room. Clips are labelled with which items are visible when, by one person and checked by a second. Test only. | Must | Data report |
| `data-crop-objects` | The pipeline turns headset clips into frames (5 per second) and frames into object crops with the detector, labelled by the clip labels. It removes blurry crops (sharpness score) and near-duplicates (perceptual hash), and writes a report: counts per item and split, what each filter removed, and sample pictures. | Must | Test; data report |
| `data-no-leaks` | Splits are made once, saved as lists and reused by every run. SOP is split by product, CORe50 and the headset clips by recording session, and PODS by its own object split. A test fails if any SOP product, PODS object, or CORe50 or headset session appears in two splits (CORe50 uses the same 50 objects in every session on purpose). | Must | Test |
| `data-fake-set` | A fake-data generator makes a small dataset with the same layout, for the quick end-to-end test (`make smoke`). | Must | Test (in CI) |

## 13. Training and evaluation

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `train-ladder` | The training ladder runs as designed: rung 0 (ResNet-18 from scratch), rung 1 (frozen DINOv3-small + nearest neighbour), rung 2 (linear probe), rung 3 (fine-tune last 2 blocks), rung 4 (+ batch-hard mining), rung 5 (five losses compared), rung 6 (last-2 / full / LoRA, each ± layer-wise learning-rate decay, then the winner blended with the original weights), rung 7 (head-camera augmentation with room backgrounds and lamp colours), rung 8 (stage 2 on CORe50). Rungs 6–8 choose their winner by the average of SOP validation and moved-item Recall@1 ([Decision 24](design.md#decisions)). Each rung is compared with the one before on the same splits and scores. Details: [training and data §2](training-and-data.md#2-the-training-ladder). | Must | Run log; result tables |
| `train-tune-on-validation` | Settings are searched with Optuna on validation data only. The test sets are used only once, for the final numbers. | Must | Test (the launcher refuses the test split in search mode) |
| `train-evaluate` | One command computes Recall@1, Recall@5 and MAP@R with 95% confidence intervals, for every rung on every test set (SOP test, CORe50 test sessions, PODS test, headset clips), plus the moved-item check, and saves them in `results/`. Learning from a few pictures is tested too (ours vs pretrained). Every number in the report links to a file in `results/` and the run that made it. Results are also split by condition (lookalike group, session, small or cut-off items), and each rung's trained weights and time per picture are reported. Targets are written and committed in `results/targets.md` before any test set is scored, and the report says which were met. | Must | Test (hand-worked examples); git history of the targets file |
| `train-threshold` | Each live model's confidence threshold is set on validation data (precision 0.95 or more). The chosen model is exported with its threshold, saved examples and checksum for the brain. Precision and coverage are reported at several thresholds, with the chosen one marked. The package keeps its own threshold as `package_threshold`. The live threshold may instead be set from labelled camera pictures with the same rule, from places other than the one it is tested in. | Must | Test; run log |
| `train-learning-animation` | The pipeline makes the "watch it learn" animation for a chosen run. | Should | Run log |
| `repeat-run-records` | Every training or evaluation run starts from a config file in `configs/` and saves its config, seeds, commit, package versions, device and splits next to its results. Re-running with the same config and seed on the same machine gives Recall@1 within ±0.5 points. Training runs on an NVIDIA GPU, an Apple GPU or the CPU. | Must | Test |

## 14. Speed targets

None of these is measured yet. They are targets.

| Tag | Target | Priority | Checked by |
|---|---|---|---|
| `speed-4-fps` | Live view: 4 or more frames per second (median, at 640 px), with all models loaded in 6 GB of memory or less. A frame's round trip phone → laptop → labels under 400 ms. | Must | `make bench` |
| `speed-reminder` | A trigger comes into view → its reminder card appears in under 1.5 seconds (median). | Must | Trial |
| `speed-command` | End of a spoken command → reply in under 3 seconds (median) with the cloud model, under 1.5 seconds with the simple rules. | Must | Trial |
| `speed-ask` | End of a question → cloud answer in under 5 seconds (median), with internet; the live view keeps 4 frames per second meanwhile. | Should | Trial |
| `speed-rung-training` | One ladder rung (one setting) trains in under 3 hours on the chosen computer. | Should | Run log |

## 15. Privacy, security and reliability

| Tag | What it must do | Priority | Checked by |
|---|---|---|---|
| `privacy-stays-on-laptop` | The live video, face fingerprints and the memory database stay on the laptop and phone. Only these may leave, each when the wearer speaks or asks: command audio (to cloud speech-to-text), command text (to the cloud language model), single pictures for an ask, and the records that match a memory question ([Decision 13 (cloud on request)](design.md#decisions)). Free tiers are allowed. The cloud provider is used only after its terms are read and written down. Logs never contain what people said, fingerprints or snapshots. | Must | Inspection; test |
| `privacy-no-video-stored` | No continuous video is stored; only small snapshots at sightings and events, and the close-ups used to teach an item. Sightings and snapshots older than 7 days are deleted when the brain starts. Teaching close-ups are kept until the item is forgotten ([Decision 20](design.md#decisions)). | Must | Test with a fake clock |
| `privacy-nothing-in-git` | No face, voice, recording, dataset, model weights or secret is ever committed. The cloud API key is read only from an environment variable or a git-ignored `.env` file, and is never logged. | Must | Hygiene test; secret scan |
| `security-pairing-code` | The brain uses HTTPS and secure WebSockets only, listens only on the local network, and refuses web pages other than its own. A phone or screen must give the pairing code shown on the laptop before it can connect: by scanning the laptop's QR code, whose link carries the code after `#` (so it never appears in a web address the brain receives or logs), or by typing it. The code and QR code are shown only to the laptop itself. | Must | Test |
| `security-upload-checks` | Uploads are checked for size and type (videos MP4/MOV up to 200 MB, frames JPEG up to 2 MB, and audio WebM, Ogg, WAV or M4A up to 2 MB and 15 s). Names typed or spoken by users are never used as file paths. Pretrained models and datasets come only from official sources, with checksums checked. | Must | Test |
| `reliable-demo-twice` | The demo script runs from start to end twice in a row without restarting the brain. The brain starts in under 60 seconds (models already downloaded) and reports which models are ready. Database changes happen completely or not at all. | Must | Demo check "Runs twice" |
| `easy-readable-cards` | Helmet view text is readable inside the VR box. A first-time wearer can ask "where are my keys?" after a 1-minute explanation. After 10 minutes of wearing, the headset suggests a break. | Should | Rehearsal |

## 16. Things the glasses must never do (abuse cases)

These are covered by the requirements above; they are listed so tests check them on purpose.

| Must never | Covered by |
|---|---|
| Name a stranger, or store anything about one (except in the background of a snapshot, [Decision 19](design.md#decisions), or of a teaching close-up, [Decision 20](design.md#decisions)) | `faces-strangers-unknown` |
| Run a command hidden in speech, a sign in view, or a model's answer, outside the fixed list | `voice-fixed-commands` |
| Delete everything at once without confirming twice on the memory page, or delete on an unconfirmed memory-page request or hostile phrase | `voice-fixed-commands`, `forget-by-name` |
| Send the live video, or a stream of pictures, to the cloud | `ask-one-picture`, `privacy-stays-on-laptop` |
| Let the cloud vision model act on anything | `ask-question` |
| Let a stranger on the Wi-Fi connect to the brain | `security-pairing-code` |
| Keep data that "forget" should delete, or hide what may remain | `forget-delete-all` |
