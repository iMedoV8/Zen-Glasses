"""Reminder records shared by memory and the engine."""

from dataclasses import dataclass
from typing import Literal

RequestStatus = Literal["pending", "dismissed", "cancelled"]
ReminderStatus = Literal["pending", "dismissed", "cancelled", "delivered"]


@dataclass(frozen=True)
class ReminderRecord:
    id: int
    entity_id: int
    text: str
    status: ReminderStatus
    repeat: bool
    created_at: str
    delivered_at: str | None
    revision: int


@dataclass(frozen=True)
class Delivery:
    reminder_id: int
    revision: int
    delivered_at: str
