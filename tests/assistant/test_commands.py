import subprocess
import sys

import pytest

from zen_glasses.assistant.commands import COMMAND_NAMES, TOOL_SCHEMAS, parse_command

EXPECTED_NAMES = (
    "name_this",
    "add_reminder",
    "where_last_seen",
    "who_did_i_see",
    "did_i",
    "list_reminders",
    "forget",
    "ask_about_view",
)


@pytest.mark.parametrize(
    "details",
    [
        {"tool": "name_this", "name": "Dr. X", "type": "person", "kind": None},
        {"tool": "name_this", "name": "charger", "type": "item", "kind": "electronics"},
        {"tool": "add_reminder", "name": "bottle", "text": "x" * 280, "repeat": True},
        {"tool": "where_last_seen", "name": "k" * 60},
        {"tool": "who_did_i_see", "since_minutes": 1},
        {"tool": "did_i", "name": "medicine", "since_minutes": 1440},
        {"tool": "list_reminders", "status": "pending"},
        {"tool": "list_reminders", "status": "delivered"},
        {"tool": "forget", "name": "Dr. X", "confirmed": True},
        {"tool": "ask_about_view", "question": "x" * 300},
    ],
)
def test_voice_fixed_commands_accepts_valid_details(details):
    command = parse_command(details)
    assert command is not None
    assert command.model_dump() == details
    assert parse_command({**details, "extra": "unexpected"}) is None


def test_voice_fixed_commands_trims_names():
    command = parse_command({"tool": "where_last_seen", "name": f"  {'k' * 60}  "})
    assert command is not None
    assert command.name == "k" * 60


@pytest.mark.parametrize(
    "details",
    [
        {"tool": "invented"},
        {"name": "charger", "type": "item"},
        {"tool": "name_this", "name": "charger", "type": "object"},
        {"tool": "name_this", "name": "Dr. X", "type": "person", "kind": "teacher"},
        {"tool": "name_this", "name": "charger", "type": "item", "kind": ""},
        {"tool": "name_this", "name": "charger", "type": "item", "kind": "x" * 61},
        {"tool": "where_last_seen", "name": 123},
        {"tool": "where_last_seen", "name": ""},
        {"tool": "where_last_seen", "name": "   "},
        {"tool": "where_last_seen", "name": "x" * 61},
        {"tool": "where_last_seen", "name": "a\x00b"},
        {"tool": "where_last_seen", "name": "keys\t"},
        {"tool": "where_last_seen", "name": "bad\ud800name"},
        {"tool": "add_reminder", "name": "bottle", "text": 1},
        {"tool": "add_reminder", "name": "bottle", "text": ""},
        {"tool": "add_reminder", "name": "bottle", "text": "x" * 281},
        {"tool": "add_reminder", "name": "bottle", "text": "Refill it", "repeat": 1},
        {"tool": "who_did_i_see", "since_minutes": "30"},
        {"tool": "who_did_i_see", "since_minutes": 0},
        {"tool": "who_did_i_see", "since_minutes": 1441},
        {"tool": "did_i", "name": "medicine", "since_minutes": True},
        {"tool": "did_i", "name": "medicine", "since_minutes": 60.0},
        {"tool": "list_reminders", "status": "cancelled"},
        {"tool": "forget", "name": "Dr. X", "confirmed": "true"},
        {"tool": "ask_about_view", "question": ""},
        {"tool": "ask_about_view", "question": "x" * 301},
    ],
)
def test_voice_fixed_commands_rejects_bad_details(details):
    assert parse_command(details) is None


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        '{"tool": "list_reminders"}',
        {"tool": [{"tool": "forget"}]},
        {"tool": "forget", "name": {"value": [None, {"name": "keys"}]}},
        "x" * 100_000,
        {"tool": "x" * 100_000},
        {"tool": "forget", "name": "x" * 100_000},
    ],
    ids=["none", "list", "json", "nested-tool", "nested-name", "long-raw", "long-tool", "long-name"],
)
def test_voice_fixed_commands_junk_returns_none(raw):
    assert parse_command(raw) is None


def test_voice_fixed_commands_tool_schemas_match_models():
    assert tuple(COMMAND_NAMES) == EXPECTED_NAMES
    assert tuple(entry["name"] for entry in TOOL_SCHEMAS) == EXPECTED_NAMES
    examples = {
        "name_this": {"name": "Omar", "type": "person"},
        "add_reminder": {"name": "bottle", "text": "Refill it"},
        "where_last_seen": {"name": "keys"},
        "who_did_i_see": {},
        "did_i": {"name": "medicine"},
        "list_reminders": {},
        "forget": {"name": "Omar"},
        "ask_about_view": {"question": "What is this?"},
    }
    for entry in TOOL_SCHEMAS:
        assert set(entry) == {"name", "description", "parameters"}
        assert entry["description"].strip()
        tool = entry["name"]
        command = parse_command({"tool": tool, **examples[tool]})
        assert command is not None
        schema = command.model_json_schema()
        parameters = entry["parameters"]
        assert parameters["type"] == "object"
        assert parameters["additionalProperties"] is False
        assert parameters["properties"] == {
            field: details for field, details in schema["properties"].items() if field != "tool"
        }
        assert parameters.get("required", []) == [field for field in schema["required"] if field != "tool"]


def test_voice_fixed_commands_tool_schema_describes_kind():
    schema = next(entry for entry in TOOL_SCHEMAS if entry["name"] == "name_this")
    description = schema["parameters"]["properties"]["kind"]["description"].lower()
    assert "items only" in description
    assert "leave it out for a person" in description


def test_voice_fixed_commands_import_does_not_load_model_libraries():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import zen_glasses.assistant.commands, sys; "
            "print([m for m in ('torch','cv2') if m in sys.modules])",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.strip() == "[]"
