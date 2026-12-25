"""The Diagnosis Agent (FR-M07): investigate an incident with tools, write a
cited diagnosis, and propose a fix that a person must approve.

One run has three parts:

1. Investigate. The model gets the four tools (app/agent/tools.py) and
   calls them one at a time, choosing what to search for. Each tool call
   is one step, and the model may make at most AGENT_MAX_STEPS of them.
   Guard rails (marked "auto" in the trace):
   - If the model wants to stop before it has used both searches, it is
     reminded once. A search it still skipped, the agent runs itself.
   - The agent always searches the runbooks with the incident's strongest
     log patterns too. A small model can misread the evidence and search
     for the wrong problem; in the first real run it searched "block
     serving exceptions" for a block deletion storm and missed RB-03.
2. Write up. One last call with a JSON schema: the model must return a
   diagnosis, at least one citation, an action type and an action. It
   also gets the Mitigate and Fix sections of the best-matching runbook,
   so the proposed action is the one that runbook recommends, and may
   only use an action type those sections name (or other). If the reply
   is unusable, the model is told what was wrong and asked once more.
   The citations must be chosen from the sections the searches returned,
   so the model cannot cite a document it never saw (AC-03).
3. Propose. The action is saved as pending, linked to this run, through
   the normal actions service. A person must approve it (AC-04); none of
   the agent's tools can approve or execute anything.

Every step is saved to agent_runs.trace as it happens (AC-13): what the
model said, which tool it called with which arguments, a short result,
and how long it took.
"""

import json
import re
import time
from datetime import UTC, datetime

import psycopg

from app.agent import tools
from app.config import AGENT_MAX_STEPS, AGENT_TIMEOUT_SECONDS, OLLAMA_CHAT_MODEL
from app.rag import ollama
from app.rag.ollama import OllamaError
from app.services import actions, agent_runs
from app.services.incidents import get_incident

INVESTIGATE_PROMPT = """You are the IncidentIQ Diagnosis Agent. You investigate one IT incident by calling tools.
Tools:
- get_incident: the incident and its unusual log templates, each with a template_id.
- get_log_samples: real log lines of the templates you name by template_id.
- search_runbooks: runbook sections that match a short description of the problem.
- find_similar_incidents: past postmortems that match a short description of the problem.
Work like this:
1. Call get_incident, then get_log_samples with the template_ids of the strongest templates.
2. Call search_runbooks with the main problem in a few words, for example "DataNode write failures".
3. Call find_similar_incidents with the same kind of description.
4. Call one tool at a time. When you have the evidence, stop calling tools and reply with one sentence: the likely cause.
Use only what the tools return."""


def nudge(missing: list[str]) -> str:
    return (
        f"You have not called {' and '.join(missing)} yet. Call {missing[0]}"
        " now with the main problem in a few words."
    )


EVIDENCE_REASON = (
    "Always search the strongest log patterns too, so a wrong or vague query"
    " cannot hide the matching runbook."
)

WRITE_UP_PROMPT = """You write the final diagnosis of an IT incident for an on-call engineer.
Use only the incident, the log evidence and the sources below. Never add outside knowledge.
Return JSON with these fields:
- diagnosis: 2 to 4 sentences: the likely cause, the log evidence that shows it, and how to fix it. After each sentence, put only the ID of its source in square brackets, for example [RB-01]. Do not copy source titles or section names into the text.
- citations: the IDs of the sources you used (at least one).
- action_type: one of the allowed action types listed at the end. Use restart_service only if the source says to restart something, rollback only if it says to roll a change back, otherwise other.
- action: one full sentence with the fix from the Mitigate or Fix section of the best-matching runbook. A person approves it before anything runs.
Prefer the sources whose symptoms name the same log patterns as the evidence."""

NO_SOURCES_PROMPT = """You write the final diagnosis of an IT incident for an on-call engineer.
No runbook or postmortem matched this incident. Use only the incident and the log evidence below.
Return JSON with these fields:
- diagnosis: 2 to 3 sentences: say that no runbook covers this incident, and describe the log evidence.
- citations: an empty list.
- action_type: other.
- action: one sentence proposing a manual investigation of the strongest log pattern."""

MAX_SOURCES = 6  # sections given to the write-up, best first
# Reply length limits in tokens (about 3/4 of a word each). A tool call or
# a one-sentence summary fits easily in 384; the JSON write-up is about
# 150 to 300 tokens. See ollama.chat_message for why the limit matters.
INVESTIGATE_TOKENS = 384
WRITE_UP_TOKENS = 768
# Upper limits inside the JSON format. Ollama will not let the model write
# past them, so a reply that starts looping (the same citations again and
# again, or copied source text) is closed off and still valid JSON.
MAX_DIAGNOSIS_CHARS = 1000
MAX_ACTION_CHARS = 300
MIN_DIAGNOSIS = 20  # characters; a shorter diagnosis is sent back to the model
# A diagnosis this close to MAX_DIAGNOSIS_CHARS was cut off by the limit,
# usually because the model copied the sources instead of writing 2 to 4
# sentences. It is sent back once; if the retry is cut off too, it is kept
# up to its last whole sentence, so no one reads half a sentence.
CUT_OFF_MARGIN = 10
CUT_OFF_PROBLEM = (
    "the diagnosis was cut off at the length limit because it repeated the"
    " sources; write 2 to 4 short sentences in your own words"
)
MIN_ACTION = 10  # characters; "N/A" or "" is not an action


class AgentTimeout(Exception):
    """The run took longer than AGENT_TIMEOUT_SECONDS."""


class AgentFailed(Exception):
    """The model did not produce a usable diagnosis."""


class Trace:
    """The run's steps, saved to the database after every new step."""

    def __init__(self, conn: psycopg.Connection, run_id: int):
        self.conn, self.run_id = conn, run_id
        self.steps: list[dict] = []
        self.tool_steps = 0  # tool calls so far: the number the step limit counts

    def add(self, kind: str, **details) -> None:
        if kind == "tool":
            self.tool_steps += 1
            details = {"step": self.tool_steps, **details}
        self.steps.append(
            {"kind": kind, **details, "at": datetime.now(UTC).isoformat()}
        )
        agent_runs.save_trace(self.conn, self.run_id, self.steps, self.tool_steps)


def milliseconds(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


def check_time(deadline: float) -> None:
    if time.monotonic() > deadline:
        raise AgentTimeout(f"The run took longer than {AGENT_TIMEOUT_SECONDS:g} s")


def text_tool_calls(content: str) -> list[dict]:
    """Tool calls written as JSON text instead of in "tool_calls".

    Small models sometimes write {"name": "get_incident", "arguments": {}}
    in their reply text. Any such object naming a real tool counts.
    """
    decoder, calls = json.JSONDecoder(), []
    position = content.find("{")
    while position != -1:
        try:
            value, end = decoder.raw_decode(content, position)
        except json.JSONDecodeError:
            position = content.find("{", position + 1)
            continue
        if isinstance(value, dict) and value.get("name") in tools.TOOL_NAMES:
            arguments = value.get("arguments") or value.get("parameters") or {}
            calls.append({"function": {"name": value["name"], "arguments": arguments}})
        position = content.find("{", end)
    return calls


def name_and_arguments(call: dict) -> tuple[str, dict]:
    function = call.get("function") or {}
    arguments = function.get("arguments") or {}
    if isinstance(arguments, str):  # some versions send the arguments as text
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            arguments = {"query": arguments}
    return str(function.get("name", "")), arguments if isinstance(
        arguments, dict
    ) else {}


def call_tool(ctx: tools.Context, trace: Trace, name: str, arguments: dict, **extra):
    """Run one tool, record it in the trace, and return its result.

    A wrong tool name or bad arguments become an error result, so the model
    can correct itself instead of the run failing.
    """
    start = time.perf_counter()
    try:
        result = tools.run_tool(ctx, name, arguments)
    except tools.ToolError as error:
        result = {"error": str(error)}
    trace.add(
        "tool",
        tool=name,
        arguments=arguments,
        result=tools.summary(name, result),
        duration_ms=milliseconds(start),
        **extra,
    )
    return result


def investigate(ctx: tools.Context, trace: Trace, deadline: float) -> None:
    """Let the model call tools until it stops or reaches the step limit."""
    incident = ctx.incident
    messages = [
        {"role": "system", "content": INVESTIGATE_PROMPT},
        {
            "role": "user",
            "content": f"Investigate incident {incident['id']}: {incident['title']}"
            f" (service {incident['service']}, severity {incident['severity']}).",
        },
    ]
    nudged = False
    while trace.tool_steps < AGENT_MAX_STEPS:
        check_time(deadline)
        start = time.perf_counter()
        reply = ollama.chat_message(
            messages, tools=tools.TOOLS, max_tokens=INVESTIGATE_TOKENS
        )
        content = reply.get("content") or ""
        calls = reply.get("tool_calls") or text_tool_calls(content)
        trace.add(
            "model",
            content=content[:500],
            tool_calls=[name_and_arguments(call)[0] for call in calls],
            duration_ms=milliseconds(start),
        )
        messages.append(
            {
                "role": "assistant",
                "content": content,
                "tool_calls": reply.get("tool_calls") or [],
            }
        )
        if not calls:
            missing = missing_searches(ctx)
            if not missing or nudged:
                break
            nudged = True
            trace.add("guard", message=nudge(missing))
            messages.append({"role": "user", "content": nudge(missing)})
            continue
        for call in calls:
            if trace.tool_steps >= AGENT_MAX_STEPS:
                break
            check_time(deadline)
            name, arguments = name_and_arguments(call)
            result = call_tool(ctx, trace, name, arguments)
            messages.append(
                {"role": "tool", "tool_name": name, "content": tools.to_json(result)}
            )
    else:
        trace.add(
            "guard",
            message=f"Step limit reached ({AGENT_MAX_STEPS} tool calls);"
            " moving on to the write-up.",
        )

    query = evidence_query(incident)
    check_time(deadline)
    call_tool(
        ctx,
        trace,
        "search_runbooks",
        {"query": query},
        auto=True,
        reason=EVIDENCE_REASON,
    )
    if not ctx.searched_similar:
        check_time(deadline)
        call_tool(
            ctx,
            trace,
            "find_similar_incidents",
            {"query": query},
            auto=True,
            reason="The model did not look for similar past incidents.",
        )


def missing_searches(ctx: tools.Context) -> list[str]:
    done = {
        "search_runbooks": ctx.searched_runbooks,
        "find_similar_incidents": ctx.searched_similar,
    }
    return [name for name, searched in done.items() if not searched]


def evidence_query(incident: dict) -> str:
    """The two strongest log templates, as written in the runbooks' symptoms."""
    templates = list(
        dict.fromkeys(w["template"] for w in tools.strongest_windows(incident))
    )
    return "; ".join(templates[:2]) or incident["title"]


def ranked_sources(ctx: tools.Context) -> list[dict]:
    chunks = sorted(ctx.sources.values(), key=lambda c: c["similarity"], reverse=True)
    return chunks[:MAX_SOURCES]


def source_text(chunk: dict) -> str:
    return (
        f"[{chunk['doc_id']}] {chunk['title']}, section {chunk['section']}\n"
        f"{chunk['content'][: tools.SNIPPET_CHARS]}"
    )


def write_up_messages(
    incident: dict, sources: list[dict], fixes: list[dict], allowed: list[str]
) -> list[dict]:
    evidence = "\n".join(
        f"- [{w['level']}] {w['template']}: {w['observed']} lines against"
        f" {w['expected']} expected (score {w['score']}), from {w['window_start']}"
        for w in tools.strongest_windows(incident)
    )
    text = (
        f"Incident {incident['id']}: {incident['title']}\n"
        f"Service: {incident['service']}. Severity: {incident['severity']}."
        f" Status: {incident['status']}.\n\n"
        f"Log evidence (strongest windows first):\n{evidence or '- none'}\n"
    )
    if sources:
        text += "\nSources (best match first):\n\n" + "\n\n".join(
            source_text(chunk) for chunk in sources
        )
    if fixes:
        text += (
            f"\n\nHow to fix it, from the best-matching runbook ({fixes[0]['doc_id']}):"
            "\n\n" + "\n\n".join(source_text(chunk) for chunk in fixes)
        )
    if sources:
        text += f"\n\nAllowed action types: {', '.join(allowed)}."
    text += "\n\nWrite the JSON now."
    prompt = WRITE_UP_PROMPT if sources else NO_SOURCES_PROMPT
    return [{"role": "system", "content": prompt}, {"role": "user", "content": text}]


def best_runbook_fixes(
    ctx: tools.Context, trace: Trace, sources: list[dict]
) -> tuple[str | None, list[dict], list[str]]:
    """The best-matching runbook, its fix sections not already in sources,
    and the action types its fix sections allow."""
    runbook = next((c["doc_id"] for c in sources if c["doc_type"] == "runbook"), None)
    if runbook is None:
        return None, [], ["other"]
    all_fixes = tools.fix_sections(ctx, runbook)
    allowed = tools.allowed_action_types(all_fixes)
    shown = {(c["doc_id"], c["section"]) for c in sources}
    fixes = [c for c in all_fixes if (c["doc_id"], c["section"]) not in shown]
    trace.add(
        "context",
        doc_id=runbook,
        sections=list(dict.fromkeys(chunk["section"] for chunk in fixes)),
        allowed_action_types=allowed,
        message="Added the fix sections of the best-matching runbook; the"
        " action type must be one they name, or other.",
    )
    return runbook, fixes, allowed


def write_up_schema(doc_ids: list[str], allowed: list[str]) -> dict:
    """The JSON the write-up must return.

    Citations can only be source IDs, at most one per source, and the
    action type only one the best-matching runbook allows. Every field has
    an upper limit, so the reply always ends.
    """
    citations = (
        {
            "type": "array",
            "items": {"type": "string", "enum": doc_ids},
            "minItems": 1,
            "maxItems": len(doc_ids),
        }
        if doc_ids
        else {"type": "array", "items": {"type": "string"}, "maxItems": 0}
    )
    return {
        "type": "object",
        "properties": {
            "diagnosis": {"type": "string", "maxLength": MAX_DIAGNOSIS_CHARS},
            "citations": citations,
            "action_type": {"type": "string", "enum": allowed},
            "action": {"type": "string", "maxLength": MAX_ACTION_CHARS},
        },
        "required": ["diagnosis", "citations", "action_type", "action"],
    }


def parse_write_up(content: str, allowed: list[str]) -> tuple[dict | None, str]:
    """The write-up as a dict, or None and what is wrong with it."""
    try:
        value = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return None, "the reply was not valid JSON"
    if not isinstance(value, dict):
        return None, "the reply was not a JSON object"
    diagnosis = str(value.get("diagnosis", "")).strip()
    action = str(value.get("action", "")).strip()
    if len(diagnosis) < MIN_DIAGNOSIS:
        return None, f"the diagnosis was shorter than {MIN_DIAGNOSIS} characters"
    if len(action) < MIN_ACTION:
        return None, f"the action was shorter than {MIN_ACTION} characters"
    citations = value.get("citations")
    action_type = value.get("action_type")
    return {
        "diagnosis": diagnosis,
        "citations": [str(c) for c in citations] if isinstance(citations, list) else [],
        "action_type": action_type if action_type in allowed else "other",
        "action": action,
        "cut_off": len(diagnosis) >= MAX_DIAGNOSIS_CHARS - CUT_OFF_MARGIN,
    }, ""


def last_whole_sentence(text: str) -> str:
    """Keep text up to the end of its last whole sentence.

    A sentence ends with . ! or ? (and any [RB-01] citations after it)
    followed by a space or the end, so the dots inside an IP address or a
    class name such as dfs.FSNamesystem do not count.
    """
    ends = [m.end() for m in re.finditer(r"[.!?](?:\s*\[[^\]\s]+\])*(?=\s|$)", text)]
    return text[: ends[-1]].strip() if ends else text


def write_up(ctx: tools.Context, trace: Trace, deadline: float) -> tuple[dict, list]:
    """Ask for the final diagnosis; return it and its citations."""
    sources = ranked_sources(ctx)
    runbook, fixes, allowed = best_runbook_fixes(ctx, trace, sources)
    doc_ids = list(dict.fromkeys(chunk["doc_id"] for chunk in sources))
    schema = write_up_schema(doc_ids, allowed)
    messages = write_up_messages(ctx.incident, sources, fixes, allowed)
    result = None
    for attempt in (1, 2):
        check_time(deadline)
        start = time.perf_counter()
        content = ollama.chat_message(
            messages, response_format=schema, max_tokens=WRITE_UP_TOKENS
        ).get("content")
        result, problem = parse_write_up(content or "", allowed)
        if result and result["cut_off"] and attempt == 1:
            result, problem = None, CUT_OFF_PROBLEM
        details = (
            {"problem": problem, "reply": (content or "")[:300]} if problem else {}
        )
        trace.add(
            "write_up",
            attempt=attempt,
            valid=result is not None,
            sources=doc_ids,
            duration_ms=milliseconds(start),
            **details,
        )
        if result:
            break
        # The same messages at temperature 0 would give the same reply, so
        # the model sees its reply and what was wrong with it.
        messages = messages + [
            {"role": "assistant", "content": content or ""},
            {
                "role": "user",
                "content": f"That JSON cannot be used: {problem}. Write the"
                " whole JSON again, with every field filled in full sentences,"
                " and keep it under 150 words.",
            },
        ]
    if result is None:
        raise AgentFailed(f"The model did not return a usable diagnosis: {problem}")
    if result.pop("cut_off"):
        shorter = last_whole_sentence(result["diagnosis"])
        if len(shorter) >= MIN_DIAGNOSIS:
            result["diagnosis"] = shorter
        trace.add(
            "guard",
            message="The diagnosis was cut off at the length limit again; kept it"
            " up to its last whole sentence.",
        )

    cited = [doc for doc in dict.fromkeys(result["citations"]) if doc in doc_ids]
    if not cited and doc_ids:
        cited = [doc_ids[0]]
        trace.add(
            "guard",
            message=f"No valid citation in the write-up; cited the best-matching"
            f" source, {doc_ids[0]}.",
        )
    runbook_cited = any(
        chunk["doc_type"] == "runbook" and chunk["doc_id"] in cited for chunk in sources
    )
    if runbook and not runbook_cited:
        # The proposed action comes from this runbook's fix sections, so the
        # diagnosis must cite it (AC-03: every diagnosis cites a runbook).
        cited.append(runbook)
        trace.add(
            "guard",
            message=f"No runbook cited; added {runbook}, whose fix sections the"
            " proposed action follows.",
        )
    citations = [
        {key: chunk[key] for key in ("doc_id", "doc_type", "title", "section")}
        for chunk in sources + fixes
        if chunk["doc_id"] in cited
    ]
    return result, citations


def diagnose(
    conn: psycopg.Connection, incident_id: int, user_id: int, propose: bool = True
) -> dict:
    """Run the agent on one incident and return the saved run.

    propose=False is for evaluations: the run and its trace are saved as
    usual, and the trace records the action the agent would propose, but
    no action is saved, so the approval queue does not fill with tests.

    Raises NotFoundError for an unknown incident and OllamaError when the
    model cannot be reached (the run is then saved as failed).
    """
    incident = get_incident(conn, incident_id)
    run_id = agent_runs.create_run(conn, incident_id, user_id)
    trace = Trace(conn, run_id)
    deadline = time.monotonic() + AGENT_TIMEOUT_SECONDS
    ctx = tools.Context(conn=conn, incident=incident)
    trace.add(
        "start",
        incident_id=incident_id,
        model=OLLAMA_CHAT_MODEL,
        max_steps=AGENT_MAX_STEPS,
        timeout_seconds=AGENT_TIMEOUT_SECONDS,
    )

    def stop(status: str, message: str) -> None:
        trace.add("stop", status=status, message=message)
        agent_runs.finish_run(conn, run_id, status, trace.steps, trace.tool_steps)

    try:
        investigate(ctx, trace, deadline)
        result, citations = write_up(ctx, trace, deadline)
    except AgentTimeout as error:
        stop("timed_out", str(error))
        return agent_runs.get_run(conn, run_id)
    except AgentFailed as error:
        stop("failed", str(error))
        return agent_runs.get_run(conn, run_id)
    except OllamaError as error:
        stop("failed", str(error))
        raise

    if propose:
        action = actions.propose_action(
            conn,
            user_id,
            incident_id,
            result["action_type"],
            f"{result['action']} (proposed by the Diagnosis Agent, run {run_id})"[
                :1000
            ],
            agent_run_id=run_id,
        )
        trace.add(
            "propose",
            action_id=action["id"],
            action_type=result["action_type"],
            status="pending",
            message="Waiting for an approver; the agent cannot approve or execute.",
        )
    else:
        trace.add(
            "propose",
            saved=False,
            action_type=result["action_type"],
            action=result["action"],
            message="Evaluation run: the action is recorded here, not saved.",
        )
    agent_runs.finish_run(
        conn,
        run_id,
        "completed",
        trace.steps,
        trace.tool_steps,
        recommendation=result["diagnosis"],
        citations=citations,
    )
    return agent_runs.get_run(conn, run_id)
