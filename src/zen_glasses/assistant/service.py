"""Run typed commands using the brain's local services."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import timedelta
from time import monotonic
from typing import Literal

from zen_glasses.api.forget import PERSON_NOTICE
from zen_glasses.api.live_forget import LiveForget, VideoStopFailed
from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.api.memory import _sighting_json
from zen_glasses.assistant import rules
from zen_glasses.assistant.commands import (
    AddReminder,
    AskAboutView,
    Command,
    DidI,
    Forget,
    ListReminders,
    NameThis,
    WhereLastSeen,
    WhoDidISee,
)
from zen_glasses.enrolment.items import ItemEnrolments, MissingItem, TeachingBusy
from zen_glasses.memory.store import Entity, MemoryStore, NameTaken, _named
from zen_glasses.perception.pipeline import ModelNotReady
from zen_glasses.video.jobs import VideoJobs

NOT_UNDERSTOOD = (
    "Sorry, I can: learn something, remind you, find something, tell you who you saw, "
    "check if you did something, list reminders, forget, or answer a question about what you see."
)
CommandPath = Literal["rules", "cloud"]


@dataclass(frozen=True)
class Reply:
    reply: str
    speak: bool = True
    command: str | None = None
    path: CommandPath | None = None
    confirm: bool = False
    evidence: list[dict] | None = None


@dataclass(frozen=True)
class _WaitingForget:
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
    ):
        self.store = store
        self.reminders = reminders
        self.teaching = teaching
        self.forget = forget
        self.video_jobs = video_jobs
        self.clock = clock
        self._waiting: _WaitingForget | None = None
        self._turn = asyncio.Lock()

    def _understand(self, text: str) -> tuple[Command | None, CommandPath]:
        return rules.parse(text), "rules"

    async def handle_text(self, text: str) -> Reply:
        async with self._turn:
            waiting = self._waiting
            self._waiting = None
            name, path, ok = None, None, False
            try:
                answer = rules.yes_or_no(text) if waiting and self.clock() < waiting.deadline else None
                if waiting is not None and answer is not None:
                    name, path = "forget", "rules"
                    reply, ok = await self._confirm_forget(waiting, answer)
                else:
                    command, path = self._understand(text)
                    if command is None:
                        reply = Reply(NOT_UNDERSTOOD)
                    else:
                        name = command.tool
                        reply, ok = await self._run(command)
                return replace(reply, command=name, path=path)
            finally:
                await asyncio.to_thread(self.store.log_command, name, path, ok)

    def _lookup(self, name: str) -> Entity | None:
        entity = self.store.get_entity_by_name(name)
        first, _, rest = name.partition(" ")
        if entity is None and rest and first.casefold() in {"my", "the", "your"}:
            return self.store.get_entity_by_name(rest)
        return entity

    async def _run(self, command: Command) -> tuple[Reply, bool]:
        if isinstance(command, NameThis):
            return await self._teach(command)
        if isinstance(command, WhoDidISee):
            return await asyncio.to_thread(self._people_seen, command), True
        if isinstance(command, ListReminders):
            return await asyncio.to_thread(self._list_reminders, command), True
        if isinstance(command, DidI):
            return Reply("I can't answer that yet."), False
        if isinstance(command, AskAboutView):
            return Reply("I can't do that yet."), False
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
            return Reply(found.answer, evidence=[{"snapshot_url": url}] if url else None), True

        preview = await asyncio.to_thread(self.store.forget_preview, entity.id)
        if preview is None or preview.name is None:
            return unknown, False
        self._waiting = _WaitingForget(entity.id, preview.name, self.clock() + 30)
        question = f"Delete everything about {preview.name}? This can't be undone."
        if preview.type == "person":
            question += " " + PERSON_NOTICE
        return Reply(question, confirm=True), True

    async def _teach(self, command: NameThis) -> tuple[Reply, bool]:
        not_ready = Reply(f"{command.type.capitalize()} teaching is not ready.")
        if self.teaching is None:
            return not_ready, False
        try:
            status = await self.teaching.start(command.name, command.type, kind=command.kind)
        except NameTaken:
            return Reply("That name is already in use."), False
        except ModelNotReady:
            return not_ready, False
        except (TeachingBusy, MissingItem, ValueError) as exc:
            return Reply(str(exc)), False
        return Reply(status.message), True

    def _people_seen(self, command: WhoDidISee) -> Reply:
        minutes = command.since_minutes
        since = (
            self.store.start_of_today()
            if minutes is None
            else self.store.clock() - timedelta(minutes=minutes)
        )
        people = [
            f"{row.name} at {row.last_seen.astimezone(self.store._local_tz):%H:%M}"
            for row in self.store.people_seen_since(since)
        ]
        if not people:
            period = "today" if minutes is None else f"in the last {minutes} minutes"
            return Reply(f"I haven't seen anyone you taught me {period}.")
        when = "Today" if minutes is None else f"In the last {minutes} minutes,"
        names = people[0] if len(people) == 1 else ", ".join(people[:-1]) + " and " + people[-1]
        return Reply(f"{when} you saw {names}.")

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
