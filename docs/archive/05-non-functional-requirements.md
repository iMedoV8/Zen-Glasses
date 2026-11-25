# 05 — Quality requirements: how well Zen Glasses must work

> **In short.** Document 04 says *what* the glasses do. This one says *how well*: how fast, how private, how safe, how reliable. Each line has a tag (like `speed-4-fps`) and, where it makes sense, a number to hit. **None of these numbers has been measured yet**; a task that affects one reports the number before and after (`RULES.md` §5).
>
> **Who reads it:** everyone; especially whoever works on the live view, privacy or the experiments.

| Field | Value |
|---|---|
| Based on | ISO/IEC 25010 (a standard list of software quality types), simplified |
| Version | 1.1 (draft, plain-language rewrite 2026-11-24) |
| Related | [`04-software-requirements-specification.md`](04-software-requirements-specification.md), [`../RULES.md`](../../RULES.md) §3–§5 |

Reference machines: the team's Apple Silicon laptop and the headset phone. Columns mean the same as in document 04.

### Words used here

| Word | Meaning |
|---|---|
| FPS (frames per second) | How many camera pictures the laptop handles each second |
| Delay (latency) | Time between something happening and the glasses reacting |
| Median | The middle value: half the measurements are faster, half slower |
| Checksum | A short code computed from a file; if the file changes, the code changes, so we can spot a tampered download |
| Environment variable | A setting given to a program when it starts, outside the code; used for the API key so it never ends up in git |
| Fake-data quick test | Running the whole training pipeline on tiny fake data in a few minutes, to catch breakage (also called a smoke test) |
| CUDA / MPS / CPU | NVIDIA graphics card / Apple graphics chip / the normal processor |

## 1. Speed (`speed-…`)

How fast things must be. Every target is **proposed and not measured yet**.

| Tag | What we measure | Target | How we measure it | Priority |
|---|---|---|---|---|
| `speed-4-fps` | Frames the laptop processes per second in the live view (detector + fingerprints + faces + rules) | ≥ 4 FPS median at 640 px | Benchmark script over a recorded clip; audience metrics | Must |
| `speed-reminder` | Time from a thing coming into view to its reminder card appearing | < 1.5 s median (includes the 1 s confirmation window) | Timed trials, 20 runs | Must |
| `speed-command` | Time from the end of a spoken command to the reply | < 3 s median with the language model; < 1.5 s on the fallback path | Timed trials over the voice set | Must |
| `speed-frame-round-trip` | Time for a frame to go phone → laptop → labels back | < 400 ms median on the local Wi-Fi | WebSocket timestamps | Should |
| `speed-teach` | Time to teach a new item or person | ≤ 10 s, about 10 frames | Timed trials | Must |
| `speed-rung-training` | Training time of one ladder rung (one setting) | ≤ 3 h on the chosen compute | Run logs | Should |
| `speed-ram` | Laptop memory (RAM) used with all models loaded | ≤ 6 GB | Activity monitor during the demo script | Should |
| `speed-memory-answer` | Time to answer where / who / did-I questions | < 200 ms with 10,000 sightings | API test with seeded database | Should |
| `speed-ask` | "Ask about what I see": time from the end of the question to the answer, with internet | < 5 s median; the live view keeps ≥ 4 FPS during the request | Timed trials over the ask question set | Should |

## 2. Privacy (`privacy-…`)

What may be stored, and what may leave the laptop.

| Tag | What must be true | How we check | Priority |
|---|---|---|---|
| `privacy-stays-on-laptop` | The live video, audio, face pictures and fingerprints, snapshots and memory stay on the laptop and phone. Only two things may leave: command text to the cloud language model, and single face-blurred frames when the wearer asks (Decision 13). | Inspection of code paths; network capture during the demo script | Must |
| `privacy-consent-only` | Only people with a saved consent are enrolled or named. | Test `faces-consent-first`; inspection | Must |
| `privacy-no-video-stored` | No continuous video is stored; only small snapshots (640 px at most) at sightings and events. | Test; inspection of storage | Must |
| `privacy-no-audio-kept` | Audio is not kept after it becomes text. | Test `voice-delete-audio` | Must |
| `privacy-clean-logs` | Logs never contain what people said, face fingerprints or snapshots; they may contain command names and record numbers. | Log review checklist | Must |
| `privacy-nothing-in-git` | No face, voice or video of a person is ever committed to the repository. | `tests/test_repo_hygiene.py`; review | Must |
| `privacy-forget-complete` | After "forget", no record or file about that person or item is left. | Test `forget-delete-all` scanning DB and files | Must |
| `privacy-7-day-keep` | Sightings are kept for 7 days by default. | Test `forget-old-sightings` | Should |
| `privacy-provider-terms` | A cloud provider is used only after its data terms (does it train on our data? how long does it keep it?) are read and written in the model cards. | Inspection of doc 18 | Must |

## 3. Security (`security-…`)

Keeping other devices, hostile files and hostile text out.

| Tag | What must be true | How we check | Priority |
|---|---|---|---|
| `security-https-local` | The laptop app uses encrypted connections (HTTPS/WSS) only, listens only on the local network, and refuses requests from web pages other than its own. | Config inspection; test | Must |
| `security-pairing-code` | A phone or audience screen must enter a pairing code shown on the laptop before it can connect. | Test | Should |
| `security-text-is-data` | Text from speech, a language model or an uploaded file is treated as data: it can only pick a command from the fixed list, with checked details. | Tests with hostile phrases (abuse cases) | Must |
| `security-upload-checks` | Uploads are checked for size and type (videos MP4/MOV up to 200 MB; frames JPEG up to 2 MB) and opened in a way that cannot write outside the data folder. | Tests | Must |
| `security-official-downloads` | Pretrained models and datasets are downloaded only from their official sources, and their checksums are recorded and checked. | Inspection; test | Should |
| `security-no-secrets-in-git` | No secret is ever stored in the repository; the secret scan passes on every pull request. | CI `gitleaks` | Must |
| `security-safe-file-names` | Names typed or spoken by users are never used as file paths; snapshot files get generated names. | Test | Must |
| `security-api-key` | The cloud API key is read only from an environment variable or a git-ignored `.env` file, is never logged, and the provider account has a spending limit. | Inspection; log review; secret scan | Must |

## 4. Reliability (`reliable-…`)

The demo must not break, and must recover when something fails.

| Tag | What must be true | Target | Priority |
|---|---|---|---|
| `reliable-demo-twice` | The demo script runs from start to end twice in a row without a restart. | 2/2 rehearsals | Must |
| `reliable-fallback-commands` | If the language models fail or there is no internet, commands still work through the fixed-phrase parser. | 100% of demo phrases | Must |
| `reliable-reconnect` | If the phone disconnects, it reconnects by itself within 5 seconds of the network coming back, without losing memory. | Test | Should |
| `reliable-safe-writes` | Database changes happen completely or not at all; a crash never leaves something half-deleted. | Test with injected failure | Must |
| `reliable-start-60s` | The laptop app starts in under 60 seconds with all models already downloaded, and reports which models are ready. | Measured | Should |

## 5. Ease of use (`easy-…`)

Readable, understandable and comfortable.

| Tag | What must be true | Target | Priority |
|---|---|---|---|
| `easy-readable-cards` | Glass card text is readable inside the VR box. | ≥ 28 px equivalent per eye; checked by two wearers | Must |
| `easy-first-time-wearer` | A first-time wearer can ask "where are my keys?" without help after a 1-minute explanation. | 3 of 3 test users | Should |
| `easy-text-for-speech` | Every spoken reply also appears as text. | Inspection | Must |
| `easy-break-reminder` | Wearing sessions are kept short; after 10 minutes the headset shows a reminder to take it off. | Inspection | Could |
| `easy-trained-vs-pretrained` | On the audience page, a TA can always tell which parts are trained by us and which are pretrained. | Labels present on every model output | Must |

## 6. Repeatable experiments (`repeat-…`)

Every number in the report can be produced again. The grade depends on this.

| Tag | What must be true | How we check | Priority |
|---|---|---|---|
| `repeat-run-records` | Every training or evaluation run starts from a config file in `configs/` and saves its config, seeds, commit, package versions and data splits next to its results. | Test of the run launcher; inspection | Must |
| `repeat-same-result` | Re-running a rung with the same config and seed on the same machine gives Recall@1 within ±0.5 percentage points. | Measured once per rung | Should |
| `repeat-test-once` | Test sets are used only for the final number; tuning and early stopping use validation data. | Code inspection; the launcher refuses `split=test` in search mode (test) | Must |
| `repeat-fixed-splits` | Splits are made once, saved as lists, and reused by every run. | Test | Must |
| `repeat-traceable-numbers` | Every number in the report can be traced to a file in `results/` and the run that made it. | Report review checklist | Must |

## 7. Code quality (`code-…`)

Code the three of us can read, change and test.

| Tag | What must be true | How we check | Priority |
|---|---|---|---|
| `code-lint` | Code passes `ruff check` and `ruff format --check` with the repository settings. | CI | Must |
| `code-small-modules` | Each module has a small interface and is tested through it. | Review | Should |
| `code-tests-with-changes` | Every merged change has tests for what it does, and the fake-data quick test passes. | CI | Must |
| `code-config-files` | Settings (thresholds, timings, paths) live in config files, not in code. | Review | Should |
| `code-type-hints` | Public functions have type hints. | Review | Should |

## 8. Where it runs (`runs-on-…`)

Computers, phones and browsers it must work on.

| Tag | What must be true | Target | Priority |
|---|---|---|---|
| `runs-on-mac-linux` | The laptop app runs on macOS (Apple Silicon) and Linux; Windows is best effort. | macOS + Linux CI | Should |
| `runs-on-phone-browsers` | The headset page works in current Chrome for Android and Safari for iOS. | Manual check on two phones | Must |
| `runs-on-gpu-or-cpu` | Training runs on an NVIDIA GPU (CUDA), an Apple GPU (MPS) or the CPU, chosen by config. | Smoke test on CPU in CI | Must |

## 9. General limits

- The live view and every trained feature need only the local network once models are downloaded. Internet is needed only for the cloud features (Decision 13); without it they fall back to the local paths.
- Python 3.11–3.12 (`pyproject.toml`).
- Licences of all libraries, models and datasets must allow course use, and are recorded in the [data plan](16-data-management-plan.md) and the [model cards](18-model-cards.md).

## 10. Example situations

Each row is a short story that must end well.

| Situation | What happens | What the glasses must do | Pass when |
|---|---|---|---|
| Lookalike demo | A TA picks their bottle among 4 identical ones | Label only that bottle | Right in at least 8 of 10 tries (target) |
| Language models down | No internet and Ollama stopped; wearer asks "where are my keys?" | The fixed-phrase parser answers | Reply in under 1.5 s |
| Stranger in view | A bystander walks past | Show "unknown" or nothing; store nothing | 0 records |
| Forget | "Forget Omar" + yes | Name gone from the next frame; data removed | 0 rows, 0 files |
| Repeat a result | A grader reruns the rung 4 config | Same Recall@1 | Within ±0.5 points |
| Wi-Fi blip | The phone loses its connection | Reconnect by itself | Within 5 s of the network returning |
| Ask with a person in view | "What is this?" while a teammate is in the frame | Answer shown; the sent frame has the face blurred | 0 unblurred faces in sent frames |

Counts: Speed 9 · Privacy 9 · Security 8 · Reliability 5 · Ease of use 5 · Repeatable experiments 5 · Code quality 5 · Where it runs 3 = 49.
