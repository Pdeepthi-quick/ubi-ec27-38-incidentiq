// Diagnosis workspace: run the Diagnosis Agent on an incident and read what
// it did. The conversation panel shows the request, the agent's answer with
// its citations, the fix it proposed (which still needs an approver), and
// the full step trace: every model reply, tool call and guard rail (AC-13).
//
// The page address keeps the choice (?incident=5&run=12), so the incident
// page can link straight here and a run can be shared by its link.

import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { formatLabel, formatTime } from "../format.js";

export default function Diagnose() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const incidentId = params.get("incident") || "";
  const runId = params.get("run") || "";

  const [incidents, setIncidents] = useState([]);
  const [runs, setRuns] = useState([]);
  const [run, setRun] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // The incidents to choose from (all 79 fit on one page of 100).
  useEffect(() => {
    api("/incidents?page_size=100")
      .then((page) => setIncidents(page.items))
      .catch((err) => setError(err.message));
  }, []);

  const loadRuns = useCallback(() => {
    if (!incidentId) {
      setRuns([]);
      return;
    }
    api(`/incidents/${incidentId}/agent-runs`)
      .then(setRuns)
      .catch((err) => setError(err.message));
  }, [incidentId]);

  useEffect(loadRuns, [loadRuns]);

  // The run in the address, with its full trace.
  useEffect(() => {
    if (!runId) {
      setRun(null);
      return;
    }
    api(`/agent-runs/${runId}`)
      .then(setRun)
      .catch((err) => setError(err.message));
  }, [runId]);

  function choose(next) {
    setError("");
    setParams(next);
  }

  async function diagnose() {
    setBusy(true);
    setError("");
    setRun(null);
    try {
      const result = await api(`/incidents/${incidentId}/diagnose`, {
        method: "POST",
      });
      setParams({ incident: incidentId, run: String(result.id) });
      setRun(result);
      loadRuns();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const incident = incidents.find((i) => String(i.id) === incidentId);

  return (
    <>
      <h1>Diagnosis workspace</h1>
      <p className="muted">
        The agent investigates an incident with four read-only tools, cites the
        runbooks it used, and proposes a fix. The fix waits for an approver.
      </p>

      <div className="workspace">
        <aside className="card">
          <label className="field">
            <span className="muted small">Incident</span>
            <select
              value={incidentId}
              onChange={(e) =>
                choose(e.target.value ? { incident: e.target.value } : {})
              }
            >
              <option value="">Choose an incident…</option>
              {incidents.map((i) => (
                <option key={i.id} value={i.id}>
                  #{i.id} {i.severity} · {i.title}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="primary"
            onClick={diagnose}
            disabled={!incidentId || busy}
          >
            {busy ? "Diagnosing…" : "Run diagnosis"}
          </button>
          {incident && (
            <p className="small">
              <Link to={`/incidents/${incident.id}`}>Open incident page →</Link>
            </p>
          )}

          <h3>Past runs</h3>
          {!incidentId && (
            <p className="muted small">Choose an incident to see its runs.</p>
          )}
          {incidentId && runs.length === 0 && (
            <p className="muted small">No runs yet for this incident.</p>
          )}
          <ul className="runs">
            {runs.map((r) => (
              <li key={r.id}>
                <button
                  type="button"
                  className={String(r.id) === runId ? "selected" : ""}
                  onClick={() =>
                    choose({ incident: incidentId, run: String(r.id) })
                  }
                >
                  <span>Run {r.id}</span>
                  <span className={`status ${r.status}`}>
                    {formatLabel(r.status)}
                  </span>
                  <span className="muted small">
                    {formatTime(r.started_at)} · {r.step_count} tool calls
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        <section className="card conversation">
          {busy && (
            <p className="muted">
              The agent is calling its tools and writing a diagnosis. This takes
              10 to 60 seconds.
            </p>
          )}
          {error && <p className="error">{error}</p>}
          {!busy && !run && !error && (
            <p className="muted">
              Choose an incident and click <strong>Run diagnosis</strong>, or
              open one of its past runs.
            </p>
          )}
          {run && !busy && (
            <RunView
              run={run}
              incident={incident}
              isApprover={user.role === "approver"}
            />
          )}
        </section>
      </div>
    </>
  );
}

function RunView({ run, incident, isApprover }) {
  const stop = run.trace.findLast((step) => step.kind === "stop");
  const proposal = run.trace.findLast((step) => step.kind === "propose");
  const [action] = run.actions;
  const seconds = run.finished_at
    ? (new Date(run.finished_at) - new Date(run.started_at)) / 1000
    : null;

  return (
    <>
      <div className="bubble request">
        <span className="muted small">Request</span>
        <p>
          Diagnose incident #{run.incident_id}
          {incident ? `: ${incident.title}` : ""}
        </p>
      </div>

      <div className="bubble answer">
        <span className="muted small">
          Diagnosis Agent ·{" "}
          <span className={`status ${run.status}`}>
            {formatLabel(run.status)}
          </span>
          {seconds !== null && ` · ${seconds.toFixed(1)} s`} · {run.step_count}{" "}
          tool calls
        </span>
        {run.recommendation ? (
          <p className="answer-text">
            <CitedText text={run.recommendation} />
          </p>
        ) : (
          <p className="error">{stop ? stop.message : "No diagnosis yet."}</p>
        )}

        {run.citations.length > 0 && (
          <>
            <h3>Sources cited</h3>
            <ul className="citations">
              {groupCitations(run.citations).map((c) => (
                <li key={c.doc_id}>
                  <strong>{c.doc_id}</strong> {c.title} ›{" "}
                  {c.sections.join(", ")}{" "}
                  <span className="muted small">
                    ({formatLabel(c.doc_type)})
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}

        {(action || proposal) && (
          <div className="proposal">
            <h3>Proposed fix</h3>
            <p>
              <strong>
                {formatLabel(
                  action ? action.action_type : proposal.action_type,
                )}
              </strong>
              : {action ? action.description : proposal.action}
            </p>
            {action ? (
              <p className="small">
                <span className={`status ${action.status}`}>
                  {formatLabel(action.status)}
                </span>{" "}
                {action.status === "pending" &&
                  (isApprover ? (
                    <Link to="/approvals">Review it in Approvals →</Link>
                  ) : (
                    <span className="muted">
                      Waiting for an approver. The agent cannot approve or run
                      it.
                    </span>
                  ))}
              </p>
            ) : (
              <p className="muted small">
                Evaluation run: the fix was recorded, not saved.
              </p>
            )}
          </div>
        )}
      </div>

      <details className="trace" open>
        <summary>
          Step trace: {run.trace.length} steps (saved as they happened)
        </summary>
        <ol>
          {run.trace.map((step, index) => (
            <TraceStep key={index} step={step} />
          ))}
        </ol>
      </details>
    </>
  );
}

// "[RB-03]" in the answer becomes a highlighted source marker.
function CitedText({ text }) {
  return text.split(/(\[[A-Z]{2}-\d{2,3}\])/).map((part, index) =>
    /^\[[A-Z]{2}-\d{2,3}\]$/.test(part) ? (
      <mark key={index} className="cite">
        {part.slice(1, -1)}
      </mark>
    ) : (
      part
    ),
  );
}

// One line per document, with all its cited sections.
function groupCitations(citations) {
  const byDoc = new Map();
  for (const c of citations) {
    if (!byDoc.has(c.doc_id)) byDoc.set(c.doc_id, { ...c, sections: [] });
    const entry = byDoc.get(c.doc_id);
    if (!entry.sections.includes(c.section)) entry.sections.push(c.section);
  }
  return [...byDoc.values()];
}

function TraceStep({ step }) {
  const time =
    step.duration_ms !== undefined
      ? `${(step.duration_ms / 1000).toFixed(1)} s`
      : "";
  return (
    <li className={`step ${step.kind}`}>
      <div className="step-head">
        <span className="kind">{STEP_LABELS[step.kind] || step.kind}</span>
        <span className="step-title">{stepTitle(step)}</span>
        <span className="muted small">{time}</span>
      </div>
      {stepDetail(step)}
    </li>
  );
}

const STEP_LABELS = {
  start: "Start",
  model: "Model",
  tool: "Tool",
  guard: "Guard rail",
  context: "Context",
  write_up: "Write-up",
  propose: "Proposal",
  stop: "Stopped",
};

function stepTitle(step) {
  switch (step.kind) {
    case "start":
      return `${step.model}, at most ${step.max_steps} tool calls and ${step.timeout_seconds} s`;
    case "model":
      return step.tool_calls.length
        ? `asked for ${step.tool_calls.join(", ")}`
        : "replied without a tool call";
    case "tool":
      return `${step.step}. ${step.tool}(${formatArguments(step.arguments)})${
        step.auto ? " · run by the agent itself" : ""
      }`;
    case "context":
      return `fix sections of ${step.doc_id}; allowed action types: ${(
        step.allowed_action_types || []
      ).join(", ")}`;
    case "write_up":
      return `attempt ${step.attempt}: ${step.valid ? "usable" : "not usable"}`;
    case "propose":
      return `${formatLabel(step.action_type)} · ${
        step.saved === false ? "recorded only" : formatLabel(step.status)
      }`;
    case "stop":
      return formatLabel(step.status);
    default:
      return "";
  }
}

function stepDetail(step) {
  if (step.kind === "model" && step.content)
    return <p className="small">{step.content}</p>;
  if (step.kind === "tool")
    return (
      <>
        {step.reason && <p className="small muted">{step.reason}</p>}
        <pre className="log">{JSON.stringify(step.result, null, 1)}</pre>
      </>
    );
  if (step.kind === "write_up" && !step.valid)
    return <p className="small error">{step.problem}</p>;
  if (["guard", "propose", "stop", "context"].includes(step.kind))
    return <p className="small">{step.message}</p>;
  return null;
}

function formatArguments(args) {
  return Object.entries(args || {})
    .map(([key, value]) => `${key}: ${JSON.stringify(value)}`)
    .join(", ");
}
