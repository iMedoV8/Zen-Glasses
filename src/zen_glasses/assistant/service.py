"""Run typed commands using the brain's local services."""

import asyncio
from base64 import b64encode
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from math import isfinite
from pathlib import Path
from time import monotonic
from typing import Literal

from zen_glasses.api.forget import PERSON_NOTICE
from zen_glasses.api.live_forget import LiveForget, VideoStopFailed
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.api.memory import _sighting_json
from zen_glasses.api.messages import Assistant as AssistantMessage
from zen_glasses.api.messages import Cloud
from zen_glasses.assistant import rules
from zen_glasses.assistant.ask import prepare_picture
from zen_glasses.assistant.cloud import CloudClient, CloudUnavailable, NoCloud
from zen_glasses.assistant.commands import (
    TOOL_SCHEMAS,
    AddReminder,
    AskAboutView,
    CancelTeaching,
    Command,
    DidI,
    Forget,
    ListReminders,
    NameThis,
    WhereLastSeen,
    WhoDidISee,
    parse_command,
)
from zen_glasses.assistant.speech import (
    AudioTooLarge,
    InvalidAudio,
    LocalSpeech,
    SpeechToText,
    SpeechUnavailable,
    audio_duration,
)
from zen_glasses.assistant.wake import WAKE_SECONDS, split_wake
from zen_glasses.enrolment.items import CANCELLED, WANTED, ItemEnrolments, MissingItem, TeachingBusy
from zen_glasses.memory.store import MAX_VIEWS, Entity, ItemFull, MemoryStore, NameTaken, _named
from zen_glasses.perception.pipeline import ModelNotReady
from zen_glasses.video.jobs import VideoJobs

NOT_UNDERSTOOD = (
    "Sorry, I can: learn something, remind you, find something, tell you who you saw, "
    "check if you did something, list reminders, forget, or answer a question about what you see."
)
_TYPE_INSTEAD = "I can't understand speech right now. You can type instead."
_CLOUD_UNAVAILABLE = "I can't reach the cloud right now."
_ASK_TOO_SOON = "One moment, I'm still looking."
ASK_TIMEOUT = 8.0
ASK_INTERVAL = 3.0
CommandPath = Literal["rules", "cloud", "local"]
CloudState = Literal["sending", "idle", "unavailable"]


@dataclass(frozen=True)
class Reply:
    reply: str
    speak: bool = True
    command: str | None = None
    path: CommandPath | None = None
    confirm: bool = False
    evidence: list[dict] | None = None
    source: Literal["cloud_language", "cloud_vision"] | None = None
    trained_by: Literal["pretrained"] | None = None
    heard: str | None = None


@dataclass(frozen=True)
class _WaitingForget:
    entity_id: int
    name: str
    deadline: float


@dataclass(frozen=True)
class _WaitingAddViews:
    entity_id: int
    name: str
    deadline: float


class Assistant:
    def __init__(
        self,
        store: MemoryStore,
        reminders: LiveReminders,
        teaching: ItemEnrolments | None,
        forget: LiveForget,
        video_jobs: Callable[[], VideoJobs | None],
        clock: Callable[[], float] = monotonic,
        *,
        cloud: CloudClient | None = None,
        speech_cloud: CloudClient | None = None,
        vision_cloud: CloudClient | None = None,
        cloud_enabled: bool = True,
        cloud_timeout: float = 5.0,
        push: Callable[[dict], None] = lambda _: None,
        local_speech: LocalSpeech | None = None,
    ):
        self.store = store
        self.reminders = reminders
        self.teaching = teaching
        self.forget = forget
        self.video_jobs = video_jobs
        self.clock = clock
        self.cloud = cloud if cloud is not None else NoCloud()
        self.vision_cloud = vision_cloud if vision_cloud is not None else self.cloud
        self.cloud_enabled = cloud_enabled
        self.cloud_timeout = cloud_timeout
        self.push = push
        self.latest_jpeg: bytes | None = None
        self._last_ask = float("-inf")
        self._ask_in_flight = False
        self._cloud_state: CloudState | None = None
        self._waiting: _WaitingForget | _WaitingAddViews | None = None
        self._turn = asyncio.Lock()
        speech_cloud = speech_cloud if speech_cloud is not None else self.cloud
        self.speech = SpeechToText(
            speech_cloud,
            local_speech,
            lambda: self._cloud_is_usable(speech_cloud),
            cloud_timeout,
            call_cloud=self._call_cloud,
        )

    async def set_cloud_enabled(self, enabled: bool) -> None:
        await asyncio.to_thread(self.store.set_setting, "cloud_enabled", "true" if enabled else "false")

    def _push_cloud_state(self, state: CloudState, jpeg: bytes | None = None) -> None:
        if state != self._cloud_state or jpeg is not None:
            self._cloud_state = state
            preview = b64encode(jpeg).decode("ascii") if jpeg is not None else None
            self.push(Cloud(state=state, jpeg_b64=preview).model_dump(exclude_none=True))

    async def _cloud_is_enabled(self) -> bool:
        saved = await asyncio.to_thread(self.store.get_setting, "cloud_enabled")
        return self.cloud_enabled if saved is None else saved == "true"

    async def _cloud_is_usable(self, client: CloudClient) -> bool:
        if client.has_key and await self._cloud_is_enabled():
            return True
        self._push_cloud_state("unavailable")
        return False

    async def _call_cloud(
        self,
        call: Callable[..., object],
        *args: object,
        timeout: float | None = None,
        jpeg: bytes | None = None,
    ) -> object:
        timeout = self.cloud_timeout if timeout is None else timeout
        self._push_cloud_state("sending", jpeg)
        try:
            result = await asyncio.wait_for(asyncio.to_thread(call, *args, timeout), timeout=timeout)
        except asyncio.CancelledError:
            self._push_cloud_state("unavailable")
            raise
        except Exception:
            self._push_cloud_state("unavailable")
            return None
        self._push_cloud_state("idle")
        return result

    async def _understand(self, text: str) -> tuple[Command | None, CommandPath]:
        if await self._cloud_is_usable(self.cloud):
            raw = await self._call_cloud(self.cloud.pick_command, text, TOOL_SCHEMAS)
            if (command := parse_command(raw)) is not None and not isinstance(command, AskAboutView):
                return command, "cloud"
        return rules.parse(text), "rules"

    async def _answer_memory(self, question: str, records: list[dict], local: Reply) -> Reply:
        if records and await self._cloud_is_usable(self.cloud):
            answer = await self._call_cloud(self.cloud.answer_memory, question, records)
            if isinstance(answer, str) and 1 <= len(answer := answer.strip()) <= 500:
                return replace(local, reply=answer, source="cloud_language", trained_by="pretrained")
        return local

    async def _ask_about_view(self, question: str) -> Reply:
        if not await self._cloud_is_enabled():
            self._push_cloud_state("unavailable")
            return Reply(_CLOUD_UNAVAILABLE)
        # Take one copy after checking the switch. A headset can leave during that check.
        if (latest := self.latest_jpeg) is None:
            return Reply("I can't see anything yet.")
        if not self.vision_cloud.has_key:
            self._push_cloud_state("unavailable")
            return Reply(_CLOUD_UNAVAILABLE)
        try:
            jpeg = await asyncio.to_thread(prepare_picture, latest)
        except (OSError, ValueError, SyntaxError):
            return Reply("I can't see anything yet.")
        if not await self._cloud_is_enabled():
            self._push_cloud_state("unavailable")
            return Reply(_CLOUD_UNAVAILABLE)
        self._last_ask = self.clock()
        answer = await self._call_cloud(
            self._describe_picture, question, jpeg, timeout=ASK_TIMEOUT, jpeg=jpeg
        )
        if isinstance(answer, str):
            return Reply(answer, source="cloud_vision", trained_by="pretrained")
        return Reply(_CLOUD_UNAVAILABLE)

    def _describe_picture(self, question: str, jpeg: bytes, timeout: float) -> str:
        answer = self.vision_cloud.describe_picture(question, jpeg, timeout)
        if not isinstance(answer, str) or not (answer := answer.strip()):
            raise CloudUnavailable("cloud response has no picture answer")
        return answer

    def _attempt_ids(self) -> tuple[str | None, str | None]:
        if self.teaching is None:
            return None, None
        return self.teaching.cancellable_item_id(), self.teaching.cancellable_item_id(collecting_only=True)

    async def handle_text(self, text: str) -> Reply:
        return await self._dispatch(text, self._attempt_ids())

    async def handle_audio(self, audio: Path) -> Reply:
        attempts = self._attempt_ids()
        try:
            text, _ = await self.speech.transcribe(audio)
        except SpeechUnavailable:
            return Reply("I can't understand speech right now. You can type instead.")
        if not text:
            return Reply("Sorry, I didn't catch that.")
        return replace(await self._dispatch(text, attempts), heard=text)

    async def handle_voice_command(self, text: str, proposal: object) -> Reply:
        attempts = self._attempt_ids()
        return await self._dispatch(text, attempts, local_voice=True, proposal=proposal)

    async def _dispatch(
        self,
        text: str,
        attempts: tuple[str | None, str | None],
        *,
        local_voice: bool = False,
        proposal: object = None,
    ) -> Reply:
        arrived_at = self.clock()
        explicit = rules.cancels_teaching(text)
        waiting = self._waiting is not None and self.clock() < self._waiting.deadline
        bare = attempts[1] is not None and not waiting and rules.cancels_teaching(text, bare=True)
        # A spoken yes/no takes precedence over a model proposal for a pending delete.
        command = (
            parse_command(proposal, local_voice=True)
            if local_voice and not (explicit or bare or (waiting and rules.yes_or_no(text) is not None))
            else None
        )
        proposed_cancel = isinstance(command, CancelTeaching)
        if explicit or bare or proposed_cancel:
            identifier = attempts[1] if bare else attempts[0]
            path = "local" if proposed_cancel else "rules"
            self._waiting = None
            allowed = (
                self.teaching is not None
                and identifier is not None
                and (not bare or self.teaching.cancellable_item_id(collecting_only=True) == identifier)
            )
            ok = allowed and self.teaching.cancel(identifier)
            await asyncio.to_thread(self.store.log_command, "cancel_teaching", path, ok)
            reply = Reply(CANCELLED if ok else "Nothing is being taught.")
            return self._publish_reply(reply, "cancel_teaching", path)

        parsed = rules.parse(text)
        ask = parsed if isinstance(parsed, AskAboutView) else None
        if ask is not None:
            if self._ask_in_flight or arrived_at - self._last_ask < ASK_INTERVAL:
                self._waiting = None
                return self._publish_reply(Reply(_ASK_TOO_SOON), ask.tool, "rules")
            self._ask_in_flight = True
        try:
            async with self._turn:
                return await self._handle_text(text, ask=ask, local_voice=local_voice, proposed=command)
        finally:
            if ask is not None:
                self._ask_in_flight = False

    async def handle_wake_audio(self, audio: Path) -> Reply | None:
        local = self.speech.local
        duration = local.duration if local is not None else audio_duration
        try:
            seconds = await asyncio.to_thread(duration, audio)
        except ValueError:
            raise InvalidAudio("The audio could not be read.") from None
        if not isfinite(seconds) or seconds <= 0:
            raise InvalidAudio("The audio could not be read.")
        if seconds > WAKE_SECONDS:
            raise AudioTooLarge(f"Wake clips can be at most {WAKE_SECONDS} seconds.")

        if local is None:
            raise SpeechUnavailable
        try:
            transcribe = getattr(local, "transcribe_wake", local.transcribe)
            text = (await asyncio.to_thread(transcribe, audio)).strip()
        except Exception:
            raise SpeechUnavailable from None

        command = split_wake(text)
        if command is None:
            return None
        if not command:
            return Reply("", speak=False, heard=text)
        return replace(await self.handle_text(command), heard=command)

    async def _handle_text(
        self,
        text: str,
        *,
        ask: AskAboutView | None = None,
        local_voice: bool = False,
        proposed: Command | None = None,
    ) -> Reply:
        waiting = self._waiting
        self._waiting = None
        name, path, ok = None, None, False
        try:
            answer = rules.yes_or_no(text) if waiting and self.clock() < waiting.deadline else None
            if isinstance(waiting, _WaitingAddViews) and answer is not None:
                name, path = "name_this", "rules"
                reply, ok = await self._confirm_add_views(waiting, answer)
            elif isinstance(waiting, _WaitingForget) and answer is not None:
                name, path = "forget", "rules"
                reply, ok = await self._confirm_forget(waiting, answer)
            elif ask is not None:
                name, path = ask.tool, "rules"
                reply = await self._ask_about_view(ask.question)
            else:
                if local_voice:
                    if isinstance(proposed, AskAboutView):
                        proposed = None
                    command, path = (
                        (proposed, "local") if proposed is not None else (rules.parse(text), "rules")
                    )
                else:
                    command, path = await self._understand(text)
                # A model suggestion alone cannot authorize sending the camera picture.
                if command is None or isinstance(command, AskAboutView):
                    reply = Reply(NOT_UNDERSTOOD)
                else:
                    name = command.tool
                    reply, ok = await self._run(command, text, local_voice=local_voice)
        finally:
            if name != "ask_about_view":
                await asyncio.to_thread(self.store.log_command, name, path, ok)
        return self._publish_reply(reply, name, path)

    def _publish_reply(self, reply: Reply, name: str | None, path: CommandPath | None) -> Reply:
        message = AssistantMessage(
            reply=reply.reply,
            speak=reply.speak,
            evidence=reply.evidence,
            source=reply.source,
            trained_by=reply.trained_by,
        )
        self.push(message.model_dump(exclude_none=True))
        return replace(reply, command=name, path=path)

    def _lookup(self, name: str) -> Entity | None:
        entity = self.store.get_entity_by_name(name)
        first, _, rest = name.partition(" ")
        if entity is None and rest and first.casefold() in {"my", "the", "your"}:
            return self.store.get_entity_by_name(rest)
        return entity

    async def _run(self, command: Command, question: str, *, local_voice: bool = False) -> tuple[Reply, bool]:
        if isinstance(command, NameThis):
            return await self._teach(command.name, command.type, kind=command.kind)
        if isinstance(command, WhoDidISee):
            local, records = await asyncio.to_thread(self._people_seen, command)
            return (local if local_voice else await self._answer_memory(question, records, local)), True
        if isinstance(command, ListReminders):
            return await asyncio.to_thread(self._list_reminders, command), True
        if isinstance(command, DidI):
            return Reply("I can't answer that yet."), False
        if isinstance(command, Forget) and command.name.casefold() in {"everything", "all"}:
            return Reply("Use the memory page for that."), False

        entity = await asyncio.to_thread(self._lookup, command.name)
        unknown = Reply(f"I don't know anything called '{command.name}' yet.")
        if entity is None:
            return unknown, False

        if isinstance(command, AddReminder):
            try:
                reminder = await self.reminders.create(entity.id, command.text, command.repeat)
            except ValueError:
                return Reply("Check the reminder fields."), False
            if reminder is None:
                return unknown, False
            return Reply(f"I'll remind you when I see {_named(entity)}."), True

        if isinstance(command, WhereLastSeen):
            found = await asyncio.to_thread(self.store.last_seen, entity.id)
            if found is None:
                return unknown, False
            if found.sighting is None:
                label = _named(found.entity)
                article, _, rest = label.partition(" ")
                if found.entity.type == "item" and rest and article.casefold() in {"my", "the"}:
                    label = "your " + rest
                return Reply(f"I haven't seen {label} yet."), True
            url = _sighting_json(found.sighting)["snapshot_url"]
            local = Reply(found.answer, evidence=[{"snapshot_url": url}] if url else None)
            seen_at = found.sighting.seen_at.astimezone(self.store._local_tz)
            records = [
                {
                    "name": found.entity.name,
                    "last_seen_local": f"{seen_at:%H:%M}",
                    "last_seen_date_local": seen_at.date().isoformat(),
                }
            ]
            return (local if local_voice else await self._answer_memory(question, records, local)), True

        preview = await asyncio.to_thread(self.store.forget_preview, entity.id)
        if preview is None or preview.name is None:
            return unknown, False
        self._waiting = _WaitingForget(entity.id, preview.name, self.clock() + 30)
        question = f"Delete everything about {preview.name}? This can't be undone."
        if preview.type == "person":
            question += " " + PERSON_NOTICE
        return Reply(question, confirm=True), True

    async def _teach(
        self, name: str, type: str, *, kind: str | None = None, add_to_existing: bool = False
    ) -> tuple[Reply, bool]:
        not_ready = Reply(f"{type.capitalize()} teaching is not ready.")
        if self.teaching is None:
            return not_ready, False
        try:
            if type == "item" and not add_to_existing:
                entity = await asyncio.to_thread(self.store.get_entity_by_name, name)
                if entity is not None and entity.type == "item" and entity.kind:
                    views = await asyncio.to_thread(self.store.view_count, entity.id)
                    self.teaching.check_start_allowed(type)
                    if views + WANTED > MAX_VIEWS:
                        raise ItemFull.for_item(entity.name)
                    self._waiting = _WaitingAddViews(entity.id, entity.name, self.clock() + 30)
                    return Reply(
                        f"You already taught {entity.name}. Add views from here? Say yes or no.", confirm=True
                    ), True
            if add_to_existing:
                status = await self.teaching.start(name, type, add_to_existing=True)
            else:
                status = await self.teaching.start(name, type, kind=kind)
        except NameTaken:
            return Reply("That name is already in use."), False
        except ModelNotReady:
            return not_ready, False
        except (TeachingBusy, MissingItem, ValueError) as exc:
            return Reply(str(exc)), False
        return Reply(status.message), True

    async def _confirm_add_views(self, waiting: _WaitingAddViews, answer: bool) -> tuple[Reply, bool]:
        if not answer:
            return Reply(
                f"OK, I kept {waiting.name} as it was. Use another name to teach something new."
            ), True
        entity = await asyncio.to_thread(self.store.get_entity_by_name, waiting.name)
        if (
            entity is None
            or entity.id != waiting.entity_id
            or entity.name != waiting.name
            or entity.type != "item"
        ):
            return Reply(f"{waiting.name} is already gone."), False
        return await self._teach(entity.name, "item", add_to_existing=True)

    def _people_seen(self, command: WhoDidISee) -> tuple[Reply, list[dict]]:
        minutes = command.since_minutes
        since = (
            self.store.start_of_today()
            if minutes is None
            else self.store.clock() - timedelta(minutes=minutes)
        )
        zone = self.store._local_tz
        records = [
            {
                "name": row.name,
                "first_seen_local": f"{row.first_seen.astimezone(zone):%H:%M}",
                "last_seen_local": f"{row.last_seen.astimezone(zone):%H:%M}",
            }
            for row in self.store.people_seen_since(since)
        ]
        if not records:
            period = "today" if minutes is None else f"in the last {minutes} minutes"
            return Reply(f"I haven't seen anyone you taught me {period}."), []
        people = [f"{record['name']} at {record['last_seen_local']}" for record in records]
        when = "Today" if minutes is None else f"In the last {minutes} minutes,"
        names = people[0] if len(people) == 1 else ", ".join(people[:-1]) + " and " + people[-1]
        return Reply(f"{when} you saw {names}."), records

    def _list_reminders(self, command: ListReminders) -> Reply:
        reminders = self.store.list_reminders(command.status)
        if not reminders:
            return Reply("You have no reminders.")
        examples = []
        for reminder in reminders[:5]:
            entity = self.store.get_entity(reminder.entity_id)
            if entity is not None:
                examples.append(f"{reminder.text} (when you see {_named(entity)})")
        count = f"{len(reminders)} reminder" + ("s" if len(reminders) != 1 else "")
        listed = ": " + "; ".join(examples) if examples else ""
        return Reply(f"You have {count}{listed}.")

    async def _confirm_forget(self, waiting: _WaitingForget, answer: bool) -> tuple[Reply, bool]:
        if not answer:
            return Reply("OK, nothing was deleted."), True
        already_gone = Reply(f"{waiting.name} is already gone.")
        entity = await asyncio.to_thread(self.store.get_entity_by_name, waiting.name)
        if entity is None or entity.id != waiting.entity_id or entity.name != waiting.name:
            return already_gone, False
        try:
            report = await self.forget.forget(entity.id, video=self.video_jobs())
        except VideoStopFailed:
            return Reply(
                "Video could not be stopped, so nothing was forgotten. Restart the brain, then try again."
            ), False
        if report is None:
            return already_gone, False
        message = f"Forgot {waiting.name}."
        if report.type == "person":
            message += " " + PERSON_NOTICE
        if report.file_cleanup_failed or report.files["left"]:
            message += " Some files could not be deleted."
        return Reply(message), True
