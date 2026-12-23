"""Thin client for the local Ollama HTTP API."""
import httpx

from .config import settings


class OllamaError(RuntimeError):
    pass


def _post(path: str, payload: dict, timeout: float) -> dict:
    try:
        r = httpx.post(f"{settings.ollama_url}{path}", json=payload, timeout=timeout)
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
        data = _post("/api/embed", {"model": settings.embed_model, "input": batch}, timeout=180)
        out.extend(data["embeddings"])
    return out


def chat(messages: list[dict], json_mode: bool = False, temperature: float = 0.2, model: str | None = None) -> str:
    payload = {"model": model or settings.chat_model, "messages": messages, "stream": False,
               "options": {"temperature": temperature}}
    if json_mode:
        payload["format"] = "json"  # Ollama constrains the output to valid JSON
    data = _post("/api/chat", payload, timeout=300)
    return data["message"]["content"].strip()
