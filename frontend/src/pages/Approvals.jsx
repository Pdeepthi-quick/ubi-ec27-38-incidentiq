// The approval queue: every fix waiting for a decision (GET /actions?status=pending).
// Only approvers see the Approve and Reject buttons; the backend also
// refuses engineers with 403 (AC-04).

import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";

import { api } from "../api.js";
import { useAuth } from "../auth.jsx";
import { formatLabel, formatTime } from "../format.js";

export default function Approvals() {
  const { user } = useAuth();
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [reasons, setReasons] = useState({});

  const load = useCallback(() => {
    api("/actions?status=pending&page_size=100")
      .then(setPage)
      .catch((err) => setError(err.message));
  }, []);

  useEffect(load, [load]);

  async function decide(action, decision) {
    setMessage("");
    const reason = reasons[action.id]?.trim();
    try {
      await api(`/actions/${action.id}/${decision}`, {
        method: "POST",
        body: decision === "reject" && reason ? { reason } : undefined,
      });
      setMessage(
        `Fix ${action.id} ${decision === "approve" ? "approved" : "rejected"}.`,
      );
      load();
    } catch (err) {
      setMessage(`Error: ${err.message}`);
    }
  }

  if (error) return <p className="error">{error}</p>;
  if (!page) return <p className="muted">Loading…</p>;

  const isApprover = user.role === "approver";

  return (
    <>
      <h1>Approvals</h1>
      <p className="muted">
        {isApprover
          ? "Fixes waiting for your decision. Every decision is recorded in the audit log."
          : "Fixes waiting for an approver. Only users with the approver role can decide."}
      </p>
      {message && (
        <p className={message.startsWith("Error") ? "error" : "ok"}>
          {message}
        </p>
      )}

      <table className="card list">
        <thead>
          <tr>
            <th>#</th>
            <th>Incident</th>
            <th>Type</th>
            <th>Description</th>
            <th>Proposed</th>
            {isApprover && <th>Decision</th>}
          </tr>
        </thead>
        <tbody>
          {page.items.map((action) => (
            <tr key={action.id}>
              <td className="muted">{action.id}</td>
              <td>
                <Link to={`/incidents/${action.incident_id}`}>
                  #{action.incident_id}
                </Link>
              </td>
              <td>{formatLabel(action.action_type)}</td>
              <td>{action.description}</td>
              <td className="nowrap">{formatTime(action.created_at)}</td>
              {isApprover && (
                <td>
                  <div className="decision">
                    <button
                      type="button"
                      onClick={() => decide(action, "approve")}
                    >
                      Approve
                    </button>
                    <input
                      placeholder="Reason (optional)"
                      value={reasons[action.id] || ""}
                      onChange={(e) =>
                        setReasons({ ...reasons, [action.id]: e.target.value })
                      }
                    />
                    <button
                      type="button"
                      onClick={() => decide(action, "reject")}
                    >
                      Reject
                    </button>
                  </div>
                </td>
              )}
            </tr>
          ))}
          {page.items.length === 0 && (
            <tr>
              <td colSpan={isApprover ? 6 : 5} className="muted">
                Nothing is waiting for approval.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </>
  );
}