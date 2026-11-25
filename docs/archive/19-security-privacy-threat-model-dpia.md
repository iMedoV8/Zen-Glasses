# 19 — Threat model and privacy assessment

> **In short.** Where things could go wrong for security and privacy, and what we do about each. It uses two checklists: **STRIDE** for security (spoofing, tampering, denial, information leaks…) and **LINDDUN** for privacy (linking, identifying, unawareness…). Threat IDs like S-01 or I-05 are just row labels inside this document. It ends with a **privacy assessment (DPIA)**, the structured check that face recognition requires. DF1–DF9 label the data flows in the diagram.
>
> **Who reads it:** Member 2 and the team lead; the second reviewer for any privacy-related change.

| Field | Value |
|---|---|
| Basis | STRIDE (security threats), LINDDUN (privacy threats; KU Leuven, referenced by ISO/IEC 27550), structure of the EDPB DPIA template (2026) and GDPR Art. 35 elements |
| Status | Course-project assessment; not a legal opinion. Written before code so controls are designed in |
| Related | [`07-misuse-cases.md`](07-misuse-cases.md), [`16-data-management-plan.md`](16-data-management-plan.md), [`../RULES.md`](../../RULES.md) §3 |

## 1. System description for the assessment

Zen Glasses captures camera frames on a phone, sends them over the local Wi-Fi to the team's laptop, detects objects and faces, recognises enrolled items and consenting people, stores sightings with small snapshots, and answers voice commands transcribed locally. Since [Decision 13 (cloud only on request)](adr/0013-hybrid-cloud-on-request.md), two flows leave the laptop, only on request: command text to a cloud language model, and one face-blurred frame with the wearer's question to a cloud vision model. Purpose: a course demonstration of machine-learning recognition and memory assistance.

## 2. Data-flow diagram

```mermaid
flowchart LR
    subgraph TB1[Trust boundary: phone]
        cam[Camera + mic]
        hv[Headset view]
    end
    subgraph TB2[Trust boundary: laptop]
        api[Brain API<br/>HTTPS/WSS]
        perc[Perception]
        stt[Speech to text]
        llm[Local LLM, fallback]
        gate[assistant.cloud<br/>allow-list, face blur,<br/>rate limit, switch]
        mem[(Memory DB<br/>+ snapshots)]
        art[(Model artefacts)]
    end
    subgraph TB3[Trust boundary: projector browser]
        aud[Audience view]
    end
    subgraph TB4[Trust boundary: cloud provider]
        cllm[Cloud language model]
        cvlm[Cloud vision model]
    end
    person([Enrolled person / bystander]) -. appears in .-> cam
    wearer([Wearer]) --> hv
    cam --> hv
    hv -- "DF1 frames (JPEG)" --> api
    hv -- "DF2 audio" --> api
    api --> perc
    api --> stt
    stt -- "DF3 transcript (text)" --> llm
    perc -- "DF4 sightings, embeddings" --> mem
    api -- "DF5 labels, reminders" --> hv
    api -- "DF6 mirror, scores, log" --> aud
    art --> perc
    stt --> gate
    perc -- "blurred frame on ask" --> gate
    gate -- "DF8 command text" --> cllm
    gate -- "DF9 one face-blurred frame + question" --> cvlm
    ext[(Model hubs / dataset sites)] -. "DF7 one-time download" .-> art
```

| Flow | Data | Personal? | Protection |
|---|---|---|---|
| DF1 | Camera frames | Yes (faces, places) | WSS, pairing, never stored except event snapshots |
| DF2 | Audio | Yes (voice) | HTTPS, deleted after transcription |
| DF3 | Transcript | Possibly | Not stored (command log keeps tool + args) |
| DF4 | Face embeddings, sightings, snapshots | Yes (biometric for people) | Consent, retention 7 days, forget |
| DF5/DF6 | Names, boxes, scores | Yes | Paired clients only |
| DF7 | Weights, datasets | No | Official sources, checksums |
| DF8 | Command text to the cloud language model | Possibly (names of people or items in a command) | TLS; only when cloud is on; tool schemas only, no memory data; provider terms recorded (`privacy-provider-terms`) |
| DF9 | One frame + question to the cloud vision model | Possibly (places, objects, text in view; faces blurred) | Only on explicit request; faces blurred, ≤ 1024 px, metadata removed; not sent if face detection fails; ≤ 1 per 3 s; indicator shown |

## 3. STRIDE analysis

Rating: likelihood (L) and impact (I) 1–3; risk = L × I (1–2 low, 3–4 medium, 6–9 high).

| ID | Element | STRIDE | Threat | L | I | Risk | Mitigation | Verified by |
|---|---|---|---|---|---|---|---|---|
| S-01 | WebSocket `/ws/glasses` | Spoofing | Another device pretends to be the headset and injects frames | 2 | 2 | 4 | Pairing code + token (`security-pairing-code`); one headset client | API test: unpaired connect refused |
| S-02 | Enrolment | Spoofing | Photo of a person shown to the camera to enrol them | 2 | 2 | 4 | Consent step; course-only use; accepted residual risk | Review |
| T-01 | Memory DB | Tampering | Another local user edits `zen.db` | 1 | 2 | 2 | Laptop account + disk encryption; data folder permissions | Review |
| T-02 | Model artefacts | Tampering | Replaced weights run code on load (pickle) | 1 | 3 | 3 | safetensors / `weights_only=True`; sha256 check (`security-official-downloads`) | Test: wrong checksum refused |
| T-03 | Assistant | Tampering | Transcript/LLM output tries to trigger out-of-set actions | 2 | 2 | 4 | Fixed tool set, schema validation, confirmation for deletes (`security-text-is-data`) | Abuse phrase tests |
| R-01 | Forget | Repudiation | Unclear whether data was really deleted | 2 | 2 | 4 | Deletion report with counts; command log entry (no content) | Test `forget-report` |
| I-01 | Snapshots endpoint | Information disclosure | Unpaired client downloads snapshots | 2 | 3 | 6 | Auth on every endpoint; random file names; local bind | API test |
| I-02 | Logs | Information disclosure | Transcripts or embeddings in logs | 2 | 2 | 4 | Logging policy (`privacy-clean-logs`); review checklist | Log scan test |
| I-03 | Repository | Information disclosure | Faces/recordings committed to git | 2 | 3 | 6 | `.gitignore`, hygiene test, secret scan in CI | CI |
| I-04 | Wi-Fi | Information disclosure | Frames sniffed on shared Wi-Fi | 2 | 2 | 4 | TLS; private hotspot for the demo | Config review |
| D-01 | Brain | Denial of service | Huge upload or frame flood stalls the demo | 2 | 2 | 4 | Size/rate limits, one frame in flight, worker timeouts (`security-upload-checks`) | API tests |
| D-02 | LLM | Denial of service | Cloud model or Ollama hangs, or no internet | 2 | 1 | 2 | 5 s timeout per model → next path → fallback parser | Test with fake cloud |
| D-03 | Cloud account | Denial of service | Ask flood or stolen key exhausts the budget; account suspended | 2 | 2 | 4 | Rate limit, spend cap, pairing, key only in environment (abuse case "Stolen API key or cost abuse") | Test: rate limit; secret scan |
| T-04 | Cloud vision answer | Tampering | Text in the view injects instructions into the model's answer (abuse case "Hidden instructions in the view") | 2 | 2 | 4 | Vision model has no tools; answer only shown and spoken (`ask-no-tools`) | Test: answer containing "forget Omar" changes nothing |
| I-05 | DF9 to provider | Information disclosure | A bystander's face is sent because the detector missed it (abuse case "Stranger sent to the cloud") | 2 | 2 | 4 | Face blur with margin; no send on detection failure; one frame per request | Unit test on synthetic faces; residual risk accepted |
| I-06 | DF8/DF9 at provider | Information disclosure | Provider keeps or trains on sent data | 2 | 2 | 4 | Read and record terms before use; choose a provider that does not train on API data by default if available (quick test "Cloud provider") | Inspection of doc 18 |
| I-07 | API key | Information disclosure | Key committed or logged | 2 | 2 | 4 | Environment variable only, never logged, gitleaks (`security-api-key`) | CI; log scan |
| E-01 | Upload handling | Elevation of privilege | Path traversal via file names | 1 | 3 | 3 | Generated names, safe paths (`security-safe-file-names`) | Test with `../` names |
| E-02 | Dependencies | Elevation of privilege | Vulnerable package | 1 | 3 | 3 | Pinned lock file; licence and vulnerability check before adding (`pip-audit` proposed) | Review |

## 4. LINDDUN analysis

| ID | Category | Threat | Mitigation |
|---|---|---|---|
| L-01 | **Linking** | Sightings link a person's appearances across days into a movement history | 7-day retention; people sightings only for consenting enrolled people; "who did I see" limited to today by default |
| L-02 | **Identifying** | Bystanders identified from their faces | Unknown faces never named or stored (`faces-strangers-unknown`); no external face database |
| L-03 | **Non-repudiation** | A stored snapshot proves someone was somewhere | Snapshots only at sightings, small, retained 7 days, deletable |
| L-04 | **Detecting** | Others can tell someone is enrolled (their name appears on the audience screen) | Audience view used only in the demo with consenting participants |
| L-05 | **Data disclosure** | Memory DB copied from the laptop; frames or command text kept by the cloud provider | Disk encryption; the memory DB is never synced or uploaded; only DF8/DF9 go to the provider, under recorded terms |
| L-06 | **Unawareness** | People in view do not know they are being processed, or that a frame may go to a cloud provider | Visible "camera on" and "sending to cloud" indicators; demo announced; consent form explains both |
| L-07 | **Non-compliance** | Biometric processing without a lawful basis or beyond purpose | Explicit consent; purpose limited to the course; deletion at course end; this DPIA |

## 5. Data protection impact assessment (DPIA)

Structured after the EDPB DPIA template; scaled to a student project.

### 5.1 Need for a DPIA

Processing biometric data (face embeddings) to uniquely identify people is a high-risk processing type that triggers a DPIA under GDPR-style rules (Art. 35; EDPB template triggers). The team treats the project as if those rules applied.

### 5.2 Description of processing

| Element | Description |
|---|---|
| Controller (role) | The project team (team lead accountable) |
| Purpose | Course demonstration of item recognition, memory and reminders; evaluation of pretrained face recognition |
| Data subjects | Team members; consenting volunteers (e.g. TAs); bystanders (only transiently processed) |
| Personal data | Face images in frames, face embeddings, snapshots, names, sighting times and places, voice audio, transcripts; command text and face-blurred frames sent to the cloud on request |
| Special category | Biometric data for unique identification (enrolled people) |
| Recipients | The cloud provider (processor) for DF8 and DF9 only; audience at the demo sees names of consenting participants |
| Storage location | One laptop (disk-encrypted); phone holds nothing after streaming |
| Retention | Sightings 7 days; enrolments until forget or course end; audio not kept |
| Transfers | To the cloud provider for DF8/DF9 only; the provider's processing location and retention are recorded once chosen (quick test "Cloud provider") |

### 5.3 Necessity and proportionality

| Principle | How it is met |
|---|---|
| Lawful basis | Explicit, written consent for enrolment and recordings (form in [`16`](16-data-management-plan.md) §5.2) |
| Purpose limitation | Course project only; no other use; no release of personal data |
| Data minimisation | Embeddings + small snapshots at events only; no continuous video; no transcripts stored; cloud gets text or one face-blurred frame per request, never audio, faces or memory |
| Accuracy | Threshold tuned for precision; "unknown" rather than a guess; wording says "last seen" |
| Storage limitation | 7-day retention; deletion at course end |
| Integrity and confidentiality | Live loop local, TLS to the provider, pairing, disk encryption, no logs of content, key only in the environment |
| Data subject rights | Forget on request within 24 h; contact on the consent form |
| Privacy by design and default | Retention on by default; unknown faces not stored; camera-on and cloud indicators; faces blurred before any upload; one switch turns cloud off |

### 5.4 Risks to people

| Risk | Source threats | Likelihood | Severity | Level | Measures | Residual |
|---|---|---|---|---|---|---|
| Identification of non-consenting people | L-02, abuse case "Identify a stranger" | Low | High | Medium | `faces-strangers-unknown`; demo protocol | Low |
| Enrolment without real consent | Enrol without consent | Low | High | Medium | Consent step + form; team rule | Medium (cannot be verified technically) — accepted for course scope |
| Exposure of movement history | L-01, I-01 | Low | Medium | Low | Retention, auth, encryption | Low |
| Leak through the repository | I-03 | Low | High | Medium | Hygiene test, review | Low |
| False reassurance (did I…?) | False reassurance | Medium | Medium | Medium | Honest wording; demo-only use | Low |
| Loss of data subject control | L-07 | Low | Medium | Low | Forget; deletion at course end | Low |
| Bystander or place sent to a cloud provider | I-05, I-06, abuse case "Stranger sent to the cloud" | Medium | Medium | Medium | Face blur, no send on detection failure, on request only, indicator, recorded terms | Low to medium (the detector can miss a face; "forget" cannot reach data already sent) — accepted for course scope |

### 5.5 Conclusion and sign-off

With the measures above, residual risk is **low to medium**, acceptable for a supervised course demonstration with consenting participants. Before any use outside the course, a new assessment is required. Open item: check whether the university requires ethics approval for recording volunteers.

| Role | Name | Decision | Date |
|---|---|---|---|
| Team lead | Member 1 | Pending | — |
| Privacy reviewer (second team member) | Member 2 | Pending | — |

## 6. Security and privacy controls checklist (traceable)

| Control | Requirement | Test level |
|---|---|---|
| Only DF8/DF9 leave the laptop | `privacy-stays-on-laptop` | Inspection + network capture |
| Faces blurred before upload; no send on detection failure | `ask-blur-faces`, `ask-no-send-if-unsure` | Unit test with synthetic faces |
| Cloud vision has no tools | `ask-no-tools` | Integration test with fake provider |
| Cloud switch and offline fallback | `ask-offline-ok`, `ask-cloud-switch` | API test |
| API key handling | `security-api-key` | CI gitleaks + log scan |
| Consent before face enrolment | `faces-consent-first`, `privacy-consent-only` | API test + DB trigger test |
| Unknown faces not stored | `faces-strangers-unknown` | Unit + integration test |
| Forget deletes everything | `forget-delete-all`, `privacy-forget-complete` | Integration test scanning DB and files |
| Retention | `forget-old-sightings` | Unit test with fake clock |
| Audio deletion | `voice-delete-audio` | Unit test including failure path |
| Fixed command set | `voice-fixed-commands`, `security-text-is-data` | Abuse phrase test |
| Pairing and origin check | `security-https-local`, `security-pairing-code` | API test |
| Upload limits and safe paths | `security-upload-checks`, `security-safe-file-names` | API test |
| Model checksums | `security-official-downloads` | Unit test |
| No personal data in git | `privacy-nothing-in-git` | CI hygiene test |
| Secret scan | `security-no-secrets-in-git` | CI gitleaks |

Changes to any control above need a second review (RULES §3).
