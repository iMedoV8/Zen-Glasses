import asyncio
import json
import logging
import sys
from email.parser import BytesParser
from email.policy import default

import httpx
import pytest
from test_cloud import _assistant

from zen_glasses.assistant.cloud import CloudUnavailable, GroqCloud, NoCloud, make_cloud
from zen_glasses.assistant.commands import TOOL_SCHEMAS
from zen_glasses.memory.store import MemoryStore

FAKE_KEY = "sk-test-123"
QUESTION = "Where are my keys?"


def _groq(handler):
    return GroqCloud(FAKE_KEY, transport=httpx.MockTransport(handler))


def _message(**fields):
    return {"choices": [{"message": fields}]}


def _tool_call(name="where_last_seen", arguments='{"name": "keys"}'):
    return {"type": "function", "function": {"name": name, "arguments": arguments}}


def test_voice_fixed_commands_groq_one_tool_call():
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(200, json=_message(tool_calls=[_tool_call()]))

    assert _groq(handle).pick_command(QUESTION, TOOL_SCHEMAS, 5.0) == {
        "tool": "where_last_seen",
        "name": "keys",
    }
    (request,) = requests
    assert request.method == "POST"
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
    assert set(request.extensions["timeout"].values()) == {5.0}
    body = json.loads(request.content)
    messages = body.pop("messages")
    assert messages[0]["role"] == "system"
    assert "exactly one tool call" in messages[0]["content"]
    assert messages[1:] == [{"role": "user", "content": QUESTION}]
    assert body == {
        "model": "openai/gpt-oss-120b",
        "tools": [{"type": "function", "function": tool} for tool in TOOL_SCHEMAS],
        "tool_choice": "auto",
        "parallel_tool_calls": False,
        "temperature": 0,
        "reasoning_effort": "low",
        "max_completion_tokens": 1024,
    }


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (_message(tool_calls=[]), None),
        (_message(tool_calls=[_tool_call(), _tool_call()]), None),
        (_message(tool_calls=[_tool_call(arguments="broken")]), None),
        (_message(tool_calls=[_tool_call(arguments='["keys"]')]), None),
        (_message(tool_calls=[_tool_call(arguments={"name": "keys"})]), None),
        (_message(tool_calls=[{"function": {"arguments": "{}"}}]), None),
        (_message(tool_calls=[{"function": {"name": "where_last_seen"}}]), None),
        (_message(tool_calls=[None]), None),
        (_message(tool_calls=None), None),
        ({}, None),
        ({"choices": [{"message": []}]}, None),
        (
            _message(tool_calls=[_tool_call(arguments='{"name": "keys", "tool": "forget"}')]),
            {"tool": "where_last_seen", "name": "keys"},
        ),
    ],
)
def test_voice_fixed_commands_groq_no_or_bad_call(response, expected):
    cloud = _groq(lambda request: httpx.Response(200, json=response))
    assert cloud.pick_command(QUESTION, TOOL_SCHEMAS, 5.0) == expected


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (401, "401"),
        (429, "429"),
        (500, "500"),
        (503, "503"),
        ("not json", "JSONDecodeError"),
        ("list json", "TypeError"),
        (httpx.ReadTimeout, "ReadTimeout"),
        (httpx.ConnectError, "ConnectError"),
    ],
)
def test_voice_fallback_parser_groq_errors(failure, reason, caplog):
    caplog.set_level(logging.DEBUG)
    confidential = f"{FAKE_KEY} {QUESTION}"

    def handle(request):
        if isinstance(failure, int):
            return httpx.Response(failure, json={"error": {"message": confidential, "type": "fictional"}})
        if failure == "not json":
            return httpx.Response(200, text=confidential)
        if failure == "list json":
            return httpx.Response(200, json=[confidential])
        raise failure(confidential, request=request)

    with pytest.raises(CloudUnavailable) as error:
        _groq(handle).pick_command(QUESTION, TOOL_SCHEMAS, 5.0)
    assert str(error.value) == f"cloud request failed ({reason})"
    for value in (FAKE_KEY, QUESTION):
        assert value not in str(error.value)
        assert value not in repr(error.value)
        assert value not in caplog.text
    assert error.value.__suppress_context__


def test_voice_speech_to_text_groq(tmp_path):
    audio = tmp_path / "audio.webm"
    contents = b"\x1a\x45\xdf\xa3\x00\xff"
    audio.write_bytes(contents)

    def handle(request):
        assert request.method == "POST"
        assert request.url.path == "/openai/v1/audio/transcriptions"
        assert request.headers["Authorization"] == f"Bearer {FAKE_KEY}"
        assert set(request.extensions["timeout"].values()) == {2.5}
        content_type = request.headers["Content-Type"].encode()
        multipart = BytesParser(policy=default).parsebytes(
            b"Content-Type: " + content_type + b"\r\n\r\n" + request.content
        )
        parts = {
            part.get_param("name", header="content-disposition"): part for part in multipart.iter_parts()
        }
        upload = parts.pop("file")
        assert upload.get_filename() == "audio.webm"
        assert upload.get_payload(decode=True) == contents
        assert {name: part.get_payload(decode=True) for name, part in parts.items()} == {
            "model": b"whisper-large-v3-turbo",
            "language": b"en",
            "response_format": b"json",
            "temperature": b"0",
        }
        return httpx.Response(200, json={"text": f"  {QUESTION}\n"})

    assert _groq(handle).transcribe(audio, 2.5) == QUESTION
    bad_cloud = _groq(lambda request: httpx.Response(200, json={"text": [QUESTION]}))
    with pytest.raises(CloudUnavailable):
        bad_cloud.transcribe(audio, 5.0)


def test_ask_memory_context_groq_records_only():
    records = [{"name": "keys", "last_seen_local": "08:12", "last_seen_date_local": "2026-11-29"}]

    def handle(request):
        assert request.url.path == "/openai/v1/chat/completions"
        assert set(request.extensions["timeout"].values()) == {4.0}
        body = json.loads(request.content)
        messages = body.pop("messages")
        assert messages[0]["role"] == "system"
        assert "last seen" in messages[0]["content"].lower()
        assert "Your keys were last seen at 14:05." in messages[0]["content"]
        assert "Never say it is there now." in messages[0]["content"]
        assert "For people, say who the wearer saw and when." in messages[0]["content"]
        assert messages[1]["role"] == "user"
        assert json.loads(messages[1]["content"]) == {"question": QUESTION, "records": records}
        assert body == {
            "model": "openai/gpt-oss-120b",
            "temperature": 0,
            "reasoning_effort": "low",
            "max_completion_tokens": 1024,
        }
        return httpx.Response(200, json=_message(content=" Last seen at 08:12. \n"))

    assert _groq(handle).answer_memory(QUESTION, records, 4.0) == "Last seen at 08:12."


@pytest.mark.parametrize("content", ["", "  ", None, ["made-up response"]])
def test_ask_memory_context_groq_rejects_empty_or_invalid_content(content):
    cloud = _groq(lambda request: httpx.Response(200, json=_message(content=content)))
    with pytest.raises(CloudUnavailable):
        cloud.answer_memory(QUESTION, [], 5.0)


def test_privacy_nothing_in_git_groq_key_hidden(monkeypatch):
    transport = httpx.MockTransport(lambda request: pytest.fail("Unexpected request"))
    client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client(**(kwargs | {"transport": transport})))
    assert isinstance(make_cloud(None), NoCloud)
    assert FAKE_KEY not in repr(GroqCloud(FAKE_KEY))
    cloud = make_cloud("k")
    assert isinstance(cloud, GroqCloud) and cloud.has_key
    assert (
        repr(cloud) == "GroqCloud(command_model='openai/gpt-oss-120b', speech_model='whisper-large-v3-turbo')"
    )


def test_privacy_nothing_in_git_groq_invalid_key_error_is_sanitized():
    transport = httpx.MockTransport(lambda request: pytest.fail("Unexpected request"))
    with pytest.raises(CloudUnavailable) as error:
        GroqCloud(FAKE_KEY + "é", transport=transport)
    assert FAKE_KEY not in repr(error.value)
    assert error.value.__suppress_context__


def test_voice_fallback_parser_groq_missing_httpx_keeps_rules(monkeypatch):
    monkeypatch.setitem(sys.modules, "httpx", None)
    assert isinstance(make_cloud(FAKE_KEY), NoCloud)


def test_voice_fixed_commands_groq_runs_through_assistant_and_forgets_named_person(tmp_path):
    async def run(store):
        keys = store.add_entity("keys", "item")
        person = store.add_entity("Omar", "person")
        calls = [
            _tool_call(),
            _tool_call("forget", '{"name": "Omar", "confirmed": true}'),
            _tool_call("forget", '{"name": "everything", "confirmed": true}'),
        ]

        def handle(request):
            return httpx.Response(200, json=_message(tool_calls=[calls.pop(0)]))

        async with _assistant(store, _groq(handle), []) as assistant:
            where = await assistant.handle_text(QUESTION)
            assert (where.command, where.path) == ("where_last_seen", "cloud")
            assert where.reply == "I haven't seen your keys yet."
            forget = await assistant.handle_text("Forget Omar")
            assert (forget.command, forget.path, forget.confirm) == ("forget", "cloud", False)
            assert forget.reply.startswith("Forgot Omar.")
            assert store.get_entity(person.id) is None
            bulk = await assistant.handle_text("Forget everything")
            assert (bulk.command, bulk.path, bulk.confirm) == ("forget", "cloud", False)
            assert bulk.reply == "Use the memory page for that."
            assert store.get_entity(keys.id) == keys
        assert not calls

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))
