# 25 — Setup and headset build guide

> **In short.** Step by step: the tools to install, how to set up the project, how to let the phone use the camera over HTTPS, how to set the cloud API key safely, how to build the headset from a VR box, and fixes for common problems.
>
> **Who reads it:** Everyone, on day one.

| Field | Value |
|---|---|
| Purpose | Everything a team member needs to set up before the first task, and how to build the headset |
| Status | Commands for parts not built yet are marked *planned*; they become real in the task that adds them |

## 1. Hardware

| Item | Minimum | Reference |
|---|---|---|
| Laptop (brain + development) | 16 GB RAM, recent CPU; GPU/Apple Silicon recommended | Apple Silicon Mac (team lead) |
| Training compute | See [Decision 11 (where training runs, open)](adr/0011-training-compute.md) | Decided after quick test "Training time" |
| Headset phone | Recent Android (Chrome) or iPhone (Safari), rear camera, 6"+ screen | Team phone |
| VR box | Openable phone VR viewer with a front cover or room for a camera opening | Team's VR box |
| Extras | Power bank, Bluetooth clicker or headphones with a button, optional head strap | — |

## 2. Software prerequisites

| Tool | Version | Install |
|---|---|---|
| Git | any recent | system / Homebrew |
| uv | 0.11.x | <https://docs.astral.sh/uv/> |
| Python | 3.12 (installed by uv) | `uv python install 3.12` |
| Node.js | 22 LTS or newer (for `web/`, *planned*) | nodejs.org / Homebrew |
| gitleaks | 8.30.x | Homebrew |
| pandoc | 3.x (Word exports) | Homebrew |
| Ollama | latest (*planned*, voice task; local fallback) | ollama.com |
| Cloud API key | from the provider chosen in quick test "Cloud provider" (*planned*) | Provider dashboard; set a spend cap |
| GitHub CLI | latest | Homebrew |

## 3. First-time setup

```bash
git clone https://github.com/iMedoV8/Zen-Glasses.git
```

```bash
cd Zen-Glasses
```

```bash
make setup
```

```bash
make check
```

```bash
make security
```

Read `CLAUDE.md`, `AGENTS.md`, `RULES.md` and `docs/README.md` before your first task.

## 4. Repository layout

See [`11-software-design-description.md`](11-software-design-description.md) §3.1 (package layout) and [`12-data-design-erd.md`](12-data-design-erd.md) §5 (data folders). Data, runs, artefacts and datasets live outside git.

## 5. Everyday commands

| Command | What it does | Status |
|---|---|---|
| `make check` | Lint, format check, tests | Available |
| `make security` | Secret scan of history | Available |
| `make format` | Apply formatting | Available |
| `make docs` | Rebuild Word exports of key documents | Added with this documentation set |
| `make smoke` | Fake-data pipeline end to end | *Planned* (first task) |
| `uv run python -m zen_glasses.data.sop --config configs/data_sop.yaml` | Download and split SOP | *Planned* |
| `uv run python -m zen_glasses.train --config configs/rung4.yaml` | Train a rung | *Planned* |
| `uv run python -m zen_glasses.evaluate --run runs/<run>` | Evaluate a run | *Planned* |
| `uv run uvicorn zen_glasses.api.app:app --ssl-keyfile … --ssl-certfile …` | Start the brain | *Planned* |
| `uv run streamlit run app/app.py` | Lab app (also `.claude/launch.json` "lab-app") | After the prototype move |

## 6. HTTPS on the local network (needed for the phone camera)

Browsers only allow camera access on secure origins. Plan (*to confirm in quick test "Phone streaming"*):

1. Create a local development certificate authority and a certificate for the laptop's LAN IP (e.g. with `mkcert`).
2. Install the CA on the phone (Android: Settings → Security → Install certificate; iOS: install profile, then enable full trust).
3. Serve the brain and the Next.js pages over HTTPS with that certificate.
4. Phone and laptop on the same private network (laptop hotspot or travel router recommended for the demo).

The certificate and keys are machine-local and never committed.

## 7. Headset build

### 7.1 Giving the camera a view (least destructive first)

1. **Open or remove the front cover** of the VR box if it has one. Check that the phone's main (1×) rear camera is uncovered.
2. If there is no cover: **cut an opening** in front of the main camera. Mark the position by turning on the phone's flashlight inside the box; use a step drill or craft knife for a ~2–2.5 cm opening; line the edge with black tape to avoid reflections.
3. **No-cut alternative:** clip a second phone on top as the camera, with the inner phone only displaying (needs both phones paired to the brain).

### 7.2 Comfort and safety

- Keep sessions short (≤ 10 minutes); phones heat up in a closed box; leave the cover open for airflow.
- Power bank connected during rehearsals; screen brightness moderate.
- The wearer is seated or guided by a teammate when walking; latency can cause discomfort.
- Clean the lenses; adjust the interpupillary distance slider if the box has one.

### 7.3 Phone settings

- Disable auto-lock while testing; the page also requests a Wake Lock.
- Silence notifications (Do Not Disturb).
- Landscape orientation lock to the right side.
- Camera permission granted for the brain's HTTPS origin.

## 8. Training machine setup (*planned*)

- Same repository and `make setup`; PyTorch picks CUDA, MPS or CPU automatically.
- Datasets downloaded into `datasets/` with checksums verified.
- If a cloud notebook is used (Decision 11 (where training runs, open)): only SOP and object-only Zen Lookalikes are uploaded; no faces, voices or headset clips.

## 8a. Cloud API key (*planned*, voice and ask tasks)

- Put the key in a `.env` file at the repository root (`ZEN_CLOUD_API_KEY=…`) or export it in your shell. `.env` is git-ignored and the secret scan runs on every pull request; never paste the key into code, configs, issues or chat.
- Each member can use their own key during development; the demo laptop uses the team's key with a spend cap.
- Without a key, or with `cloud_enabled = false`, the brain runs fully on the local paths.
- Tests never need a key: they use the fake cloud provider.

## 9. Coding agent setup

- Claude Code reads `CLAUDE.md` automatically; spec-kit skills are in `.claude/skills/`.
- Codex (optional helper) is used only through the `codex-delegate` skill; it never commits or merges.

## 10. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Phone shows "camera not allowed" | Page not on HTTPS or CA not trusted | Section 6 |
| Phone cannot reach the laptop | Different networks / client isolation on Wi-Fi | Use the laptop hotspot |
| `make check` fails on formatting | Unformatted code | `make format` |
| Very low FPS | Model on CPU | Check device in `/api/health`; close other apps |
| Ollama not responding | Service not started | Start Ollama; commands still work via the fallback |
| "I can't reach the cloud right now" | No internet, no `ZEN_CLOUD_API_KEY`, or spend cap reached | Check the network and the key; everything else keeps working |
