# 22 — Risk Register

| Field | Value |
|---|---|
| Scale | Likelihood (L) and impact (I): 1 low, 2 medium, 3 high. Score = L × I. **High ≥ 6**, medium 3–4, low ≤ 2 |
| Review | Weekly planning; owner updates status |
| Related | Feasibility spikes ([`03`](03-feasibility-study.md)), threats ([`19`](19-security-privacy-threat-model-dpia.md)) |

| ID | Risk (cause → effect) | Category | L | I | Score | Owner | Mitigation (before) | Trigger | Contingency (after) | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| R-01 | Training too slow on available compute → ladder not finished by week 11 | Technical / schedule | 3 | 3 | **9** | M1 | Spike S1; cached frozen features; subset search; seeds only for finals; ADR-0011 | S1 epoch time × plan > available hours | Reduce trials; drop multi-seed for rungs 5–6 variants; cloud GPU | Open |
| R-02 | Lookalike groups too easy → no visible training gain | Data | 2 | 3 | **6** | M1 | Spike S4; pick genuinely similar items | Frozen Recall@1 ≈ 1.0 on a group | Record harder groups; add distractors | Open |
| R-03 | Too little own data recorded by week 6 | Data / schedule | 2 | 3 | **6** | M1 | Recording sessions booked in week 4–5; protocol ready | < 50% clips by end of week 5 | Fewer items per group, more clips per item | Open |
| R-04 | Test leakage discovered late → results invalid | Quality | 1 | 3 | 3 | M1 | Split files, overlap test, launcher guard, review checklist | Overlap test fails | Re-split (v2), rerun affected rungs | Open |
| R-05 | Phone → laptop streaming lag/blocked Wi-Fi | Technical | 2 | 2 | 4 | M3 | Spike S3; private hotspot; 2–3 fps fallback | Latency > 400 ms | Laptop webcam glasses | Open |
| R-06 | Live perception < 4 FPS | Technical | 2 | 2 | 4 | M2 | Spike S2; detector every other frame; smaller input | FPS < 3 | Lower resolution; drop faces from every frame (every 2nd) | Open |
| R-07 | Voice misheard in noisy room | Technical | 3 | 1 | 3 | M2 | Push-to-talk; rehearsed phrases; fallback; typing | WER > 20% in noisy trial | Use typing in demo | Open |
| R-08 | Local LLM unreliable or slow | Technical | 2 | 1 | 2 | M2 | Fallback parser; 5 s timeout | Intent accuracy < fallback | Fallback only | Open |
| R-09 | Scope creep (features/polish) starves the ladder | Management | 2 | 3 | **6** | M1 | Build order; weekly check; constitution VI | Ladder > 1 week late | Cut in reverse build order | Open |
| R-10 | Team member unavailable (exams, illness) | Organisational | 2 | 2 | 4 | M1 | Pairing; docs; small tasks; shared knowledge | > 1 week absence | Re-plan; drop Could items | Open |
| R-11 | Consent or ethics concern raised by instructor/university | Legal / ethical | 1 | 3 | 3 | M1 | DPIA; consent forms; ask early | Instructor raises it | Demo faces only with teammates; remove face feature from demo if required | Open |
| R-12 | Dataset licence forbids planned use | Legal | 1 | 3 | 3 | M1 | Read terms before download | Terms unclear/restrictive | Ask instructor; switch to Products-10K or another documented set | Open |
| R-13 | Phone overheats in the VR box during demo | Operational | 2 | 2 | 4 | M3 | Short sessions; power bank; cover open | Thermal warning in rehearsal | Second phone; laptop webcam | Open |
| R-14 | Demo-day failure (room lighting, network) | Operational | 2 | 3 | **6** | M2 | Rehearse in the room; offline models; backup video | Rehearsal fails | Play backup video and show results | Open |
| R-15 | Personal data committed to git | Privacy | 1 | 3 | 3 | M1 | `.gitignore`; hygiene test; review | Hygiene test fails / review finds it | Remove, rewrite history before push, rotate | Open |
| R-16 | Upstream model/package changes break the build | Technical | 2 | 2 | 4 | M2 | `uv.lock`; pinned model versions and checksums | CI fails after update | Pin previous version | Open |
| R-17 | Mixed-skill team struggles with PyTorch/Next.js | People | 2 | 2 | 4 | M1 | Learning videos; pairing; prototype as reference; small tasks | Task slips > 3 days | Re-assign; simplify | Open |
| R-18 | Instructor judges self-recorded data as non-compliant | Course | 1 | 2 | 2 | M1 | SOP is the main dataset; own data released with datasheet; ask early | Instructor feedback | Present own data as optional real-world test | Open |
| R-19 | Report written too late, numbers inconsistent | Quality | 2 | 2 | 4 | M3 | Report outline now; tables generated from `results/` | Week 11 without draft | Freeze features; all on report | Open |

## Heat map (current)

| L \ I | 1 | 2 | 3 |
|---|---|---|---|
| **3** | R-07 | — | R-01 |
| **2** | R-08 | R-05, R-06, R-10, R-13, R-16, R-17, R-19 | R-02, R-03, R-09, R-14 |
| **1** | — | R-18 | R-04, R-11, R-12, R-15 |

## Top risks this week

1. **R-01 compute** — run spike S1 first.
2. **R-02 lookalikes too easy** — spike S4 before recording the full set.
3. **R-09 scope creep** — the build order is enforced in weekly planning.
4. **R-14 demo-day failure** — backup video recorded as soon as features work.
