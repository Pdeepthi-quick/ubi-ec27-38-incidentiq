// Ask the assistant: answers come only from the runbooks and postmortems,
// with the sections they used (POST /rag/ask). Questions the documents do
// not cover get "Not found in the available sources."

import { useState } from "react";

import { api } from "../api.js";
import { formatLabel } from "../format.js";

const EXAMPLES = [
  "How do I find the addresses behind an SSH brute-force attack?",
  "What should I check when DataNodes log Broken pipe exceptions?",
  "What caused the missing blocks after two DataNodes restarted together?",
  "What is the capital of France?",
];

export default function Ask() {
  const [question, setQuestion] = useState("");
  const [docType, setDocType] = useState("");
  const [service, setService] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function ask(text) {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const body = { question: text };
      if (docType) body.doc_type = docType;
      if (service) body.service = service;
      setResult(await api("/rag/ask", { method: "POST", body }));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event) {
    event.preventDefault();
    ask(question.trim());
  }

  function tryExample(text) {
    setQuestion(text);
    ask(text);
  }

  return (
    <>
      <h1>Ask the runbooks</h1>
      <p className="muted">
        Answers come only from the 7 runbooks and 20 postmortems, and every
        answer names the sections it used.
      </p>

      <form className="card ask" onSubmit={submit}>
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="For example: How do I stop an SSH brute-force attack?"
          rows={3}
          minLength={3}
          maxLength={500}
          required
        />
        <div className="buttons">
          <select value={docType} onChange={(e) => setDocType(e.target.value)}>
            <option value="">Runbooks and postmortems</option>
            <option value="runbook">Runbooks only</option>
            <option value="postmortem">Postmortems only</option>
          </select>
          <select value={service} onChange={(e) => setService(e.target.value)}>
            <option value="">All services</option>
            <option value="hdfs">HDFS</option>
            <option value="ssh">SSH</option>
          </select>
          <button type="submit" disabled={busy}>
            {busy ? "Thinking…" : "Ask"}
          </button>
        </div>
        <div className="examples">
          <span className="muted small">Try:</span>
          {EXAMPLES.map((text) => (
            <button
              key={text}
              type="button"
              className="link small"
              onClick={() => tryExample(text)}
              disabled={busy}
            >
              {text}
            </button>
          ))}
        </div>
      </form>

      {busy && (
        <p className="muted">
          The local model is reading the sources. This takes a few seconds.
        </p>
      )}
      {error && <p className="error">{error}</p>}
      {result && <AnswerCard result={result} />}
    </>
  );
}

function AnswerCard({ result }) {
  return (
    <section className={`card answer ${result.found ? "" : "not-found"}`}>
      <h2>{result.found ? "Answer" : "Not found"}</h2>
      <p className="answer-text">{result.answer}</p>

      {result.citations.length > 0 && (
        <>
          <h3>Sources used</h3>
          <ul className="citations">
            {result.citations.map((c) => (
              <li key={`${c.doc_id}-${c.section}`}>
                <strong>{c.doc_id}</strong> {c.title} › {c.section}{" "}
                <span className="muted small">({formatLabel(c.doc_type)})</span>
              </li>
            ))}
          </ul>
        </>
      )}

      <details>
        <summary className="muted small">
          All {result.sources.length} sections searched, with their similarity
          (numbers in the answer refer to this list)
        </summary>
        <ol className="sources">
          {result.sources.map((s) => (
            <li key={`${s.doc_id}-${s.section}`}>
              <strong>{s.doc_id}</strong> › {s.section}{" "}
              <span className="muted small">
                similarity {s.similarity.toFixed(2)}
              </span>
              <pre>{s.content}</pre>
            </li>
          ))}
        </ol>
      </details>

      <p className="muted small">
        Model {result.model} · {(result.duration_ms / 1000).toFixed(1)} s
      </p>
    </section>
  );
}
