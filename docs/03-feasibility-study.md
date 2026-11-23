# 03 — Feasibility Study

Assesses whether Zen Glasses can be built by three students within the course, before any code is written. Each area ends with a verdict and the spikes (short throwaway experiments) that remove the remaining doubt. Numbers marked *estimate* are not measured.

## 1. Summary

| Area | Verdict | Main condition |
|---|---|---|
| Technical: training ladder | Feasible | Compute budget per rung holds (spike S1) |
| Technical: live perception | Feasible with fallbacks | ≥ 4 FPS on the laptop at 640 px (spike S2) |
| Technical: phone headset | Feasible | Phone camera over HTTPS and stereo page work (spike S3) |
| Technical: voice assistant | Feasible with fallback | Fixed-command fallback covers every demo phrase |
| Data | Feasible | SOP downloadable; enough Zen Lookalikes recorded by week 6 |
| Schedule | Feasible if the build order is followed | Ladder first; features fall back in reverse order |
| Team skills | Feasible | Pairing on the ladder; mixed-skill tasks kept small |
| Economic | Feasible | No paid services; existing devices |
| Legal and ethical | Feasible with controls | Consent, local processing, dataset licences (to verify) |
| Operational (demo day) | Feasible with fallbacks | Backup video, laptop-webcam glasses, typing path |

**Overall: go**, subject to spikes S1–S5 in weeks 3–4.

## 2. Technical feasibility

### 2.1 Training ladder

- **Prior evidence:** the prototype in `../Ai project ideas/` already trains DINOv2-small (last 2 blocks + head) with triplet loss and evaluates against two baselines on fake data end to end. On its fake set, fine-tuning reached Recall@1 0.995 vs 0.716 for the frozen model (fake data only; says nothing about real data).
- **Scale:** SOP training split is 59,551 images of 11,318 classes; test is 60,502 images of 11,316 classes (Song et al., 2016).
- **Compute estimate:** DINOv2-small has about 21 M parameters. One epoch over SOP training at 224 px is an *estimate* of 15–40 minutes on an Apple Silicon laptop GPU (MPS) and less on a free cloud GPU. Rungs that fine-tune run several epochs; Optuna searches multiply that.
- **Risk:** the full ladder × search × seeds may not fit. **Mitigations:** small search budgets (≤ 20 trials on a class-subset of SOP), early stopping on validation, cache frozen features for rungs 1–2, run multi-seed only for the final configuration of each rung.
- **Open decision:** where to train (laptop MPS, a free cloud GPU notebook, or a university lab machine). Only public SOP data and our object-only recordings would ever go to a cloud notebook; no faces or voice. Recorded in [`adr/0011-training-compute.md`](adr/0011-training-compute.md) as *proposed*.

### 2.2 Live perception

Per frame: YOLO-World detection, crop embedding with our model, face detection and embedding, matching, rules. The prototype ran YOLO-World on recorded video. *Estimate:* 4–8 FPS at 640 px on an Apple Silicon laptop. Fallbacks: 2–3 FPS, smaller input, detector every other frame with tracking in between.

### 2.3 Phone headset

- Browsers allow `getUserMedia` (camera) only in a secure context, so the laptop serves HTTPS on the local network with a self-signed or development certificate.
- Stereo view = the same video element drawn twice side by side; no WebXR required.
- Wake Lock API keeps the screen on; speech synthesis is built into mobile browsers.
- Physical: open the VR box cover or cut a camera opening (see [`25-development-environment.md`](25-development-environment.md)). Phones heat up in a closed box: short sessions, power bank.

### 2.4 Faces

OpenCV ships YuNet (detection) and SFace (recognition) in its model zoo; both run on CPU. Accuracy is checked on LFW and on enrolled teammates in new rooms.

### 2.5 Voice assistant

faster-whisper runs locally; a small Ollama model handles tool calling. Language models can misparse; the fixed-command fallback handles every demo phrase, and typing always works.

## 3. Data feasibility

| Dataset | Availability | Size | Risk | Verdict |
|---|---|---|---|---|
| SOP | Public download (Stanford) | ~120 k images | Licence wording to verify; download size | Feasible |
| Zen Lookalikes | We record it | Target: ≥ 4 lookalike groups × 3–4 items × 4 sessions × 2–3 clips | Too few or too easy lookalikes | Feasible; recording protocol in [`16-data-management-plan.md`](16-data-management-plan.md) |
| Headset clips | We record it | Target: ≥ 10 walk-throughs | Motion blur makes labels hard | Feasible |
| LFW | Public | 13,233 images, 5,749 people | Only for the face check | Feasible |
| Voice command set | We write and record it | ~50 commands | Accents, room noise | Feasible |

## 4. Schedule feasibility

The course gives milestones at weeks 3, 6, 11, 12 and 13. The plan in [`21-project-management-plan.md`](21-project-management-plan.md) puts the ladder on the critical path and every feature after it. Slack exists between weeks 6 and 11 for features; if the ladder slips, features are cut in reverse build order (did-I rule → voice → faces), never the ladder.

## 5. Team feasibility

| Skill needed | Available | Gap plan |
|---|---|---|
| PyTorch training, metric learning | Member 1 (partly) | Prototype code, pairing, learning videos list (`../Ai project ideas/docs/VIDEOS.md`) |
| Computer vision models (YOLO-World, OpenCV) | Member 2 (partly) | Prototype `detect.py`; spike S2 |
| FastAPI, SQLite, WebSockets | Member 2 | Spec-kit tasks kept small |
| Next.js, browser camera, CSS | Member 3 | Spike S3 |
| Report writing, statistics | All | Experiment protocol fixes the tables early |

## 6. Economic feasibility

| Item | Cost |
|---|---|
| Software and models | Free and open (licences checked per component) |
| Compute | Existing laptops; free cloud notebooks if adopted |
| Hardware | Existing phones and the VR box; optional power bank and head strap |
| Total required spend | 0 |

## 7. Legal and ethical feasibility

- **Faces are biometric data.** Identifying people from their faces is a high-risk processing type under GDPR-style rules (it is a DPIA trigger in the EDPB template). The project treats it that way even as a course project: consent, local processing, minimal storage, deletion. See [`19-security-privacy-threat-model-dpia.md`](19-security-privacy-threat-model-dpia.md).
- **Bystanders:** unknown faces are never named, embedded into storage or logged.
- **Dataset licences:** SOP and LFW are distributed for research use; exact terms are read and cited before use.
- **University rules:** if the university requires ethics approval for recording volunteers, the team lead asks before recording (open question).

## 8. Operational feasibility (demo day)

| Failure | Fallback |
|---|---|
| Wi-Fi blocks phone ↔ laptop | Phone hotspot from the laptop or a travel router |
| Phone overheats | Second phone; laptop webcam as "glasses" |
| Room lighting breaks recognition | Rehearse in the room; backup video |
| Voice misheard | Typing path; rehearsed phrases |
| Live demo fails entirely | Recorded backup video of every feature |

## 9. Spikes (weeks 3–4)

| ID | Question | Method | Pass criterion | Owner |
|---|---|---|---|---|
| S1 | How long does one rung take? | Train rung 3 for 1 epoch on SOP on each candidate machine | Time per epoch measured; ladder budget ≤ available hours | Member 1 |
| S2 | Is live perception fast enough? | Run detector + embedding + faces on 640 px frames from a recorded clip | ≥ 4 FPS median | Member 2 |
| S3 | Does the phone stream to the laptop? | Minimal HTTPS page: camera → WebSocket → echo boxes | Works on the team's phone in the VR box; latency measured | Member 3 |
| S4 | Do lookalikes look alike enough? | Record one group, run frozen DINOv2 kNN | Frozen Recall@1 clearly below 1.0 on the group (otherwise pick harder items) | Member 1 |
| S5 | Can the fallback parse all demo phrases? | Write the 50-command set; test the regex fallback | 100% of demo phrases parsed | Member 2 |

Spike code is throwaway and stays out of `main`; findings go into the relevant document.

## 10. Recommendation

Proceed. Run spikes S1–S5 first; if S1 shows the ladder cannot fit, reduce search budgets and seeds before cutting any rung, and record the change as an ADR.
