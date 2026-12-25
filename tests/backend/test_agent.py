"""Tests for the Diagnosis Agent, with a scripted fake model.

The fake model returns prepared replies in order: tool calls first, then
the JSON write-up. Every search gets the same embedding, which points the
same way as the HDFS documents below, so it is known which sections each
search must find (and which it must not, such as the SSH runbook).
"""

import json

import pytest

from app.agent import runner, tools
from app.rag import ollama
from app.rag.ingest import to_vector
from app.rag.ollama import OllamaError
from tests.backend.conftest import TEST_PASSWORDS, login

DIAGNOSIS = (
    "DataNodes failed while writing blocks, as the WARN spike shows [RB-01]."
    " Restart the failing DataNode [RB-01]."
)
ACTION = "Restart the DataNode service on the failing host"


def direction(*positions: int) -> list[float]:
    vector = [0.0] * 768
    for position in positions:
        vector[position] = 1.0
    return vector


# doc_id, doc_type, service, title, section, embedding
CHUNKS = [
    ("RB-01", "runbook", "hdfs", "DataNode write failures", "Symptoms", direction(1)),
    # Points another way, so no search finds it; the write-up still gets it.
    ("RB-01", "runbook", "hdfs", "DataNode write failures", "Fix", direction(3)),
    ("RB-05", "runbook", "ssh", "SSH brute force", "Fix", direction(1)),
    ("RB-07", "runbook", "all", "Logging gaps", "Fix", direction(2)),
    ("PM-003", "postmortem", "hdfs", "DataNode outage", "Root cause", direction(1)),
    ("PM-003", "postmortem", "hdfs", "DataNode outage", "Timeline", direction(1, 2)),
    ("PM-010", "postmortem", "ssh", "SSH attack", "Root cause", direction(1)),
]


# Section texts that matter to a test; the others are "Text of <doc>."
TEXTS = {
    (
        "RB-01",
        "Fix",
    ): "Restart the DataNode (IncidentIQ action type `restart_service`).",
}


@pytest.fixture
def setup(client, db_conn):
    """An HDFS incident with two anomaly windows, the corpus, and a user."""
    for index, (doc_id, doc_type, service, title, section, vector) in enumerate(CHUNKS):
        db_conn.execute(
            "INSERT INTO document_chunks (doc_id, doc_type, service, title, section,"
            " chunk_index, content, content_hash, embedding)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, 'hash', %s::vector)",
            (
                doc_id,
                doc_type,
                service,
                title,
                section,
                index,
                f"{doc_id}: {title}\nSection: {section}\n\n"
                + TEXTS.get((doc_id, section), f"Text of {doc_id}."),
                to_vector(vector),
            ),
        )
    incident_id = db_conn.execute(
        "INSERT INTO incidents (title, service, severity)"
        " VALUES ('HDFS: spike in write failures', 'hdfs', 'P1') RETURNING id"
    ).fetchone()["id"]
    template_ids = []
    for number, (template, score) in enumerate(
        [("Receiving block <*>", 12.0), ("writeBlock <*> received exception", 80.0)]
    ):
        template_id = db_conn.execute(
            "INSERT INTO log_templates (service, pipeline_template_id, template, level)"
            " VALUES ('hdfs', %s, %s, 'WARN') RETURNING id",
            (number, template),
        ).fetchone()["id"]
        anomaly_id = db_conn.execute(
            "INSERT INTO anomalies (template_id, incident_id, window_start, window_end,"
            " observed_count, expected_count, score) VALUES (%s, %s,"
            " '2008-11-10 10:00+00', '2008-11-10 10:05+00', 120, 3.5, %s)"
            " RETURNING id",
            (template_id, incident_id, score),
        ).fetchone()["id"]
        for line_no in (1, 2):
            db_conn.execute(
                "INSERT INTO log_samples (anomaly_id, line_no, logged_at, level,"
                " component, message) VALUES (%s, %s, %s, 'WARN', 'dfs.DataNode', %s)",
                (
                    anomaly_id,
                    line_no,
                    f"2008-11-10 10:00:0{line_no}+00",
                    f"{template} line {line_no}",
                ),
            )
        template_ids.append(template_id)
    user_id = db_conn.execute(
        "SELECT id FROM users WHERE username = 'engineer'"
    ).fetchone()["id"]
    db_conn.commit()
    # template_ids[1] is the strongest template (score 80).
    return {
        "incident_id": incident_id,
        "user_id": user_id,
        "template_ids": template_ids,
    }


def call(name: str, **arguments) -> dict:
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"function": {"name": name, "arguments": arguments}}],
    }


def say(text: str) -> dict:
    return {"role": "assistant", "content": text}


def write_up(
    citations=("RB-01",),
    action_type="restart_service",
    action=ACTION,
    diagnosis=DIAGNOSIS,
) -> dict:
    return say(
        json.dumps(
            {
                "diagnosis": diagnosis,
                "citations": list(citations),
                "action_type": action_type,
                "action": action,
            }
        )
    )


GOOD_INVESTIGATION = [
    call("get_incident"),
    call("get_log_samples"),  # no ids: falls back to the strongest templates
    call("search_runbooks", query="DataNode write failures"),
    call("find_similar_incidents", text="DataNode write failures"),
    say("The DataNode is failing to write blocks."),
]


class FakeModel:
    """Returns the given replies in order (the last one repeats)."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, messages, tools=None, response_format=None, max_tokens=512):
        self.calls.append(
            {
                "messages": list(messages),
                "tools": tools,
                "format": response_format,
                "max_tokens": max_tokens,
            }
        )
        return self.replies[min(len(self.calls), len(self.replies)) - 1]


@pytest.fixture
def model(monkeypatch):
    def script(*replies):
        fake = FakeModel(*replies)
        monkeypatch.setattr(ollama, "chat_message", fake)
        monkeypatch.setattr(ollama, "embed", lambda texts: [direction(1)])
        return fake

    return script


def tool_steps(run):
    return [step for step in run["trace"] if step["kind"] == "tool"]


def test_the_agent_has_only_read_only_tools():
    # The four tools the brief names; none of them can change anything.
    assert tools.TOOL_NAMES == [
        "get_incident",
        "get_log_samples",
        "search_runbooks",
        "find_similar_incidents",
    ]


def test_a_full_run_gives_a_cited_diagnosis_and_a_pending_action(db_conn, setup, model):
    fake = model(*GOOD_INVESTIGATION, write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    assert run["status"] == "completed"
    assert run["recommendation"] == DIAGNOSIS
    assert {c["doc_id"] for c in run["citations"]} == {"RB-01"}
    assert [s["tool"] for s in tool_steps(run)] == [
        "get_incident",
        "get_log_samples",
        "search_runbooks",
        "find_similar_incidents",
        "search_runbooks",  # the agent's own search of the strongest patterns
    ]
    assert run["step_count"] == 5
    [action] = run["actions"]
    assert action["status"] == "pending"
    assert action["agent_run_id"] == run["id"]
    assert action["action_type"] == "restart_service"
    assert ACTION in action["description"]
    # The write-up was limited to the sources the searches returned.
    schema = fake.calls[-1]["format"]
    assert schema["properties"]["citations"]["items"]["enum"] == ["RB-01", "PM-003"]


def test_the_trace_records_every_step_with_arguments_and_timing(db_conn, setup, model):
    model(*GOOD_INVESTIGATION, write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    kinds = [step["kind"] for step in run["trace"]]
    assert kinds[0] == "start" and kinds[-1] == "propose"
    assert "write_up" in kinds
    search = tool_steps(run)[2]
    assert search["arguments"] == {"query": "DataNode write failures"}
    assert search["result"]["results"][0]["doc_id"] == "RB-01"
    assert all("duration_ms" in step for step in tool_steps(run))


def test_searches_only_see_the_incidents_service_and_matching_sections(
    db_conn, setup, model
):
    model()
    ctx = tools.Context(
        conn=db_conn, incident=runner.get_incident(db_conn, setup["incident_id"])
    )

    runbooks = tools.run_tool(ctx, "search_runbooks", {"query": "write failures"})
    similar = tools.run_tool(ctx, "find_similar_incidents", {"query": "outage"})

    # RB-05 and PM-010 are SSH; RB-07 points another way (below the threshold).
    assert [r["doc_id"] for r in runbooks["results"]] == ["RB-01"]
    # PM-003 has two matching sections but is listed once, with its best one.
    assert [r["doc_id"] for r in similar["results"]] == ["PM-003"]


def context(db_conn, setup):
    return tools.Context(
        conn=db_conn, incident=runner.get_incident(db_conn, setup["incident_id"])
    )


def test_get_incident_lists_the_templates_strongest_first(db_conn, setup):
    result = tools.run_tool(context(db_conn, setup), "get_incident", {})

    assert result["anomaly_windows"] == 2
    assert [t["template_id"] for t in result["templates"]] == [
        setup["template_ids"][1],
        setup["template_ids"][0],
    ]
    assert result["templates"][0]["template"] == "writeBlock <*> received exception"


def test_get_incident_refuses_another_incident(db_conn, setup):
    ctx = context(db_conn, setup)

    with pytest.raises(tools.ToolError, match="investigates incident"):
        tools.run_tool(ctx, "get_incident", {"id": 9999})
    # Its own id, even written as text, is fine.
    assert tools.run_tool(ctx, "get_incident", {"id": str(setup["incident_id"])})


def test_get_log_samples_returns_real_lines_of_the_asked_templates(db_conn, setup):
    strong = setup["template_ids"][1]

    result = tools.run_tool(
        context(db_conn, setup), "get_log_samples", {"template_ids": [strong]}
    )

    [template] = result["templates"]
    assert template["template_id"] == strong
    line = "2008-11-10 10:00:0{} WARN dfs.DataNode: writeBlock <*> received exception"
    assert template["lines"] == [line.format(1) + " line 1", line.format(2) + " line 2"]
    assert "note" not in result


@pytest.mark.parametrize(
    "arguments", [{"template_ids": "{0}"}, {"template_ids": ["{0}"]}, {"ids": "{0}"}]
)
def test_get_log_samples_accepts_ids_written_as_text(db_conn, setup, arguments):
    strong = setup["template_ids"][1]
    arguments = {
        key: (
            [v.format(strong) for v in value]
            if isinstance(value, list)
            else value.format(strong)
        )
        for key, value in arguments.items()
    }

    result = tools.run_tool(context(db_conn, setup), "get_log_samples", arguments)

    assert [t["template_id"] for t in result["templates"]] == [strong]


def test_get_log_samples_without_this_incidents_ids_shows_the_strongest(db_conn, setup):
    result = tools.run_tool(
        context(db_conn, setup), "get_log_samples", {"template_ids": [9999]}
    )

    assert [t["template_id"] for t in result["templates"]] == [
        setup["template_ids"][1],
        setup["template_ids"][0],
    ]
    assert "showing its two strongest templates" in result["note"]


def test_the_incident_detail_api_shows_the_sample_lines(client, setup):
    headers = login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])

    detail = client.get(f"/incidents/{setup['incident_id']}", headers=headers).json()

    samples = detail["anomalies"][0]["samples"]
    assert [s["line_no"] for s in samples] == [1, 2]
    assert samples[0]["message"] == "Receiving block <*> line 1"
    assert detail["anomalies"][0]["template_id"] == setup["template_ids"][0]


def test_the_write_up_format_has_an_upper_limit_on_every_field():
    schema = runner.write_up_schema(["RB-03", "PM-005"], ["rollback", "other"])

    fields = schema["properties"]
    assert fields["diagnosis"]["maxLength"] == runner.MAX_DIAGNOSIS_CHARS
    assert fields["action"]["maxLength"] == runner.MAX_ACTION_CHARS
    # A looping list of citations stops after one per source.
    assert fields["citations"]["maxItems"] == 2
    assert fields["citations"]["items"]["enum"] == ["RB-03", "PM-005"]


def test_every_model_call_has_a_reply_length_limit(db_conn, setup, model):
    fake = model(*GOOD_INVESTIGATION, write_up())

    runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    limits = [call["max_tokens"] for call in fake.calls]
    assert limits[:-1] == [runner.INVESTIGATE_TOKENS] * (len(fake.calls) - 1)
    assert limits[-1] == runner.WRITE_UP_TOKENS


def test_the_write_up_gets_the_fix_section_of_the_best_runbook(db_conn, setup, model):
    fake = model(*GOOD_INVESTIGATION, write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    prompt = fake.calls[-1]["messages"][1]["content"]
    assert "How to fix it, from the best-matching runbook (RB-01)" in prompt
    assert "[RB-01] DataNode write failures, section Fix" in prompt
    [context] = [s for s in run["trace"] if s["kind"] == "context"]
    assert context["doc_id"] == "RB-01" and context["sections"] == ["Fix"]
    assert context["allowed_action_types"] == ["restart_service", "other"]
    assert {"RB-01": ["Symptoms", "Fix"]} == {
        "RB-01": [c["section"] for c in run["citations"] if c["doc_id"] == "RB-01"]
    }


def test_a_citation_the_searches_never_returned_is_dropped(db_conn, setup, model):
    model(*GOOD_INVESTIGATION, write_up(citations=["RB-99", "PM-003"]))

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    cited = {c["doc_id"] for c in run["citations"]}
    assert "RB-99" not in cited
    assert "PM-003" in cited


def test_a_diagnosis_citing_only_postmortems_also_cites_the_runbook(
    db_conn, setup, model
):
    model(*GOOD_INVESTIGATION, write_up(citations=["PM-003"]))

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    assert {c["doc_id"] for c in run["citations"]} == {"PM-003", "RB-01"}
    assert any(
        s["kind"] == "guard"
        and s["message"].startswith("No runbook cited; added RB-01")
        for s in run["trace"]
    )


def test_without_any_valid_citation_the_best_source_is_cited(db_conn, setup, model):
    model(*GOOD_INVESTIGATION, write_up(citations=["RB-99"]))

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    assert {c["doc_id"] for c in run["citations"]} == {"RB-01"}
    assert any(
        step["kind"] == "guard" and "No valid citation" in step["message"]
        for step in run["trace"]
    )


def test_an_agent_that_never_searches_is_nudged_then_searched_for(
    db_conn, setup, model
):
    model(say("It is a disk problem."), say("Still a disk problem."), write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    guards = [s for s in run["trace"] if s["kind"] == "guard"]
    assert guards[0]["message"] == runner.nudge(
        ["search_runbooks", "find_similar_incidents"]
    )
    search, similar = tool_steps(run)
    assert (search["tool"], similar["tool"]) == (
        "search_runbooks",
        "find_similar_incidents",
    )
    assert search["auto"] is True and similar["auto"] is True
    assert run["status"] == "completed"
    assert {c["doc_id"] for c in run["citations"]} == {"RB-01"}


def test_the_strongest_log_patterns_are_always_searched(db_conn, setup, model):
    model(*GOOD_INVESTIGATION, write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    last = tool_steps(run)[-1]
    assert last["tool"] == "search_runbooks"
    assert last["auto"] is True
    assert last["reason"] == runner.EVIDENCE_REASON
    # Strongest template first, as the runbooks write it in their symptoms.
    assert last["arguments"]["query"] == (
        "writeBlock <*> received exception; Receiving block <*>"
    )


def test_the_reminder_names_only_the_search_still_missing(db_conn, setup, model):
    model(
        call("search_runbooks", query="DataNode write failures"),
        say("Done."),
        call("find_similar_incidents", text="DataNode write failures"),
        say("Done."),
        write_up(),
    )

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    [guard] = [s for s in run["trace"] if s["kind"] == "guard"]
    assert guard["message"] == runner.nudge(["find_similar_incidents"])
    # The model searched for similar incidents itself, so no auto call for it.
    assert [(s["tool"], s.get("auto", False)) for s in tool_steps(run)] == [
        ("search_runbooks", False),
        ("find_similar_incidents", False),
        ("search_runbooks", True),
    ]


def test_the_step_limit_stops_the_tool_calls(db_conn, setup, model, monkeypatch):
    monkeypatch.setattr(runner, "AGENT_MAX_STEPS", 3)
    model(call("get_incident"), call("get_incident"), call("get_incident"), write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    steps = tool_steps(run)
    # 3 calls by the model, then the agent's own two searches.
    assert [s["tool"] for s in steps] == ["get_incident"] * 3 + [
        "search_runbooks",
        "find_similar_incidents",
    ]
    assert any("Step limit reached" in s.get("message", "") for s in run["trace"])
    assert run["status"] == "completed"


def test_an_unknown_tool_is_reported_back_to_the_model(db_conn, setup, model):
    fake = model(call("approve_action", action_id=1), *GOOD_INVESTIGATION, write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    first = tool_steps(run)[0]
    assert first["tool"] == "approve_action"
    assert "Unknown tool" in first["result"]["error"]
    assert "Unknown tool" in fake.calls[1]["messages"][-1]["content"]
    assert run["status"] == "completed"


def test_a_tool_call_written_as_text_is_understood(db_conn, setup, model):
    model(
        say(
            '<tool_call>{"name": "search_runbooks", "arguments":'
            ' {"query": "DataNode write failures"}}</tool_call>'
        ),
        say("Done."),
        say("Done."),
        write_up(),
    )

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    first = tool_steps(run)[0]
    assert first["tool"] == "search_runbooks"
    assert first["arguments"] == {"query": "DataNode write failures"}
    assert "auto" not in first


def test_an_unusable_write_up_is_sent_back_with_what_was_wrong(db_conn, setup, model):
    fake = model(*GOOD_INVESTIGATION, say("not json"), write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    assert run["status"] == "completed"
    first, second = [s for s in run["trace"] if s["kind"] == "write_up"]
    assert (first["valid"], second["valid"]) == (False, True)
    assert first["problem"] == "the reply was not valid JSON"
    assert first["reply"] == "not json"
    # The retry is not the same request again: the model sees its reply
    # and the problem, so temperature 0 does not repeat the same answer.
    retry = fake.calls[-1]["messages"]
    assert retry[-2] == {"role": "assistant", "content": "not json"}
    assert "the reply was not valid JSON" in retry[-1]["content"]


def test_an_action_that_is_too_short_is_sent_back(db_conn, setup, model):
    model(*GOOD_INVESTIGATION, write_up(action="N/A"), write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    first = next(s for s in run["trace"] if s["kind"] == "write_up")
    assert first["problem"] == "the action was shorter than 10 characters"
    assert run["status"] == "completed"


def test_only_action_types_the_runbook_names_are_allowed(db_conn, setup, model):
    fake = model(*GOOD_INVESTIGATION, write_up(action_type="rollback"))

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    schema = fake.calls[-1]["format"]
    assert schema["properties"]["action_type"]["enum"] == ["restart_service", "other"]
    assert (
        "Allowed action types: restart_service, other."
        in (fake.calls[-1]["messages"][1]["content"])
    )
    # RB-01 never says to roll anything back, so rollback becomes other.
    assert run["actions"][0]["action_type"] == "other"


def test_allowed_action_types_come_from_the_fix_sections():
    chunks = [
        {"content": "Roll back the change (IncidentIQ action type `rollback`)."},
        {"content": "Stop the job. (IncidentIQ action type `delete_all`)"},
    ]

    assert tools.allowed_action_types(chunks) == ["rollback", "other"]
    assert tools.allowed_action_types([]) == ["other"]


# A diagnosis that copies the sources until the length limit stops it.
CUT_OFF = (
    "The DataNode cannot write blocks to its disk [RB-01]. "
    + "RB-01 DataNode write failures, section Symptoms: the DataNode logs " * 40
)[: runner.MAX_DIAGNOSIS_CHARS]


def test_a_cut_off_diagnosis_is_sent_back_once(db_conn, setup, model):
    fake = model(*GOOD_INVESTIGATION, write_up(diagnosis=CUT_OFF), write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    first, second = [s for s in run["trace"] if s["kind"] == "write_up"]
    assert (first["valid"], second["valid"]) == (False, True)
    assert first["problem"] == runner.CUT_OFF_PROBLEM
    assert runner.CUT_OFF_PROBLEM in fake.calls[-1]["messages"][-1]["content"]
    assert run["recommendation"] == DIAGNOSIS


def test_a_second_cut_off_diagnosis_keeps_its_whole_sentences(db_conn, setup, model):
    model(*GOOD_INVESTIGATION, write_up(diagnosis=CUT_OFF))

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    assert run["status"] == "completed"
    assert (
        run["recommendation"] == "The DataNode cannot write blocks to its disk [RB-01]."
    )
    assert any(
        s["kind"] == "guard" and "last whole sentence" in s["message"]
        for s in run["trace"]
    )


def test_last_whole_sentence_ignores_dots_inside_addresses():
    text = "Block deletion storm [RB-03]. Lines from 10.250.13.240 show it. The spike in 10.25"
    assert runner.last_whole_sentence(text) == (
        "Block deletion storm [RB-03]. Lines from 10.250.13.240 show it."
    )
    assert runner.last_whole_sentence("It was deleted. [RB-03] Then it") == (
        "It was deleted. [RB-03]"
    )
    assert runner.last_whole_sentence("no sentence end here") == "no sentence end here"


def test_two_unusable_write_ups_fail_the_run_without_an_action(db_conn, setup, model):
    model(*GOOD_INVESTIGATION, say('{"diagnosis": "short"}'))

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    assert run["status"] == "failed"
    assert run["actions"] == []
    assert run["finished_at"] is not None


def test_a_run_over_the_time_limit_stops_as_timed_out(
    db_conn, setup, model, monkeypatch
):
    monkeypatch.setattr(runner, "AGENT_TIMEOUT_SECONDS", -1)
    model(*GOOD_INVESTIGATION, write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    assert run["status"] == "timed_out"
    assert run["actions"] == []
    assert run["trace"][-1]["kind"] == "stop"


def test_the_api_runs_the_agent_and_returns_the_trace(client, setup, model):
    model(*GOOD_INVESTIGATION, write_up())
    headers = login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])

    created = client.post(
        f"/incidents/{setup['incident_id']}/diagnose", headers=headers
    )
    run_id = created.json()["id"]
    read = client.get(f"/agent-runs/{run_id}", headers=headers)
    listed = client.get(
        f"/incidents/{setup['incident_id']}/agent-runs", headers=headers
    )

    assert created.status_code == 201
    assert created.json()["actions"][0]["status"] == "pending"
    assert read.json()["trace"] == created.json()["trace"]
    assert [run["id"] for run in listed.json()] == [run_id]


def test_starting_a_run_is_audited(client, db_conn, setup, model):
    model(*GOOD_INVESTIGATION, write_up())

    run = runner.diagnose(db_conn, setup["incident_id"], setup["user_id"])

    rows = db_conn.execute(
        "SELECT action, entity_type FROM audit_log ORDER BY id"
    ).fetchall()
    assert {"action": "start", "entity_type": "agent_run"} in rows
    assert {"action": "propose", "entity_type": "remediation_action"} in rows
    assert run["actions"][0]["status"] == "pending"


def test_an_unreachable_model_gives_503_and_a_failed_run(
    client, db_conn, setup, monkeypatch
):
    def down(*args, **kwargs):
        raise OllamaError("Cannot reach Ollama")

    monkeypatch.setattr(ollama, "chat_message", down)
    headers = login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])

    response = client.post(
        f"/incidents/{setup['incident_id']}/diagnose", headers=headers
    )

    assert response.status_code == 503
    status = db_conn.execute("SELECT status FROM agent_runs").fetchone()["status"]
    assert status == "failed"


def test_unknown_incident_or_run_gives_404(client, setup):
    headers = login(client, "engineer", TEST_PASSWORDS["SEED_ENGINEER_PASSWORD"])

    assert client.post("/incidents/9999/diagnose", headers=headers).status_code == 404
    assert client.get("/agent-runs/9999", headers=headers).status_code == 404


def test_the_agent_needs_a_login(client, setup):
    response = client.post(f"/incidents/{setup['incident_id']}/diagnose")

    assert response.status_code == 401


def test_an_evaluation_run_records_the_action_without_saving_it(db_conn, setup, model):
    model(*GOOD_INVESTIGATION, write_up())

    run = runner.diagnose(
        db_conn, setup["incident_id"], setup["user_id"], propose=False
    )

    assert run["status"] == "completed"
    assert run["actions"] == []
    last = run["trace"][-1]
    assert last["kind"] == "propose" and last["saved"] is False
    assert last["action_type"] == "restart_service"
    assert last["action"] == ACTION
    count = db_conn.execute("SELECT count(*) AS n FROM remediation_actions")
    assert count.fetchone()["n"] == 0
