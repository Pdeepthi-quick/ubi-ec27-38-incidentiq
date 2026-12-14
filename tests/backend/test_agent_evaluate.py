"""Tests for the Diagnosis Agent evaluation (labels, scoring, report)."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from psycopg.rows import dict_row

from app.agent import evaluate, runner
from app.rag.ollama import OllamaError

START = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
LABEL = {
    "title": "HDFS: deletion storm",
    "expected_runbooks": ["RB-03"],
    "expected_action_types": ["rollback", "other"],
}


def fake_run(
    citations=(("RB-03", "runbook"), ("PM-005", "postmortem")),
    action_type="rollback",
    status="completed",
    incident_id=1,
):
    return {
        "incident_id": incident_id,
        "status": status,
        "citations": [{"doc_id": d, "doc_type": t} for d, t in citations],
        "trace": [{"kind": "propose", "action_type": action_type}],
        "step_count": 5,
        "started_at": START,
        "finished_at": START + timedelta(seconds=10),
    }


# ---------------------------------------------------------------- judging


def test_a_run_citing_the_expected_runbook_with_an_allowed_action_is_correct():
    row = evaluate.judge(fake_run(), LABEL)

    assert row["correct"] is True
    assert row["runbooks"] == ["RB-03"]
    assert row["cited"] == ["RB-03", "PM-005"]
    assert row["seconds"] == 10


def test_citing_another_runbook_is_wrong_and_says_which():
    row = evaluate.judge(fake_run(citations=[("RB-02", "runbook")]), LABEL)

    assert row["correct"] is False
    assert row["reason"] == "cited RB-02 instead of RB-03"


def test_the_expected_runbook_cited_second_is_correct_but_not_first():
    run = fake_run(citations=[("RB-02", "runbook"), ("RB-03", "runbook")])

    row = evaluate.judge(run, LABEL)

    assert row["correct"] is True
    assert row["first_ok"] is False


def test_an_action_type_the_label_does_not_allow_is_wrong():
    row = evaluate.judge(fake_run(action_type="restart_service"), LABEL)

    assert row["correct"] is False
    assert row["reason"] == "action type restart_service, expected rollback or other"


def test_a_run_without_citations_is_wrong():
    row = evaluate.judge(fake_run(citations=[]), LABEL)

    assert row["has_citation"] is False
    assert row["reason"] == "no citation"


def test_a_pattern_labelled_none_is_not_scored():
    label = {"title": "SSH: logout error", "expected_runbooks": ["none"]}

    row = evaluate.judge(fake_run(), label)

    assert row["labelled"] is False
    assert row["correct"] is None
    assert row["has_citation"] is True


def test_a_failed_run_is_wrong_with_its_status():
    run = fake_run(status="error", citations=[]) | {
        "error": "timed out",
        "trace": [],
        "started_at": None,
    }

    row = evaluate.judge(run, LABEL)

    assert row["reason"] == "run error: timed out"
    assert row["seconds"] == 0


def test_summary_counts_citations_over_all_runs_and_scores_only_labelled_ones():
    none_label = {"title": "other", "expected_runbooks": ["none"]}
    rows = [
        evaluate.judge(fake_run(), LABEL),
        evaluate.judge(fake_run(citations=[("RB-02", "runbook")]), LABEL),
        evaluate.judge(fake_run(), none_label),
    ]

    summary = evaluate.summarise(rows)

    assert summary["runs"] == 3
    assert summary["with_citation"] == 3
    assert summary["with_runbook_citation"] == 3
    assert summary["labelled_runs"] == 2
    assert summary["correct"] == 1
    assert summary["runbook_rate"] == 0.5
    assert summary["same_answer"] is False


def test_repeated_runs_with_the_same_answer_are_reported_as_consistent():
    rows = [evaluate.judge(fake_run(), LABEL) for _ in range(3)]

    summary = evaluate.summarise(rows)
    text = evaluate.report(rows, summary, "python -m app.agent.evaluate")

    assert summary["same_answer"] is True
    assert "| Same first runbook and action type in every run | yes |" in text


def test_the_report_shows_the_headline_numbers_and_every_run():
    rows = [
        evaluate.judge(fake_run(), LABEL),
        evaluate.judge(
            fake_run(citations=[("RB-02", "runbook")], incident_id=2), LABEL
        ),
    ]

    text = evaluate.report(rows, evaluate.summarise(rows), "cmd")

    assert "| At least one citation | 2 of 2 (100%) |" in text
    assert "| At least one runbook citation (AC-03) | 2 of 2 |" in text
    assert "| Correct (all of the above) | 1 of 2 (50%) |" in text
    assert "| HDFS: deletion storm | 2 | RB-03 | 1 of 2 |" in text
    assert "cited RB-02 instead of RB-03" in text


def test_missing_labels_lists_unlabelled_and_empty_patterns():
    labels = {"A": {"expected_runbooks": ["RB-01"]}, "B": {"expected_runbooks": []}}

    assert evaluate.missing_labels(["A", "B", "C", "A"], labels) == ["B", "C"]


def test_command_line_records_the_options_used():
    args = evaluate.parse_args(
        ["--incident", "1", "--repeats", "10", "--output", "../x/repeat.md"]
    )

    assert evaluate.command_line(args) == (
        "python -m app.agent.evaluate --incident 1 --repeats 10 --output repeat.md"
    )
    assert evaluate.output_path(args.output) == evaluate.EVALUATION_DIR / "repeat.md"


# ---------------------------------------------------------------- database


@pytest.fixture
def incidents(db_conn):
    """Two incidents with one title, one with another; each has one window."""
    db_conn.row_factory = dict_row  # as app.db.connect() gives
    ids = []
    for number, title in enumerate(["HDFS: deletion storm"] * 2 + ["HDFS: reads"]):
        template_id = db_conn.execute(
            "INSERT INTO log_templates (service, pipeline_template_id, template, level)"
            " VALUES ('hdfs', %s, %s, 'INFO') RETURNING id",
            (number, f"template {number}"),
        ).fetchone()["id"]
        incident_id = db_conn.execute(
            "INSERT INTO incidents (title, service, severity)"
            " VALUES (%s, 'hdfs', 'P3') RETURNING id",
            (title,),
        ).fetchone()["id"]
        db_conn.execute(
            "INSERT INTO anomalies (template_id, incident_id, window_start, window_end,"
            " observed_count, expected_count, score) VALUES (%s, %s,"
            " '2008-11-10 10:00+00', '2008-11-10 10:05+00', 90, 2, 60)",
            (template_id, incident_id),
        )
        ids.append(incident_id)
    db_conn.commit()
    return ids


def test_make_labels_writes_one_entry_per_pattern(db_conn, incidents, tmp_path):
    path = tmp_path / "labels.json"

    entries = evaluate.make_labels(db_conn, path)

    assert [(e["title"], e["incidents"]) for e in entries] == [
        ("HDFS: deletion storm", 2),
        ("HDFS: reads", 1),
    ]
    assert entries[0]["example_incident"] == incidents[0]
    assert entries[0]["strongest_templates"] == ["[INFO] template 0"]
    assert entries[0]["expected_runbooks"] == []
    assert json.loads(path.read_text()) == entries


def test_make_labels_keeps_the_labels_already_written(db_conn, incidents, tmp_path):
    path = tmp_path / "labels.json"
    path.write_text(
        json.dumps(
            [
                {
                    "title": "HDFS: deletion storm",
                    "expected_runbooks": ["RB-03"],
                    "expected_action_types": ["rollback"],
                    "reason": "Symptoms list NameSystem.delete",
                }
            ]
        )
    )

    entries = evaluate.make_labels(db_conn, path)

    assert entries[0]["expected_runbooks"] == ["RB-03"]
    assert entries[0]["reason"] == "Symptoms list NameSystem.delete"
    assert entries[1]["expected_runbooks"] == []


def test_evaluate_runs_each_incident_without_saving_actions(
    db_conn, incidents, monkeypatch
):
    calls = []

    def fake_diagnose(conn, incident_id, user_id, propose=True):
        calls.append((incident_id, propose))
        return fake_run(incident_id=incident_id)

    monkeypatch.setattr(runner, "diagnose", fake_diagnose)
    labels = {
        "HDFS: deletion storm": LABEL,
        "HDFS: reads": {"title": "HDFS: reads", "expected_runbooks": ["none"]},
    }
    printed = []

    rows = evaluate.evaluate(db_conn, incidents, labels, 1, progress=printed.append)

    assert calls == [(i, False) for i in incidents]
    assert [r["correct"] for r in rows] == [True, True, None]
    assert printed[0] == f"Incident {incidents[0]} (1/3): ok [10.0 s]"
    assert printed[2].endswith("cited RB-03 (no label) [10.0 s]")


def test_evaluate_retries_once_when_ollama_fails(db_conn, incidents, monkeypatch):
    replies = [OllamaError("timed out"), fake_run(incident_id=incidents[0])]

    def flaky(conn, incident_id, user_id, propose=True):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(runner, "diagnose", flaky)
    monkeypatch.setattr(evaluate.time, "sleep", lambda seconds: None)

    [row] = evaluate.evaluate(
        db_conn, incidents[:1], {"HDFS: deletion storm": LABEL}, 1, progress=print
    )

    assert row["correct"] is True


def test_two_ollama_failures_are_recorded_as_an_error(db_conn, incidents, monkeypatch):
    def down(conn, incident_id, user_id, propose=True):
        raise OllamaError("Cannot reach Ollama")

    monkeypatch.setattr(runner, "diagnose", down)
    monkeypatch.setattr(evaluate.time, "sleep", lambda seconds: None)

    [row] = evaluate.evaluate(
        db_conn, incidents[:1], {"HDFS: deletion storm": LABEL}, 1, progress=print
    )

    assert row["status"] == "error"
    assert row["reason"] == "run error: Cannot reach Ollama"
