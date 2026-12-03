# Implementation Plan: Voice assistant

**Branch**: `task/308-voice-assistant` | **Date**: 2026-12-02 | **Spec**: [spec.md](spec.md)

## In short

A new `assistant/` folder turns text (typed, or from speech) into one checked command and runs it with the services the brain already has. The cloud lives behind one small interface with a fake for every test. Paths are under `src/zen_glasses/` unless they start with `tests/`, `docs/` or `configs/`.

## Technical Context and Constitution Check

- Python 3.12. FastAPI, Pydantic and `python-multipart` (uploads, already installed through `streamlit`) are in `uv.lock`. The upload tests fail if `python-multipart` ever goes missing.
- **New packages, in an optional `voice` group** (the team lead allowed new packages on 2026-12-02 and asked for `python-dotenv`):
  - `python-dotenv` 1.2.4 (BSD-3-Clause) reads `.env`.
  - `faster-whisper` 1.2.1 (MIT) is the laptop speech backup. It pulls in `ctranslate2` (MIT), `av` (BSD-3-Clause; its wheels bundle FFmpeg libraries under the LGPL), `onnxruntime` (MIT), `tokenizers` (Apache 2.0) and `flatbuffers` (Apache 2.0).
  - `make setup` and the GitHub checks now run `uv sync --locked --extra voice`.
- **Checked on 2026-12-02:** the SageMaker training package's exported requirements (`uv export --frozen --no-dev --no-emit-project`, which leaves out optional groups) are byte-for-byte unchanged. So rung 6 can use the same setup as rung 5.
- **faster-whisper's model is not downloaded in this step** (that needs the team lead's yes). No provider package, real cloud request or training change.
- This branch starts at 307's `ab90942`. Its pull request targets `task/307-faces` until that merges, and it cannot merge until the team lead ends the rung 5 freeze.
- Tests come first, and each one is seen failing.

## Design

### Commands: `assistant/commands.py`

One strict Pydantic model per command (`extra="forbid"`), with `tool: Literal[...]` and the limits from system §3.3:
- `name_this` (`name` 1–60, `type` person|item, `kind?` 1–60, items only)
- `add_reminder` (`name`, `text` 1–280, `repeat` bool)
- `where_last_seen` (`name`)
- `who_did_i_see` (`since_minutes?` 1–1440)
- `did_i` (`name`, `since_minutes?`)
- `list_reminders` (`status?` pending|delivered)
- `forget` (`name`, `confirmed` bool, which is **kept but never trusted**)
- `ask_about_view` (`question` 1–300)

`parse_command(raw: object) -> Command | None` returns `None` for anything invalid. `TOOL_SCHEMAS` is the JSON list given to the language model, built from the same models.

### Rules: `assistant/rules.py`

`parse(text) -> Command | None` and `yes_or_no(text) -> bool | None`. Lower-case, trim, drop end punctuation and a leading "zen", then match patterns in order. "Remind me to X when I see Y" and "Remind me to ask Y about X" both give `add_reminder(name=Y, text=…)`. Names drop a leading "my" or "the" only for lookup (see Running). Every demo phrase is a test case. "Yes" means only `yes`, `yes please`, `yes delete it`, `yes, delete it` or `confirm`. "No" means `no`, `no thanks`, `cancel` or `stop`. A person's name that is only an everyday word ("great", "fine", "okay" and similar) gives no command.

### Cloud: `assistant/cloud.py` (the only code that talks to the cloud)

```python
class CloudClient(Protocol):
    def transcribe(self, audio: Path, timeout: float) -> str: ...
    def pick_command(self, text: str, tools: list[dict], timeout: float) -> object: ...
    def answer_memory(self, question: str, records: list[dict], timeout: float) -> str: ...
```

- **`FakeCloud`** records every call and can be set to answer, be slow, fail or return a wrong command.
- **`NoCloud`** is used when there is no key. Every call raises `CloudUnavailable`.
- **The real provider** is Groq, chosen on 3 December 2026. The adapter uses its speech-to-text and chat endpoints in a worker thread and passes the timeout to each request.
- **`load_api_key(env_file)`** returns `ZEN_CLOUD_API_KEY` from the environment first. Otherwise it reads that key from the git-ignored `.env` with `dotenv_values` (from `python-dotenv`), which never changes the environment. Its value is never printed, logged or put in an error.

### Speech: `assistant/speech.py`

`SpeechToText(cloud, local, settings).transcribe(path) -> (text, path_used)`:
1. Cloud first, with a 5 s limit, if it is on and there is a key.
2. If not, `LocalSpeech` (an interface). In step 8, the brain checks all four faster-whisper file sizes and SHA-256 hashes against `Systran/faster-whisper-small` revision `536b066` before loading. Until then, `LocalSpeech` without a model raises `SpeechUnavailable`, and the reply says so.

The upload is checked by its type, by size (≤ 2 MB, counted while reading) and by its first bytes (WebM/Matroska, Ogg, RIFF/WAVE or MP4 `ftyp`).

- It is written to a new private temporary folder (`tempfile.mkdtemp`, mode 0700) as `audio.<checked extension>`.
- The brain checks the length (≤ 15 s) with PyAV before every transcription and refuses audio it cannot read.
- **`try/finally` deletes the file and folder** after success, an error, a timeout or a cancellation.

### The assistant: `assistant/service.py`

`Assistant(store, reminders, teaching, forget, cloud, speech, settings, clock)`:
- `handle_text(text) -> Reply`:
  1. If a forget is waiting, `yes_or_no` decides first.
  2. Otherwise understand: cloud `pick_command` and then `parse_command` (a 5 s limit), or the rules.
  3. Run the command.
  4. Write `command_log`.
- `handle_audio(path) -> Reply`: transcribe, then `handle_text`.
- `Reply(reply: str, speak: bool = True, command: str | None, path: "cloud"|"rules"|None, confirm: bool = False, evidence: list | None)`.

**Running** (blocking store calls go through `asyncio.to_thread`, as routes do today):

| Command | Calls |
|---|---|
| `name_this` | `ItemEnrolments.start(name, type, kind=…)`. Map `NameTaken`, `TeachingBusy`, `ModelNotReady` and `ValueError` to their messages |
| `add_reminder` | `store.get_entity_by_name`, then `LiveReminders.create` |
| `where_last_seen` | `store.last_seen(entity.id).answer` |
| `who_did_i_see` | `store.people_seen_since(store.start_of_today())`, or now minus `since_minutes`. Wording from system §5 |
| `list_reminders` | `store.list_reminders(status)` |
| `forget` | `store.forget_preview(id)` → waiting forget (30 s) → on "yes", check that the same entity still exists, then `LiveForget.forget(id, video=…)` |
| `did_i`, `ask_about_view` | A fixed "not yet" reply |

**Name lookup:** try the name as said, then without a leading "my " or "the ". If no match: "I don't know anything called '…' yet."

**Memory answers** (`where_last_seen`, `who_did_i_see`) with the cloud on: send the question and a small list of the matching records' **text**: only the asked-about person's or item's name and the local date and time. The local sentence is **not** sent, because it can name other things or people nearby. If it fails or is slow, use the local sentence. **No snapshots** (spec Choices). The `evidence` field carries snapshot URLs for the page only; they are never sent to the cloud.

### Requests: `api/assistant.py`

- **`POST /api/assistant/chat`** `{"text": str}`, with strict checks and at most 500 characters. Returns the `Reply`.
- **`POST /api/assistant/voice`** with multipart field `audio`. `FILE_TOO_LARGE` or `UNSUPPORTED_MEDIA` on a bad upload.
- **`PUT /api/settings/cloud`** `{"cloud_enabled": bool}` returns the new value.
- All of them need pairing (existing middleware). The `Assistant` is built in `create_app` next to `LiveForget` and passed into the router, as forget's router is.

### Live messages: `api/live.py`

- Send `Assistant` (each reply) and `Cloud` (`sending` before a cloud call, then `idle`, or `unavailable` when off, without a key, or on failure).
- `Cloud` states go to the headset and audience pages. `Assistant` replies go to audience pages only, because the headset already gets the HTTP reply. Both use the same queue pattern as enrolment status (`notify`, `live.py:193`).
- No new message types. `Assistant.source` accepts `cloud_language` as well as `cloud_vision`, so a memory answer written by the cloud language model is labelled too.

### Settings and database version 7: `memory/database.py`, `memory/store.py`, `config.py`

```sql
CREATE TABLE app_setting (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE command_log (id INTEGER PRIMARY KEY, at TEXT NOT NULL, command TEXT, path TEXT, ok INTEGER NOT NULL);
```

- `command_log` keeps at most 1,000 rows (the oldest are deleted) and **never the words**. Forget-everything also clears it.
- `cloud_enabled` is read from `app_setting`, or from `configs/app.yaml` (`cloud_enabled: true`) if it isn't set.
- `config.py` reads `true`/`false` for a bool from `ZEN_CLOUD_ENABLED`.
- Back up the memory data first: older code cannot open version 7.

### Files git must ignore

`.gitignore` and `tests/test_repo_hygiene.py` add `.webm`, `.ogg`, `.opus` and `.aac`.

## Existing tests that must change

- `tests/memory/test_database.py`, `tests/memory/test_video_store.py` and `tests/api/test_live_forget.py`: their version checks move from 6 to 7. No other checks are removed.
- `tests/test_repo_hygiene.py`: more audio types are added, and none are removed.
- `tests/api/test_config.py`: `ZEN_CLOUD_API_KEY` stays outside the settings (unchanged); add a bool check.

## Rules touched

- **Privacy:**
  - cloud on request: only command audio, command text, the command list and matching records' text are sent;
  - one switch turns the cloud off;
  - commands are data, and deleting needs a "yes";
  - nothing personal or secret in git: no audio, the key only from the environment;
  - store little: no transcripts;
  - second review: missing, so the team lead is asked.
- **Experiments:** none. No training, splits or scores.
- **Speed:** `speed-command`, measured only in the live check (step 8).

## Risks

- The rules may miss natural ways of saying things. They cover the demo phrases; the cloud covers the rest. 206 measures them later.
- Whether Safari's m4a/mp4 audio can be read is not checked until faster-whisper or the real provider is in.
- The waiting forget is one shared slot, which is fine for one headset.

## Files

New: `assistant/{__init__,commands,rules,cloud,speech,service}.py`, `api/assistant.py`, tests in `tests/assistant/` and `tests/api/test_assistant*.py`. Changed: `api/app.py`, `api/live.py`, `memory/database.py`, `memory/store.py`, `config.py`, `configs/app.yaml`, `pyproject.toml`, `uv.lock`, `Makefile`, `.gitignore`, `tests/test_repo_hygiene.py`, and the documents named in the spec.
