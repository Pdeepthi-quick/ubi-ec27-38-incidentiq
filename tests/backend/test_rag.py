"""Tests for retrieval and cited answers, with fake Ollama functions.

Each stored chunk gets a simple embedding that points in one direction
(1.0 in one position, 0 elsewhere). A question pointing the same way has
similarity 1.0 with that chunk and 0.0 with the others, so it is easy to
know which chunks must be found.
"""

import pytest

from app.rag import answer as rag
from app.rag import ollama
from app.rag.ingest import to_vector
from tests.backend.conftest import TEST_PASSWORDS, login


def direction(*positions: int) -> list[float]:
    vector = [0.0] * 768
    for position in positions:
        vector[position] = 1.0
    return vector


CHUNKS = [
    ("RB-05", "runbook", "ssh", "SSH brute-force login attempts", "Diagnose", 0),
    ("RB-01", "runbook", "hdfs", "DataNode write and transfer failures", "Symptoms", 1),
    ("RB-07", "runbook", "all", "Logging gaps", "Fix", 2),
]


@pytest.fixture
def corpus(db_conn):
    for doc_id, doc_type, service, title, section, position in CHUNKS:
        db_conn.execute(
            "INSERT INTO document_chunks (doc_id, doc_type, service, title, section,"
            " chunk_index, content, content_hash, embedding)"
            " VALUES (%s, %s, %s, %s, %s, 0, %s, 'hash', %s::vector)",
            (
                doc_id,
                doc_type,
                service,
                title,
                section,
                f"{doc_id}: {title}\nSection: {section}\n\nText of {doc_id}.",
                to_vector(direction(position)),
            ),
        )
    db_conn.commit()


class FakeChat:
    """Returns the given replies in order (the last one repeats)."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.messages = None
        self.calls = 0

    def __call__(self, messages):
        self.messages = messages
        self.calls += 1
        return self.replies[min(self.calls, len(self.replies)) - 1]


@pytest.fixture
def fake_ollama(monkeypatch):
    """Set the question's embedding and the model's reply for one test."""

    def setup(question_vector, *replies):
        chat = FakeChat(
            *(replies or ["Count failures per address, then block them [1]."])
        )
        monkeypatch.setattr(ollama, "embed", lambda texts: [question_vector])
        monkeypatch.setattr(ollama, "chat", chat)
        return chat

    return setup


def test_the_answer_cites_the_source_it_used(db_conn, corpus, fake_ollama):
    chat = fake_ollama(direction(0))

    result = rag.ask(db_conn, "How do I find the attacking addresses?")

    assert result["found"] is True
    assert [c["doc_id"] for c in result["citations"]] == ["RB-05"]
    assert result["sources"][0]["similarity"] == 1.0
    assert "Text of RB-05." in chat.messages[1]["content"]
    assert "Text of RB-01." not in chat.messages[1]["content"]  # below threshold


def test_an_unrelated_question_is_not_found_without_asking_the_model(
    db_conn, corpus, fake_ollama
):
    chat = fake_ollama(direction(5))

    result = rag.ask(db_conn, "What is the capital of France?")

    assert result["answer"] == rag.NOT_FOUND
    assert result["found"] is False
    assert result["citations"] == []
    assert chat.messages is None  # the model was never asked


def test_the_model_can_say_not_found(db_conn, corpus, fake_ollama):
    fake_ollama(direction(0), "Not found in the available sources.")

    result = rag.ask(db_conn, "Who wrote this runbook?")

    assert result["found"] is False
    assert result["citations"] == []


def test_an_answer_without_numbers_lists_every_relevant_source(
    db_conn, corpus, fake_ollama
):
    fake_ollama(direction(0), "Block the addresses at the firewall.")

    result = rag.ask(db_conn, "How do I stop the attack?")

    assert [c["doc_id"] for c in result["citations"]] == ["RB-05"]


def test_the_service_filter_keeps_that_service_and_all(db_conn, corpus, fake_ollama):
    fake_ollama(direction(0, 1, 2))

    result = rag.ask(db_conn, "What should I check?", service="hdfs")

    assert {s["doc_id"] for s in result["sources"]} == {"RB-01", "RB-07"}


def test_out_of_range_citation_numbers_are_ignored():
    chunks = [{"doc_id": "RB-05"}]

    assert rag.cited_chunks("See [1], [1] and [7].", chunks) == chunks


def test_ask_endpoint_needs_login(client):
    assert client.post("/rag/ask", json={"question": "Hello there"}).status_code == 401


def test_ask_endpoint_returns_a_cited_answer(client, db_conn, corpus, fake_ollama):
    fake_ollama(direction(0))
    headers = login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])

    response = client.post(
        "/rag/ask", json={"question": "How do I find the attackers?"}, headers=headers
    )

    assert response.status_code == 200
    assert response.json()["citations"][0]["section"] == "Diagnose"


def test_ask_endpoint_gives_503_when_ollama_is_down(client, monkeypatch):
    def broken(texts):
        raise ollama.OllamaError("Cannot reach Ollama")

    monkeypatch.setattr(ollama, "embed", broken)
    headers = login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])

    response = client.post("/rag/ask", json={"question": "Anything?"}, headers=headers)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


def test_a_too_short_question_is_refused(client):
    headers = login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])

    response = client.post("/rag/ask", json={"question": "Hi"}, headers=headers)

    assert response.status_code == 422


def test_a_reply_with_only_numbers_is_asked_again(db_conn, corpus, fake_ollama):
    chat = fake_ollama(
        direction(0), "[4]", "Count the failures per source address [1]."
    )

    result = rag.ask(db_conn, "How do I find the attacking addresses?")

    assert chat.calls == 2
    assert result["answer"] == "Count the failures per source address [1]."
    assert chat.messages[-1]["content"] == rag.RETRY_PROMPT


def test_a_good_reply_is_not_asked_again(db_conn, corpus, fake_ollama):
    chat = fake_ollama(direction(0))

    rag.ask(db_conn, "How do I find the attacking addresses?")

    assert chat.calls == 1
