"""Tests for judging and summarising the RAG evaluation (no model needed)."""

from app.rag.evaluate import (
    EVALUATION_DIR,
    judge,
    output_path,
    parse_args,
    report,
    summarise,
)

ANSWERABLE = {
    "id": "Q01",
    "question": "How do I find the attacking addresses?",
    "answerable": True,
    "expected_docs": ["RB-05"],
    "keywords": ["grep", "count"],
}
UNANSWERABLE = {"id": "U01", "question": "Capital of France?", "answerable": False}


def reply(answer, found=True, cited=(), sources=()):
    return {
        "answer": answer,
        "found": found,
        "citations": [{"doc_id": d} for d in cited],
        "sources": [{"doc_id": d} for d in sources],
        "duration_ms": 1500,
    }


def test_a_good_answer_is_a_hit_and_correct():
    row = judge(
        ANSWERABLE,
        reply("Count failures with grep [1].", cited=["RB-05"], sources=["RB-05"]),
    )

    assert row["hit"] is True
    assert row["correct"] is True


def test_an_answer_citing_the_wrong_document_is_not_correct():
    row = judge(
        ANSWERABLE,
        reply("Count failures with grep [1].", cited=["PM-013"], sources=["RB-05"]),
    )

    assert row["hit"] is True
    assert row["correct"] is False
    assert row["reason"] == "cited PM-013 instead of RB-05"


def test_an_answer_without_any_keyword_is_not_correct():
    row = judge(
        ANSWERABLE, reply("Look at the logs [1].", cited=["RB-05"], sources=["RB-05"])
    )

    assert row["correct"] is False
    assert row["reason"] == "the answer has none of the expected keywords"


def test_declining_an_unanswerable_question_is_correct():
    row = judge(UNANSWERABLE, reply("Not found in the available sources.", found=False))

    assert row["hit"] is None
    assert row["correct"] is True


def test_answering_an_unanswerable_question_is_wrong():
    row = judge(UNANSWERABLE, reply("Paris [1].", cited=["RB-05"]))

    assert row["correct"] is False


def test_the_summary_and_report_count_correctly():
    rows = [
        judge(ANSWERABLE, reply("grep [1]", cited=["RB-05"], sources=["RB-05"])),
        judge(ANSWERABLE, reply("Not found", found=False, sources=["PM-001"])),
        judge(UNANSWERABLE, reply("Not found", found=False)),
    ]

    summary = summarise(rows)

    assert summary["retrieval_hit_rate"] == 0.5
    assert summary["answerable_correct"] == 1
    assert summary["unanswerable_declined"] == 1
    assert summary["false_declines"] == 1
    assert abs(summary["answer_correctness"] - 2 / 3) < 1e-9
    assert "| Retrieval hit rate (expected document in top 5) | 50% |" in report(
        rows, summary
    )


def test_a_failing_model_is_retried_then_recorded_as_an_error(monkeypatch):
    from app.rag import evaluate
    from app.rag.ollama import OllamaError

    calls = []

    def broken(conn, question):
        calls.append(question)
        raise OllamaError("timed out")

    monkeypatch.setattr(evaluate.rag, "ask", broken)
    monkeypatch.setattr(evaluate.time, "sleep", lambda seconds: None)

    result = evaluate.ask_with_retry(None, "Any question?")

    assert len(calls) == 2
    assert result["answer"] == "ERROR: timed out"
    assert result["found"] is False


def test_a_model_that_recovers_gives_a_normal_answer(monkeypatch):
    from app.rag import evaluate
    from app.rag.ollama import OllamaError

    replies = [OllamaError("timed out"), reply("Count with grep [1].", cited=["RB-05"])]

    def flaky(conn, question):
        answer = replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(evaluate.rag, "ask", flaky)
    monkeypatch.setattr(evaluate.time, "sleep", lambda seconds: None)

    assert evaluate.ask_with_retry(None, "Q?")["found"] is True


def test_the_report_goes_to_rag_results_by_default():
    args = parse_args([])

    assert output_path(args.output) == EVALUATION_DIR / "rag_results.md"


def test_another_output_name_stays_inside_the_evaluation_folder():
    args = parse_args(["--output", "../../etc/rag_results_7b.md"])

    assert output_path(args.output) == EVALUATION_DIR / "rag_results_7b.md"


def test_the_report_shows_the_command_with_the_output_name():
    rows = [
        judge(
            ANSWERABLE,
            reply("Count failures with grep [1].", cited=["RB-05"], sources=["RB-05"]),
        )
    ]
    text = report(rows, summarise(rows), "rag_results_7b.md")

    assert "python -m app.rag.evaluate --output rag_results_7b.md" in text
