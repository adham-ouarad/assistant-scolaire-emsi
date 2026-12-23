"""Thin client for the local Ollama HTTP API."""
import json
from collections.abc import Iterator

import httpx

_client = httpx.Client()  # keeps the connection open between calls

from .config import settings


class OllamaError(RuntimeError):
    pass


def _post(path: str, payload: dict, timeout: float) -> dict:
    try:
        r = _client.post(f"{settings.ollama_url}{path}", json=payload, timeout=timeout)
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as e:
        raise OllamaError(f"Ollama indisponible ou erreur ({path}): {e}") from e


EMBED_BATCH = 32


def embed(texts: list[str]) -> list[list[float]]:
    # Send in small batches: one huge request for a long PDF can exceed the timeout.
    out: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i:i + EMBED_BATCH]
        data = _post("/api/embed", {"model": settings.embed_model, "input": batch, "keep_alive": settings.keep_alive}, timeout=180)
        out.extend(data["embeddings"])
    return out


def _options(model: str, temperature: float) -> dict:
    opts = {"temperature": temperature}
    if model == settings.chat_model:  # sized so the small chat model fits in GPU memory; other models keep their defaults
        opts |= {"num_ctx": settings.chat_num_ctx, "num_predict": settings.chat_max_tokens}
    return opts


def chat(messages: list[dict], json_mode: bool = False, temperature: float = 0.2, model: str | None = None) -> str:
    model = model or settings.chat_model
    payload = {"model": model, "messages": messages, "stream": False, "keep_alive": settings.keep_alive,
               "options": _options(model, temperature)}
    if json_mode:
        payload["format"] = "json"  # Ollama constrains the output to valid JSON
    data = _post("/api/chat", payload, timeout=300)
    return data["message"]["content"].strip()


def chat_stream(messages: list[dict], temperature: float = 0.2) -> Iterator[str]:
    """The chat model's answer, piece by piece as it is written."""
    model = settings.chat_model
    payload = {"model": model, "messages": messages, "stream": True, "keep_alive": settings.keep_alive,
               "options": _options(model, temperature)}
    try:
        with _client.stream("POST", f"{settings.ollama_url}/api/chat", json=payload, timeout=300) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line:
                    continue
                data = json.loads(line)
                if data.get("error"):
                    raise OllamaError(f"Ollama: {data['error']}")
                piece = data.get("message", {}).get("content", "")
                if piece:
                    yield piece
                if data.get("done"):
                    return
    except httpx.HTTPError as e:
        raise OllamaError(f"Ollama indisponible ou erreur (/api/chat): {e}") from e


def warm_up() -> None:
    """Load the chat and embedding models now, so the first student does not wait for it."""
    _post("/api/chat", {"model": settings.chat_model, "messages": [], "keep_alive": settings.keep_alive,
                        "options": _options(settings.chat_model, 0.2)}, timeout=120)
    embed(["warm up"])
