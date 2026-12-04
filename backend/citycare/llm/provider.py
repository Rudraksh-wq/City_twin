"""One small interface over Gemini, OpenAI and a deterministic mock."""

import json
import logging
import time
from typing import Protocol

import httpx

from citycare.config import Settings, get_settings

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 10.0  # one attempt
DEADLINE_SECONDS = 20.0  # all attempts together
ATTEMPTS = 3
BACKOFF_SECONDS = 0.5  # doubles after each failed attempt
LONGEST_WAIT_SECONDS = 4.0
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class LLMError(RuntimeError):
    """Any failure to get usable text from a provider. Messages never include keys."""


class EmptyReply(LLMError):
    """The provider answered but said nothing. Worth asking once more."""


class Provider(Protocol):
    name: str

    def complete(
        self, system: str, user: str, json_output: bool = False, schema: dict | None = None
    ) -> str: ...


class MockProvider:
    """No network. Callers that need real behaviour offline supply their own rules."""

    name = "mock"

    def complete(
        self, system: str, user: str, json_output: bool = False, schema: dict | None = None
    ) -> str:
        raise LLMError("the mock provider has no free-text completion")


def _wait_for(response: httpx.Response | None, attempt: int) -> float:
    asked = response.headers.get("retry-after", "") if response is not None else ""
    wait = float(asked) if asked.isdigit() else BACKOFF_SECONDS * 2**attempt
    return min(wait, LONGEST_WAIT_SECONDS)


class _HttpProvider:
    """Posts with a timeout and retries rate limits, server errors and lost connections."""

    name = ""

    def __init__(
        self, key: str, model: str, client: httpx.Client | None = None, sleep=time.sleep
    ) -> None:
        self._key, self.model = key, model
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._sleep = sleep

    def _post(self, url: str, headers: dict, body: dict) -> dict:
        deadline = time.monotonic() + DEADLINE_SECONDS
        status: object = "no response"
        for attempt in range(ATTEMPTS):
            response = None
            try:
                response = self._client.post(url, headers=headers, json=body)
                status = response.status_code
                if response.is_success:
                    return response.json()
                if status not in RETRY_STATUSES:
                    break
            except httpx.TransportError as error:
                status = type(error).__name__
            except (httpx.HTTPError, json.JSONDecodeError):
                break
            wait = _wait_for(response, attempt)
            if attempt == ATTEMPTS - 1 or time.monotonic() + wait > deadline:
                break
            log.info("%s answered %s, trying again in %.1f s", self.name, status, wait)
            self._sleep(wait)
        raise LLMError(f"{self.name} request failed ({status})")


class OpenAIProvider(_HttpProvider):
    """Never verified against the real service: there was no key."""

    name = "openai"

    def complete(
        self, system: str, user: str, json_output: bool = False, schema: dict | None = None
    ) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if json_output:
            body["response_format"] = {"type": "json_object"}
        data = self._post(
            "https://api.openai.com/v1/chat/completions",
            {"Authorization": f"Bearer {self._key}"},
            body,
        )
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("openai reply had no text") from None


class GeminiProvider(_HttpProvider):
    """Gemini's Interactions API (https://ai.google.dev/gemini-api/docs/interactions-overview)."""

    name = "gemini"
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"
    thinking_level = "minimal"  # quickest; not every model accepts it

    def complete(
        self, system: str, user: str, json_output: bool = False, schema: dict | None = None
    ) -> str:
        body: dict = {
            "model": self.model,
            "store": False,  # report texts are not to be kept for later retrieval
            "system_instruction": system,
            "input": user,
            "generation_config": {"thinking_level": self.thinking_level},
        }
        if json_output:
            body["response_format"] = {"type": "text", "mime_type": "application/json"}
            if schema:
                body["response_format"]["schema"] = schema
        data = self._post(self.url, {"x-goog-api-key": self._key}, body)
        try:
            if data["status"] != "completed":
                raise LLMError(f"gemini did not finish ({data['status']})")
            text = "".join(
                part["text"]
                for step in data["steps"]
                if step["type"] == "model_output"
                for part in step["content"]
                if part["type"] == "text"
            )
        except (KeyError, TypeError):
            raise LLMError("gemini reply had no text") from None
        if not text.strip():
            raise EmptyReply("gemini reply had no text")
        return text


def get_provider(settings: Settings | None = None) -> Provider:
    """The configured provider. `auto` is Gemini when its key is set. No key means the mock."""
    settings = settings or get_settings()
    if settings.llm_provider in ("auto", "gemini") and settings.gemini_api_key:
        return GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    if settings.llm_provider == "openai" and settings.openai_api_key:
        return OpenAIProvider(settings.openai_api_key.get_secret_value(), settings.openai_model)
    return MockProvider()
