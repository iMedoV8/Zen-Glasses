# 22 — Risk list: what could go wrong, and the backup plan

> **In short.** Every risk we can think of, how likely it is and how bad (each scored 1–3), who watches it, what we do now to prevent it, the warning sign, and the backup plan if it happens. The heat map shows the biggest risks at a glance.
>
> **Who reads it:** The team lead weekly; everyone at milestones.

| Field | Value |
|---|---|
| Scale | Likelihood (L) and impact (I): 1 low, 2 medium, 3 high. Score = L × I. **High ≥ 6**, medium 3–4, low ≤ 2 |
| Review | Weekly planning; owner updates status |
| Related | Feasibility quick tests ([`03`](03-feasibility-study.md)), threats ([`19`](19-security-privacy-threat-model-dpia.md)) |

| Risk | What could happen (cause → effect) | Kind | Likelihood (1–3) | Impact (1–3) | Score (L × I) | Owner | Mitigation (before) | Trigger | Contingency (after) | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| Training too slow | Training too slow on available compute → ladder not finished by week 11 | Technical / schedule | 3 | 3 | **9** | Member 1 | Quick test "Training time"; cached frozen features; subset search; seeds only for finals; Decision 11 (where training runs, open) | quick test "Training time" epoch time × plan > available hours | Reduce trials; drop multi-seed for rungs 5–6 variants; cloud GPU | Open |
| Lookalikes too easy | Lookalike groups too easy → no visible training gain | Data | 2 | 3 | **6** | Member 1 | Quick test "Lookalike difficulty"; pick genuinely similar items | Frozen Recall@1 ≈ 1.0 on a group | Record harder groups; add distractors | Open |
| Too little own data | Too little own data recorded by week 6 | Data / schedule | 2 | 3 | **6** | Member 1 | Recording sessions booked in week 4–5; protocol ready | < 50% clips by end of week 5 | Fewer items per group, more clips per item | Open |
| Test data leak found late | Test leakage discovered late → results invalid | Quality | 1 | 3 | 3 | Member 1 | Split files, overlap test, launcher guard, review checklist | Overlap test fails | Re-split (v2), rerun affected rungs | Open |
| Phone streaming lag | Phone → laptop streaming lag/blocked Wi-Fi | Technical | 2 | 2 | 4 | Member 3 | Quick test "Phone streaming"; private hotspot; 2–3 fps fallback | Latency > 400 ms | Laptop webcam glasses | Open |
| Live view too slow | Live perception < 4 FPS | Technical | 2 | 2 | 4 | Member 2 | Quick test "Live speed"; detector every other frame; smaller input | FPS < 3 | Lower resolution; drop faces from every frame (every 2nd) | Open |
| Voice misheard | Voice misheard in noisy room | Technical | 3 | 1 | 3 | Member 2 | Push-to-talk; rehearsed phrases; fallback; typing | WER > 20% in noisy trial | Use typing in demo | Open |
| Language models unreliable | Language models (cloud or local) unreliable or slow | Technical | 2 | 1 | 2 | Member 2 | Cloud → Ollama → fallback parser; 5 s timeout each | Intent accuracy < fallback | Fallback only | Open |
| Scope creep | Scope creep (features/polish) starves the ladder | Management | 2 | 3 | **6** | Member 1 | Build order; weekly check; constitution VI | Ladder > 1 week late | Cut in reverse build order | Open |
| Team member unavailable | Team member unavailable (exams, illness) | Organisational | 2 | 2 | 4 | Member 1 | Pairing; docs; small tasks; shared knowledge | > 1 week absence | Re-plan; drop Could items | Open |
| Consent or ethics concern | Consent or ethics concern raised by instructor/university | Legal / ethical | 1 | 3 | 3 | Member 1 | DPIA; consent forms; ask early | Instructor raises it | Demo faces only with teammates; remove face feature from demo if required | Open |
| Dataset licence problem | Dataset licence forbids planned use | Legal | 1 | 3 | 3 | Member 1 | Read terms before download | Terms unclear/restrictive | Ask instructor; switch to Products-10K or another documented set | Open |
| Phone overheats | Phone overheats in the VR box during demo | Operational | 2 | 2 | 4 | Member 3 | Short sessions; power bank; cover open | Thermal warning in rehearsal | Second phone; laptop webcam | Open |
| Demo-day failure | Demo-day failure (room lighting, network) | Operational | 2 | 3 | **6** | Member 2 | Rehearse in the room; offline models; trained features need no internet; backup video | Rehearsal fails | Play backup video and show results | Open |
| Personal data in git | Personal data committed to git | Privacy | 1 | 3 | 3 | Member 1 | `.gitignore`; hygiene test; review | Hygiene test fails / review finds it | Remove, rewrite history before push, rotate | Open |
| Upstream changes break the build | Upstream model/package changes break the build | Technical | 2 | 2 | 4 | Member 2 | `uv.lock`; pinned model versions and checksums | CI fails after update | Pin previous version | Open |
| Skills gap | Mixed-skill team struggles with PyTorch/Next.js | People | 2 | 2 | 4 | Member 1 | Learning videos; pairing; prototype as reference; small tasks | Task slips > 3 days | Re-assign; simplify | Open |
| Own data judged non-compliant | Instructor judges self-recorded data as non-compliant | Course | 1 | 2 | 2 | Member 1 | SOP is the main dataset; own data released with datasheet; ask early | Instructor feedback | Present own data as optional real-world test | Open |
| Report written too late | Report written too late, numbers inconsistent | Quality | 2 | 2 | 4 | Member 3 | Report outline now; tables generated from `results/` | Week 11 without draft | Freeze features; all on report | Open |
| Cloud provider problems | Cloud provider: no internet in the room, outage, cost overrun or unacceptable data terms | Technical / legal | 2 | 2 | 4 | Member 2 | Quick test "Cloud provider"; spend cap; rate limit; local fallbacks; terms read first | Rehearsal without internet; bill near cap; terms change | Cloud off: skip "Ask anything", commands via Ollama/parser | Open |
| Cloud work steals training time | Cloud features pull attention from the training ladder | Management | 2 | 3 | **6** | Member 1 | Ask feature is a Should, built after the ladder (build order); report keeps trained vs pretrained vs cloud apart | Ask work starts before rungs 0–4 are done | Drop the ask feature; keep the cloud LLM only | Open |

## Heat map (current)

| Likelihood ↓ / Impact → | 1 (small) | 2 (medium) | 3 (large) |
|---|---|---|---|
| **3** | Voice misheard | — | Training too slow |
| **2** | Language models unreliable | Phone streaming lag, Live view too slow, Team member unavailable, Phone overheats, Upstream changes break the build, Skills gap, Report written too late, Cloud provider problems | Lookalikes too easy, Too little own data, Scope creep, Demo-day failure, Cloud work steals training time |
| **1** | — | Own data judged non-compliant | Test data leak found late, Consent or ethics concern, Dataset licence problem, Personal data in git |

## Top risks this week

1. **risk "Training too slow" compute** — run quick test "Training time" first.
2. **risk "Lookalikes too easy" lookalikes too easy** — quick test "Lookalike difficulty" before recording the full set.
3. **risk "Scope creep" scope creep** — the build order is enforced in weekly planning.
4. **risk "Demo-day failure" demo-day failure** — backup video recorded as soon as features work.
