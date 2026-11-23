# 19 — Security and Privacy Threat Model and Data Protection Impact Assessment

| Field | Value |
|---|---|
| Basis | STRIDE (security threats), LINDDUN (privacy threats; KU Leuven, referenced by ISO/IEC 27550), structure of the EDPB DPIA template (2026) and GDPR Art. 35 elements |
| Status | Course-project assessment; not a legal opinion. Written before code so controls are designed in |
| Related | [`07-misuse-cases.md`](07-misuse-cases.md), [`16-data-management-plan.md`](16-data-management-plan.md), [`../RULES.md`](../RULES.md) §3 |

## 1. System description for the assessment

Zen Glasses captures camera frames on a phone, sends them over the local Wi-Fi to the team's laptop, detects objects and faces, recognises enrolled items and consenting people, stores sightings with small snapshots, and answers voice commands transcribed locally. Purpose: a course demonstration of machine-learning recognition and memory assistance.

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
        llm[Local LLM]
        mem[(Memory DB<br/>+ snapshots)]
        art[(Model artefacts)]
    end
    subgraph TB3[Trust boundary: projector browser]
        aud[Audience view]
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
    ext[(Model hubs / dataset sites)] -. "DF7 one-time download" .-> art
```

| Flow | Data | Personal? | Protection |
|---|---|---|---|
| DF1 | Camera frames | Yes (faces, places) | WSS, pairing, never stored except event snapshots |
| DF2 | Audio | Yes (voice) | HTTPS, deleted after transcription |
| DF3 | Transcript | Possibly | Local only, not stored (command log keeps tool + args) |
| DF4 | Face embeddings, sightings, snapshots | Yes (biometric for people) | Consent, retention 7 days, forget |
| DF5/DF6 | Names, boxes, scores | Yes | Paired clients only |
| DF7 | Weights, datasets | No | Official sources, checksums |

## 3. STRIDE analysis

Rating: likelihood (L) and impact (I) 1–3; risk = L × I (1–2 low, 3–4 medium, 6–9 high).

| ID | Element | STRIDE | Threat | L | I | Risk | Mitigation | Verified by |
|---|---|---|---|---|---|---|---|---|
| S-01 | WebSocket `/ws/glasses` | Spoofing | Another device pretends to be the headset and injects frames | 2 | 2 | 4 | Pairing code + token (NFR-SEC-002); one headset client | API test: unpaired connect refused |
| S-02 | Enrolment | Spoofing | Photo of a person shown to the camera to enrol them | 2 | 2 | 4 | Consent step; course-only use; accepted residual risk | Review |
| T-01 | Memory DB | Tampering | Another local user edits `zen.db` | 1 | 2 | 2 | Laptop account + disk encryption; data folder permissions | Review |
| T-02 | Model artefacts | Tampering | Replaced weights run code on load (pickle) | 1 | 3 | 3 | safetensors / `weights_only=True`; sha256 check (NFR-SEC-005) | Test: wrong checksum refused |
| T-03 | Assistant | Tampering | Transcript/LLM output tries to trigger out-of-set actions | 2 | 2 | 4 | Fixed tool set, schema validation, confirmation for deletes (NFR-SEC-003) | Misuse phrase tests |
| R-01 | Forget | Repudiation | Unclear whether data was really deleted | 2 | 2 | 4 | Deletion report with counts; command log entry (no content) | Test FR-FGT-004 |
| I-01 | Snapshots endpoint | Information disclosure | Unpaired client downloads snapshots | 2 | 3 | 6 | Auth on every endpoint; random file names; local bind | API test |
| I-02 | Logs | Information disclosure | Transcripts or embeddings in logs | 2 | 2 | 4 | Logging policy (NFR-PRIV-005); review checklist | Log scan test |
| I-03 | Repository | Information disclosure | Faces/recordings committed to git | 2 | 3 | 6 | `.gitignore`, hygiene test, secret scan in CI | CI |
| I-04 | Wi-Fi | Information disclosure | Frames sniffed on shared Wi-Fi | 2 | 2 | 4 | TLS; private hotspot for the demo | Config review |
| D-01 | Brain | Denial of service | Huge upload or frame flood stalls the demo | 2 | 2 | 4 | Size/rate limits, one frame in flight, worker timeouts (NFR-SEC-004) | API tests |
| D-02 | LLM | Denial of service | Ollama hangs | 2 | 1 | 2 | 5 s timeout → fallback | Test |
| E-01 | Upload handling | Elevation of privilege | Path traversal via file names | 1 | 3 | 3 | Generated names, safe paths (NFR-SEC-007) | Test with `../` names |
| E-02 | Dependencies | Elevation of privilege | Vulnerable package | 1 | 3 | 3 | Pinned lock file; licence and vulnerability check before adding (`pip-audit` proposed) | Review |

## 4. LINDDUN analysis

| ID | Category | Threat | Mitigation |
|---|---|---|---|
| L-01 | **Linking** | Sightings link a person's appearances across days into a movement history | 7-day retention; people sightings only for consenting enrolled people; "who did I see" limited to today by default |
| L-02 | **Identifying** | Bystanders identified from their faces | Unknown faces never named or stored (FR-FAC-004); no external face database |
| L-03 | **Non-repudiation** | A stored snapshot proves someone was somewhere | Snapshots only at sightings, small, retained 7 days, deletable |
| L-04 | **Detecting** | Others can tell someone is enrolled (their name appears on the audience screen) | Audience view used only in the demo with consenting participants |
| L-05 | **Data disclosure** | Memory DB copied from the laptop | Disk encryption; data never synced or uploaded |
| L-06 | **Unawareness** | People in view do not know they are being processed | Visible "camera on" indicator; demo announced; consent form explains processing |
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
| Personal data | Face images in frames, face embeddings, snapshots, names, sighting times and places, voice audio, transcripts |
| Special category | Biometric data for unique identification (enrolled people) |
| Recipients | None outside the team; audience at the demo sees names of consenting participants |
| Storage location | One laptop (disk-encrypted); phone holds nothing after streaming |
| Retention | Sightings 7 days; enrolments until forget or course end; audio not kept |
| Transfers | None (no cloud) |

### 5.3 Necessity and proportionality

| Principle | How it is met |
|---|---|
| Lawful basis | Explicit, written consent for enrolment and recordings (form in [`16`](16-data-management-plan.md) §5.2) |
| Purpose limitation | Course project only; no other use; no release of personal data |
| Data minimisation | Embeddings + small snapshots at events only; no continuous video; no transcripts stored |
| Accuracy | Threshold tuned for precision; "unknown" rather than a guess; wording says "last seen" |
| Storage limitation | 7-day retention; deletion at course end |
| Integrity and confidentiality | Local processing, TLS, pairing, disk encryption, no logs of content |
| Data subject rights | Forget on request within 24 h; contact on the consent form |
| Privacy by design and default | Retention on by default; unknown faces not stored; camera-on indicator |

### 5.4 Risks to people

| Risk | Source threats | Likelihood | Severity | Level | Measures | Residual |
|---|---|---|---|---|---|---|
| Identification of non-consenting people | L-02, MU-01 | Low | High | Medium | FR-FAC-004; demo protocol | Low |
| Enrolment without real consent | MU-02 | Low | High | Medium | Consent step + form; team rule | Medium (cannot be verified technically) — accepted for course scope |
| Exposure of movement history | L-01, I-01 | Low | Medium | Low | Retention, auth, encryption | Low |
| Leak through the repository | I-03 | Low | High | Medium | Hygiene test, review | Low |
| False reassurance (did I…?) | MU-11 | Medium | Medium | Medium | Honest wording; demo-only use | Low |
| Loss of data subject control | L-07 | Low | Medium | Low | Forget; deletion at course end | Low |

### 5.5 Conclusion and sign-off

With the measures above, residual risk is **low to medium**, acceptable for a supervised course demonstration with consenting participants. Before any use outside the course, a new assessment is required. Open item: check whether the university requires ethics approval for recording volunteers.

| Role | Name | Decision | Date |
|---|---|---|---|
| Team lead | Member 1 | Pending | — |
| Privacy reviewer (second team member) | Member 2 | Pending | — |

## 6. Security and privacy controls checklist (traceable)

| Control | Requirement | Test level |
|---|---|---|
| Local-only processing | NFR-PRIV-001 | Inspection + network capture |
| Consent before face enrolment | FR-FAC-003, NFR-PRIV-002 | API test + DB trigger test |
| Unknown faces not stored | FR-FAC-004 | Unit + integration test |
| Forget deletes everything | FR-FGT-002, NFR-PRIV-007 | Integration test scanning DB and files |
| Retention | FR-FGT-005 | Unit test with fake clock |
| Audio deletion | FR-VOI-008 | Unit test including failure path |
| Fixed command set | FR-VOI-009, NFR-SEC-003 | Misuse phrase test |
| Pairing and origin check | NFR-SEC-001/002 | API test |
| Upload limits and safe paths | NFR-SEC-004/007 | API test |
| Model checksums | NFR-SEC-005 | Unit test |
| No personal data in git | NFR-PRIV-006 | CI hygiene test |
| Secret scan | NFR-SEC-006 | CI gitleaks |

Changes to any control above need a second review (RULES §3).
