"""Validate the fixed command list and share its fields as tool schemas."""

from typing import Annotated, Literal, Self, get_args

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, TypeAdapter, model_validator

from zen_glasses.memory.store import clean_name


def _clean_name(value: object) -> object:
    return clean_name(value) if isinstance(value, str) else value


Name = Annotated[str, Field(min_length=1, max_length=60), BeforeValidator(_clean_name)]
SinceMinutes = Annotated[int, Field(ge=1, le=1440)]


class _CommandModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NameThis(_CommandModel):
    """Learn the name of a person or item in view."""

    tool: Literal["name_this"]
    name: Name = Field(description="The name exactly as the wearer said it, without a leading 'my' or 'the'.")
    type: Literal["person", "item"] = Field(description="person for a person, item for a thing.")
    kind: Name | None = Field(
        default=None,
        description="Items only: what sort of thing it is, such as 'bottle'. Leave it out for a person.",
    )

    @model_validator(mode="after")
    def check_kind(self) -> Self:
        if self.type == "person" and self.kind is not None:
            raise ValueError("Only items can have a kind.")
        return self


class AddReminder(_CommandModel):
    """Set a reminder for when the wearer sees the named person or item."""

    tool: Literal["add_reminder"]
    name: Name
    text: str = Field(min_length=1, max_length=280)
    repeat: bool = False


class WhereLastSeen(_CommandModel):
    """Find where the wearer last saw something."""

    tool: Literal["where_last_seen"]
    name: Name


class WhoDidISee(_CommandModel):
    """Find who the wearer saw today or in the requested time window."""

    tool: Literal["who_did_i_see"]
    since_minutes: SinceMinutes | None = None


class DidI(_CommandModel):
    """Check whether the wearer held the named item up close."""

    tool: Literal["did_i"]
    name: Name
    since_minutes: SinceMinutes | None = None


class ListReminders(_CommandModel):
    """List reminders, optionally filtered by status."""

    tool: Literal["list_reminders"]
    status: Literal["pending", "delivered"] | None = None


class Forget(_CommandModel):
    """Ask to forget a named person or item."""

    tool: Literal["forget"]
    name: Name
    confirmed: bool = False  # The service requires its own confirmation from the wearer.


class AskAboutView(_CommandModel):
    """Answer a question about what the wearer sees."""

    tool: Literal["ask_about_view"]
    question: str = Field(min_length=1, max_length=300)


class CancelTeaching(_CommandModel):
    """Cancel the item teaching in progress when the wearer asks to stop it."""

    tool: Literal["cancel_teaching"]


_CommandModels = (
    NameThis | AddReminder | WhereLastSeen | WhoDidISee | DidI | ListReminders | Forget | AskAboutView
)
Command = Annotated[_CommandModels, Field(discriminator="tool")]
_COMMAND_ADAPTER = TypeAdapter(Command)


LocalCommand = Annotated[_CommandModels | CancelTeaching, Field(discriminator="tool")]
_LOCAL_COMMAND_ADAPTER = TypeAdapter(LocalCommand)


def parse_command(raw: object, *, local_voice: bool = False) -> LocalCommand | None:
    if not isinstance(raw, dict):
        return None
    try:
        return (_LOCAL_COMMAND_ADAPTER if local_voice else _COMMAND_ADAPTER).validate_python(raw)
    except Exception:
        # Arbitrary Python objects in a dict can raise during validation.
        return None


def _tool_schema(model: type[_CommandModel]) -> dict:
    parameters = model.model_json_schema()
    tool = parameters["properties"].pop("tool")["const"]
    parameters["required"].remove("tool")
    parameters.pop("title")
    return {"name": tool, "description": parameters.pop("description"), "parameters": parameters}


TOOL_SCHEMAS = [_tool_schema(model) for model in get_args(_CommandModels)]
CANCEL_TEACHING_SCHEMA = _tool_schema(CancelTeaching)
COMMAND_NAMES = tuple(schema["name"] for schema in TOOL_SCHEMAS)
