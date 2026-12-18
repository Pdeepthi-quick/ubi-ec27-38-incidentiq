// One incident: its details, the log evidence (anomaly windows), status
// changes, and the fixes proposed for it (remediation actions).

import { Fragment, useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import {
  formatClock,
  formatLabel,
  formatNumber,
  formatTime,
} from "../format.js";

// Same rules as the backend (services/incidents.py). The backend still
// checks every change; this only decides which buttons to show.
const NEXT_STATUSES = {
  open: ["investigating", "resolved"],
  investigating: ["open", "resolved"],
  resolved: ["investigating", "closed"],
  closed: [],
};

const ACTION_TYPES = ["restart_service", "rollback", "other"];

export default function IncidentDetail() {
  const { id } = useParams();
  const { user } = useAuth();
  const [incident, setIncident] = useState(null);
  const [actions, setActions] = useState([]);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    Promise.all([api(`/incidents/${id}`), api(`/incidents/${id}/actions`)])
      .then(([incidentData, actionPage]) => {
        setIncident(incidentData);
        setActions(actionPage.items);
      })
      .catch((err) => setError(err.message));
  }, [id]);

  useEffect(load, [load]);

  // Run a change, show the API's error message if it fails, then reload.
  async function run(change, doneMessage) {
    setMessage("");
    try {
      await change();
      setMessage(doneMessage);
      load();
    } catch (err) {
      setMessage(`Error: ${err.message}`);
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!incident) return <p className="muted">Loading…</p>;

  const isApprover = user.role === "approver";

  return (
    <>
      <p>
        <Link to="/incidents">← All incidents</Link>
      </p>
      <h1>
        <span className={`badge ${incident.severity}`}>
          {incident.severity}
        </span>{" "}
        {incident.title}
      </h1>
      {message && (
        <p className={message.startsWith("Error") ? "error" : "ok"}>
          {message}
        </p>
      )}

      <section className="card facts">
        <Fact label="Service" value={incident.service.toUpperCase()} />
        <Fact
          label="Status"
          value={<span className="status">{incident.status}</span>}
        />
        <Fact label="Started" value={formatTime(incident.created_at)} />
        <Fact label="Resolved" value={formatTime(incident.resolved_at)} />
        <Fact
          label="Created by"
          value={incident.created_by ? "a person" : "the detector"}
        />
      </section>

      <section className="card">
        <h2>Diagnosis Agent</h2>
        <p className="muted small">
          The agent reads this incident's log evidence, searches the runbooks
          and past incidents, and proposes a fix with its sources.
        </p>
        <Link className="button" to={`/diagnose?incident=${id}`}>
          Diagnose with the agent →
        </Link>
      </section>

      <section className="card">
        <h2>Change status</h2>
        <div className="buttons">
          {NEXT_STATUSES[incident.status].map((status) => (
            <button
              key={status}
              type="button"
              onClick={() =>
                run(
                  () =>
                    api(`/incidents/${id}/status`, {
                      method: "PATCH",
                      body: { status },
                    }),
                  `Status changed to ${status}.`,
                )
              }
            >
              Mark {status}
            </button>
          ))}
          {incident.status === "closed" && (
            <span className="muted">Closed incidents cannot change.</span>
          )}
        </div>
      </section>

      <section className="card">
        <h2>Log evidence</h2>
        <p className="muted small">
          The anomaly windows behind this incident: minutes where a log template
          was far above its usual count. Open a window to see its first log
          lines.
        </p>
        <table>
          <thead>
            <tr>
              <th>Template</th>
              <th>Level</th>
              <th>Window (UTC)</th>
              <th className="number">Seen</th>
              <th className="number">Expected</th>
              <th className="number">Score</th>
            </tr>
          </thead>
          <tbody>
            {incident.anomalies.map((anomaly) => (
              <Fragment key={anomaly.id}>
                <tr>
                  <td className="mono">{anomaly.template}</td>
                  <td>{anomaly.level}</td>
                  <td className="nowrap">
                    {formatTime(anomaly.window_start)} –{" "}
                    {formatClock(anomaly.window_end)}
                  </td>
                  <td className="number">
                    {formatNumber(anomaly.observed_count)}
                  </td>
                  <td className="number">
                    {anomaly.expected_count.toFixed(1)}
                  </td>
                  <td className="number">{anomaly.score.toFixed(0)}</td>
                </tr>
                <tr className="samples">
                  <td colSpan="6">
                    <SampleLines samples={anomaly.samples} />
                  </td>
                </tr>
              </Fragment>
            ))}
            {incident.anomalies.length === 0 && (
              <tr>
                <td colSpan="6" className="muted">
                  No anomaly windows (created by hand).
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </section>

      <section className="card">
        <h2>Fixes</h2>
        <p className="muted small">
          A fix must be approved by an approver before it can be marked as
          executed.
        </p>
        <ActionTable
          actions={actions}
          isApprover={isApprover}
          onStep={(action, step) =>
            run(
              () => api(`/actions/${action.id}/${step}`, { method: "POST" }),
              `Fix ${action.id}: ${step} done.`,
            )
          }
        />
        <ProposeForm
          onPropose={(body) =>
            run(
              () => api(`/incidents/${id}/actions`, { method: "POST", body }),
              "Fix proposed. It now waits for an approver.",
            )
          }
        />
      </section>
    </>
  );
}

// "2008-11-09 21:33:01": the time in UTC, as the logs write it. The API may
// send the time in another zone (+05:30), so it is converted, not cut.
function utcTime(iso) {
  return new Date(iso).toISOString().replace("T", " ").slice(0, 19);
}

// The window's first log lines, as the log wrote them (times in UTC).
function SampleLines({ samples }) {
  if (!samples || samples.length === 0)
    return <span className="muted small">No sample lines stored.</span>;
  return (
    <details>
      <summary className="small">
        Show {samples.length} log line{samples.length === 1 ? "" : "s"}
      </summary>
      <pre className="log">
        {samples
          .map(
            (s) =>
              `${utcTime(s.logged_at)} ${s.level} ` +
              `${s.component || "-"}: ${s.message}`,
          )
          .join("\n")}
      </pre>
    </details>
  );
}

function Fact({ label, value }) {
  return (
    <div>
      <span className="muted small">{label}</span>
      <div>{value}</div>
    </div>
  );
}

function ActionTable({ actions, isApprover, onStep }) {
  if (actions.length === 0)
    return <p className="muted">No fixes proposed yet.</p>;
  return (
    <table>
      <thead>
        <tr>
          <th>#</th>
          <th>Type</th>
          <th>Description</th>
          <th>Status</th>
          <th>Decided by</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {actions.map((action) => (
          <tr key={action.id}>
            <td className="muted">{action.id}</td>
            <td>{formatLabel(action.action_type)}</td>
            <td>{action.description}</td>
            <td>
              <span className={`status ${action.status}`}>
                {formatLabel(action.status)}
              </span>
            </td>
            <td>{action.decided_by_name || "–"}</td>
            <td>
              <div className="buttons">
                {action.status === "pending" && isApprover && (
                  <>
                    <button
                      type="button"
                      onClick={() => onStep(action, "approve")}
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      onClick={() => onStep(action, "reject")}
                    >
                      Reject
                    </button>
                  </>
                )}
                {action.status === "pending" && !isApprover && (
                  <span className="muted small">Waiting for an approver</span>
                )}
                {action.status === "approved" && (
                  <button
                    type="button"
                    onClick={() => onStep(action, "execute")}
                  >
                    Mark executed (simulated)
                  </button>
                )}
              </div>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function ProposeForm({ onPropose }) {
  const [actionType, setActionType] = useState(ACTION_TYPES[0]);
  const [description, setDescription] = useState("");

  function submit(event) {
    event.preventDefault();
    onPropose({ action_type: actionType, description });
    setDescription("");
  }

  return (
    <form className="propose" onSubmit={submit}>
      <select
        value={actionType}
        onChange={(e) => setActionType(e.target.value)}
      >
        {ACTION_TYPES.map((type) => (
          <option key={type} value={type}>
            {formatLabel(type)}
          </option>
        ))}
      </select>
      <input
        value={description}
        onChange={(e) => setDescription(e.target.value)}
        placeholder="Describe the fix, e.g. Restart the DataNode on host 10.250.19.102"
        minLength={5}
        maxLength={1000}
        required
      />
      <button type="submit">Propose fix</button>
    </form>
  );
}
