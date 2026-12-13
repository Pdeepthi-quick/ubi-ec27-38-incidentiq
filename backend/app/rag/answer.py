"""Answer a question from the knowledge corpus, with citations (FR-M06).

1. Embed the question and retrieve the top-k chunks (with filters).
2. Keep only chunks above the similarity threshold. If none is left, the
   corpus does not cover the question: reply "not found" without asking
   the model, so it cannot invent an answer.
3. Otherwise give the model the numbered chunks and strict rules: answer
   only from them, cite the number after each sentence, or say "not found".
4. Turn the cited numbers into citations (document, section).
"""

import re
import time

import psycopg

from app.config import OLLAMA_CHAT_MODEL, RAG_MIN_SIMILARITY, RAG_TOP_K
from app.rag import ollama
from app.rag.retrieval import search

NOT_FOUND = "Not found in the available sources."

# The chunks were already chosen because they are close to the question
# (similarity >= 0.6), so the model is told they usually hold the answer.
# Without that line, the 3B model said "not found" too often (4 of 16
# answerable questions in the first evaluation).
SYSTEM_PROMPT = f"""You are the IncidentIQ assistant for IT incidents.
You get numbered sources from runbooks and postmortems. They were chosen because
they match the question, so they usually contain the answer.
Rules:
1. Answer in 2 to 5 full sentences, or a short list, using the facts in the sources.
2. After each sentence, put the number of its source in square brackets.
   Example: Block the top source addresses at the firewall [2].
3. Use only facts from the sources. Never add outside knowledge.
4. Only if no source is about the question at all, reply exactly: {NOT_FOUND}"""

RETRY_PROMPT = "Your answer had no text. Answer again in full sentences, with the source numbers in brackets."

CITATION = re.compile(r"\[(\d+)\]")


def build_messages(question: str, chunks: list[dict]) -> list[dict]:
    """The system rules plus the numbered sources and the question."""
    sources = "\n\n".join(
        f"[{number}] {chunk['content']}" for number, chunk in enumerate(chunks, 1)
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"Sources:\n\n{sources}\n\nQuestion: {question}\n\n"
            "Answer now, following the rules.",
        },
    ]


def has_text(answer: str) -> bool:
    """False for a reply that is only citation numbers, such as "[4]"."""
    return len(CITATION.sub("", answer).strip()) >= 20


def generate(question: str, chunks: list[dict]) -> str:
    """Ask the model; if the reply has no real text, ask once more.

    Small models sometimes answer with just "[4]". One retry, with the
    first reply shown back to the model, fixes this almost every time.
    """
    messages = build_messages(question, chunks)
    answer = ollama.chat(messages)
    if not has_text(answer) and NOT_FOUND.rstrip(".").lower() not in answer.lower():
        messages += [
            {"role": "assistant", "content": answer},
            {"role": "user", "content": RETRY_PROMPT},
        ]
        answer = ollama.chat(messages)
    return answer


def cited_chunks(answer: str, chunks: list[dict]) -> list[dict]:
    """The chunks whose numbers appear in the answer, in order, no repeats."""
    numbers = dict.fromkeys(int(n) for n in CITATION.findall(answer))
    return [chunks[n - 1] for n in numbers if 1 <= n <= len(chunks)]


def citation(chunk: dict) -> dict:
    return {key: chunk[key] for key in ("doc_id", "doc_type", "title", "section")}


def ask(
    conn: psycopg.Connection,
    question: str,
    doc_type: str | None = None,
    service: str | None = None,
    k: int = RAG_TOP_K,
) -> dict:
    """Answer one question; the reply says whether the corpus covered it."""
    start = time.perf_counter()
    vector = ollama.embed([f"search_query: {question}"])[0]
    hits = search(conn, vector, k, doc_type, service)
    relevant = [hit for hit in hits if hit["similarity"] >= RAG_MIN_SIMILARITY]
    sources = [
        {
            **citation(hit),
            "similarity": round(hit["similarity"], 3),
            "content": hit["content"],
        }
        for hit in hits
    ]

    if not relevant:
        answer, cited = NOT_FOUND, []
    else:
        answer = generate(question, relevant)
        cited = cited_chunks(answer, relevant)
        if NOT_FOUND.rstrip(".").lower() in answer.lower():
            answer, cited = NOT_FOUND, []
        elif not cited:
            # The model forgot the numbers: list every source it was given.
            cited = relevant

    return {
        "answer": answer,
        "found": answer != NOT_FOUND,
        "citations": [citation(chunk) for chunk in cited],
        "sources": sources,
        "model": OLLAMA_CHAT_MODEL,
        "duration_ms": round((time.perf_counter() - start) * 1000),
    }
