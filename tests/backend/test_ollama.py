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


def test_chat_returns_the_reply_text(monkeypatch):
    sent = {}

    def fake_post(path, payload, timeout=120):
        sent.update(path=path, payload=payload)
        return {"message": {"role": "assistant", "content": "  An answer [1].  "}}

    monkeypatch.setattr(ollama, "post", fake_post)

    reply = ollama.chat([{"role": "user", "content": "Question?"}])

    assert reply == "An answer [1]."
    assert sent["path"] == "/api/chat"
    assert sent["payload"]["options"]["temperature"] == 0
    assert sent["payload"]["stream"] is False


def test_a_chat_reply_without_a_message_is_an_error(monkeypatch):
    monkeypatch.setattr(ollama, "post", lambda *args, **kwargs: {})

    with pytest.raises(ollama.OllamaError):
        ollama.chat([{"role": "user", "content": "Question?"}])


def test_chat_message_sends_tools_and_schema_and_returns_the_message(monkeypatch):
    sent = {}
    tool_calls = [{"function": {"name": "get_incident", "arguments": {}}}]

    def fake_post(path, payload, timeout=120):
        sent.update(payload=payload)
        return {
            "message": {"role": "assistant", "content": "", "tool_calls": tool_calls}
        }

    monkeypatch.setattr(ollama, "post", fake_post)

    message = ollama.chat_message(
        [{"role": "user", "content": "Go"}],
        tools=[{"type": "function"}],
        response_format={"type": "object"},
    )

    assert message["tool_calls"] == tool_calls
    assert sent["payload"]["tools"] == [{"type": "function"}]
    assert sent["payload"]["format"] == {"type": "object"}


def test_chat_message_without_tools_sends_neither_key(monkeypatch):
    sent = {}

    def fake_post(path, payload, timeout=120):
        sent.update(payload=payload)
        return {"message": {"role": "assistant", "content": "Hi"}}

    monkeypatch.setattr(ollama, "post", fake_post)

    ollama.chat_message([{"role": "user", "content": "Hi"}])

    assert "tools" not in sent["payload"]
    assert "format" not in sent["payload"]


def test_every_reply_has_a_length_limit(monkeypatch):
    sent = {}

    def fake_post(path, payload, timeout=120):
        sent.update(payload=payload)
        return {"message": {"role": "assistant", "content": "Hi"}}

    monkeypatch.setattr(ollama, "post", fake_post)

    ollama.chat([{"role": "user", "content": "Hi"}])
    assert sent["payload"]["options"]["num_predict"] == 512

    ollama.chat_message([{"role": "user", "content": "Hi"}], max_tokens=100)
    assert sent["payload"]["options"]["num_predict"] == 100
