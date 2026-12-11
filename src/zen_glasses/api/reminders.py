"""Paired REST requests for item and person reminders."""

from dataclasses import asdict
from typing import Annotated, Self

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from zen_glasses.api.live_reminders import LiveReminders
from zen_glasses.memory.snapshots import MAX_ENTITY_ID
from zen_glasses.memory.store import clean_reminder_text
from zen_glasses.reminders.records import ReminderRecord, ReminderStatus, RequestStatus

REMINDER_PATH = "/api/reminders"
router = APIRouter(prefix=REMINDER_PATH)


def _clean_text(value):
    return clean_reminder_text(value) if isinstance(value, str) else value


Text = Annotated[str, BeforeValidator(_clean_text)]


class ReminderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class CreateReminder(ReminderRequest):
    entity_id: int = Field(ge=1, le=MAX_ENTITY_ID)
    text: Text
    repeat: bool = False


class PatchReminder(ReminderRequest):
    # Unset fields have defaults. An explicitly supplied null fails their non-null types.
    text: Text = Field(default=None)
    repeat: bool = Field(default=None)
    status: RequestStatus = Field(default=None)

    @model_validator(mode="after")
    def require_change(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Send at least one reminder field.")
        return self


def _service(request: Request) -> LiveReminders:
    reminders = request.app.state.reminders
    if reminders is None or not reminders.memory.store.is_open:
        raise HTTPException(503, "The memory database is not ready.")
    return reminders


def _reminder_id(reminder_id: Annotated[str, Path(pattern=r"^[1-9][0-9]{0,18}$")]) -> int:
    value = int(reminder_id)
    if value > MAX_ENTITY_ID:
        raise HTTPException(422, "Choose a valid reminder ID.")
    return value


Service = Annotated[LiveReminders, Depends(_service)]
ReminderID = Annotated[int, Depends(_reminder_id)]


def _public(reminder: ReminderRecord) -> dict:
    fields = asdict(reminder)
    del fields["revision"]
    return fields


@router.get("")
def list_reminders(reminders: Service, status: ReminderStatus | None = None):
    return {"reminders": [_public(row) for row in reminders.memory.store.list_reminders(status)]}


@router.post("", status_code=201)
async def create_reminder(request: CreateReminder, reminders: Service):
    try:
        row = await reminders.create(request.entity_id, request.text, request.repeat)
    except ValueError as exc:
        raise HTTPException(422, "Check the reminder fields.") from exc
    if row is None:
        raise HTTPException(404, "No item or person has that ID.")
    return _public(row)


@router.patch("/{reminder_id}")
async def patch_reminder(reminder_id: ReminderID, request: PatchReminder, reminders: Service):
    row = await reminders.patch(reminder_id, **request.model_dump(exclude_unset=True))
    if row is None:
        raise HTTPException(404, "No reminder has that ID.")
    return _public(row)


@router.delete("/{reminder_id}", status_code=204)
async def delete_reminder(reminder_id: ReminderID, reminders: Service):
    if not await reminders.delete(reminder_id):
        raise HTTPException(404, "No reminder has that ID.")
    return Response(status_code=204)
