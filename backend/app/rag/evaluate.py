"""Evaluate the RAG assistant on a fixed set of questions (AC-12).

For every question in evaluation/rag_questions.json it asks the assistant
and judges the reply:

- Answerable question: the retrieval is a HIT if one of the expected
  documents is among the top-k sections. The answer is CORRECT if it was
  given (not "not found"), cites an expected document, and contains one of
  the expected keywords.
- Unanswerable question: CORRECT only if the assistant declines with
  "Not found in the available sources."

It prints the scores and writes evaluation/rag_results.md for the runbook.

Run (Ollama and the database running, corpus ingested):
  cd backend && python3 -m app.rag.evaluate
"""

import json
import time
from datetime import UTC, datetime
from pathlib import Path

from app.config import OLLAMA_CHAT_MODEL, OLLAMA_EMBED_MODEL, RAG_MIN_SIMILARITY
from app.db import connect
from app.rag import answer as rag
from app.rag.ollama import OllamaError

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"


def judge(question: dict, result: dict) -> dict:
    """Score one reply against what the question expects."""
    sources = {s["doc_id"] for s in result["sources"]}
    cited = list(dict.fromkeys(c["doc_id"] for c in result["citations"]))
    row = {
        "id": question["id"],
        "question": question["question"],
        "answerable": question["answerable"],
        "found": result["found"],
        "cited": cited,
        "duration_ms": result["duration_ms"],
        "answer": result["answer"],
    }
    if question["answerable"]:
        expected = set(question["expected_docs"])
        text = result["answer"].lower()
        row["hit"] = bool(expected & sources)
        if not result["found"]:
            row["reason"] = "declined, but the documents hold the answer"
        elif not expected & set(cited):
            row["reason"] = (
                f"cited {', '.join(cited)} instead of {', '.join(sorted(expected))}"
            )
        elif not any(keyword.lower() in text for keyword in question["keywords"]):
            row["reason"] = "the answer has none of the expected keywords"
        else:
            row["reason"] = ""
    else:
        row["hit"] = None
        row["reason"] = "" if not result["found"] else "answered instead of declining"
    row["correct"] = row["reason"] == ""
    return row


def ask_with_retry(conn, question: str) -> dict:
    """Ask once more after a pause if Ollama fails (for example a timeout).

    If it fails twice, the question is recorded as an error and the
    evaluation goes on, so one slow answer does not lose the whole run.
    """
    for attempt in (1, 2):
        try:
            return rag.ask(conn, question)
        except OllamaError as error:
            if attempt == 2:
                return {
                    "answer": f"ERROR: {error}",
                    "found": False,
                    "citations": [],
                    "sources": [],
                    "duration_ms": 0,
                }
            time.sleep(5)


def summarise(rows: list[dict]) -> dict:
    """The headline numbers over all judged questions."""
    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    return {
        "questions": len(rows),
        "answerable": len(answerable),
        "unanswerable": len(unanswerable),
        "retrieval_hit_rate": sum(r["hit"] for r in answerable) / len(answerable),
        "answer_correctness": sum(r["correct"] for r in rows) / len(rows),
        "answerable_correct": sum(r["correct"] for r in answerable),
        "unanswerable_declined": sum(r["correct"] for r in unanswerable),
        "false_declines": sum(not r["found"] for r in answerable),
        "average_seconds": sum(r["duration_ms"] for r in rows) / len(rows) / 1000,
    }


def report(rows: list[dict], summary: dict) -> str:
    """The results as Markdown, ready for the runbook."""
    lines = [
        "# RAG evaluation results",
        "",
        (
            f"Run on {datetime.now(UTC):%Y-%m-%d %H:%M} UTC with {OLLAMA_CHAT_MODEL}"
            f" (answers) and {OLLAMA_EMBED_MODEL} (embeddings),"
            f" similarity threshold {RAG_MIN_SIMILARITY}."
        ),
        (
            "Questions: evaluation/rag_questions.json."
            " Command: cd backend && python3 -m app.rag.evaluate"
        ),
        "",
        "| Measure | Result |",
        "| --- | --- |",
        (
            f"| Questions | {summary['questions']} ({summary['answerable']} answerable,"
            f" {summary['unanswerable']} unanswerable) |"
        ),
        (
            f"| Retrieval hit rate (expected document in top 5) |"
            f" {summary['retrieval_hit_rate']:.0%} |"
        ),
        f"| Answer correctness (all questions) | {summary['answer_correctness']:.0%} |",
        (
            f"| Answerable questions answered correctly |"
            f" {summary['answerable_correct']} of {summary['answerable']} |"
        ),
        (
            f"| Unanswerable questions declined |"
            f" {summary['unanswerable_declined']} of {summary['unanswerable']} |"
        ),
        f"| Answerable questions wrongly declined | {summary['false_declines']} |",
        f"| Average time per question | {summary['average_seconds']:.1f} s |",
        "",
        "| ID | Question | Hit | Correct | Cited | Seconds | Why wrong |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        hit = "–" if r["hit"] is None else ("yes" if r["hit"] else "no")
        lines.append(
            f"| {r['id']} | {r['question']} | {hit} | {'yes' if r['correct'] else 'NO'}"
            f" | {', '.join(r['cited']) or '–'} | {r['duration_ms'] / 1000:.1f}"
            f" | {r['reason'] or '–'} |"
        )
    lines += ["", "## Answers", ""]
    for r in rows:
        lines += [f"**{r['id']}.** {r['question']}", "", f"> {r['answer']}", ""]
    return "\n".join(lines)


def main() -> None:
    questions = json.loads((EVALUATION_DIR / "rag_questions.json").read_text())
    rows = []
    with connect() as conn:
        for question in questions["questions"]:
            row = judge(question, ask_with_retry(conn, question["question"]))
            rows.append(row)
            verdict = "ok" if row["correct"] else f"WRONG ({row['reason']})"
            print(f"{row['id']}: {verdict} [{row['duration_ms'] / 1000:.1f} s]")
    summary = summarise(rows)
    (EVALUATION_DIR / "rag_results.md").write_text(report(rows, summary) + "\n")
    print(
        f"\nRetrieval hit rate {summary['retrieval_hit_rate']:.0%},"
        f" answer correctness {summary['answer_correctness']:.0%},"
        f" unanswerable declined {summary['unanswerable_declined']}"
        f" of {summary['unanswerable']}."
        f"\nWrote {EVALUATION_DIR / 'rag_results.md'}"
    )


if __name__ == "__main__":
    main()
