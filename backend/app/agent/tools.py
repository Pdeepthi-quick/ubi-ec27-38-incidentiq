"""The Diagnosis Agent's four tools (FR-M07, FR-G01).

All four only read data. The agent has no tool that approves, executes or
changes anything; its one write is the pending action it proposes at the
end, through the same service the API uses, so a person must still
approve it (AC-04).

The tools are tied to the incident under investigation: get_incident and
get_log_evidence take no arguments, and both searches only look at
documents for the incident's service (plus documents for "all"). A small
model therefore cannot drift to another incident or service.

Every result is kept short (a few sections, at most 500 characters each),
so a whole investigation fits in the model's 4096-token context.
"""

import json
import re
from dataclasses import dataclass, field

import psycopg
from psycopg.rows import dict_row

from app.config import RAG_MIN_SIMILARITY
from app.rag import ollama
from app.rag.retrieval import search

MAX_EVIDENCE = 8  # anomaly windows shown, strongest first
RUNBOOK_RESULTS = 3  # runbook sections per search
SIMILAR_RESULTS = 3  # postmortems per search
SNIPPET_CHARS = 500


def _tool(name: str, description: str, query: bool = False) -> dict:
    """One tool in the format Ollama expects."""
    properties, required = {}, []
    if query:
        properties["query"] = {
            "type": "string",
            "description": "The problem in a few words, e.g. 'DataNode write failures'",
        }
        required = ["query"]
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


TOOLS = [
    _tool(
        "get_incident",
        "Title, service, severity and status of the incident under investigation.",
    ),
    _tool(
        "get_log_evidence",
        "The unusual log patterns of the incident: how often each appeared"
        " compared with normal, strongest first.",
    ),
    _tool(
        "search_runbooks",
        "Runbook sections (symptoms, diagnosis, fix) that match a short"
        " description of the problem.",
        query=True,
    ),
    _tool(
        "find_similar_incidents",
        "Past incidents (postmortems) that match a short description of the"
        " problem, with their cause and resolution.",
        query=True,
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


def get_incident(ctx: Context) -> dict:
    incident = ctx.incident
    return {
        "id": incident["id"],
        "title": incident["title"],
        "service": incident["service"],
        "severity": incident["severity"],
        "status": incident["status"],
        "created_at": str(incident["created_at"]),
        "anomaly_windows": incident["anomaly_count"],
    }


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


def get_log_evidence(ctx: Context) -> dict:
    return {
        "anomaly_windows": len(ctx.incident["anomalies"]),
        "strongest": strongest_windows(ctx.incident),
    }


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


def find_similar_incidents(ctx: Context, query: str) -> dict:
    ctx.searched_similar = True
    # Several chunks can come from one postmortem; keep its best one.
    hits = find_sections(ctx, query, "postmortem", SIMILAR_RESULTS * 3)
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


def query_argument(name: str, arguments: dict) -> str:
    """The search text. Small models sometimes use another key; accept it."""
    value = arguments.get("query")
    if not isinstance(value, str):
        value = next((v for v in arguments.values() if isinstance(v, str)), None)
    if not value or not value.strip():
        raise ToolError(f"{name} needs a 'query': the problem in a few words")
    return value.strip()[:300]


def run_tool(ctx: Context, name: str, arguments: dict) -> dict:
    """Call one tool by name. Raises ToolError for an unknown tool."""
    if name == "get_incident":
        return get_incident(ctx)
    if name == "get_log_evidence":
        return get_log_evidence(ctx)
    if name == "search_runbooks":
        return search_runbooks(ctx, query_argument(name, arguments))
    if name == "find_similar_incidents":
        return find_similar_incidents(ctx, query_argument(name, arguments))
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
    if name == "get_log_evidence":
        return {
            "anomaly_windows": result["anomaly_windows"],
            "top_templates": [w["template"] for w in result["strongest"][:3]],
        }
    return result


def to_json(result: dict) -> str:
    return json.dumps(result, default=str)
