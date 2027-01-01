# Architecture

IncidentIQ is a set of small services started by one `docker compose up`. Batch jobs turn raw logs and documents into database rows; the API and the web app read those rows; local AI models run in Ollama.

```mermaid
flowchart LR
    subgraph inputs["Inputs"]
        logs[("Loghub logs<br/>HDFS + SSH")]
        docs[("knowledge/<br/>7 runbooks + 20 postmortems")]
    end

    subgraph jobs["Batch jobs (run once, then stop)"]
        subgraph pipeline["pipeline (Python, DuckDB)"]
            bronze["Bronze<br/>raw files"] --> silver["Silver<br/>parsed lines (Parquet)"]
            silver --> gold["Gold<br/>counts per template per minute"]
            gold --> detectors["Detectors A + B<br/>anomaly windows"]
            detectors --> samples["Log samples<br/>5 real lines per window"]
            samples --> load["Load + group into incidents"]
        end
        ingest["ingest<br/>chunk by section + embed"]
    end

    subgraph services["Services (always on)"]
        db[("PostgreSQL 17 + pgvector<br/>incidents, anomalies, log samples,<br/>agent runs, audit log, document_chunks")]
        ollama["Ollama<br/>qwen2.5:3b (answers)<br/>nomic-embed-text (embeddings)"]
        api["FastAPI<br/>JWT login, roles, incidents, approvals,<br/>dashboard, RAG, Diagnosis Agent"]
        web["frontend<br/>React app served by nginx"]
    end

    user(["Engineer / approver<br/>(browser)"])

    logs --> bronze
    load --> db
    docs --> ingest
    ingest -- "embed" --> ollama
    ingest --> db
    user --> web
    web -- "/api/... forwarded" --> api
    api --> db
    api -- "embed, answer,<br/>agent tool calls" --> ollama
```

## Components

| Component | Technology | Job |
| --- | --- | --- |
| `pipeline` | Python, Drain3, DuckDB, Parquet | Downloads the logs, parses them into templates, builds Bronze, Silver and Gold, runs the two anomaly detectors, keeps 5 real log lines per anomaly window, runs 6 quality checks, loads the results and creates incidents. Idempotent. |
| `ingest` | Python | Splits each runbook and postmortem into one chunk per `##` section, embeds the chunks with Ollama and stores them in `document_chunks`. Unchanged documents are skipped. |
| `db` | PostgreSQL 17 + pgvector | One database for everything: incidents and their evidence, approvals, the audit log, data-quality results, and the embedded knowledge chunks (HNSW index). |
| `ollama` | Ollama | Runs the local models, so nothing needs a paid key. CPU by default; `docker-compose.gpu.yml` adds an NVIDIA GPU. |
| `api` | FastAPI | Login (JWT, Argon2), two roles, incidents, anomalies, the approval workflow, dashboard metrics, data quality, `/rag/ask`, and the Diagnosis Agent (`/incidents/{id}/diagnose`, `/agent-runs/{id}`). One error format and JSON logs with a request ID. |
| `frontend` | React (Vite), nginx | Dashboard, incident list and detail (with log lines), the Diagnosis workspace, approvals, and the Ask page. nginx forwards `/api/...` to the API, so the browser talks to one address. |

## Three important flows

**A cited answer (`POST /rag/ask`).** The API embeds the question, finds the 5 closest chunks in pgvector (with optional filters), drops chunks below similarity 0.6, and asks the model to answer only from the numbered chunks. If no chunk is close enough, it answers "Not found in the available sources." without calling the model.

**An agent diagnosis (`POST /incidents/{id}/diagnose`).** The Diagnosis Agent calls four read-only tools, `get_incident(id)`, `get_log_samples(template_ids)`, `search_runbooks(query)` and `find_similar_incidents(text)`, at most 8 times. Guard rails make sure both searches happen and that the strongest log pattern is always searched. A final call in a fixed JSON format writes the diagnosis: it may only cite sections the searches returned, and only use an action type the best runbook names. The fix is saved as **pending**, and every step is saved to `agent_runs.trace`, which the Diagnosis workspace shows.

**A gated fix.** Anyone logged in, or the agent, proposes a fix for an incident. Only an approver can approve or reject it (403 otherwise), and only an approved fix can be marked "Executed (simulated)". Every step writes an `audit_log` row in the same transaction.

## Decisions

The main design choices are recorded as decision records in `docs/adr/`:

- [ADR-0001: Medallion layers with Parquet and DuckDB](adr/0001-medallion-parquet-duckdb.md)
- [ADR-0002: Two anomaly detectors](adr/0002-two-anomaly-detectors.md)
- [ADR-0003: Local models with Ollama, and pgvector in PostgreSQL](adr/0003-local-models-ollama-pgvector.md)
- [ADR-0004: A small agent loop on Ollama tool calling, instead of LangGraph](adr/0004-agent-loop-on-ollama-tool-calling.md)
