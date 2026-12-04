"""One small interface over OpenAI, Gemini and a deterministic mock."""

import json
from typing import Protocol

import httpx

from citycare.config import Settings, get_settings

TIMEOUT_SECONDS = 20.0


class LLMError(RuntimeError):
    """Any failure to get usable text from a provider. Messages never include keys."""


class Provider(Protocol):
    name: str

    def complete(self, system: str, user: str, json_output: bool = False) -> str: ...


class MockProvider:
    """No network. Callers that need real behaviour offline supply their own rules."""

    name = "mock"

    def complete(self, system: str, user: str, json_output: bool = False) -> str:
        raise LLMError("the mock provider has no free-text completion")


class _HttpProvider:
    name = ""

    def __init__(self, key: str, model: str, client: httpx.Client | None = None) -> None:
        self._key, self.model = key, model
        self._client = client or httpx.Client(timeout=TIMEOUT_SECONDS)

    def _post(self, url: str, headers: dict, body: dict) -> dict:
        try:
            response = self._client.post(url, headers=headers, json=body)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, json.JSONDecodeError) as error:
            status = getattr(getattr(error, "response", None), "status_code", "no response")
            raise LLMError(f"{self.name} request failed ({status})") from None


class OpenAIProvider(_HttpProvider):
    name = "openai"

    def complete(self, system: str, user: str, json_output: bool = False) -> str:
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
    name = "gemini"

    def complete(self, system: str, user: str, json_output: bool = False) -> str:
        body: dict = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
        }
        if json_output:
            body["generationConfig"] = {"responseMimeType": "application/json"}
        data = self._post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            {"x-goog-api-key": self._key},
            body,
        )
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("gemini reply had no text") from None


def get_provider(settings: Settings | None = None) -> Provider:
    """The configured provider, or the mock when its key is missing."""
    settings = settings or get_settings()
    if settings.llm_provider == "openai" and settings.openai_api_key:
        return OpenAIProvider(settings.openai_api_key.get_secret_value(), settings.openai_model)
    if settings.llm_provider == "gemini" and settings.gemini_api_key:
        return GeminiProvider(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
    return MockProvider()
