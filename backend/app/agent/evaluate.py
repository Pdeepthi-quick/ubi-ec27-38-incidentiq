"""Evaluate the Diagnosis Agent on every incident (AC-03).

Step 1: list the log patterns to label.

  docker compose run --rm --build -v "$PWD/evaluation:/evaluation" \
    ingest python -m app.agent.evaluate --make-labels

This writes evaluation/agent_labels.json with one entry per incident title.
Incidents are named after their strongest log pattern, so incidents with
the same title share one label. Each entry shows the strongest log
templates. A person fills in, for each pattern, the runbook(s) the agent
should cite and the action type(s) that fit, judged from the runbooks'
Symptoms and Fix sections (never from the agent's own output). "none"
means no runbook covers the pattern. Running --make-labels again keeps
every label already written and only adds new patterns.

Step 2: run the agent on every incident and score it.

  docker compose run --rm --build -v "$PWD/evaluation:/evaluation" \
    ingest python -m app.agent.evaluate

One incident several times, to check the answer stays the same:

  ... ingest python -m app.agent.evaluate --incident 1 --repeats 10 \
    --output agent_repeat_results.md

Evaluation runs are real agent runs, saved with their traces in
agent_runs. Only their actions are not saved (propose=False), so the
approval queue does not fill with tests; each trace records the action
the agent would have proposed.

Scores for each run:
- completed: the run finished (not failed, timed out or errored).
- cited: it has at least one citation, and at least one runbook citation
  (AC-03: "Diagnosis cites runbook", 100% of outputs in a 10-run sample).
- runbook: an expected runbook is among the runbooks it cited.
  "first" is stricter: the first runbook cited (its best match) is expected.
- action: the action type is one the label allows.
A run is correct when it is completed, cited, cites an expected runbook and
has an allowed action type. Patterns labelled "none" have no right answer,
so they are left out of the correctness scores and shown separately.
"""

import argparse
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from app.agent import runner, tools
from app.config import AGENT_MAX_STEPS, OLLAMA_CHAT_MODEL
from app.db import connect
from app.rag.ollama import OllamaError

EVALUATION_DIR = Path(__file__).resolve().parents[3] / "evaluation"
LABELS_FILE = "agent_labels.json"
DEFAULT_OUTPUT = "agent_results.md"
NONE = "none"
RETRY_PAUSE = 30  # seconds


def output_path(name: str) -> Path:
    """A file inside evaluation/; only the file name is kept."""
    return EVALUATION_DIR / Path(name).name


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate the Diagnosis Agent.")
    parser.add_argument(
        "--make-labels",
        action="store_true",
        help=f"write or update evaluation/{LABELS_FILE}, then stop",
    )
    parser.add_argument("--incident", type=int, help="evaluate only this incident")
    parser.add_argument(
        "--repeats", type=int, default=1, help="runs per incident (default 1)"
    )
    parser.add_argument("--limit", type=int, help="evaluate only the first N incidents")
    parser.add_argument(
        "--user", default="engineer", help="user the runs are recorded for"
    )
    parser.add_argument(
        "--output",
        default=DEFAULT_OUTPUT,
        help=f"file name inside evaluation/ (default {DEFAULT_OUTPUT})",
    )
    return parser.parse_args(argv)


# ---------------------------------------------------------------- labels


PATTERNS_SQL = """
    SELECT service, title, count(*) AS incidents, min(id) AS example_incident
    FROM incidents
    GROUP BY service, title
    ORDER BY incidents DESC, title
"""


def make_labels(conn: psycopg.Connection, path: Path) -> list[dict]:
    """Write one entry per incident title, keeping labels already written."""
    existing = load_labels(path) if path.exists() else {}
    entries = []
    for pattern in conn.execute(PATTERNS_SQL).fetchall():
        incident = runner.get_incident(conn, pattern["example_incident"])
        old = existing.get(pattern["title"], {})
        entries.append(
            {
                "title": pattern["title"],
                "service": pattern["service"],
                "incidents": pattern["incidents"],
                "example_incident": pattern["example_incident"],
                "strongest_templates": [
                    f"[{w['level']}] {w['template']}"
                    for w in tools.strongest_windows(incident)[:3]
                ],
                "expected_runbooks": old.get("expected_runbooks", []),
                "expected_action_types": old.get("expected_action_types", []),
                "reason": old.get("reason", ""),
            }
        )
    path.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n")
    return entries


def load_labels(path: Path) -> dict[str, dict]:
    """The labels by incident title."""
    return {entry["title"]: entry for entry in json.loads(path.read_text())}


def missing_labels(titles: list[str], labels: dict[str, dict]) -> list[str]:
    """Titles with no label, or with no expected runbook filled in."""
    return sorted({t for t in titles if not labels.get(t, {}).get("expected_runbooks")})


# ---------------------------------------------------------------- running


def run_with_retry(conn: psycopg.Connection, incident_id: int, user_id: int) -> dict:
    """One agent run; one retry after a pause if Ollama fails.

    The pause is long (RETRY_PAUSE seconds) because a timeout usually means
    Ollama or Docker is busy or recovering, not that the request was bad.
    If it fails twice, the run is recorded as an error and the evaluation
    goes on, so one slow model call does not lose the whole evaluation.
    """
    for attempt in (1, 2):
        try:
            return runner.diagnose(conn, incident_id, user_id, propose=False)
        except OllamaError as error:
            if attempt == 2:
                return {
                    "incident_id": incident_id,
                    "status": "error",
                    "error": str(error),
                    "citations": [],
                    "trace": [],
                    "step_count": 0,
                    "started_at": None,
                    "finished_at": None,
                }
            time.sleep(RETRY_PAUSE)


def proposed_action_type(run: dict) -> str | None:
    step = next((s for s in reversed(run["trace"]) if s["kind"] == "propose"), None)
    return step["action_type"] if step else None


def seconds(run: dict) -> float:
    if not run.get("started_at") or not run.get("finished_at"):
        return 0.0
    return (run["finished_at"] - run["started_at"]).total_seconds()


def judge(run: dict, label: dict) -> dict:
    """Score one run against its pattern's label."""
    cited = list(dict.fromkeys(c["doc_id"] for c in run["citations"]))
    runbooks = list(
        dict.fromkeys(
            c["doc_id"] for c in run["citations"] if c["doc_type"] == "runbook"
        )
    )
    expected = label["expected_runbooks"]
    allowed = label.get("expected_action_types", [])
    action_type = proposed_action_type(run)
    row = {
        "incident_id": run["incident_id"],
        "title": label["title"],
        "status": run["status"],
        "cited": cited,
        "runbooks": runbooks,
        "action_type": action_type,
        "steps": run["step_count"],
        "seconds": seconds(run),
        "expected": expected,
        "labelled": NONE not in expected,
        "has_citation": bool(cited),
        "has_runbook_citation": bool(runbooks),
    }
    if not row["labelled"]:
        row.update(runbook_ok=None, first_ok=None, action_ok=None, correct=None)
        row["reason"] = "no runbook covers this pattern"
        return row
    row["runbook_ok"] = bool(set(expected) & set(runbooks))
    row["first_ok"] = bool(runbooks) and runbooks[0] in expected
    row["action_ok"] = action_type in allowed
    if run["status"] != "completed":
        reason = f"run {run['status']}" + (
            f": {run['error']}" if run.get("error") else ""
        )
    elif not cited:
        reason = "no citation"
    elif not row["runbook_ok"]:
        reason = (
            f"cited {', '.join(runbooks) or 'no runbook'}"
            f" instead of {' or '.join(expected)}"
        )
    elif not row["action_ok"]:
        reason = f"action type {action_type}, expected {' or '.join(allowed)}"
    else:
        reason = ""
    row["reason"] = reason
    row["correct"] = reason == ""
    return row


def share(rows: list[dict], key: str) -> float:
    return sum(bool(r[key]) for r in rows) / len(rows) if rows else 0.0


def summarise(rows: list[dict]) -> dict:
    labelled = [r for r in rows if r["labelled"]]
    finished = [r for r in rows if r["status"] == "completed"]
    summary = {
        "runs": len(rows),
        "labelled_runs": len(labelled),
        "completed": len(finished),
        "with_citation": sum(r["has_citation"] for r in rows),
        "with_runbook_citation": sum(r["has_runbook_citation"] for r in rows),
        "citation_rate": share(rows, "has_citation"),
        "runbook_rate": share(labelled, "runbook_ok"),
        "first_rate": share(labelled, "first_ok"),
        "action_rate": share(labelled, "action_ok"),
        "correct": sum(bool(r["correct"]) for r in labelled),
        "correct_rate": share(labelled, "correct"),
        "average_steps": (
            sum(r["steps"] for r in finished) / len(finished) if finished else 0
        ),
        "max_steps": max((r["steps"] for r in rows), default=0),
        "average_seconds": (
            sum(r["seconds"] for r in finished) / len(finished) if finished else 0
        ),
    }
    first_runbooks = {r["runbooks"][0] if r["runbooks"] else "–" for r in rows}
    action_types = {r["action_type"] for r in rows}
    summary["same_answer"] = len(first_runbooks) == 1 and len(action_types) == 1
    return summary


def evaluate(
    conn: psycopg.Connection,
    incident_ids: list[int],
    labels: dict[str, dict],
    user_id: int,
    progress=print,
) -> list[dict]:
    titles = {
        r["id"]: r["title"] for r in conn.execute("SELECT id, title FROM incidents")
    }
    rows = []
    for number, incident_id in enumerate(incident_ids, start=1):
        run = run_with_retry(conn, incident_id, user_id)
        row = judge(run, labels[titles[incident_id]])
        rows.append(row)
        if row["correct"] is None:
            verdict = f"cited {', '.join(row['runbooks']) or 'no runbook'} (no label)"
        else:
            verdict = "ok" if row["correct"] else f"WRONG ({row['reason']})"
        progress(
            f"Incident {incident_id} ({number}/{len(incident_ids)}): {verdict}"
            f" [{row['seconds']:.1f} s]"
        )
    return rows


# ---------------------------------------------------------------- report


def short(text: str, limit: int = 70) -> str:
    text = text.replace("|", "/")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def yes(value) -> str:
    return "–" if value is None else ("yes" if value else "NO")


def report(rows: list[dict], summary: dict, command: str) -> str:
    labelled = summary["labelled_runs"]
    lines = [
        "# Diagnosis Agent evaluation results",
        "",
        (
            f"Run on {datetime.now(UTC):%Y-%m-%d %H:%M} UTC with {OLLAMA_CHAT_MODEL},"
            f" step limit {AGENT_MAX_STEPS} tool calls. Labels: evaluation/{LABELS_FILE}."
            f" Command (inside the ingest container): {command}"
        ),
        "",
        "| Measure | Result |",
        "| --- | --- |",
        f"| Runs | {summary['runs']} ({labelled} on labelled patterns) |",
        f"| Completed | {summary['completed']} of {summary['runs']} |",
        (
            f"| At least one citation | {summary['with_citation']} of"
            f" {summary['runs']} ({summary['citation_rate']:.0%}) |"
        ),
        (
            f"| At least one runbook citation (AC-03) |"
            f" {summary['with_runbook_citation']} of {summary['runs']} |"
        ),
        f"| Expected runbook cited | {summary['runbook_rate']:.0%} |",
        f"| Expected runbook cited first | {summary['first_rate']:.0%} |",
        f"| Action type allowed by the label | {summary['action_rate']:.0%} |",
        (
            f"| Correct (all of the above) | {summary['correct']} of {labelled}"
            f" ({summary['correct_rate']:.0%}) |"
        ),
        (
            f"| Tool calls per run | {summary['average_steps']:.1f} on average,"
            f" {summary['max_steps']} at most |"
        ),
        f"| Average time per run | {summary['average_seconds']:.1f} s |",
    ]
    if len({r["incident_id"] for r in rows}) == 1 and len(rows) > 1:
        lines.append(
            f"| Same first runbook and action type in every run |"
            f" {'yes' if summary['same_answer'] else 'NO'} |"
        )
    lines += [
        "",
        "## By log pattern",
        "",
        "| Pattern | Runs | Expected | Correct |",
        "| --- | --- | --- | --- |",
    ]
    for title in dict.fromkeys(r["title"] for r in rows):
        group = [r for r in rows if r["title"] == title]
        correct = (
            "–"
            if group[0]["correct"] is None
            else f"{sum(bool(r['correct']) for r in group)} of {len(group)}"
        )
        lines.append(
            f"| {short(title)} | {len(group)} | {', '.join(group[0]['expected'])}"
            f" | {correct} |"
        )
    lines += [
        "",
        "## Every run",
        "",
        (
            "| Incident | Status | Runbooks cited | Action type | Runbook | First"
            " | Action | Steps | Seconds | Why wrong |"
        ),
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        lines.append(
            f"| {r['incident_id']} | {r['status']} | {', '.join(r['runbooks']) or '–'}"
            f" | {r['action_type'] or '–'} | {yes(r['runbook_ok'])}"
            f" | {yes(r['first_ok'])} | {yes(r['action_ok'])} | {r['steps']}"
            f" | {r['seconds']:.1f} | {r['reason'] or '–'} |"
        )
    return "\n".join(lines)


def command_line(args: argparse.Namespace) -> str:
    command = "python -m app.agent.evaluate"
    if args.incident:
        command += f" --incident {args.incident}"
    if args.repeats != 1:
        command += f" --repeats {args.repeats}"
    if args.limit:
        command += f" --limit {args.limit}"
    if args.output != DEFAULT_OUTPUT:
        command += f" --output {Path(args.output).name}"
    return command


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    labels_path = EVALUATION_DIR / LABELS_FILE
    with connect() as conn:
        if args.make_labels:
            entries = make_labels(conn, labels_path)
            todo = missing_labels(
                [e["title"] for e in entries], load_labels(labels_path)
            )
            print(
                f"Wrote {labels_path}: {len(entries)} patterns,"
                f" {len(todo)} still to label."
            )
            return

        if args.incident:
            incident_ids = [args.incident] * args.repeats
        else:
            ids = [
                r["id"] for r in conn.execute("SELECT id FROM incidents ORDER BY id")
            ]
            incident_ids = [i for i in ids[: args.limit] for _ in range(args.repeats)]

        labels = load_labels(labels_path) if labels_path.exists() else {}
        titles = conn.execute(
            "SELECT title FROM incidents WHERE id = ANY(%s)", (incident_ids,)
        ).fetchall()
        todo = missing_labels([t["title"] for t in titles], labels)
        if todo:
            raise SystemExit(
                "These patterns have no expected runbook yet. Run --make-labels"
                f" and fill them in evaluation/{LABELS_FILE}:\n- " + "\n- ".join(todo)
            )
        user = conn.execute(
            "SELECT id FROM users WHERE username = %s", (args.user,)
        ).fetchone()
        if user is None:
            raise SystemExit(f"No user called {args.user!r}; run the seed first.")

        rows = evaluate(conn, incident_ids, labels, user["id"])

    summary = summarise(rows)
    target = output_path(args.output)
    target.write_text(report(rows, summary, command_line(args)) + "\n")
    print(
        f"\nRunbook citation in {summary['with_runbook_citation']} of"
        f" {summary['runs']} runs (AC-03),"
        f" expected runbook cited {summary['runbook_rate']:.0%}"
        f" (first {summary['first_rate']:.0%}),"
        f" action type right {summary['action_rate']:.0%},"
        f" correct {summary['correct']} of {summary['labelled_runs']}."
        f"\nWrote {target}"
    )


if __name__ == "__main__":
    main()
