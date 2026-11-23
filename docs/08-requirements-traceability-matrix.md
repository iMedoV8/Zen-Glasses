# 08 — Requirements Traceability Matrix

| Field | Value |
|---|---|
| Basis | ISO/IEC/IEEE 29148 traceability (requirement ↔ source ↔ design ↔ verification) |
| Coverage | 91 functional and 46 non-functional requirements; every ID in [`04`](04-software-requirements-specification.md) and [`05`](05-non-functional-requirements.md) appears below |
| Maintenance | Regenerated or edited in the same pull request that changes a requirement; specs link here |

## 1. How to read it

Each row links a requirement to the use case it serves ([`06`](06-use-cases-and-user-stories.md)), the design element that implements it ([`09`](09-architecture.md), [`11`](11-software-design-description.md), [`12`](12-data-design-erd.md), [`13`](13-api-specification.md)), the planned verification ([`20`](20-test-strategy-and-master-test-plan.md); test names are planned names) and the course grading criterion it supports. Test levels: L1 unit · L2 component · L3 pipeline smoke · L4 API · L5 end-to-end · trials = system trials ([`17`](17-experiment-and-evaluation-protocol.md) §6) · AT = acceptance tests ([`26`](26-demo-and-acceptance-plan.md)).

## 2. Forward traceability: charter objectives → requirements

| Objective | Requirements |
|---|---|
| OBJ-1 Proposal | — (document deliverable) |
| OBJ-2 Data ready | FR-DATA-001…010, NFR-REPRO-004 |
| OBJ-3 Ladder complete | FR-ML-001…010, FR-ML-013, FR-ML-014, NFR-REPRO-001…003 |
| OBJ-4 Evaluation | FR-ML-011, FR-ML-012, FR-ML-015, NFR-REPRO-005, system trials |
| OBJ-5 Report and demo | FR-REC, FR-MEM, FR-ENR, FR-REM, FR-FAC, FR-VOI, FR-DID, FR-FGT, FR-VID, FR-UI, NFR-REL-001 |
| OBJ-6 Training helps on lookalikes | FR-ML-004…009, FR-ML-011, FR-REC-003, FR-REM-007 |

## 3. Matrix

| ID | Requirement (short) | Pri | Use case | Design element | Verification (planned) | Grading criterion |
|---|---|---|---|---|---|---|
| FR-REC-001 | The system shall detect candidate objects in each processed frame using the open-vocabular… | M | UC-01 | perception.object_matcher, perception.tracker (SDD §5.2, §8.1) | L1 test_matching_assignment; L2 test_pipeline_fake_models; trial 'which one is mine' | Model building (40%) / Evaluation (20%) |
| FR-REC-002 | The system shall compute an embedding for each detected object crop with the active object… | M | UC-01 | perception.object_matcher, perception.tracker (SDD §5.2, §8.1) | L1 test_matching_assignment; L2 test_pipeline_fake_models; trial 'which one is mine' | Model building (40%) / Evaluation (20%) |
| FR-REC-003 | The system shall label a detection with an item's name only when its similarity to that it… | M | UC-01 | perception.object_matcher, perception.tracker (SDD §5.2, §8.1) | L1 test_matching_assignment; L2 test_pipeline_fake_models; trial 'which one is mine' | Model building (40%) / Evaluation (20%) |
| FR-REC-004 | The system shall track detections across frames and show a label only after the same match… | S | UC-01 | perception.object_matcher, perception.tracker (SDD §5.2, §8.1) | L1 test_matching_assignment; L2 test_pipeline_fake_models; trial 'which one is mine' | Model building (40%) / Evaluation (20%) |
| FR-REC-005 | When the best similarity is below the threshold, the system shall show no name (optionally… | M | UC-01 | perception.object_matcher, perception.tracker (SDD §5.2, §8.1) | L1 test_matching_assignment; L2 test_pipeline_fake_models; trial 'which one is mine' | Model building (40%) / Evaluation (20%) |
| FR-REC-006 | The system shall let the presenter switch at runtime between the trained object model and … | M | UC-01 | perception.object_matcher, perception.tracker (SDD §5.2, §8.1) | L1 test_matching_assignment; L2 test_pipeline_fake_models; trial 'which one is mine' | Model building (40%) / Evaluation (20%) |
| FR-REC-007 | The system shall store each item's lookalike group and use it in evaluation and in the aud… | S | UC-01 | perception.object_matcher, perception.tracker (SDD §5.2, §8.1) | L1 test_matching_assignment; L2 test_pipeline_fake_models; trial 'which one is mine' | Model building (40%) / Evaluation (20%) |
| FR-MEM-001 | The system shall log a sighting for each confidently recognised item or enrolled person, a… | M | UC-02 | memory.events, memory.store (SDD §8.3; ERD sighting) | L1 test_event_recorder; L4 test_last_seen_api; trial 'where did I leave it' | Problem (10%) / Documentation (10%) — system evidence |
| FR-MEM-002 | Each sighting shall store the time, confidence, normalised box, a snapshot of at most 640 … | M | UC-02 | memory.events, memory.store (SDD §8.3; ERD sighting) | L1 test_event_recorder; L4 test_last_seen_api; trial 'where did I leave it' | Problem (10%) / Documentation (10%) — system evidence |
| FR-MEM-003 | Each sighting shall reference the capture session it came from. | S | UC-02 | memory.events, memory.store (SDD §8.3; ERD sighting) | L1 test_event_recorder; L4 test_last_seen_api; trial 'where did I leave it' | Problem (10%) / Documentation (10%) — system evidence |
| FR-MEM-004 | Given an entity name, the system shall return its most recent sighting. | M | UC-02 | memory.events, memory.store (SDD §8.3; ERD sighting) | L1 test_event_recorder; L4 test_last_seen_api; trial 'where did I leave it' | Problem (10%) / Documentation (10%) — system evidence |
| FR-MEM-005 | Memory answers shall say "last seen" with the time, nearby entities and snapshot, and shal… | M | UC-02 | memory.events, memory.store (SDD §8.3; ERD sighting) | L1 test_event_recorder; L4 test_last_seen_api; trial 'where did I leave it' | Problem (10%) / Documentation (10%) — system evidence |
| FR-MEM-006 | The memory view shall list sightings with filters by entity, type and time range. | S | UC-02 | memory.events, memory.store (SDD §8.3; ERD sighting) | L1 test_event_recorder; L4 test_last_seen_api; trial 'where did I leave it' | Problem (10%) / Documentation (10%) — system evidence |
| FR-ENR-001 | The wearer shall be able to start enrolment with "this is <name>" spoken, typed, or by tap… | M | UC-03 | enrolment.service (SDD §6.1, §7.2) | L2 test_enrolment_service; L4 test_enrol_ws_flow | Problem (10%) / Documentation (10%) — system evidence |
| FR-ENR-002 | The enrolment target shall be the tapped box; otherwise the largest face (for a person) or… | M | UC-03 | enrolment.service (SDD §6.1, §7.2) | L2 test_enrolment_service; L4 test_enrol_ws_flow | Problem (10%) / Documentation (10%) — system evidence |
| FR-ENR-003 | Enrolment shall collect about 10 good crops within 10 seconds, rejecting crops that are to… | M | UC-03 | enrolment.service (SDD §6.1, §7.2) | L2 test_enrolment_service; L4 test_enrol_ws_flow | Problem (10%) / Documentation (10%) — system evidence |
| FR-ENR-004 | An enrolled entity shall be recognisable from the next processed frame, without retraining… | M | UC-03 | enrolment.service (SDD §6.1, §7.2) | L2 test_enrolment_service; L4 test_enrol_ws_flow | Problem (10%) / Documentation (10%) — system evidence |
| FR-ENR-005 | A new item kind shall be added to the detector's prompt list. | M | UC-03 | enrolment.service (SDD §6.1, §7.2) | L2 test_enrolment_service; L4 test_enrol_ws_flow | Problem (10%) / Documentation (10%) — system evidence |
| FR-ENR-006 | Enrolling a name that already exists shall ask whether to add examples to it or choose ano… | S | UC-03 | enrolment.service (SDD §6.1, §7.2) | L2 test_enrolment_service; L4 test_enrol_ws_flow | Problem (10%) / Documentation (10%) — system evidence |
| FR-ENR-007 | The wearer shall be able to add examples to an existing entity. | C | UC-03 | enrolment.service (SDD §6.1, §7.2) | L2 test_enrolment_service; L4 test_enrol_ws_flow | Problem (10%) / Documentation (10%) — system evidence |
| FR-REM-001 | The wearer shall be able to create an object reminder (trigger item + text, 1–280 characte… | M | UC-05, UC-06 | reminders.engine (SDD §7.1, §8.4; ERD reminder) | L1 test_reminder_state_machine; L4 test_reminder_fires; trials reminders | Problem (10%) / Documentation (10%) — system evidence |
| FR-REM-002 | The wearer shall be able to create a people reminder with an enrolled person as trigger. | M | UC-05, UC-06 | reminders.engine (SDD §7.1, §8.4; ERD reminder) | L1 test_reminder_state_machine; L4 test_reminder_fires; trials reminders | Problem (10%) / Documentation (10%) — system evidence |
| FR-REM-003 | A pending reminder shall fire when its trigger is recognised confidently for at least 1 se… | M | UC-05, UC-06 | reminders.engine (SDD §7.1, §8.4; ERD reminder) | L1 test_reminder_state_machine; L4 test_reminder_fires; trials reminders | Problem (10%) / Documentation (10%) — system evidence |
| FR-REM-004 | A fired reminder shall appear as a glass card in the headset view and be read aloud. | M | UC-05, UC-06 | reminders.engine (SDD §7.1, §8.4; ERD reminder) | L1 test_reminder_state_machine; L4 test_reminder_fires; trials reminders | Problem (10%) / Documentation (10%) — system evidence |
| FR-REM-005 | A reminder shall fire once and become *delivered*, unless it is marked repeating. | M | UC-05, UC-06 | reminders.engine (SDD §7.1, §8.4; ERD reminder) | L1 test_reminder_state_machine; L4 test_reminder_fires; trials reminders | Problem (10%) / Documentation (10%) — system evidence |
| FR-REM-006 | Reminders shall have the statuses pending, delivered, dismissed and cancelled, and be list… | S | UC-05, UC-06 | reminders.engine (SDD §7.1, §8.4; ERD reminder) | L1 test_reminder_state_machine; L4 test_reminder_fires; trials reminders | Problem (10%) / Documentation (10%) — system evidence |
| FR-REM-007 | An object reminder shall fire only on its own item, not on a lookalike (consequence of FR-… | M | UC-05, UC-06 | reminders.engine (SDD §7.1, §8.4; ERD reminder) | L1 test_reminder_state_machine; L4 test_reminder_fires; trials reminders | Problem (10%) / Documentation (10%) — system evidence |
| FR-FAC-001 | The system shall detect faces in each processed frame. | M | UC-04, UC-07 | perception.faces, enrolment.service (SDD §6.1; ERD consent_record) | L2 test_face_gallery_fake; L4 test_consent_required; trial people reminder | Problem (10%) / Documentation (10%) — system evidence |
| FR-FAC-002 | The system shall embed detected faces and name an enrolled person only above the face thre… | M | UC-04, UC-07 | perception.faces, enrolment.service (SDD §6.1; ERD consent_record) | L2 test_face_gallery_fake; L4 test_consent_required; trial people reminder | Problem (10%) / Documentation (10%) — system evidence |
| FR-FAC-003 | Enrolling a person shall require a consent confirmation ("does <name> agree to be recognis… | M | UC-04, UC-07 | perception.faces, enrolment.service (SDD §6.1; ERD consent_record) | L2 test_face_gallery_fake; L4 test_consent_required; trial people reminder | Problem (10%) / Documentation (10%) — system evidence |
| FR-FAC-004 | Unknown faces shall be shown as "unknown" at most, and no embedding, snapshot or sighting … | M | UC-04, UC-07 | perception.faces, enrolment.service (SDD §6.1; ERD consent_record) | L2 test_face_gallery_fake; L4 test_consent_required; trial people reminder | Problem (10%) / Documentation (10%) — system evidence |
| FR-FAC-005 | "Who did I see today?" shall list enrolled people with sightings since local midnight, wit… | M | UC-04, UC-07 | perception.faces, enrolment.service (SDD §6.1; ERD consent_record) | L2 test_face_gallery_fake; L4 test_consent_required; trial people reminder | Problem (10%) / Documentation (10%) — system evidence |
| FR-FAC-006 | A person's name label shall follow their face across frames. | S | UC-04, UC-07 | perception.faces, enrolment.service (SDD §6.1; ERD consent_record) | L2 test_face_gallery_fake; L4 test_consent_required; trial people reminder | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-001 | The headset and memory views shall offer push-to-talk that records up to 15 seconds of aud… | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-002 | The brain shall transcribe audio locally with faster-whisper. | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-003 | The brain shall map a transcript or typed message to exactly one command from the fixed se… | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-004 | When the language model is unavailable, times out (> 5 s) or returns an invalid call, the … | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-005 | Every command shall be available by typing. | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-006 | Replies shall be shown as text and read aloud by the browser. | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-007 | Commands that delete data shall require an explicit confirmation before acting. | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-008 | Audio shall be deleted immediately after transcription, also when transcription fails. | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-VOI-009 | The command set shall be: name this, add reminder, where last seen, who did I see, did I, … | M | UC-12 | assistant.* (SDD §6.2, §8.5; API §6) | L1 test_fallback_parser; L2 test_assistant_paths; L4 test_voice_endpoint_fake_stt; misuse set | Problem (10%) / Documentation (10%) — system evidence |
| FR-DID-001 | The system shall log an up-close event when a named item's box covers at least the configu… | S | UC-08 | memory.events up-close (SDD §7.4; ERD upclose_event) | L1 test_upclose_rule; trial 'did I' with decoys | Problem (10%) / Documentation (10%) — system evidence |
| FR-DID-002 | "Did I … <item> today?" shall be answered from today's up-close events. | S | UC-08 | memory.events up-close (SDD §7.4; ERD upclose_event) | L1 test_upclose_rule; trial 'did I' with decoys | Problem (10%) / Documentation (10%) — system evidence |
| FR-DID-003 | The answer shall say the item was "seen held up close at <time>" with the snapshot, and sh… | S | UC-08 | memory.events up-close (SDD §7.4; ERD upclose_event) | L1 test_upclose_rule; trial 'did I' with decoys | Problem (10%) / Documentation (10%) — system evidence |
| FR-DID-004 | A glance shorter than 2 seconds shall not create an event. | S | UC-08 | memory.events up-close (SDD §7.4; ERD upclose_event) | L1 test_upclose_rule; trial 'did I' with decoys | Problem (10%) / Documentation (10%) — system evidence |
| FR-FGT-001 | The wearer shall be able to forget an entity by name (voice, typing or memory view), after… | M | UC-09 | memory.forget (SDD §6.4; ERD §7) | L4 test_forget_deletes_everything; L1 test_retention_fake_clock | Problem (10%) / Documentation (10%) — system evidence |
| FR-FGT-002 | Forgetting shall delete, in one transaction, the entity, its examples, sightings, up-close… | M | UC-09 | memory.forget (SDD §6.4; ERD §7) | L4 test_forget_deletes_everything; L1 test_retention_fake_clock | Problem (10%) / Documentation (10%) — system evidence |
| FR-FGT-003 | A forgotten entity shall disappear from the live view from the next processed frame. | M | UC-09 | memory.forget (SDD §6.4; ERD §7) | L4 test_forget_deletes_everything; L1 test_retention_fake_clock | Problem (10%) / Documentation (10%) — system evidence |
| FR-FGT-004 | Forgetting shall report the number of records and files deleted. | S | UC-09 | memory.forget (SDD §6.4; ERD §7) | L4 test_forget_deletes_everything; L1 test_retention_fake_clock | Problem (10%) / Documentation (10%) — system evidence |
| FR-FGT-005 | At start-up, sightings and snapshots older than the retention period (default 7 days) shal… | S | UC-09 | memory.forget (SDD §6.4; ERD §7) | L4 test_forget_deletes_everything; L1 test_retention_fake_clock | Problem (10%) / Documentation (10%) — system evidence |
| FR-FGT-006 | A "forget everything" reset shall delete all memory data after a double confirmation. | C | UC-09 | memory.forget (SDD §6.4; ERD §7) | L4 test_forget_deletes_everything; L1 test_retention_fake_clock | Problem (10%) / Documentation (10%) — system evidence |
| FR-VID-001 | The presenter shall be able to upload a recorded video (MP4/MOV, ≤ 2 minutes). | S | UC-10 | video.search (SDD §6.5; ERD video_job) | L4 test_video_job_fake_detector | Problem (10%) / Documentation (10%) — system evidence |
| FR-VID-002 | The brain shall process the video at a configurable sample rate (default 4 frames per seco… | S | UC-10 | video.search (SDD §6.5; ERD video_job) | L4 test_video_job_fake_detector | Problem (10%) / Documentation (10%) — system evidence |
| FR-VID-003 | For an item, the system shall answer with the timestamp and frame of its last confident ap… | S | UC-10 | video.search (SDD §6.5; ERD video_job) | L4 test_video_job_fake_detector | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-001 | The headset view shall show the rear camera feed twice, side by side, sized for a VR box. | M | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-002 | The headset view shall send frames to the brain over a WebSocket at up to 4 per second, wi… | M | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-003 | The headset view shall draw glass cards anchored to labelled boxes in both eye views. | M | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-004 | The headset view shall show fired reminders and assistant replies as cards. | M | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-005 | The headset and memory views shall offer push-to-talk and a text box. | M | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-006 | The audience view shall mirror the wearer's view and show confidence scores, a live log an… | M | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-007 | The audience view shall offer the trained/untrained model switch. | M | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-008 | The memory view shall list entities, sightings and reminders, with forget and edit actions… | S | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-009 | Every view that uses the camera shall show a visible "camera on" indicator. | M | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-010 | Views shall show connection status and reconnect automatically; the laptop webcam can repl… | S | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-UI-011 | The headset view shall keep the screen awake while streaming. | S | UC-01, UC-11 | web/ headset, audience, memory (UI spec §4–6; API §5) | L5 e2e headset/audience/memory; AT-01…AT-12 | Problem (10%) / Documentation (10%) — system evidence |
| FR-DATA-001 | The pipeline shall download SOP, verify the file checksums, use the official class-disjoin… | M | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-002 | Zen Lookalikes shall be recorded following the protocol in `16-data-management-plan.md` (g… | M | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-003 | The pipeline shall turn videos into frames and object crops with the detector, labelled fr… | M | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-004 | Crops below a blur threshold (Laplacian variance) shall be removed. | M | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-005 | Near-duplicate crops shall be removed with perceptual hashing. | M | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-006 | Our data shall be split by recording session; a test shall fail if any class (SOP) or sess… | M | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-007 | The pipeline shall produce a preprocessing report: counts per class/split, removals per fi… | M | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-008 | Headset clips shall be labelled with the items visible per time range for evaluation. | S | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-009 | Zen Lookalikes shall be released with a datasheet after the team lead's approval. | S | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-DATA-010 | A fake-data generator shall produce a small dataset with the same layout, for the smoke te… | M | UC-13 | data.sop, data.videos, data.filters, data.splits (Data plan §2) | L1 test_filters, test_splits_no_overlap; L3 smoke | Data (20%) |
| FR-ML-001 | Rung 0: train a ResNet-18 from random initialisation with triplet loss. | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-002 | Rung 1: frozen DINOv2-small features with nearest-neighbour retrieval. | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-003 | Rung 2: frozen features with a logistic-regression probe. | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-004 | Rung 3: fine-tune the last 2 transformer blocks and a projection head with triplet loss an… | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-005 | Rung 4: add batch-hard negative mining to rung 3. | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-006 | Rung 5: compare contrastive, triplet, multi-similarity, ArcFace and SupCon losses under th… | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-007 | Rung 6: compare last-2-blocks, full and LoRA fine-tuning, each with and without layer-wise… | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-008 | Rung 7: add head-camera augmentation (motion blur, low light, tilt, crop jitter). | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-009 | Rung 8: fine-tune the best SOP model on Zen Lookalikes training sessions (stage 2). | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-010 | Hyperparameters shall be searched with Optuna on validation folds only. | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-011 | An evaluation command shall compute Recall@1, Recall@5 and MAP@R with 95% CIs for every ru… | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-012 | The pipeline shall produce the "watch it learn" embedding animation for a chosen run. | S | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-013 | The confidence threshold of each runtime model shall be calibrated on validation data. | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-014 | The pipeline shall export the chosen model, its threshold and galleries for the brain. | M | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| FR-ML-015 | Few-shot enrolment shall be evaluated on held-out items (ours vs pretrained). | S | UC-14 | models.*, train.*, evaluate.*, export (ML design §4–6) | L1 test_losses, test_metrics, test_sampler; L3 smoke + overfit-one-batch; results/ | Model building (40%) / Evaluation (20%) |
| NFR-PERF-001 | Frames processed per second by the brain in the live view (detector + embeddings + faces +… | M | — | perception.pipeline, api.ws (Arch §6, §8) | Benchmark script; system trial 'speed' | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PERF-002 | Trigger latency: entity enters view → reminder card shown | M | — | perception.pipeline, api.ws (Arch §6, §8) | Benchmark script; system trial 'speed' | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PERF-003 | Spoken command (end of speech) → reply shown | M | — | perception.pipeline, api.ws (Arch §6, §8) | Benchmark script; system trial 'speed' | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PERF-004 | Frame round trip phone → brain → labels | S | — | perception.pipeline, api.ws (Arch §6, §8) | Benchmark script; system trial 'speed' | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PERF-005 | Enrolment duration | M | — | perception.pipeline, api.ws (Arch §6, §8) | Benchmark script; system trial 'speed' | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PERF-006 | Training time of one ladder rung (single configuration) | S | — | perception.pipeline, api.ws (Arch §6, §8) | Benchmark script; system trial 'speed' | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PERF-007 | Brain memory use with all models loaded | S | — | perception.pipeline, api.ws (Arch §6, §8) | Benchmark script; system trial 'speed' | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PERF-008 | Memory query response (where/who/did) | S | — | perception.pipeline, api.ws (Arch §6, §8) | Benchmark script; system trial 'speed' | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PRIV-001 | Camera frames, audio, face embeddings and memory data shall be processed and stored only o… | M | — | memory.forget, assistant.speech, logging (DPIA §6) | L4 privacy tests; hygiene test; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PRIV-002 | Only people with a consent record shall be enrolled or named. | M | — | memory.forget, assistant.speech, logging (DPIA §6) | L4 privacy tests; hygiene test; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PRIV-003 | No continuous video shall be stored; snapshots only at sightings and events, ≤ 640 px. | M | — | memory.forget, assistant.speech, logging (DPIA §6) | L4 privacy tests; hygiene test; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PRIV-004 | Audio shall not be persisted after transcription. | M | — | memory.forget, assistant.speech, logging (DPIA §6) | L4 privacy tests; hygiene test; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PRIV-005 | Logs shall not contain transcripts of private speech, face embeddings, or snapshots; they … | M | — | memory.forget, assistant.speech, logging (DPIA §6) | L4 privacy tests; hygiene test; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PRIV-006 | No face, voice or video of a person shall be committed to the repository. | M | — | memory.forget, assistant.speech, logging (DPIA §6) | L4 privacy tests; hygiene test; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PRIV-007 | Deletion ("forget") shall leave no record or file of the entity. | M | — | memory.forget, assistant.speech, logging (DPIA §6) | L4 privacy tests; hygiene test; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PRIV-008 | Retention of sightings shall default to 7 days. | S | — | memory.forget, assistant.speech, logging (DPIA §6) | L4 privacy tests; hygiene test; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-SEC-001 | The brain shall serve HTTPS/WSS only and bind to the local network interface; it shall rej… | M | — | api.security, video.search (Threat model §3) | L4 security tests; misuse set; CI gitleaks | Problem (10%) / Documentation (10%) — system evidence |
| NFR-SEC-002 | A pairing code shown on the laptop shall be required to connect a phone or audience view. | S | — | api.security, video.search (Threat model §3) | L4 security tests; misuse set; CI gitleaks | Problem (10%) / Documentation (10%) — system evidence |
| NFR-SEC-003 | Text from speech recognition, the language model or uploaded files shall be treated as dat… | M | — | api.security, video.search (Threat model §3) | L4 security tests; misuse set; CI gitleaks | Problem (10%) / Documentation (10%) — system evidence |
| NFR-SEC-004 | Uploaded videos and frames shall be size- and type-checked (≤ 200 MB, MP4/MOV; JPEG frames… | M | — | api.security, video.search (Threat model §3) | L4 security tests; misuse set; CI gitleaks | Problem (10%) / Documentation (10%) — system evidence |
| NFR-SEC-005 | Pretrained model and dataset files shall be downloaded only from their official sources an… | S | — | api.security, video.search (Threat model §3) | L4 security tests; misuse set; CI gitleaks | Problem (10%) / Documentation (10%) — system evidence |
| NFR-SEC-006 | No secret shall be stored in the repository; the secret scan shall pass on every pull requ… | M | — | api.security, video.search (Threat model §3) | L4 security tests; misuse set; CI gitleaks | Problem (10%) / Documentation (10%) — system evidence |
| NFR-SEC-007 | File paths derived from user input (names) shall never be used directly; snapshot files ar… | M | — | api.security, video.search (Threat model §3) | L4 security tests; misuse set; CI gitleaks | Problem (10%) / Documentation (10%) — system evidence |
| NFR-REL-001 | The demo script shall run end to end twice in a row without restart. | M | — | api.app lifespan, assistant fallback (Arch §8) | L4 reconnect/fallback tests; AT-11 | Problem (10%) / Documentation (10%) — system evidence |
| NFR-REL-002 | If the language model fails, commands shall still work through the fallback. | M | — | api.app lifespan, assistant fallback (Arch §8) | L4 reconnect/fallback tests; AT-11 | Problem (10%) / Documentation (10%) — system evidence |
| NFR-REL-003 | If the phone disconnects, it shall reconnect automatically within 5 s of the network retur… | S | — | api.app lifespan, assistant fallback (Arch §8) | L4 reconnect/fallback tests; AT-11 | Problem (10%) / Documentation (10%) — system evidence |
| NFR-REL-004 | Database writes shall be atomic; a crash shall not leave half-deleted entities. | M | — | api.app lifespan, assistant fallback (Arch §8) | L4 reconnect/fallback tests; AT-11 | Problem (10%) / Documentation (10%) — system evidence |
| NFR-REL-005 | The brain shall start in under 60 s with all models cached and report readiness per model. | S | — | api.app lifespan, assistant fallback (Arch §8) | L4 reconnect/fallback tests; AT-11 | Problem (10%) / Documentation (10%) — system evidence |
| NFR-USE-001 | Glass card text shall be readable in the VR box. | M | — | web/ (UI spec §7–9) | Usability test (UI spec §10) | Problem (10%) / Documentation (10%) — system evidence |
| NFR-USE-002 | A first-time wearer shall complete "where are my keys?" without help after a 1-minute expl… | S | — | web/ (UI spec §7–9) | Usability test (UI spec §10) | Problem (10%) / Documentation (10%) — system evidence |
| NFR-USE-003 | Every voice reply shall also appear as text. | M | — | web/ (UI spec §7–9) | Usability test (UI spec §10) | Problem (10%) / Documentation (10%) — system evidence |
| NFR-USE-004 | Wearing sessions shall be limited to short periods; the headset view shall show a reminder… | C | — | web/ (UI spec §7–9) | Usability test (UI spec §10) | Problem (10%) / Documentation (10%) — system evidence |
| NFR-USE-005 | The audience view shall let a TA tell which parts are trained by us and which are pretrain… | M | — | web/ (UI spec §7–9) | Usability test (UI spec §10) | Problem (10%) / Documentation (10%) — system evidence |
| NFR-REPRO-001 | Every training or evaluation run shall be started from a config file in `configs/` and rec… | M | — | train.run_metadata, data.splits, evaluate (Protocol §10) | L1 search guard; L3 reproducibility; review checklist | Evaluation (20%) |
| NFR-REPRO-002 | Re-running a rung with the same config and seed on the same machine shall reproduce Recall… | S | — | train.run_metadata, data.splits, evaluate (Protocol §10) | L1 search guard; L3 reproducibility; review checklist | Evaluation (20%) |
| NFR-REPRO-003 | Test sets shall be used only for final evaluation; search and early stopping use validatio… | M | — | train.run_metadata, data.splits, evaluate (Protocol §10) | L1 search guard; L3 reproducibility; review checklist | Evaluation (20%) |
| NFR-REPRO-004 | Splits shall be generated once, saved as ID lists and reused by every run. | M | — | train.run_metadata, data.splits, evaluate (Protocol §10) | L1 search guard; L3 reproducibility; review checklist | Evaluation (20%) |
| NFR-REPRO-005 | Every number in the report shall be traceable to a file in `results/` and the run that pro… | M | — | train.run_metadata, data.splits, evaluate (Protocol §10) | L1 search guard; L3 reproducibility; review checklist | Evaluation (20%) |
| NFR-MAIN-001 | Code shall pass `ruff check` and `ruff format --check` with the repository settings. | M | — | whole codebase (QA plan §3) | CI ruff + tests; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-MAIN-002 | Each module shall expose a small interface and be tested through it (deep modules). | S | — | whole codebase (QA plan §3) | CI ruff + tests; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-MAIN-003 | Every merged change shall have tests for its behaviour; the fake-data smoke test shall pas… | M | — | whole codebase (QA plan §3) | CI ruff + tests; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-MAIN-004 | Configuration (thresholds, intervals, paths) shall live in config files, not in code. | S | — | whole codebase (QA plan §3) | CI ruff + tests; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-MAIN-005 | Public functions shall have type hints. | S | — | whole codebase (QA plan §3) | CI ruff + tests; review | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PORT-001 | The brain shall run on macOS (Apple Silicon) and Linux; Windows is best effort. | S | — | api.app, train.runner device selection | CI Linux; manual macOS + phones | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PORT-002 | The headset view shall work in current Chrome for Android and Safari for iOS. | M | — | api.app, train.runner device selection | CI Linux; manual macOS + phones | Problem (10%) / Documentation (10%) — system evidence |
| NFR-PORT-003 | Training shall run on CUDA, MPS or CPU by configuration. | M | — | api.app, train.runner device selection | CI Linux; manual macOS + phones | Problem (10%) / Documentation (10%) — system evidence |

## 4. Backward traceability: use cases → requirements

| Use case | Requirements |
|---|---|
| UC-01 Identify my item | FR-REC-001…007, FR-UI-003 |
| UC-02 Where last seen | FR-MEM-001…006 |
| UC-03 Teach a new item | FR-ENR-001…007 |
| UC-04 Enrol a person | FR-FAC-003, FR-ENR-001…004 |
| UC-05 Create a reminder | FR-REM-001, FR-REM-002 |
| UC-06 Receive a reminder | FR-REM-003…005, FR-REM-007 |
| UC-07 Who did I see | FR-FAC-005 |
| UC-08 Did I | FR-DID-001…004 |
| UC-09 Forget | FR-FGT-001…004, FR-VOI-007 |
| UC-10 Video search | FR-VID-001…003 |
| UC-11 Model switch | FR-REC-006, FR-UI-007 |
| UC-12 Voice command | FR-VOI-001…009 |
| UC-13 Prepare datasets | FR-DATA-001…010 |
| UC-14 Train and evaluate | FR-ML-001…015 |

## 5. Misuse cases → requirements

| Misuse case | Requirements |
|---|---|
| MU-01 Identify a stranger | FR-FAC-004 |
| MU-02 Enrol without consent | FR-FAC-003, FR-FGT-001 |
| MU-03 Injected voice command | FR-VOI-007, FR-FGT-006 |
| MU-04 Text acts as instruction | FR-VOI-009, NFR-SEC-003 |
| MU-05 Hijack the stream | NFR-SEC-001, NFR-SEC-002 |
| MU-06 Read memory | NFR-SEC-007, FR-FGT-005 |
| MU-07 Commit personal data | NFR-PRIV-006 |
| MU-08 Leak test data | FR-DATA-006, NFR-REPRO-003 |
| MU-09 Crafted upload | NFR-SEC-004, NFR-SEC-007 |
| MU-10 Replace model file | NFR-SEC-005 |
| MU-11 False reassurance | FR-DID-003, FR-MEM-005 |

## 6. Coverage summary

| Area | Must | Should | Could | Total |
|---|---|---|---|---|
| REC | 5 | 2 | 0 | 7 |
| MEM | 4 | 2 | 0 | 6 |
| ENR | 5 | 1 | 1 | 7 |
| REM | 6 | 1 | 0 | 7 |
| FAC | 5 | 1 | 0 | 6 |
| VOI | 9 | 0 | 0 | 9 |
| DID | 0 | 4 | 0 | 4 |
| FGT | 3 | 2 | 1 | 6 |
| VID | 0 | 3 | 0 | 3 |
| UI | 8 | 3 | 0 | 11 |
| DATA | 8 | 2 | 0 | 10 |
| ML | 13 | 2 | 0 | 15 |
| **Total** | **66** | **23** | **2** | **91** |

Non-functional: PERF 8 · PRIV 8 · SEC 7 · REL 5 · USE 5 · REPRO 5 · MAIN 5 · PORT 3 = 46.

All requirements have a design element and a planned verification. Status columns (implemented / verified) are added when implementation starts.
