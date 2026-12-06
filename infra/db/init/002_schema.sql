-- IncidentIQ database schema.
-- Runs once, the first time the database starts with an empty volume,
-- after 001_extensions.sql. It follows the ER design (docs/er-diagram.md).
-- The document_chunks table for the RAG assistant is added later, once the
-- embedding model (and so the vector size) is chosen.

-- People who log in. Passwords are stored only as hashes.
CREATE TABLE users (
    id            bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username      text        NOT NULL UNIQUE,
    password_hash text        NOT NULL,
    role          text        NOT NULL CHECK (role IN ('engineer', 'approver')),
    created_at    timestamptz NOT NULL DEFAULT now()
);

-- One row per log template, loaded from Gold templates.parquet.
-- pipeline_template_id is the template's ID inside the pipeline (Drain3).
CREATE TABLE log_templates (
    id                   bigint  GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    service              text    NOT NULL CHECK (service IN ('hdfs', 'ssh')),
    pipeline_template_id integer NOT NULL,
    template             text    NOT NULL,
    level                text    NOT NULL CHECK (level IN ('INFO', 'WARN', 'ERROR')),
    UNIQUE (service, pipeline_template_id)
);

-- Lines per template per minute (Gold template_minute_counts).
-- The two-column primary key means a reload can never create duplicates.
CREATE TABLE log_events_agg (
    template_id bigint      NOT NULL REFERENCES log_templates (id),
    minute      timestamptz NOT NULL,
    event_count integer     NOT NULL CHECK (event_count >= 0),
    PRIMARY KEY (template_id, minute)
);
CREATE INDEX log_events_agg_minute_idx ON log_events_agg (minute);

-- Results of the pipeline's data-quality checks, shown in the app.
CREATE TABLE data_quality_results (
    id           bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id       uuid        NOT NULL,
    service      text        NOT NULL CHECK (service IN ('hdfs', 'ssh')),
    check_name   text        NOT NULL,
    metric_value numeric     NOT NULL,
    threshold    numeric     NOT NULL,
    passed       boolean     NOT NULL,
    checked_at   timestamptz NOT NULL,
    UNIQUE (run_id, service, check_name)
);
CREATE INDEX data_quality_results_checked_at_idx ON data_quality_results (checked_at);

-- Incidents people work on. created_by is NULL when the detector created it.
CREATE TABLE incidents (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title       text        NOT NULL,
    service     text        NOT NULL CHECK (service IN ('hdfs', 'ssh')),
    severity    text        NOT NULL CHECK (severity IN ('P1', 'P2', 'P3', 'P4')),
    status      text        NOT NULL DEFAULT 'open'
                CHECK (status IN ('open', 'investigating', 'resolved', 'closed')),
    created_by  bigint      REFERENCES users (id),
    created_at  timestamptz NOT NULL DEFAULT now(),
    resolved_at timestamptz,
    CHECK (resolved_at IS NULL OR resolved_at >= created_at)
);
CREATE INDEX incidents_status_idx ON incidents (status);
CREATE INDEX incidents_service_idx ON incidents (service);
CREATE INDEX incidents_created_at_idx ON incidents (created_at);

-- Anomaly windows from Gold. incident_id stays NULL until grouped.
CREATE TABLE anomalies (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    template_id    bigint      NOT NULL REFERENCES log_templates (id),
    incident_id    bigint      REFERENCES incidents (id),
    window_start   timestamptz NOT NULL,
    window_end     timestamptz NOT NULL,
    observed_count integer     NOT NULL CHECK (observed_count >= 0),
    expected_count numeric     NOT NULL CHECK (expected_count >= 0),
    score          numeric     NOT NULL,
    detected_at    timestamptz NOT NULL DEFAULT now(),
    CHECK (window_end > window_start),
    UNIQUE (template_id, window_start)
);
CREATE INDEX anomalies_window_start_idx ON anomalies (window_start);
CREATE INDEX anomalies_incident_id_idx ON anomalies (incident_id);

-- Every Diagnosis Agent run, with its full tool-call trace (AC-13).
CREATE TABLE agent_runs (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incident_id    bigint      NOT NULL REFERENCES incidents (id),
    requested_by   bigint      NOT NULL REFERENCES users (id),
    status         text        NOT NULL DEFAULT 'running'
                   CHECK (status IN ('running', 'completed', 'failed', 'timed_out')),
    step_count     integer     NOT NULL DEFAULT 0 CHECK (step_count >= 0),
    trace          jsonb       NOT NULL DEFAULT '[]'::jsonb,
    recommendation text,
    citations      jsonb       NOT NULL DEFAULT '[]'::jsonb,
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    CHECK (finished_at IS NULL OR finished_at >= started_at)
);
CREATE INDEX agent_runs_incident_id_idx ON agent_runs (incident_id);

-- Fixes proposed for an incident. Only an approver can decide them.
-- A pending action has no decision yet; any other status must say who
-- decided and when.
CREATE TABLE remediation_actions (
    id           bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incident_id  bigint      NOT NULL REFERENCES incidents (id),
    agent_run_id bigint      REFERENCES agent_runs (id),
    action_type  text        NOT NULL
                 CHECK (action_type IN ('restart_service', 'rollback', 'other')),
    description  text        NOT NULL,
    status       text        NOT NULL DEFAULT 'pending'
                 CHECK (status IN ('pending', 'approved', 'rejected', 'executed_simulated')),
    decided_by   bigint      REFERENCES users (id),
    decided_at   timestamptz,
    created_at   timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'pending') = (decided_by IS NULL AND decided_at IS NULL))
);
CREATE INDEX remediation_actions_incident_id_idx ON remediation_actions (incident_id);
CREATE INDEX remediation_actions_status_idx ON remediation_actions (status);

-- Who changed what, and when: every approval, rejection and status change.
CREATE TABLE audit_log (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id    bigint      NOT NULL REFERENCES users (id),
    action      text        NOT NULL,
    entity_type text        NOT NULL,
    entity_id   bigint      NOT NULL,
    old_value   jsonb,
    new_value   jsonb,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_log_entity_idx ON audit_log (entity_type, entity_id);
CREATE INDEX audit_log_created_at_idx ON audit_log (created_at);

-- Write-ups after an incident. incident_id is NULL for the synthetic
-- historical postmortems; an incident has at most one postmortem.
CREATE TABLE postmortems (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    incident_id bigint      UNIQUE REFERENCES incidents (id),
    title       text        NOT NULL,
    service     text        NOT NULL CHECK (service IN ('hdfs', 'ssh')),
    summary     text        NOT NULL,
    root_cause  text        NOT NULL,
    resolution  text        NOT NULL,
    lessons     text        NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);