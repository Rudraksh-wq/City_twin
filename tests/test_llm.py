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
        reply = {"candidates": [{"content": {"parts": [{"text": json.dumps(GOOD)}]}}]}
        return httpx.Response(200, json=reply)

    event = normalize("water", GeminiProvider(FAKE_KEY, "m", _client(handler)))

    assert event.extracted_by == "gemini"
    assert seen["key"] == FAKE_KEY and FAKE_KEY not in seen["url"]


def test_missing_key_means_mock():
    assert get_provider(Settings(_env_file=None, llm_provider="openai")).name == "mock"
    keyed = Settings(_env_file=None, llm_provider="gemini", gemini_api_key=SecretStr(FAKE_KEY))
    assert get_provider(keyed).name == "gemini"
