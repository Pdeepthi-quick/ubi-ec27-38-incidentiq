# IncidentIQ: Intelligent IT Incident Management

IncidentIQ reads millions of raw server log lines and turns them into a short list of incidents that an engineer can act on. It finds unusual behaviour in the logs, groups it into incidents, and lets a team track each incident from "open" to "closed", with an approval step before any fix is run.

On the two public datasets used here, it reduces **11,830,776 log lines to 79 incidents**.

> Status: work in progress (UsefulBI pre-onboarding challenge UBI-EC27-38). The data pipeline, anomaly detection, database, backend API and Docker setup are done. The RAG assistant, the Diagnosis Agent and the React frontend are next. See [Project status](#project-status).

---

## Contents

- [The business problem](#the-business-problem)
- [Results so far](#results-so-far)
- [How it works](#how-it-works)
- [Quick start with Docker](#quick-start-with-docker)
- [Local development](#local-development)
- [API overview](#api-overview)
- [Testing and CI](#testing-and-ci)
- [Evidence for the acceptance criteria](#evidence-for-the-acceptance-criteria)
- [Assumptions and limitations](#assumptions-and-limitations)
- [Data sources](#data-sources)
- [Project structure](#project-structure)
- [Project status](#project-status)


---

## The business problem

IT teams have too many logs and too little time. A busy system writes millions of lines a day, and the few lines that matter (a failing disk, a brute-force attack) are hidden among normal messages. Problems are found late, and the **mean time to resolve (MTTR)** grows.

IncidentIQ helps in three ways:

1. **Less noise:** it turns raw lines into a handful of incidents, each backed by evidence from the logs.
2. **Faster diagnosis:** each incident shows exactly which log patterns were unusual and when. A RAG assistant and a Diagnosis Agent will add cited explanations (next phase).
3. **Safe action:** a fix can only be marked as executed after a person with the **approver** role approves it, and every step is recorded in an audit log.

**Main KPI: noise reduction.** How many items an engineer must look at, compared with the raw logs.

## Results so far

| Measure | Value |
| --- | --- |
| Raw log lines (HDFS + SSH) | 11,830,776 |
| Per-minute counts after aggregation (Gold layer) | 94,198 |
| Anomaly windows found | 212 |
| Incidents created | **79** (HDFS 19, SSH 60) |
| Incidents by severity | P1: 9 · P2: 9 · P3: 2 · P4: 59 |
| Anomaly detection on labelled HDFS data | precision **0.893**, recall **1.000** |
| Same detector on held-out blocks (5 random splits) | precision 0.890–0.896, recall 1.000 |
| MTTR (mean time to recovery, measured on the log timeline) | 8.2 minutes |
| Dashboard API response time on the full data | 89.6 ms (limit: 2 s) |

So an engineer reads **79 incidents instead of almost 12 million lines**, about 150,000 times fewer items.

## How it works

```
Loghub logs ─► Bronze ─► Silver ─► Gold ─► anomaly detection ─► PostgreSQL ─► FastAPI ─► (React app, next)
               raw files  clean rows  per-minute    windows and         incidents,     login, incidents,
                                      counts        incidents           audit log      approvals, dashboard
```

### 1. Data pipeline (medallion architecture)

The **medallion architecture** moves data through three layers, each cleaner and smaller than the one before:

| Layer | Holds | Stored as |
| --- | --- | --- |
| **Bronze** | The raw log files, exactly as downloaded | `data/bronze/...` |
| **Silver** | One row per log line: UTC timestamp, level, template ID and fields | Parquet, one folder per day (`date=YYYY-MM-DD`) |
| **Gold** | One row per template per minute, with a count | Parquet, one folder per day |

- **Parsing** splits each line into fields with a regular expression (a text pattern).
- **Templates (Drain3):** [Drain3](https://github.com/logpai/Drain3) groups lines that differ only in their variable parts. `Accepted password for root from 1.2.3.4` becomes `Accepted password for <*> from <*>`. IP addresses, numbers and block IDs are masked first, so templates stay stable.
- **Parquet** is a compressed, column-based file format that keeps data types and is fast to read. **DuckDB** runs SQL directly on these files to build Gold.
- **Idempotent:** running the pipeline twice gives the same result. Each run rewrites only the day folders it touches, and the database load uses **upserts** (insert, or update if the row already exists).
- **6 data-quality checks** run on every run: timestamp parse rate, template coverage, missing fields, negative counts, duplicate Gold keys, and "Gold adds up exactly to Silver" (no lost lines). Results are stored with a run ID and shown by the API.

### 2. Anomaly detection (two detectors)

| Detector | Question it answers | Used for |
| --- | --- | --- |
| **A. Spike detector** (`pipelines/anomalies.py`) | Is a log template suddenly much more frequent than usual? | Incident timing, and all SSH incidents |
| **B. Block detector** (`pipelines/block_anomalies.py`) | Did an HDFS block log something rare, or miss a message that almost every block logs? | Judging HDFS blocks (evaluated against labels) |

**Detector A** scores each template-minute as `(count − expected) / spread`, where the spread is the larger of √expected (the normal wobble of a count, from the Poisson model) and 1.4826 × MAD. **MAD** (median absolute deviation) is a measure of spread that a few extreme minutes cannot distort. Minutes scoring **50 or more** are flagged, and neighbouring flagged minutes merge into one **anomaly window**. The threshold was chosen by window counts: at 10 there were 2,349 windows, at 50 there are 212, a number an engineer can actually review.

**Detector B** flags a block if it contains a template seen in fewer than **1%** of blocks, or is missing a template seen in at least **98%** of blocks. It learns "rare" and "common" from the data. The HDFS labels are used only to measure the result.

**Evaluation on the HDFS labels (AC-02):** precision 0.893 (16,838 true positives, 2,010 false positives) and recall 1.000 (0 missed). Results stay the same for any "common" share from 95% to 98% and any "rare" share from 1% to 2%. A **held-out test** rules out overfitting: choosing the setting on one random half of the blocks and measuring it on the other half gives precision 0.890–0.896 and recall 1.000 on all 5 random splits (`python3 -m pipelines.holdout_evaluation`).

**From windows to incidents:** windows of the same service that start within 30 minutes of each other become one incident. Severity: **P1** = a warning template with score ≥ 200, **P2** = a warning template below 200, **P3** = only INFO templates with score ≥ 200, **P4** = only INFO templates below 200.

### 3. Database and API

- **PostgreSQL 17 with pgvector** holds 10 tables: users, templates, per-minute counts, data-quality results, incidents, anomalies, agent runs, remediation actions, audit log and postmortems. Rules such as allowed statuses, unique keys and "resolved time cannot be before created time" are enforced by the database itself (CHECK, UNIQUE and foreign keys), so even a bug cannot store invalid data.
- **FastAPI** backend with:
  - **Login with JWT:** a signed token that holds the username, role and expiry (60 minutes). Passwords are stored as **Argon2** hashes, a slow, salted, one-way scramble.
  - **Two roles:** `engineer` and `approver`. No token gives **401**; the wrong role gives **403**.
  - A **service layer** that holds the business rules, separate from the HTTP routes, so the coming Diagnosis Agent can reuse the same functions.
  - An **audit log** row for every change (who, what, when, old and new value), written in the same database transaction as the change itself.
  - **One error format** for every error: `{"error": {"code", "message", "request_id"}}`.
  - **JSON logs** with a **request ID** and the response time of every request. The same ID is returned in the `X-Request-ID` header, so a user's error can be matched to the exact log lines.

## Quick start with Docker

**You need:** Git and Docker Desktop (or Docker Engine with Compose v2). About 8 GB of RAM is enough.

```bash
git clone https://github.com/Pdeepthi-quick/ubi-ec27-38-incidentiq.git
cd ubi-ec27-38-incidentiq
cp .env.example .env          # then open .env and change every password and the JWT secret
docker compose up --build
```

This starts four services:

| Service | What it does |
| --- | --- |
| `db` | PostgreSQL + pgvector. Creates the tables on its first start. |
| `pipeline` | A job that runs once: downloads the logs, builds Bronze → Silver → Gold, finds anomalies, loads everything into the database and creates incidents, then stops. Running it again is safe. |
| `api` | Creates the two demo users, then serves the API. |
| `frontend` | The React app, served by nginx on http://localhost:8080. nginx forwards `/api/...` to the API. |

Open **http://localhost:8080** and log in as `engineer` (or `manager` for the approver role), using the passwords you set in `.env` (`SEED_ENGINEER_PASSWORD`, `SEED_APPROVER_PASSWORD`). The API documentation (Swagger) is at **http://localhost:8000/docs**.

The API is ready within a minute. Incidents appear when the `pipeline` job finishes. The first run downloads the logs, so it takes longer.

To stop: `docker compose down`. This keeps the data. `docker compose down -v` also **deletes** the database and the downloaded data.

## Local development

For working on the code, run Python on your machine and only the database in Docker.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # change the values
docker compose up -d db         # database only
```

**Run the pipeline** (from the project folder):

```bash
python3 -m pipelines.run_pipeline        # Bronze -> Silver -> Gold -> anomalies -> quality checks
python3 -m pipelines.load_to_db          # load templates, counts, anomalies and quality results
python3 -m pipelines.create_incidents    # group anomaly windows into incidents
python3 -m pipelines.evaluate_anomalies  # precision and recall on the HDFS labels (AC-02)
```

**Run the API:**

```bash
cd backend
python3 -m app.seed                              # create or update the demo users
uvicorn app.main:app --reload --no-access-log    # http://127.0.0.1:8000/docs
```

## API overview

All endpoints except `/health` and `/auth/token` need a login. The full list, with request and response schemas, is at `/docs` (Swagger UI).

| Method and path | What it does | Who |
| --- | --- | --- |
| `POST /auth/token` | Log in; returns a JWT | anyone |
| `GET /auth/me` | The logged-in user | logged in |
| `GET /incidents` | List incidents, newest first; filters `status`, `service`, `severity`, text search `q`; pages | logged in |
| `GET /incidents/{id}` | One incident with its anomaly windows (the log evidence) | logged in |
| `POST /incidents` | Create an incident by hand | logged in |
| `PATCH /incidents/{id}/status` | Change status (open, investigating, resolved, closed); invalid moves give 409 | logged in |
| `GET /anomalies` | Anomaly windows, optionally for one service | logged in |
| `POST /incidents/{id}/actions` | Propose a fix (starts as `pending`) | logged in |
| `GET /incidents/{id}/actions`, `GET /actions?status=pending` | Actions for an incident; the approval queue | logged in |
| `POST /actions/{id}/approve`, `POST /actions/{id}/reject` | Decide on a pending fix | **approver only** |
| `POST /actions/{id}/execute` | Mark an **approved** fix as executed (simulated) | logged in |
| `GET /dashboard/summary` | Counts, pending approvals, MTTR and the noise-reduction KPI | logged in |
| `GET /dashboard/error-rate?service=ssh&bucket=hour` | Share of WARN/ERROR lines per hour or day | logged in |
| `GET /data-quality` | The newest data-quality results per service | logged in |
| `GET /health` | Is the API running? | anyone |

## Testing and CI

- **pytest** runs about 80 tests for the pipeline and the backend. Tests that need a database create a temporary schema, build the tables in it, and drop it afterwards, so they never touch real data. Without `TEST_DATABASE_URL` set, those tests are skipped.
- **Ruff** checks code style and common mistakes.
- **GitHub Actions CI** runs on every push and pull request:
  - `lint-and-test`: Ruff, then all tests against a real PostgreSQL 17 service, failing if backend coverage drops below 60% (it is about 97%).
  - `docker`: builds both images from `.env.example` and checks that the API starts and answers `/health`.

```bash
ruff check .
pytest -q
```

## Evidence for the acceptance criteria

| ID | Criterion | Evidence |
| --- | --- | --- |
| AC-01 | Parsing covers more than 95% of lines | Parse rate 100%, template coverage 100% (data-quality checks, `GET /data-quality`) |
| AC-02 | Precision and recall on HDFS labels, recall ≥ 0.6 | Precision 0.893, recall 1.000 (`python3 -m pipelines.evaluate_anomalies`); held-out test over 5 random splits: precision 0.890–0.896, recall 1.000 (`python3 -m pipelines.holdout_evaluation`) |
| AC-04 | 403 for non-approvers; every approved action audited | `tests/backend/test_actions.py`: engineer gets 403; a query finds 0 approved actions without an audit record |
| AC-05 | Dashboard in under 2 seconds | `GET /dashboard/summary`: 89.6 ms on the full data, from the API's own JSON request log |
| AC-06 | Running twice keeps Gold row counts, 0 duplicates | Two runs: HDFS 14,769 and SSH 79,429 Gold rows both times, 0 duplicate keys; the database load and incident creation are idempotent too |
| AC-07 | `docker compose up` from a clean clone | `docker-compose.yml` + `.env.example`; the CI `docker` job checks it on every push |
| AC-08 | CI runs lint and tests on every push and PR | `.github/workflows/ci.yml` |
| AC-09 | Backend coverage ≥ 60% | About 97%, enforced in CI |
| AC-10 | Swagger lists every endpoint with schemas | `/docs` |
| AC-11 | 401 without login, 403 for the wrong role | `tests/backend/test_auth.py`, `tests/backend/test_errors_and_logging.py` |
| AC-14 | No secrets in Git history | `.env` is in `.gitignore` and was never committed; secrets come only from environment variables; `.dockerignore` keeps `.env` out of images |

AC-03, AC-12 and AC-13 (cited diagnosis, RAG evaluation, agent trace) come with the next phase.

## Assumptions and limitations

**Assumptions**

- **Time zone:** the logs carry no time zone, so all timestamps are treated as **UTC**.
- **SSH year:** SSH lines have no year. The log runs from December into January, so December lines get 2015 and January lines 2016. Only the order of events matters.
- **Replay, not live:** the logs are historical files. An incident's `created_at` is the start of its first anomaly window, as if a live system had raised it at that moment. Detected incidents have no human creator (`created_by` is empty).
- **MTTR on the log timeline:** MTTR is measured from an incident's first anomaly window to the end of its last one. Using "resolved in the app minus created" would compare a 2008 log time with today.
- **Severity rule** (P1 to P4) is a simple rule of my own; a real team would tune it.

**Limitations**

- Detector B was first tuned on the same labels it is measured on. A held-out test (choose the setting on one random half of the blocks, measure it on the other half, 5 random splits) gives the same result, precision 0.890–0.896 and recall 1.000, so it is not overfitting. It is still one dataset: on other systems the 1% and 98% may need tuning again.
- Detector A has many false alarms on bursty HDFS traffic (block precision 0.029): busy is not the same as broken. It is used for timing and SSH, not to judge HDFS blocks.
- Detector B needs block IDs, so it works only for HDFS. SSH relies on Detector A, and SSH has no labels to measure against.
- The SSH log has gaps (nothing on 24, 25, 27 and 28 Dec, and almost nothing on 26 Dec). Problems during a gap cannot be detected.
- Drain3 merged the "PacketResponder … terminating" lines into a broader template.
- A JWT cannot be cancelled before it expires (60 minutes). Fine for a demo; production would add refresh tokens or a block list.

## Data sources

Both datasets come from **[Loghub](https://github.com/logpai/loghub)**, a collection of public system logs, and are downloaded automatically by `pipelines/fetch_loghub.py`. The raw files are not stored in this repository.

| Dataset | What it is | Labels |
| --- | --- | --- |
| **HDFS_v1** | Logs from a Hadoop Distributed File System cluster, where files are stored as blocks | Yes: each block is marked Normal or Anomaly |
| **SSH** (OpenSSH) | Login logs from one server, including many failed logins from a brute-force attack | No |

The Loghub datasets are freely available for research or academic work, provided the Loghub repository is referenced and the paper is cited:

> Jieming Zhu, Shilin He, Pinjia He, Jinyang Liu, Michael R. Lyu. *Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics.* IEEE International Symposium on Software Reliability Engineering (ISSRE), 2023.

## Project structure

```
backend/app/          FastAPI app
  routers/            HTTP endpoints (auth, incidents, anomalies, actions, dashboard)
  services/           business rules and SQL (incidents, actions, dashboard, audit)
  schemas.py          request and response models
  auth.py, security.py   login, JWT, password hashing, role checks
  errors.py, middleware.py, logging_config.py   error format, request ID, JSON logs
pipelines/            data pipeline: fetch, parse, templates, silver, gold,
                      anomalies, block_anomalies, quality, load_to_db, create_incidents
infra/db/init/        SQL run on the database's first start (extensions, schema)
tests/                pytest tests for the backend and the pipeline
.github/workflows/    CI
docker-compose.yml    the full stack: db, pipeline, api
```

## Project status

- [x] Data pipeline: Bronze, Silver, Gold, data-quality checks, idempotent runs
- [x] Anomaly detection with evaluation on HDFS labels
- [x] PostgreSQL schema, data load, incident creation
- [x] Backend: login and roles, incidents, anomalies, approval workflow, dashboard, data quality, error format, JSON logs
- [x] Docker images, full compose stack, CI with tests and image builds
- [ ] React frontend (dashboard, incidents, approvals)
- [ ] RAG over runbooks and postmortems, with cited answers and an evaluation set
- [ ] Diagnosis Agent with tools, a stored trace and approval before execution
- [ ] Architecture and ER diagrams, decision records (ADRs), runbook, slide deck
