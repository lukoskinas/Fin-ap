import json
import logging
import time

import ollama

logger = logging.getLogger(__name__)


class OllamaError(Exception):
    """Raised when an Ollama call fails."""
    pass


class OllamaClient:
    def __init__(self, model: str, base_url: str = "http://localhost:11434",
                 temperature: float = 0.3, timeout: int = 120):
        self._model = model
        self._temperature = temperature
        self._client = ollama.Client(host=base_url, timeout=timeout)

    def chat(self, prompt: str, *, system: str | None = None) -> dict:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        start = time.time()
        try:
            response = self._client.chat(
                model=self._model,
                messages=messages,
                format="json",
                options={"temperature": self._temperature, "num_ctx": 8192},
            )
        except Exception as e:
            raise OllamaError(f"Ollama call failed: {e}") from e

        elapsed = time.time() - start
        raw = response["message"]["content"]
        logger.info("[ollama] Response received in %.1fs", elapsed)
        logger.debug("[ollama] Raw response: %s", raw)

        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as e:
            logger.error("[ollama] Invalid JSON response: %s", raw)
            raise OllamaError(f"Invalid JSON from Ollama: {e}") from e

        return parsed

    def verify_connection(self) -> bool:
        try:
            models = self._client.list()
            available = [m.model for m in models.models]
            if self._model not in available:
                # Try matching without tag
                base_model = self._model.split(":")[0]
                if not any(base_model in m for m in available):
                    raise OllamaError(
                        f"Model '{self._model}' not found. Available: {available}"
                    )
            return True
        except OllamaError:
            raise
        except Exception as e:
            raise OllamaError(f"Cannot connect to Ollama: {e}") from e
