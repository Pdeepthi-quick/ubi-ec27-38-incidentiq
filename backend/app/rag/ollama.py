"""A small client for the local Ollama server (embeddings now, chat later).

It uses only the Python standard library (urllib), so the API image needs
no extra package to talk to Ollama.
"""

import json
import urllib.error
import urllib.request

from app.config import OLLAMA_EMBED_MODEL, OLLAMA_URL


class OllamaError(Exception):
    """Ollama is not running, the model is missing, or the reply is wrong."""


def post(path: str, payload: dict, timeout: float = 120) -> dict:
    """Send JSON to Ollama and return its JSON reply."""
    request = urllib.request.Request(
        f"{OLLAMA_URL}{path}",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:200]
        raise OllamaError(f"Ollama answered {error.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError) as error:
        raise OllamaError(f"Cannot reach Ollama at {OLLAMA_URL}: {error}") from None


def embed(texts: list[str]) -> list[list[float]]:
    """Turn texts into embeddings (one list of numbers per text)."""
    reply = post("/api/embed", {"model": OLLAMA_EMBED_MODEL, "input": texts})
    embeddings = reply.get("embeddings")
    if not embeddings or len(embeddings) != len(texts):
        raise OllamaError("Ollama returned no embeddings")
    return embeddings
