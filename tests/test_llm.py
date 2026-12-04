import json

import httpx
import pytest
from pydantic import SecretStr

from citycare.config import Settings
from citycare.llm.normalizer import normalize
from citycare.llm.provider import (
    GeminiProvider,
    LLMError,
    MockProvider,
    OpenAIProvider,
    get_provider,
)

GOOD = {"kind": "flood", "severity": "warning", "places": ["Silk Board"],
        "summary": "Water at Silk Board", "language": "en"}  # fmt: skip
FAKE_KEY = "not-a-real-key"


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def _openai(content, status=200):
    reply = {"choices": [{"message": {"content": content}}]}
    return OpenAIProvider(FAKE_KEY, "m", _client(lambda r: httpx.Response(status, json=reply)))


def _interaction(text, status="completed"):
    """The shape of a real Interactions API reply."""
    output = {"type": "model_output", "content": [{"type": "text", "text": text}]}
    return {"status": status, "steps": [{"type": "thought"}, output]}


def _gemini(*replies, waits=None):
    """Replies are (status code, body) pairs or exceptions, used in order."""
    queue = list(replies)

    def handler(request):
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return httpx.Response(reply[0], json=reply[1])

    sleep = waits.append if waits is not None else lambda _: None
    return GeminiProvider(FAKE_KEY, "m", _client(handler), sleep=sleep), queue


def test_rate_limits_and_timeouts_are_retried_with_backoff():
    waits = []
    provider, _ = _gemini(
        (429, {}), httpx.ReadTimeout("slow"), (200, _interaction("ok")), waits=waits
    )

    assert provider.complete("s", "u") == "ok"
    assert waits == [0.5, 1.0]


def test_a_refused_request_is_not_retried():
    provider, left = _gemini((400, {}), (200, _interaction("ok")))

    with pytest.raises(LLMError):
        provider.complete("s", "u")

    assert len(left) == 1


@pytest.mark.parametrize("bad", ["", "not json", "{}"])
def test_one_repair_attempt_then_the_mock(bad):
    provider, left = _gemini((200, _interaction(bad)), (200, _interaction(bad)), (200, {}))

    assert normalize("road blocked", provider).extracted_by == "mock"
    assert len(left) == 1  # exactly two requests


def test_a_repaired_reply_is_used():
    provider, _ = _gemini((200, _interaction("oops")), (200, _interaction(json.dumps(GOOD))))

    assert normalize("water", provider).extracted_by == "gemini"


def test_an_unfinished_interaction_is_an_error():
    provider, _ = _gemini((200, _interaction("half", status="incomplete")))

    with pytest.raises(LLMError):
        provider.complete("s", "u")


def test_auto_means_gemini_only_with_its_key():
    assert get_provider(Settings(_env_file=None, llm_provider="auto")).name == "mock"
    keyed = Settings(_env_file=None, llm_provider="auto", gemini_api_key=SecretStr(FAKE_KEY))
    assert get_provider(keyed).name == "gemini"


def test_mock_rules_extract_closure_and_place():
    event = normalize("Silk Board Junction is closed, water everywhere", MockProvider())

    assert (event.kind, event.severity, event.extracted_by) == ("road_closure", "critical", "mock")
    assert event.places == ["Silk Board Junction"]


def test_mock_rules_detect_kannada():
    event = normalize("ಬೆಳ್ಳಂದೂರು ರಸ್ತೆಯಲ್ಲಿ ನೀರು ತುಂಬಿದೆ", MockProvider())

    assert (event.language, event.kind) == ("kn", "flood")


def test_valid_provider_reply_is_used():
    event = normalize("water at silk board", _openai(json.dumps(GOOD)))

    assert (event.extracted_by, event.places) == ("openai", ["Silk Board"])


@pytest.mark.parametrize(
    "reply", ["not json", json.dumps({**GOOD, "kind": "volcano"}),
              json.dumps({**GOOD, "residents": 5000})],
)  # fmt: skip
def test_invalid_or_numeric_extras_fall_back_to_rules(reply):
    assert normalize("road blocked", _openai(reply)).extracted_by == "mock"


def test_http_failure_falls_back_and_hides_the_key():
    provider = _openai("{}", status=401)

    with pytest.raises(LLMError) as raised:
        provider.complete("s", "u")

    assert FAKE_KEY not in str(raised.value)
    assert normalize("road blocked", provider).extracted_by == "mock"


def test_gemini_sends_key_in_a_header_not_the_url():
    seen = {}

    def handler(request):
        seen.update(url=str(request.url), key=request.headers.get("x-goog-api-key"))
        seen.update(body=json.loads(request.content))
        return httpx.Response(200, json=_interaction(json.dumps(GOOD)))

    event = normalize("water", GeminiProvider(FAKE_KEY, "m", _client(handler)))

    assert event.extracted_by == "gemini"
    assert seen["key"] == FAKE_KEY and FAKE_KEY not in seen["url"]
    assert seen["body"]["store"] is False
    assert seen["body"]["response_format"]["schema"]["required"] == list(
        seen["body"]["response_format"]["schema"]["properties"]
    )


def test_missing_key_means_mock():
    assert get_provider(Settings(_env_file=None, llm_provider="openai")).name == "mock"
    keyed = Settings(_env_file=None, llm_provider="gemini", gemini_api_key=SecretStr(FAKE_KEY))
    assert get_provider(keyed).name == "gemini"
