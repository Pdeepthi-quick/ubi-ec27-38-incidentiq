// Headline numbers from GET /dashboard/summary (FR-M05).
// The page also shows how long it took to load, as evidence for AC-05.

import { useEffect, useState } from "react";

import { api } from "../api.js";
import { formatNumber } from "../format.js";

const SEVERITIES = ["P1", "P2", "P3", "P4"];

export default function Dashboard() {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  const [loadMs, setLoadMs] = useState(null);

  useEffect(() => {
    const start = performance.now();
    api("/dashboard/summary")
      .then((data) => {
        setSummary(data);
        setLoadMs(Math.round(performance.now() - start));
      })
      .catch((err) => setError(err.message));
  }, []);

  if (error) return <p className="error">{error}</p>;
  if (!summary) return <p className="muted">Loading…</p>;

  const noise = summary.noise_reduction;
  const funnel = [
    ["Log lines", noise.log_lines],
    ["Minute counts", noise.minute_counts],
    ["Anomaly windows", noise.anomaly_windows],
    ["Incidents", noise.incidents],
  ];

  return (
    <>
      <div className="title-row">
        <h1>Dashboard</h1>
        <span className="muted small">Loaded in {loadMs} ms</span>
      </div>

      <section className="kpis">
        <Kpi label="Open incidents" value={summary.open_incidents} />
        <Kpi label="All incidents" value={summary.incidents_total} />
        <Kpi label="Waiting for approval" value={summary.pending_actions} />
        <Kpi
          label="MTTR (log timeline)"
          value={summary.mttr_minutes == null ? "–" : `${summary.mttr_minutes} min`}
        />
      </section>

      <section className="card">
        <h2>Noise reduction</h2>
        <p className="muted small">
          From raw log lines to incidents an engineer can read.
        </p>
        <ol className="funnel">
          {funnel.map(([label, value]) => (
            <li key={label}>
              <strong>{formatNumber(value)}</strong>
              <span>{label}</span>
            </li>
          ))}
        </ol>
      </section>

      <div className="two-columns">
        <section className="card">
          <h2>By severity</h2>
          <table>
            <tbody>
              {SEVERITIES.map((severity) => (
                <tr key={severity}>
                  <td>
                    <span className={`badge ${severity}`}>{severity}</span>
                  </td>
                  <td className="number">{summary.by_severity[severity]}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
        <section className="card">
          <h2>By service</h2>
          <table>
            <tbody>
              {Object.entries(summary.by_service).map(([service, count]) => (
                <tr key={service}>
                  <td>{service.toUpperCase()}</td>
                  <td className="number">{count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </>
  );
}

function Kpi({ label, value }) {
  return (
    <div className="card kpi">
      <span className="muted small">{label}</span>
      <strong>{typeof value === "number" ? formatNumber(value) : value}</strong>
    </div>
  );
}