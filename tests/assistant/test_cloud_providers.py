import asyncio
import json
from base64 import b64encode

import httpx
import pytest
from test_cloud import _assistant

from zen_glasses.assistant import cloud
from zen_glasses.assistant.commands import TOOL_SCHEMAS
from zen_glasses.config import NOT_SETTINGS, load_settings
from zen_glasses.memory.store import MemoryStore

KEY = "fake-key-for-mocked-requests"
QUESTION = "Read this"
PICTURE = b"example JPEG bytes"


def _message(**fields):
    return {"choices": [{"message": fields}]}


def _tool_response():
    return _message(tool_calls=[{"function": {"name": "list_reminders", "arguments": "{}"}}])


@pytest.mark.parametrize(
    ("adapter", "url", "model"),
    [
        ("GeminiCloud", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
        ("GroqCloud", "https://api.groq.com/openai/v1", "meta-llama/llama-4-scout-17b-16e-instruct"),
    ],
)
def test_ask_one_picture_provider_request(adapter, url, model):
    def handle(request):
        assert str(request.url) == f"{url}/chat/completions"
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        assert set(request.extensions["timeout"].values()) == {8.0}
        body = json.loads(request.content)
        assert body["model"] == model
        assert "tools" not in body and "tool_choice" not in body
        assert body["messages"][-1] == {
            "role": "user",
            "content": [
                {"type": "text", "text": QUESTION},
                {
                    "type": "image_url",
                    "image_url": {"url": "data:image/jpeg;base64," + b64encode(PICTURE).decode()},
                },
            ],
        }
        return httpx.Response(200, json=_message(content="  A sign.  "))

    client = getattr(cloud, adapter)(KEY, transport=httpx.MockTransport(handle))
    assert KEY not in repr(client)
    assert client.describe_picture(QUESTION, PICTURE, 8.0) == "A sign."


def test_voice_fixed_commands_and_ask_memory_context_gemini():
    requests = []
    records = [{"name": "My keys", "last_seen_local": "08:12", "last_seen_date_local": "2026-11-29"}]

    def handle(request):
        body = json.loads(request.content)
        requests.append(body)
        if "tools" in body:
            return httpx.Response(200, json=_tool_response())
        return httpx.Response(200, json=_message(content="Last seen at 08:12."))

    gemini = cloud.GeminiCloud(KEY, transport=httpx.MockTransport(handle))
    assert gemini.pick_command("list reminders", TOOL_SCHEMAS, 5.0) == {"tool": "list_reminders"}
    assert gemini.answer_memory("Where are my keys?", records, 5.0) == "Last seen at 08:12."
    command, memory = requests
    assert command["tools"] == [{"type": "function", "function": tool} for tool in TOOL_SCHEMAS]
    assert command["tool_choice"] == "auto"
    assert "reasoning_effort" not in command and "parallel_tool_calls" not in command
    assert json.loads(memory["messages"][-1]["content"]) == {
        "question": "Where are my keys?",
        "records": records,
    }


@pytest.mark.parametrize("gemini_ok", [True, False])
def test_voice_fallback_parser_groq_gemini_rules(tmp_path, monkeypatch, gemini_ok):
    hosts = []

    def handle(request):
        hosts.append(request.url.host)
        if request.url.host == "api.groq.com" or not gemini_ok:
            return httpx.Response(503)
        return httpx.Response(200, json=_tool_response())

    original_client = httpx.Client
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: original_client(**(kwargs | {"transport": transport}))
    )

    async def run(store):
        providers = cloud.make_clouds(load_settings(), KEY, "another-fake-key")
        async with _assistant(store, providers.commands, []) as assistant:
            assistant.cloud_timeout = 5.0
            reply = await assistant.handle_text("list reminders")
            assert reply.path == ("cloud" if gemini_ok else "rules")
            assert reply.reply == "You have no reminders."
        assert hosts == ["api.groq.com", "generativelanguage.googleapis.com"]

    with MemoryStore(tmp_path) as store:
        asyncio.run(run(store))


def test_ask_memory_context_fallback_sends_the_same_records():
    first = cloud.FakeCloud(error=cloud.CloudUnavailable())
    second = cloud.FakeCloud(answer="Last seen at 08:12.")
    records = [{"name": "My keys", "last_seen_local": "08:12", "last_seen_date_local": "2026-11-29"}]
    chain = cloud.FallbackCloud(first, second)
    assert chain.answer_memory("Where are my keys?", records, 5.0) == "Last seen at 08:12."
    assert first.calls[0][:3] == second.calls[0][:3] == ("answer_memory", "Where are my keys?", records)


@pytest.mark.parametrize(
    ("method", "args", "budget", "answer"),
    [
        ("describe_picture", (QUESTION, PICTURE), 8.0, "A sign."),
        ("pick_command", ("list reminders", TOOL_SCHEMAS), 5.0, {"tool": "list_reminders"}),
    ],
)
def test_cloud_fallback_slow_primary_leaves_time_for_secondary(monkeypatch, method, args, budget, answer):
    now = [10.0]
    monkeypatch.setattr(cloud, "monotonic", lambda: now[0])
    first = cloud.FakeCloud()
    second = cloud.FakeCloud(answer="A sign.", command={"tool": "list_reminders"})
    secondary_call = getattr(second, method)

    def times_out(*args):
        now[0] += args[-1]
        raise cloud.CloudUnavailable

    def answers(*args):
        assert args[-1] >= 1.0
        now[0] += 1.0
        return secondary_call(*args)

    monkeypatch.setattr(first, method, times_out)
    monkeypatch.setattr(second, method, answers)
    chain = cloud.FallbackCloud(first, second)
    assert getattr(chain, method)(*args, budget) == answer
    assert second.calls[0][-1] == pytest.approx(budget * 0.4)
    assert now[0] < 10.0 + budget


def test_ask_question_fallback_skips_secondary_with_under_half_a_second(monkeypatch):
    now = [10.0]
    monkeypatch.setattr(cloud, "monotonic", lambda: now[0])
    first = cloud.FakeCloud()
    second = cloud.FakeCloud(answer="A sign.")

    def fails_after_most_of_the_deadline(*_):
        now[0] += 7.75
        raise cloud.CloudUnavailable

    monkeypatch.setattr(first, "describe_picture", fails_after_most_of_the_deadline)
    with pytest.raises(cloud.CloudUnavailable):
        cloud.FallbackCloud(first, second).describe_picture(QUESTION, PICTURE, 8.0)
    assert not second.calls


def test_voice_speech_to_text_gemini_key_alone_keeps_clip_speech_local():
    providers = cloud.make_clouds(load_settings(), None, KEY)
    assert not providers.speech.has_key
    assert providers.commands.has_key and providers.vision.has_key


def test_privacy_nothing_in_git_gemini_key_from_environment_or_file(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_API_KEY=fake-file-value\n", encoding="utf-8")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert cloud.load_api_key(env_file, variable="GEMINI_API_KEY") == "fake-file-value"
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    assert cloud.load_api_key(env_file, variable="GEMINI_API_KEY") == KEY
    assert "GEMINI_API_KEY" in NOT_SETTINGS
    assert not any(value == KEY for value in load_settings().model_dump().values())


def test_ask_question_provider_models_use_app_settings(monkeypatch):
    monkeypatch.setenv("ZEN_CLOUD_COMMAND_MODEL_GROQ", "fake-groq-command")
    monkeypatch.setenv("ZEN_CLOUD_VISION_MODEL_GROQ", "fake-groq-vision")
    monkeypatch.setenv("ZEN_CLOUD_COMMAND_MODEL_GEMINI", "fake-gemini-command")
    monkeypatch.setenv("ZEN_CLOUD_VISION_MODEL_GEMINI", "fake-gemini-vision")
    settings = load_settings()
    actual = []

    def handle(request):
        actual.append(json.loads(request.content)["model"])
        if len(actual) in {1, 3}:
            return httpx.Response(503)
        return httpx.Response(
            200, json=_message(content="Example.", **_tool_response()["choices"][0]["message"])
        )

    original_client = httpx.Client
    transport = httpx.MockTransport(handle)
    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: original_client(**(kwargs | {"transport": transport}))
    )
    providers = cloud.make_clouds(settings, KEY, "another-fake-key")
    providers.commands.pick_command("list reminders", TOOL_SCHEMAS, 5.0)
    providers.vision.describe_picture(QUESTION, PICTURE, 8.0)
    assert actual == ["fake-groq-command", "fake-gemini-command", "fake-gemini-vision", "fake-groq-vision"]
