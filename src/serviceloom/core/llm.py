"""Client for OpenAI compatible chat completion endpoints."""

import logging
import time

import httpx

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Raised when the model endpoint cannot produce a response."""


class OpenAICompatibleClient:
    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 120.0,
        max_retries: int = 2,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._api_key = api_key
        self._max_retries = max_retries
        self._client = http_client or httpx.Client(timeout=timeout)

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        payload = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.3,
            "top_p": 0.9,
        }
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = self._client.post(
                    f"{self._base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                )
            except httpx.HTTPError as exc:
                last_error = exc
                logger.warning("LLM request failed on attempt %s: %s", attempt + 1, exc)
            else:
                if response.status_code < 400:
                    data = response.json()
                    try:
                        return data["choices"][0]["message"]["content"]
                    except (KeyError, IndexError, TypeError) as exc:
                        raise LLMError("unexpected chat completion payload") from exc

                message = f"LLM request failed: HTTP {response.status_code}: {response.text[:200]}"
                if response.status_code < 500:
                    raise LLMError(message)
                last_error = LLMError(message)
                logger.warning("LLM server error on attempt %s: %s", attempt + 1, message)

            if attempt < self._max_retries:
                time.sleep(min(2**attempt, 8))

        raise LLMError(f"LLM request failed after {self._max_retries + 1} attempts") from last_error

    def close(self) -> None:
        self._client.close()
