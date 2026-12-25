// Operations overview (FR-M05): headline numbers from GET /dashboard/summary,
// the error-rate time series from the Gold layer (FR-M03), incidents by
// severity, and the latest data-quality checks. The page shows how long the
// summary took to load, as evidence for AC-05.

import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "../api.js";
import { formatLabel, formatNumber } from "../format.js";

const SEVERITIES = ["P1", "P2", "P3", "P4"];
const SEVERITY_COLOURS = {
  P1: "#c62828",
  P2: "#ef6c00",
  P3: "#f9a825",
  P4: "#78909c",
};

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
          value={
            summary.mttr_minutes == null ? "–" : `${summary.mttr_minutes} min`
          }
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

      <ErrorRateChart />

      <div className="two-columns">
        <section className="card">
          <h2>By severity</h2>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart
              data={SEVERITIES.map((severity) => ({
                severity,
                incidents: summary.by_severity[severity] || 0,
              }))}
              margin={{ top: 8, right: 8, bottom: 0, left: -20 }}
            >
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="severity" />
              <YAxis allowDecimals={false} />
              <Tooltip />
              <Bar dataKey="incidents" name="Incidents">
                {SEVERITIES.map((severity) => (
                  <Cell key={severity} fill={SEVERITY_COLOURS[severity]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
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

      <QualityChecks />
    </>
  );
}

// Share of WARN/ERROR lines per hour or day, from the Gold minute counts.
function ErrorRateChart() {
  const [service, setService] = useState("hdfs");
  const [bucket, setBucket] = useState("hour");
  const [points, setPoints] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setPoints(null);
    setError("");
    api(`/dashboard/error-rate?service=${service}&bucket=${bucket}`)
      .then((rows) =>
        setPoints(
          rows.map((row) => ({
            time: row.bucket_start,
            rate: Math.round(row.error_rate * 1000) / 10,
            lines: row.total_lines,
          })),
        ),
      )
      .catch((err) => setError(err.message));
  }, [service, bucket]);

  return (
    <section className="card">
      <div className="title-row">
        <h2>Error rate over time</h2>
        <div className="filters">
          <select value={service} onChange={(e) => setService(e.target.value)}>
            <option value="hdfs">HDFS</option>
            <option value="ssh">SSH</option>
          </select>
          <select value={bucket} onChange={(e) => setBucket(e.target.value)}>
            <option value="hour">Per hour</option>
            <option value="day">Per day</option>
          </select>
        </div>
      </div>
      <p className="muted small">
        Share of WARN and ERROR lines among all lines, from the Gold layer
        (times in UTC).
      </p>
      {error && <p className="error">{error}</p>}
      {!error && !points && <p className="muted">Loading chart…</p>}
      {points && points.length === 0 && (
        <p className="muted">No log lines for this service yet.</p>
      )}
      {points && points.length > 0 && (
        <ResponsiveContainer width="100%" height={260}>
          <LineChart
            data={points}
            margin={{ top: 8, right: 16, bottom: 0, left: 0 }}
          >
            <CartesianGrid strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="time"
              tick={{ fontSize: 12 }}
              tickFormatter={(time) => shortTime(time, bucket)}
              minTickGap={40}
            />
            <YAxis
              width={60}
              tick={{ fontSize: 12 }}
              tickFormatter={(value) => `${value}%`}
            />
            <Tooltip
              labelFormatter={(time) => shortTime(time, bucket)}
              formatter={(value, name, item) => [
                `${value}% of ${formatNumber(item.payload.lines)} lines`,
                "WARN/ERROR",
              ]}
            />
            <Line
              type="linear"
              dataKey="rate"
              stroke="#3157d5"
              dot={false}
              strokeWidth={2}
            />
          </LineChart>
        </ResponsiveContainer>
      )}
    </section>
  );
}

// "10 Nov 14:00" for hours, "10 Nov 2008" for days, in UTC.
function shortTime(iso, bucket) {
  const options =
    bucket === "hour"
      ? { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }
      : { day: "2-digit", month: "short", year: "numeric" };
  return new Date(iso).toLocaleString("en-GB", { ...options, timeZone: "UTC" });
}

// The newest result of each data-quality check, per service.
function QualityChecks() {
  const [checks, setChecks] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/data-quality")
      .then(setChecks)
      .catch((err) => setError(err.message));
  }, []);

  return (
    <section className="card">
      <h2>Data quality (latest pipeline run)</h2>
      {error && <p className="error">{error}</p>}
      {!error && !checks && <p className="muted">Loading…</p>}
      {checks && checks.length === 0 && (
        <p className="muted">No pipeline run has been loaded yet.</p>
      )}
      {checks && checks.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Service</th>
              <th>Check</th>
              <th className="number">Value</th>
              <th className="number">Threshold</th>
              <th>Result</th>
            </tr>
          </thead>
          <tbody>
            {checks.map((check) => (
              <tr key={`${check.service}-${check.check_name}`}>
                <td>{check.service.toUpperCase()}</td>
                <td>{formatLabel(check.check_name)}</td>
                <td className="number">{formatNumber(check.metric_value)}</td>
                <td className="number">{formatNumber(check.threshold)}</td>
                <td>
                  <span
                    className={`status ${check.passed ? "completed" : "failed"}`}
                  >
                    {check.passed ? "Passed" : "Failed"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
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
