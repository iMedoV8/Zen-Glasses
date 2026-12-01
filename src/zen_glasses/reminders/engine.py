"""Decide which item reminders are due using picture arrival times."""

from collections.abc import Iterable
from dataclasses import replace

from zen_glasses.reminders.records import ReminderRecord

MATCH_SECONDS = 1.0
RETURN_SECONDS = 300.0


class ReminderEngine:
    def __init__(self, started_at: float):
        self._started_at = started_at
        self._last_confirmed: dict[int, float] = {}
        self._ready_again: set[int] = set()
        self._pending: dict[int, ReminderRecord] = {}
        self._sending: set[tuple[int, int]] = set()

    def load(self, reminders: Iterable[ReminderRecord]) -> None:
        for reminder in reminders:
            self.changed(reminder)

    def changed(self, reminder: ReminderRecord) -> None:
        if reminder.status == "pending":
            previous = self._pending.get(reminder.id)
            if previous is None or not reminder.repeat or reminder.delivered_at is None:
                self._ready_again.discard(reminder.id)
            self._pending[reminder.id] = reminder
        else:
            self.removed(reminder.id)

    def removed(self, reminder_id: int) -> None:
        self._pending.pop(reminder_id, None)
        self._ready_again.discard(reminder_id)

    def forget(self, entity_id: int | None, reminder_ids: Iterable[int]) -> set[int]:
        ids = set(reminder_ids)
        if entity_id is None:
            ids.update(self._pending)
            ids.update(id_ for id_, _ in self._sending)
            self._last_confirmed.clear()
            self._pending.clear()
            self._ready_again.clear()
            self._sending.clear()
        else:
            self._last_confirmed.pop(entity_id, None)
            ids.update(row.id for row in self._pending.values() if row.entity_id == entity_id)
            for id_ in ids:
                self.removed(id_)
            self._sending = {key for key in self._sending if key[0] not in ids}
        return ids

    def picture(self, now: float, confirmed: Iterable[tuple[int, float]]) -> list[ReminderRecord]:
        starts: dict[int, float] = {}
        for entity_id, start in confirmed:
            starts[entity_id] = min(start, starts.get(entity_id, start))
        returned = {
            entity_id
            for entity_id in starts
            if now - self._last_confirmed.get(entity_id, self._started_at) >= RETURN_SECONDS
        }
        self._last_confirmed.update(dict.fromkeys(starts, now))
        self._ready_again.update(
            reminder.id
            for reminder in self._pending.values()
            if reminder.entity_id in returned and reminder.repeat and reminder.delivered_at is not None
        )
        steady = {entity_id for entity_id, start in starts.items() if now - start >= MATCH_SECONDS}
        return sorted(
            (
                reminder
                for reminder in self._pending.values()
                if reminder.entity_id in steady
                and (reminder.delivered_at is None or reminder.id in self._ready_again)
                and (reminder.id, reminder.revision) not in self._sending
            ),
            key=lambda reminder: reminder.id,
        )

    def is_current(self, reminder: ReminderRecord) -> bool:
        return self._pending.get(reminder.id) == reminder

    def is_sending(self, reminder: ReminderRecord) -> bool:
        return (reminder.id, reminder.revision) in self._sending

    def begin(self, reminder: ReminderRecord) -> bool:
        """Claim this version just before the connection's sender starts it."""
        key = reminder.id, reminder.revision
        if not self.is_current(reminder) or key in self._sending:
            return False
        self._sending.add(key)
        return True

    def finish(self, reminder: ReminderRecord, delivered_at: str | None) -> None:
        self._sending.discard((reminder.id, reminder.revision))
        if delivered_at is not None and self.is_current(reminder):
            if reminder.repeat:
                self._pending[reminder.id] = replace(reminder, delivered_at=delivered_at)
                self._ready_again.discard(reminder.id)
            else:
                self.removed(reminder.id)
