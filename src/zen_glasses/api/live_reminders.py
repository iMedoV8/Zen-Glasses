"""Keep live reminder decisions and local writes in step."""

import asyncio
import logging
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

from zen_glasses.api.live_memory import LiveMemory
from zen_glasses.memory.store import utc_text
from zen_glasses.reminders.engine import ReminderEngine
from zen_glasses.reminders.records import Delivery, ReminderRecord, RequestStatus

logger = logging.getLogger(__name__)
ChangeResult = ReminderRecord | bool | None
Result = TypeVar("Result")


class LiveReminders:
    def __init__(self, memory: LiveMemory, started_at: float):
        self.memory = memory
        self.engine = ReminderEngine(started_at)
        self.notify_change: Callable[[int], None] | None = None
        self._unsaved: dict[int, Delivery] = {}
        self._saves: dict[Delivery, asyncio.Future] = {}
        self._changes: set[asyncio.Task] = set()
        self._change_lock = asyncio.Lock()
        self._closing = False

    async def load(self) -> None:
        reminders = await asyncio.to_thread(self.memory.store.list_reminders, "pending")
        self.engine.load(reminders)

    @property
    def is_open(self) -> bool:
        return not self._closing and self.memory.store.is_open

    def forget(self, entity_id: int | None, reminder_ids: tuple[int, ...]) -> None:
        removed = self.engine.forget(entity_id, reminder_ids)
        if entity_id is None:
            removed.update(self._unsaved)
        for reminder_id in removed:
            self._unsaved.pop(reminder_id, None)
            if self.notify_change is not None:
                self.notify_change(reminder_id)

    def finish(self, reminder: ReminderRecord, sent: bool) -> None:
        # Edits preserve an in-flight send for its original revision. Forget drops the claim.
        if not sent or not self.engine.is_sending(reminder):
            self.engine.finish(reminder, None)
            return
        delivered_at = utc_text(self.memory.store.clock())
        self.engine.finish(reminder, delivered_at)
        # The engine prevents repeats on its own, so a failed save never blocks a later, allowed one.
        delivery = Delivery(reminder.id, reminder.revision, delivered_at)
        self._unsaved[reminder.id] = delivery
        self._queue_save(delivery)

    def _queue_save(self, delivery: Delivery) -> None:
        def write():
            return self.memory.store.save_delivery(
                delivery.reminder_id, delivery.revision, delivery.delivered_at
            )

        try:
            save = asyncio.wrap_future(self.memory.submit(write))
        except Exception as exc:
            logger.error("Reminder delivery save failed: %s", type(exc).__name__)
            return
        self._saves[delivery] = save
        save.add_done_callback(lambda done: self._saved(delivery, done))

    def _saved(self, delivery: Delivery, save: asyncio.Future) -> None:
        del self._saves[delivery]
        if save.cancelled():
            return
        error = save.exception()
        if error is not None:
            logger.error("Reminder delivery save failed: %s", type(error).__name__)
        elif self._unsaved.get(delivery.reminder_id) == delivery:
            # A successful write and a stale revision both finish the attempt.
            del self._unsaved[delivery.reminder_id]

    def retry_deliveries(self) -> None:
        for delivery in self._unsaved.values():
            if delivery not in self._saves:
                self._queue_save(delivery)

    async def drain_saves(self) -> None:
        if self._saves:
            await asyncio.gather(*self._saves.values(), return_exceptions=True)

    async def create(self, entity_id: int, text: str, repeat: bool) -> ReminderRecord | None:
        return await self._change(lambda _: self.memory.store.create_reminder(entity_id, text, repeat))

    async def patch(
        self,
        reminder_id: int,
        *,
        text: str | None = None,
        repeat: bool | None = None,
        status: RequestStatus | None = None,
    ) -> ReminderRecord | None:
        return await self._change(
            lambda delivery: self.memory.store.patch_reminder(
                reminder_id, text=text, repeat=repeat, status=status, delivery=delivery
            ),
            reminder_id,
        )

    async def delete(self, reminder_id: int) -> bool:
        return await self._change(lambda _: self.memory.store.delete_reminder(reminder_id), reminder_id)

    async def _change(
        self, write: Callable[[Delivery | None], ChangeResult], reminder_id: int | None = None
    ) -> ChangeResult:
        async def commit():
            async with self._change_lock:
                # The same worker puts this behind any delivery already submitted. Keep the known
                # delivery as a fallback if that write failed.
                delivery = self._unsaved.get(reminder_id)
                result = await asyncio.wrap_future(self.memory.submit(lambda: write(delivery)))
                if isinstance(result, ReminderRecord):
                    self.engine.changed(result)
                elif result and reminder_id is not None:
                    self.engine.removed(reminder_id)
                if result and reminder_id is not None:
                    self._unsaved.pop(reminder_id, None)
                    if self.notify_change is not None:
                        self.notify_change(reminder_id)
                return result

        return await self.run_change(commit)

    async def run_change(self, change: Callable[[], Coroutine[Any, Any, Result]]) -> Result:
        if not self.is_open:
            raise RuntimeError("Memory is closing.")
        task = asyncio.create_task(change())
        self._changes.add(task)
        task.add_done_callback(self._change_done)
        return await asyncio.shield(task)

    def _change_done(self, task: asyncio.Task) -> None:
        self._changes.discard(task)
        if not task.cancelled():
            task.exception()  # The client may have disconnected before it could receive the result.

    async def close(self) -> None:
        self._closing = True
        await asyncio.gather(*self._changes, return_exceptions=True)
        await self.drain_saves()
        self.retry_deliveries()
        await self.drain_saves()
