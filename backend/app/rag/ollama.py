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


def chat_message(
    messages: list[dict],
    tools: list[dict] | None = None,
    response_format: dict | None = None,
    max_tokens: int = 512,
) -> dict:
    """Ask the chat model; return its whole reply message.

    tools: functions the model may ask to call (the Diagnosis Agent's tools).
    The reply then has "tool_calls" instead of, or as well as, "content".
    response_format: a JSON schema the reply must follow. Ollama limits the
    model to text that fits the schema, so the reply is always valid JSON.

    temperature 0 makes replies as repeatable as possible, which the
    evaluations need. num_ctx is the context window in tokens: enough for
    the question plus the retrieved chunks or the agent's tool results.
    num_predict caps the reply at max_tokens. Without it, a small model
    that starts repeating itself (for example endless spaces inside a JSON
    reply) keeps going until the request times out; with temperature 0 the
    same prompt then times out every time. A capped reply comes back in
    seconds, and the agent can retry it.
    """
    payload = {
        "model": OLLAMA_CHAT_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0, "num_ctx": 4096, "num_predict": max_tokens},
    }
    if tools:
        payload["tools"] = tools
    if response_format:
        payload["format"] = response_format
    message = post("/api/chat", payload).get("message")
    if not isinstance(message, dict):
        raise OllamaError("Ollama returned no message")
    return message


def chat(messages: list[dict]) -> str:
    """Ask the chat model; return only its reply text."""
    content = chat_message(messages).get("content")
    if content is None:
        raise OllamaError("Ollama returned no message")
    return content.strip()
