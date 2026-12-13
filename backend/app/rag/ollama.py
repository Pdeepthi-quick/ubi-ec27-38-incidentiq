"""A small client for the local Ollama server: embeddings and chat.

It uses only the Python standard library (urllib), so the API image needs
no extra package to talk to Ollama.
"""

import json
import urllib.error
import urllib.request

from app.config import OLLAMA_CHAT_MODEL, OLLAMA_EMBED_MODEL, OLLAMA_URL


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


def chat(messages: list[dict]) -> str:
    """Ask the chat model; return its reply text.

    temperature 0 makes the answer as repeatable as possible, which the
    evaluation needs. num_ctx is the context window in tokens: enough for
    the question plus five retrieved chunks.
    """
    reply = post(
        "/api/chat",
        {
            "model": OLLAMA_CHAT_MODEL,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0, "num_ctx": 4096},
        },
    )
    content = reply.get("message", {}).get("content")
    if content is None:
        raise OllamaError("Ollama returned no message")
    return content.strip()
