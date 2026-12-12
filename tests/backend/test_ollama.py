"""Tests for the Ollama client, without a running Ollama server."""

import pytest

from app.rag import ollama


def test_embed_returns_one_vector_per_text(monkeypatch):
    sent = {}

    def fake_post(path, payload, timeout=120):
        sent.update(path=path, payload=payload)
        return {"embeddings": [[0.1, 0.2], [0.3, 0.4]]}

    monkeypatch.setattr(ollama, "post", fake_post)

    vectors = ollama.embed(["first", "second"])

    assert vectors == [[0.1, 0.2], [0.3, 0.4]]
    assert sent["path"] == "/api/embed"
    assert sent["payload"]["input"] == ["first", "second"]


def test_a_reply_without_embeddings_is_an_error(monkeypatch):
    monkeypatch.setattr(ollama, "post", lambda *args, **kwargs: {"embeddings": []})

    with pytest.raises(ollama.OllamaError):
        ollama.embed(["text"])


def test_an_unreachable_server_gives_a_clear_error(monkeypatch):
    # Port 9 on this machine has nothing listening, so the connection fails.
    monkeypatch.setattr(ollama, "OLLAMA_URL", "http://127.0.0.1:9")

    with pytest.raises(ollama.OllamaError, match="Cannot reach Ollama"):
        ollama.post("/api/embed", {}, timeout=2)
