"""
A small client for the local LLM used by the paper chatbot.

    client = get_llm_client()
    text = client.generate([{"role": "system", "content": "..."}, {"role": "user", "content": "..."}])

Only Ollama is implemented (it runs on this computer, no API keys). Another provider can be
added later by writing a class with the same two methods (generate, status) and returning
it from get_llm_client().
"""
import json
import logging
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

from backend.app.config import settings

logger = logging.getLogger(__name__)

LLM_DOWN_MESSAGE = "Local LLM is not running. Start Ollama and try again."
TOO_SLOW_MESSAGE = "The local LLM took too long to answer. Try a shorter question or try again."


class LLMError(Exception):
    """The LLM could not answer (not running, model missing, timed out). The message is safe to show."""


class OllamaClient:
    def __init__(self, url: Optional[str] = None, model: Optional[str] = None, timeout: Optional[float] = None):
        self.url = (url or settings.OLLAMA_URL).rstrip("/")
        self.model = model or settings.OLLAMA_MODEL
        self.timeout = timeout or settings.LLM_TIMEOUT_SECONDS

    def _request(self, path: str, payload: Optional[Dict[str, Any]] = None, timeout: Optional[float] = None) -> Dict[str, Any]:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.url + path, data=data, headers={"Content-Type": "application/json"},
                                     method="POST" if data is not None else "GET")
        with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def status(self) -> Dict[str, Any]:
        """Whether Ollama answers and the configured model is installed."""
        try:
            tags = self._request("/api/tags", timeout=5)
        except Exception:
            return {"provider": "ollama", "model": self.model, "reachable": False, "model_available": False,
                    "ready": False, "message": LLM_DOWN_MESSAGE}
        names = {m.get("name") for m in tags.get("models", [])} | {m.get("model") for m in tags.get("models", [])}
        available = self.model in names or f"{self.model}:latest" in names
        return {"provider": "ollama", "model": self.model, "reachable": True, "model_available": available,
                "ready": available,
                "message": "" if available else f"The model {self.model} is not installed. Run: ollama pull {self.model}"}

    def generate(self, messages: List[Dict[str, str]], max_tokens: Optional[int] = None) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,  # the model answers directly, without a long hidden reasoning step
            "keep_alive": settings.OLLAMA_KEEP_ALIVE,
            "options": {"temperature": 0.1, "num_ctx": 8192,
                        "num_predict": max_tokens or settings.CHAT_MAX_ANSWER_TOKENS},
        }
        try:
            data = self._request("/api/chat", payload)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code == 404 or "not found" in body.lower():
                raise LLMError(f"The model {self.model} is not installed. Run: ollama pull {self.model}") from e
            logger.warning(f"Ollama error {e.code}: {body[:300]}")
            raise LLMError(LLM_DOWN_MESSAGE) from e
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            timed_out = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)
            # a timeout means "too slow" only if Ollama is actually there
            if timed_out and self.status()["reachable"]:
                raise LLMError(TOO_SLOW_MESSAGE) from e
            raise LLMError(LLM_DOWN_MESSAGE) from e
        if data.get("error"):
            raise LLMError(LLM_DOWN_MESSAGE)
        return (data.get("message") or {}).get("content", "").strip()


_client = None


def get_llm_client():
    """The configured LLM client (tests replace it with set_llm_client)."""
    global _client
    if _client is None:
        if settings.LLM_PROVIDER.lower() != "ollama":
            raise LLMError(f"LLM provider '{settings.LLM_PROVIDER}' is not supported; use 'ollama'.")
        _client = OllamaClient()
    return _client


def set_llm_client(client) -> None:
    global _client
    _client = client
