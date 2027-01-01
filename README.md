# IncidentIQ: Intelligent IT Incident Management

> UsefulBI Pre-Onboarding Engineering Challenge 2027 · Assignment ID: `UBI-EC27-38` · Candidate: `P Deepthi (RVCE, Bangalore)`

## 1. Overview

IT operations engineers lose time searching millions of log lines for the few that matter, and fixes are sometimes applied without evidence or a record of who approved them. **IncidentIQ** ingests public Loghub logs (HDFS and OpenSSH), detects unusual behaviour, groups it into incidents with real log lines as evidence, answers questions from runbooks and past postmortems **with citations**, and runs a **Diagnosis Agent** that proposes a fix. A fix only becomes "Executed (simulated)" after an **incident manager (approver)** approves it, and every step is written to an audit log.

On the two datasets it reduces **11,830,776 log lines to 79 incidents**.

| Measured result | Value |
| --- | --- |
| Log lines → incidents | 11,830,776 → 79 (HDFS 19, SSH 60) |
| Anomaly detection on the HDFS labels (AC-02) | precision **0.893**, recall **1.000**; on 5 held-out splits precision 0.890 to 0.896, recall 1.000 |
| RAG assistant, 20 questions with 4 unanswerable (AC-12) | retrieval hit rate 100%, answer correctness 80% (qwen2.5:3b) or 95% (qwen2.5:7b), 4 of 4 unanswerable declined |
| Diagnosis Agent on all 79 incidents (AC-03) | 67 of 72 labelled incidents correct, a runbook cited in 78 of 79 runs, 10 of 10 in the 10-run test |
| Dashboard API response time (AC-05) | 89.6 ms (limit 2 s) |
| MTTR, measured on the log timeline (FR-G03) | 8.2 minutes |
| Backend test coverage (AC-09) | 94% (CI fails below 60%) |
| Secrets in Git history (AC-14) | none: gitleaks scanned all 95 commits on 25 Dec 2026 |

**Assumptions:** the logs carry no time zone, so times are treated as UTC; SSH lines carry no year (December → 2015, January → 2016) and no level, so failed or suspicious logins count as WARN; anomaly windows of one service that start within 30 minutes of each other form one incident; restarts and rollbacks are simulated; MTTR is measured on the log timeline, not on real response times; the hours-saved figure in the presentation is an estimate.

**Out of scope:** live log streaming, running real commands on servers, cloud deployment, production hardening (HTTPS, refresh tokens, single sign-on), hosted LLM APIs, and the two optional features marked "not built" in section 3.

## 2. Architecture

![Architecture](docs/architecture.png)

The diagram source, the components and the three key flows are in [docs/architecture.md](docs/architecture.md); the 12 database tables in [docs/er-diagram.md](docs/er-diagram.md); and the main decisions, with the alternatives considered, in four decision records in [docs/adr](docs/adr/).

| Tier | Technology | Folder |
|---|---|---|
| Presentation | React 19 (Vite), React Router, Recharts, served by nginx | `frontend/` |
| Application | FastAPI, Pydantic, PostgreSQL 17, JWT login with Argon2 passwords | `backend/` |
| Data & AI | Python, Drain3, DuckDB on Parquet; local LLM via Ollama (`qwen2.5:3b`, `nomic-embed-text`); pgvector; agent loop on Ollama tool calling | `pipelines/`, `backend/app/rag/`, `backend/app/agent/`, `knowledge/`, `evaluation/` |
| DevOps | Docker, Docker Compose, GitHub Actions | `infra/`, `docker-compose.yml`, `.github/workflows/` |

Two choices differ from the template's suggestions, on purpose:

- **DuckDB on Parquet instead of PySpark or pandas.** About 12 million lines fit on one laptop; DuckDB runs SQL straight on the Parquet files with no cluster ([ADR-0001](docs/adr/0001-medallion-parquet-duckdb.md)).
- **A small agent loop of our own instead of LangGraph.** The flow is short, and the parts that matter (guard rails, a step-by-step trace in our own table) would be our own code either way ([ADR-0004](docs/adr/0004-agent-loop-on-ollama-tool-calling.md)).

There is no top-level `ai/` folder: the RAG and agent code run inside the API process, so they live in `backend/app/rag/` and `backend/app/agent/`. The documents they read are in `knowledge/`, and their evaluation sets and results in `evaluation/`.

## 3. Features

- [x] **FR-M01** – Ingest 2 Loghub datasets: HDFS_v1 and OpenSSH, 11,830,776 lines in total, downloaded automatically into Bronze unchanged.
- [x] **FR-M02** – Log parsing to templates with a regular expression per format and Drain3: timestamp parse rate and template coverage are both **100%** for both services (AC-01 asks for more than 95%), checked on every run.
- [x] **FR-M03** – Gold error-rate time series (the dashboard chart, `GET /dashboard/error-rate`) and anomaly windows (212 windows from Detector A; Detector B scores HDFS blocks against the labels).
- [x] **FR-M04** – Incident creation, by the detector or by hand (`POST /incidents`), and the lifecycle open → investigating → resolved → closed; invalid moves are refused (409).
- [x] **FR-M05** – Operations overview: KPIs, the noise-reduction funnel, error-rate and severity charts, data-quality results, and the load time on screen.
- [x] **FR-M06** – RAG over 7 runbooks written for this project and 20 synthetic postmortems: cited answers, or "Not found in the available sources."
- [x] **FR-M07** – Diagnosis Agent with four read-only tools, a stored step trace, and approval before a fix can be marked "Executed (simulated)".
- [x] **FR-G01** – Similar incident search: the agent's `find_similar_incidents(text)` tool searches the past postmortems.
- [ ] **FR-G02** – Postmortem draft: not built (optional).
- [x] **FR-G03** – MTTR on the dashboard, measured on the log timeline.
- [x] **FR-S01** – Labelled anomaly evaluation on the HDFS labels, including 5 held-out splits.
- [ ] **FR-S02** – Webhook alert simulation: not built (optional).

**Screens:** Login · Dashboard (operations overview) · Incidents (search and filters) · Incident detail with log evidence · Diagnose (the Diagnosis workspace with the agent's step trace) · Approvals (approver only) · Ask (the RAG assistant).

## 4. Datasets

| Dataset | Source URL | Licence | Downloaded on | Volume |
|---|---|---|---|---|
| HDFS_v1 (Loghub) | [github.com/logpai/loghub](https://github.com/logpai/loghub), file `HDFS_v1.zip` from [Zenodo record 8196385](https://zenodo.org/records/8196385) | Free for research and academic work; cite the Loghub paper | 4 Dec 2026 | 11,175,629 lines; 575,061 blocks labelled Normal or Anomaly |
| OpenSSH (Loghub) | same repository, file `SSH.tar.gz` from the same Zenodo record | Free for research and academic work; cite the Loghub paper | 4 Dec 2026 | 655,147 lines, no labels |
| Runbooks | `knowledge/runbooks/` | Written for this project | not downloaded | 7 documents |
| Postmortems (synthetic) | `knowledge/postmortems/` | Synthetic, generated for this project | not downloaded | 20 documents |

The full raw logs (about 1.5 GB) are not stored in this repository; the pipeline downloads them. `data/sample/` holds the first 2,000 lines of each log file, so the format can be seen without downloading. Lineage: raw files (Bronze) → parsed lines and templates (Silver) → per-minute counts, anomaly windows, log samples and quality results (Gold) → PostgreSQL → API → screens; the table of every step is in the Technical Runbook, section 9. Synthetic data: `python3 knowledge/generate_postmortems.py` writes the same 20 postmortems on every run.

The Loghub datasets are used as their authors ask:

> Jieming Zhu, Shilin He, Pinjia He, Jinyang Liu, Michael R. Lyu. *Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics.* IEEE International Symposium on Software Reliability Engineering (ISSRE), 2023. arXiv:2008.06448.

## 5. Prerequisites

- **Git** and **Docker Desktop** (or Docker Engine with Compose v2). An 8 GB RAM laptop is enough.
- About 10 GB of free disk space (estimate): the raw logs, their Parquet copies, and about 2.2 GB of models.
- **Ollama runs inside Docker**, so nothing else needs installing. On the first start the `models` service pulls `qwen2.5:3b` and `nomic-embed-text`. To run the API outside Docker instead, install Ollama and run `ollama pull qwen2.5:3b` and `ollama pull nomic-embed-text`.
- Optional: an NVIDIA GPU with its driver, for faster answers (see section 7). No cloud account is needed.

## 6. Configuration

Copy `.env.example` to `.env` and set the values. **Never commit `.env`** (it is in `.gitignore` and `.dockerignore`).

| Variable | Purpose |
|---|---|
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Database login and name (the template's `DATABASE_URL` is built from these) |
| `POSTGRES_HOST`, `POSTGRES_PORT` | Where the database is, when Python runs on your computer |
| `JWT_SECRET` | Secret that signs login tokens (make one with `python3 -c "import secrets; print(secrets.token_urlsafe(32))"`) |
| `ACCESS_TOKEN_MINUTES` | How long a login lasts (default 60) |
| `SEED_ENGINEER_PASSWORD`, `SEED_APPROVER_PASSWORD` | Passwords of the demo users `engineer` and `manager` (the approver) |
| `API_PORT`, `FRONTEND_PORT`, `OLLAMA_PORT` | Ports on your computer (default 8000, 8080, 11434) |
| `OLLAMA_URL` | Where the API finds Ollama (inside Docker: `http://ollama:11434`) |
| `OLLAMA_CHAT_MODEL`, `OLLAMA_EMBED_MODEL` | The models (the template's `LLM_PROVIDER` is always Ollama here). With a 6 GB+ NVIDIA GPU, `qwen2.5:7b` answers better |
| `COMPOSE_FILE` (optional) | Uncomment to add `docker-compose.gpu.yml` for an NVIDIA GPU |
| `RAG_TOP_K`, `RAG_MIN_SIMILARITY` (optional) | Chunks retrieved per question (default 5) and the "not found" threshold (default 0.6) |
| `AGENT_MAX_STEPS`, `AGENT_TIMEOUT_SECONDS` (optional) | The agent's step limit (default 8 tool calls) and time limit (default 150 s) |
| `VITE_API_BASE_URL` (in `frontend/.env`, optional) | Where the web app sends API calls (default `/api`) |

## 7. Run locally

```bash
git clone https://github.com/Pdeepthi-quick/ubi-ec27-38-incidentiq.git
cd ubi-ec27-38-incidentiq
cp .env.example .env          # then set every password and JWT_SECRET
docker compose up --build
# web app: http://localhost:8080  ·  API docs: http://localhost:8000/docs
```

| Service | What it does |
| --- | --- |
| `db` | PostgreSQL 17 + pgvector; creates all tables on its first start (`infra/db/init/`) |
| `pipeline` | Runs once: downloads the logs, builds Bronze → Silver → Gold, finds anomalies, keeps sample log lines, runs the quality checks, loads the database and creates incidents. Running it again is safe (idempotent) |
| `ollama` | Serves the local models |
| `models` | Runs once: pulls the two models |
| `ingest` | Runs once: splits the runbooks and postmortems into sections, embeds them and stores them in pgvector (unchanged documents are skipped) |
| `api` | Creates the demo users, then serves the API |
| `frontend` | The React app, served by nginx, which forwards `/api/...` to the API |

Log in at http://localhost:8080 as `engineer`, or as `manager` to approve fixes, with the passwords from `.env`. The first run downloads the logs and the models, so incidents and answers appear only after the `pipeline`, `models` and `ingest` jobs have finished (`docker compose ps` shows them as exited).

Useful commands:

```bash
docker compose run --rm --build pipeline                    # run the whole pipeline again
docker compose run --rm --build -v "$PWD/evaluation:/evaluation" ingest python -m app.rag.evaluate     # RAG evaluation
docker compose run --rm --build -v "$PWD/evaluation:/evaluation" ingest python -m app.agent.evaluate   # agent on every incident
docker compose run --rm --build -v "$PWD/evaluation:/evaluation" ingest python -m app.agent.evaluate --incident 1 --repeats 10 --output agent_repeat_results.md
docker compose down                                    # stop (keeps the data); add -v to delete it
```

**NVIDIA GPU:** uncomment the `COMPOSE_FILE` line in `.env`; every `docker compose` command then also uses `docker-compose.gpu.yml`.

**Development without Docker for Python:** `python3 -m venv .venv`, `source .venv/bin/activate`, `pip install -r requirements-dev.txt`, `docker compose up -d db ollama`, then `python3 -m pipelines.run_pipeline`, `python3 -m pipelines.load_to_db`, `python3 -m pipelines.create_incidents`, and `cd backend && uvicorn app.main:app --reload`. For the web app: `cd frontend && npm install && npm run dev` (http://localhost:5173).

## 8. Tests and CI

```bash
pip install -r requirements-dev.txt
ruff check .
TEST_DATABASE_URL=postgresql://incidentiq:<password>@localhost:5432/incidentiq pytest -q --cov=backend/app
```

Tests that need the database create a temporary schema, build the tables in it and drop it afterwards, so they never touch real data; without `TEST_DATABASE_URL` they are skipped. The model is replaced by a scripted fake in the RAG and agent tests, so no test needs Ollama. 187 tests cover the pipeline (parsing, Silver, Gold, detectors, quality checks, idempotency, log samples, loading), the API (login, 401 and 403, incidents, the approval gate and its audit records, dashboard, error format and request logs), the RAG assistant (chunking, ingestion, retrieval, cited answers, evaluation) and the agent (tools, guard rails, limits, trace, evaluation).

CI: `.github/workflows/ci.yml` runs on every push and pull request:

- `lint-and-test`: Ruff, then all tests against a real PostgreSQL 17 + pgvector service; fails if backend coverage is below 60%.
- `docker`: builds every image from `.env.example`, starts the database, API and web app, and checks `/health` directly and through nginx.
- `frontend`: installs the locked packages and builds the web app.

## 9. Deployment

Local Docker Compose is the supported deployment (section 7). Checklist after `docker compose up --build`:

1. `docker compose ps`: `db`, `ollama`, `api` and `frontend` are running; `pipeline`, `models` and `ingest` exited with code 0.
2. http://localhost:8000/health answers `{"status":"ok"}`, and http://localhost:8000/docs lists every endpoint.
3. http://localhost:8080: logging in works, and the dashboard shows 79 incidents and the charts.
4. The Ask page answers a runbook question with citations, and "What is the capital of France?" with "Not found in the available sources."
5. The Diagnose page runs the agent on an incident and shows its step trace; the proposed fix waits on the Approvals page, where only `manager` can approve it.

**Clean-clone test (AC-07), 25 Dec 2026:** a fresh clone with only the steps above and `.env.example` started with every job exiting cleanly. The web app and API were up in under a minute and the pipeline finished in about 8 minutes; the AI features were ready after 33 minutes in total, 32.5 of them spent downloading the two models (2.2 GB) on a slow connection. The model download happens only once. The CI `docker` job also builds and starts the stack from a clean checkout with `.env.example` on every push. No cloud deployment is used (optional in the brief).

## 10. RAG evaluation results

| Metric | Result |
|---|---|
| Questions (unanswerable) | 20 (4) |
| Retrieval hit rate @5 | 100% |
| Answer correctness | 80% with `qwen2.5:3b` (the default), 95% with `qwen2.5:7b` |
| Unanswerable questions declined | 4 of 4 |

Questions: `evaluation/rag_questions.json`. Results: `evaluation/rag_results.md` (3B), `evaluation/rag_results_7b.md` and the comparison in `evaluation/model_comparison.md`.

**Diagnosis Agent evaluation** (labels for the 21 log patterns in `evaluation/agent_labels.json`, judged from the runbooks' Symptoms and Fix sections):

| Metric | Result |
|---|---|
| Runs | 79 incidents, all completed |
| A runbook cited (AC-03) | 78 of 79 runs; 10 of 10 in the 10-run test on incident 1, with the same first runbook and action type every time |
| Expected runbook cited | 93% of labelled runs |
| Action type allowed by the runbook | 100% |
| Correct (all of the above) | 67 of 72 labelled runs (93%) |
| Tool calls and time per run | 5 on average, 6.4 s on average (RTX 4050 laptop GPU) |

Results: `evaluation/agent_results.md`, `evaluation/agent_repeat_results.md`, and the first run before the fixes it led to in `evaluation/agent_results_first_run.md`.

Both evaluations were last run on 25 Dec 2026 against the knowledge base as committed; the agent's run came after the fix that sends back a diagnosis cut off at the length limit, and its scores did not change. Of the 5 misses, 4 cite RB-05 instead of RB-06 on SSH patterns where the two runbooks overlap. The fifth, incident 26 ('fatal: no hostkey alg'), is a pattern no runbook describes: in the evaluation it cited nothing, while a later run matched RB-05 and proposed a brute-force fix, which an approver would reject.

## 11. Screenshots

| | |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) Dashboard: KPIs, noise reduction, error rate, data quality | ![Incidents](docs/screenshots/incidents.png) Incidents with search and filters |
| ![Incident detail](docs/screenshots/incident-detail.png) Incident detail with real log lines | ![Diagnose](docs/screenshots/diagnose.png) Diagnosis workspace: cited answer and pending fix |
| ![Step trace](docs/screenshots/trace.png) The agent's step trace | ![Approvals](docs/screenshots/approvals.png) Approvals (approver only) |
| ![Ask](docs/screenshots/ask.png) Ask: a cited answer | ![Phone](docs/screenshots/phone.png) Layout at 375 px |

## 12. Acknowledgements and AI assistance

**Data and research:** the Loghub datasets and paper (section 4) by the LogPAI team.

**Open-source software:** [Drain3](https://github.com/logpai/Drain3) (log templates), [DuckDB](https://duckdb.org/), [Apache Arrow / Parquet](https://arrow.apache.org/), [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [psycopg](https://www.psycopg.org/), [PyJWT](https://pyjwt.readthedocs.io/), [pwdlib](https://github.com/frankie567/pwdlib) (Argon2), [PostgreSQL](https://www.postgresql.org/), [pgvector](https://github.com/pgvector/pgvector), [Ollama](https://ollama.com/), [React](https://react.dev/), [Vite](https://vite.dev/), [React Router](https://reactrouter.com/), [Recharts](https://recharts.org/), [nginx](https://nginx.org/), [pytest](https://docs.pytest.org/) and [Ruff](https://docs.astral.sh/ruff/).

**Models:** `qwen2.5:3b` (Qwen team, Alibaba Cloud) and `nomic-embed-text` (Nomic AI), run locally through Ollama.

**AI assistance,** as the guidelines allow:

- **Claude (Anthropic)**: It drafted code (pipeline, backend, frontend, Diagnosis Agent, tests, Docker and CI) . It also drafted the 7 runbooks and the generator of the 20 synthetic postmortems. I reviewed all of it.
- **ChatGPT (OpenAI)**, to understand concepts and explain them in simpler words.

**My own work:** **My Ownership and Contributions:** I independently conceived, designed, developed, and implemented this project, taking complete ownership of its architecture, technical direction, and final outcome. I made the major engineering decisions, including selecting the detection thresholds, retaining both detectors, choosing the 3B model as the default, and defining the final evaluation labels. I personally configured the development environment, executed all commands and experiments, conducted testing and evaluations, and verified every result before documenting it. Through extensive manual testing, I identified and fixed three issues that automated tests had missed: incorrect timestamps on reopened incidents, unclear error messages, and diagnostic responses being cut off mid-sentence. I independently handled debugging, optimization, validation, and integration, ensuring the application worked as intended. Every major design choice, implementation detail, and evaluation decision was driven by my own technical judgment.

## 13. Known limitations

- **Batch, not live:** the logs are historical files, so new data appears only after the pipeline runs again. The dashboard is computed fresh from the database on every load.
- **What the data allows:** the logs carry no time zone (all times are treated as UTC), SSH lines have no year, and SSH has no labels, so SSH detection cannot be measured the way HDFS detection is.
- **A small local model:** `qwen2.5:3b` runs on a laptop GPU and is less accurate than larger models (80% answer correctness against 95% for 7B). The agent can occasionally pick the wrong runbook, which is why no fix runs until an approver accepts it.

The full list, including production gaps such as HTTPS and refresh tokens, is in the Technical Runbook submitted with this project.
