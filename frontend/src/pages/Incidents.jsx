// Incident list from GET /incidents, with filters and pages.
// The filters live in the URL (?status=open&page=2), so a filtered list
// can be bookmarked or shared, and the browser's Back button works.

import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { api } from "../api.js";
import { formatTime } from "../format.js";

const PAGE_SIZE = 20;
// filter name -> [label for "no filter", allowed values]
const FILTERS = {
  status: ["All statuses", ["open", "investigating", "resolved", "closed"]],
  service: ["All services", ["hdfs", "ssh"]],
  severity: ["All severities", ["P1", "P2", "P3", "P4"]],
};

export default function Incidents() {
  const [params, setParams] = useSearchParams();
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const page = Number(params.get("page") || 1);

  useEffect(() => {
    const query = new URLSearchParams(params);
    query.set("page_size", PAGE_SIZE);
    setError("");
    api(`/incidents?${query}`)
      .then(setResult)
      .catch((err) => setError(err.message));
  }, [params]);

  // Change one filter and go back to page 1.
  function setFilter(name, value) {
    const next = new URLSearchParams(params);
    if (value) next.set(name, value);
    else next.delete(name);
    next.delete("page");
    setParams(next);
  }

  function goToPage(number) {
    const next = new URLSearchParams(params);
    next.set("page", number);
    setParams(next);
  }

  const lastPage = result ? Math.max(1, Math.ceil(result.total / PAGE_SIZE)) : 1;

  return (
    <>
      <h1>Incidents</h1>

      <div className="filters">
        <input
          type="search"
          placeholder="Search titles"
          defaultValue={params.get("q") || ""}
          onKeyDown={(e) => e.key === "Enter" && setFilter("q", e.target.value.trim())}
        />
        {Object.entries(FILTERS).map(([name, [allLabel, options]]) => (
          <select
            key={name}
            value={params.get(name) || ""}
            onChange={(e) => setFilter(name, e.target.value)}
            aria-label={name}
          >
            <option value="">{allLabel}</option>
            {options.map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        ))}
      </div>

      {error && <p className="error">{error}</p>}
      {!result && !error && <p className="muted">Loading…</p>}

      {result && (
        <>
          <table className="card list">
            <thead>
              <tr>
                <th>#</th>
                <th>Title</th>
                <th>Service</th>
                <th>Severity</th>
                <th>Status</th>
                <th>Started</th>
                <th className="number">Windows</th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((incident) => (
                <tr key={incident.id}>
                  <td className="muted">{incident.id}</td>
                  <td>
                    <Link to={`/incidents/${incident.id}`}>{incident.title}</Link>
                  </td>
                  <td>{incident.service.toUpperCase()}</td>
                  <td>
                    <span className={`badge ${incident.severity}`}>{incident.severity}</span>
                  </td>
                  <td>{incident.status}</td>
                  <td className="nowrap">{formatTime(incident.created_at)}</td>
                  <td className="number">{incident.anomaly_count}</td>
                </tr>
              ))}
              {result.items.length === 0 && (
                <tr>
                  <td colSpan="7" className="muted">
                    No incidents match these filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>

          <div className="pager">
            <button type="button" disabled={page <= 1} onClick={() => goToPage(page - 1)}>
              ← Previous
            </button>
            <span className="muted">
              Page {page} of {lastPage} · {result.total} incidents
            </span>
            <button
              type="button"
              disabled={page >= lastPage}
              onClick={() => goToPage(page + 1)}
            >
              Next →
            </button>
          </div>
        </>
      )}
    </>
  );
}