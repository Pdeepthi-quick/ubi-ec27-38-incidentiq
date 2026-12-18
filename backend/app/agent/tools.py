"""The Diagnosis Agent's four tools, as the brief names them (FR-M07, FR-G01):

  get_incident(id)                 the incident and its unusual log templates
  get_log_samples(template_ids)    real log lines of those templates
  search_runbooks(query)           runbook sections that match the problem
  find_similar_incidents(text)     past postmortems that match the problem

All four only read data. The agent has no tool that approves, executes or
changes anything; its one write is the pending action it proposes at the
end, through the same service the API uses, so a person must still
approve it (AC-04).

The tools are tied to the incident under investigation: get_incident
refuses another id, get_log_samples only returns lines from this
incident's anomaly windows, and both searches only look at documents for
the incident's service (plus documents for "all"). A small model
therefore cannot drift to another incident or service.

Every result is kept short (a few sections, at most 500 characters each),
so a whole investigation fits in the model's 4096-token context.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import UTC

import psycopg
from psycopg.rows import dict_row

from app.config import RAG_MIN_SIMILARITY
from app.rag import ollama
from app.rag.retrieval import search

MAX_EVIDENCE = 8  # anomaly windows shown, strongest first
MAX_TEMPLATES = 5  # templates listed by get_incident, strongest first
SAMPLE_TEMPLATES = 3  # templates get_log_samples returns lines for at most
SAMPLES_PER_TEMPLATE = 3
SAMPLE_CHARS = 200
RUNBOOK_RESULTS = 3  # runbook sections per search
SIMILAR_RESULTS = 3  # postmortems per search
SNIPPET_CHARS = 500


def _tool(name: str, description: str, parameters: dict, required: list) -> dict:
    """One tool in the format Ollama expects."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": parameters,
                "required": required,
            },
        },
    }


PROBLEM = "The problem in a few words, e.g. 'DataNode write failures'"

TOOLS = [
    _tool(
        "get_incident",
        "The incident under investigation: title, service, severity, status,"
        " and its unusual log templates (template_id, text, how far above"
        " normal), strongest first.",
        {"id": {"type": "integer", "description": "The incident id"}},
        [],
    ),
    _tool(
        "get_log_samples",
        "Real log lines of some templates from this incident's anomaly windows.",
        {
            "template_ids": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "template_id values from get_incident",
            }
        },
        ["template_ids"],
    ),
    _tool(
        "search_runbooks",
        "Runbook sections (symptoms, diagnosis, fix) that match a short"
        " description of the problem.",
        {"query": {"type": "string", "description": PROBLEM}},
        ["query"],
    ),
    _tool(
        "find_similar_incidents",
        "Past incidents (postmortems) that match a short description of the"
        " problem, with their cause and resolution.",
        {"text": {"type": "string", "description": PROBLEM}},
        ["text"],
    ),
]
TOOL_NAMES = [tool["function"]["name"] for tool in TOOLS]


class ToolError(Exception):
    """The model asked for a tool that does not exist, or gave bad arguments."""


@dataclass
class Context:
    """What the tools need, and what they found during one run."""

    conn: psycopg.Connection
    incident: dict  # from services.incidents.get_incident, with its anomalies
    # Every section a search showed the model: (doc_id, section) -> chunk.
    # Only these may be cited in the final diagnosis.
    sources: dict = field(default_factory=dict)
    searched_runbooks: bool = False
    searched_similar: bool = False


def get_incident(ctx: Context, arguments: dict) -> dict:
    incident = ctx.incident
    asked = arguments.get("id")
    if asked not in (None, "") and str(asked).strip() != str(incident["id"]):
        raise ToolError(
            f"This run investigates incident {incident['id']} only. Call"
            " get_incident without another id."
        )
    return {
        "id": incident["id"],
        "title": incident["title"],
        "service": incident["service"],
        "severity": incident["severity"],
        "status": incident["status"],
        "created_at": str(incident["created_at"]),
        "anomaly_windows": incident["anomaly_count"],
        "templates": incident_templates(incident),
    }


def incident_templates(incident: dict) -> list[dict]:
    """Each unusual template once, with its strongest window, strongest first."""
    best: dict[int, dict] = {}
    for window in incident["anomalies"]:
        current = best.get(window["template_id"])
        if current is None or float(window["score"]) > float(current["score"]):
            best[window["template_id"]] = window
    ranked = sorted(best.values(), key=lambda w: float(w["score"]), reverse=True)
    return [
        {
            "template_id": w["template_id"],
            "template": w["template"],
            "level": w["level"],
            "observed": w["observed_count"],
            "expected": round(float(w["expected_count"]), 1),
            "score": round(float(w["score"]), 1),
        }
        for w in ranked[:MAX_TEMPLATES]
    ]


def strongest_windows(incident: dict) -> list[dict]:
    """The incident's anomaly windows, highest score first, in short form."""
    windows = sorted(
        incident["anomalies"], key=lambda a: float(a["score"]), reverse=True
    )
    return [
        {
            "template": window["template"],
            "level": window["level"],
            "window_start": str(window["window_start"]),
            "observed": window["observed_count"],
            "expected": round(float(window["expected_count"]), 1),
            "score": round(float(window["score"]), 1),
        }
        for window in windows[:MAX_EVIDENCE]
    ]


def template_ids_argument(arguments: dict) -> list[int]:
    """The template ids, however a small model writes them.

    Accepts [3, 7], ["3", "7"], "3, 7" or 3, under any argument name.
    """
    value = arguments.get("template_ids")
    if value is None:
        value = next(iter(arguments.values()), [])
    if not isinstance(value, list):
        value = str(value).replace("[", "").replace("]", "").split(",")
    ids = []
    for item in value:
        try:
            ids.append(int(str(item).strip()))
        except ValueError:
            continue
    return list(dict.fromkeys(ids))


def sample_line(sample: dict) -> str:
    """One log line as the log wrote it: UTC time, level, component, message.

    The database returns times in its session time zone, so they are
    turned back into UTC, the time zone of the logs.
    """
    logged_at = sample["logged_at"].astimezone(UTC)
    line = (
        f"{logged_at:%Y-%m-%d %H:%M:%S} {sample['level']}"
        f" {sample['component'] or '-'}: {sample['message']}"
    )
    return line[:SAMPLE_CHARS]


def get_log_samples(ctx: Context, arguments: dict) -> dict:
    """Up to 3 real lines per template, from the strongest windows first."""
    known = [t["template_id"] for t in incident_templates(ctx.incident)]
    asked = template_ids_argument(arguments)
    chosen = [i for i in asked if i in known][:SAMPLE_TEMPLATES]
    result: dict = {}
    if not chosen:
        chosen = known[:2]
        result["note"] = (
            "No template_ids of this incident were given; showing its two"
            f" strongest templates. Its template_ids are {known}."
        )
    elif len(chosen) < len(asked):
        result["note"] = f"Only these template_ids belong to this incident: {known}."
    windows = sorted(
        ctx.incident["anomalies"], key=lambda a: float(a["score"]), reverse=True
    )
    templates = []
    for template_id in chosen:
        lines = [
            sample_line(sample)
            for window in windows
            if window["template_id"] == template_id
            for sample in window.get("samples", [])
        ][:SAMPLES_PER_TEMPLATE]
        template = next(
            w["template"] for w in windows if w["template_id"] == template_id
        )
        templates.append(
            {
                "template_id": template_id,
                "template": template,
                "lines": lines or ["(no sample lines stored for this template)"],
            }
        )
    result["templates"] = templates
    return result


def find_sections(ctx: Context, query: str, doc_type: str, k: int) -> list[dict]:
    """The k closest chunks of one type for the incident's service.

    Chunks below the similarity threshold are dropped, as in RAG answers,
    so the agent never sees (or cites) a section that does not match.
    """
    vector = ollama.embed([f"search_query: {query}"])[0]
    hits = search(ctx.conn, vector, k, doc_type, ctx.incident["service"])
    return [hit for hit in hits if hit["similarity"] >= RAG_MIN_SIMILARITY]


def remember(ctx: Context, hit: dict) -> dict:
    """Record a section as shown to the model; return it in short form."""
    ctx.sources.setdefault((hit["doc_id"], hit["section"]), hit)
    return {
        "doc_id": hit["doc_id"],
        "title": hit["title"],
        "section": hit["section"],
        "similarity": round(hit["similarity"], 3),
        "text": hit["content"][:SNIPPET_CHARS],
    }


def search_runbooks(ctx: Context, query: str) -> dict:
    ctx.searched_runbooks = True
    hits = find_sections(ctx, query, "runbook", RUNBOOK_RESULTS)
    if not hits:
        return {"results": [], "note": "No runbook section matches. Try other words."}
    return {"results": [remember(ctx, hit) for hit in hits]}


def find_similar_incidents(ctx: Context, text: str) -> dict:
    ctx.searched_similar = True
    # Several chunks can come from one postmortem; keep its best one.
    hits = find_sections(ctx, text, "postmortem", SIMILAR_RESULTS * 3)
    best = {}
    for hit in hits:  # best first, so the first chunk seen is the best
        best.setdefault(hit["doc_id"], hit)
    top = list(best.values())[:SIMILAR_RESULTS]
    if not top:
        return {"results": [], "note": "No similar past incident found."}
    return {"results": [remember(ctx, hit) for hit in top]}


# Every runbook has these sections. They say how to fix the problem and
# name the IncidentIQ action type to use (restart_service, rollback, other).
FIX_SECTIONS = ["Mitigate", "Fix"]


def fix_sections(ctx: Context, doc_id: str) -> list[dict]:
    """The Mitigate and Fix sections of one runbook, in reading order.

    Searches rank sections by how close they are to the symptoms, so the
    fix sections rarely come back. The write-up needs them to propose the
    action the runbook recommends.
    """
    return (
        ctx.conn.cursor(row_factory=dict_row)
        .execute(
            "SELECT doc_id, doc_type, title, section, content FROM document_chunks"
            " WHERE doc_id = %s AND section = ANY(%s) ORDER BY chunk_index",
            (doc_id, FIX_SECTIONS),
        )
        .fetchall()
    )


ACTION_TYPES = ("restart_service", "rollback", "other")
NAMED_TYPE = re.compile(r"action type `(\w+)`")


def allowed_action_types(fix_chunks: list[dict]) -> list[str]:
    """The action types a runbook's fix sections name, plus "other".

    Runbooks write "(IncidentIQ action type `rollback`)" next to a fix that
    IncidentIQ can propose. The agent may only propose those types, or
    other, so it cannot suggest restarting a service the runbook never
    says to restart.
    """
    named = {
        match
        for chunk in fix_chunks
        for match in NAMED_TYPE.findall(chunk["content"])
        if match in ACTION_TYPES
    }
    return [t for t in ACTION_TYPES if t in named or t == "other"]


def text_argument(name: str, key: str, arguments: dict) -> str:
    """The search text. Small models sometimes use another key; accept it."""
    value = arguments.get(key)
    if not isinstance(value, str):
        value = next((v for v in arguments.values() if isinstance(v, str)), None)
    if not value or not value.strip():
        raise ToolError(f"{name} needs a '{key}': the problem in a few words")
    return value.strip()[:300]


def run_tool(ctx: Context, name: str, arguments: dict) -> dict:
    """Call one tool by name. Raises ToolError for an unknown tool."""
    if name == "get_incident":
        return get_incident(ctx, arguments)
    if name == "get_log_samples":
        return get_log_samples(ctx, arguments)
    if name == "search_runbooks":
        return search_runbooks(ctx, text_argument(name, "query", arguments))
    if name == "find_similar_incidents":
        return find_similar_incidents(ctx, text_argument(name, "text", arguments))
    raise ToolError(f"Unknown tool {name!r}. Use one of: {', '.join(TOOL_NAMES)}")


def summary(name: str, result: dict) -> dict:
    """A short version of a tool result for the trace (no long texts)."""
    if "error" in result:
        return result
    if name in ("search_runbooks", "find_similar_incidents"):
        return {
            "results": [
                {key: r[key] for key in ("doc_id", "section", "similarity")}
                for r in result["results"]
            ]
        }
    if name == "get_incident":
        short = {k: v for k, v in result.items() if k != "templates"}
        short["template_ids"] = [t["template_id"] for t in result["templates"]]
        return short
    if name == "get_log_samples":
        return {
            "lines_per_template": {
                str(t["template_id"]): len(t["lines"]) for t in result["templates"]
            },
            **({"note": result["note"]} if "note" in result else {}),
        }
    return result


def to_json(result: dict) -> str:
    return json.dumps(result, default=str)
