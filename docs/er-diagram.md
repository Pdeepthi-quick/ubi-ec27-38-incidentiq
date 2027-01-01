# Database design (ER diagram)

PostgreSQL holds 12 tables. The database itself enforces the rules (primary keys, foreign keys, CHECK and UNIQUE constraints), so even a bug cannot store an invalid status or a duplicate anomaly. The SQL is in `infra/db/init/002_schema.sql`, `003_document_chunks.sql` and `004_log_samples.sql`.

```mermaid
erDiagram
    users |o--o{ incidents : "created_by (empty = detector)"
    users ||--o{ agent_runs : "requested_by"
    users |o--o{ remediation_actions : "decided_by"
    users ||--o{ audit_log : "actor"
    log_templates ||--o{ log_events_agg : "counted per minute"
    log_templates ||--o{ anomalies : "spikes in"
    anomalies ||--o{ log_samples : "shown by"
    incidents |o--o{ anomalies : "groups"
    incidents ||--o{ agent_runs : "diagnosed by"
    incidents ||--o{ remediation_actions : "fixed by"
    agent_runs |o--o{ remediation_actions : "proposes"
    incidents |o--o| postmortems : "documented in"

    users {
        bigint id PK
        text username UK
        text password_hash "Argon2"
        text role "engineer or approver"
        timestamptz created_at
    }
    log_templates {
        bigint id PK
        text service "hdfs or ssh"
        int pipeline_template_id "UK with service"
        text template
        text level "INFO, WARN or ERROR"
    }
    log_events_agg {
        bigint template_id PK, FK
        timestamptz minute PK
        int event_count ">= 0"
    }
    data_quality_results {
        bigint id PK
        uuid run_id "UK with service, check_name"
        text service
        text check_name
        numeric metric_value
        numeric threshold
        boolean passed
        timestamptz checked_at
    }
    incidents {
        bigint id PK
        text title
        text service "hdfs or ssh"
        text severity "P1 to P4"
        text status "open, investigating, resolved, closed"
        bigint created_by FK "nullable"
        timestamptz created_at
        timestamptz resolved_at "not before created_at"
    }
    anomalies {
        bigint id PK
        bigint template_id FK
        bigint incident_id FK "nullable"
        timestamptz window_start "UK with template_id"
        timestamptz window_end "after window_start"
        int observed_count
        numeric expected_count
        numeric score
        timestamptz detected_at
    }
    log_samples {
        bigint id PK
        bigint anomaly_id FK "UK with line_no"
        smallint line_no "1 to 50"
        timestamptz logged_at
        text level
        text component
        text message "the real log line"
    }
    agent_runs {
        bigint id PK
        bigint incident_id FK
        bigint requested_by FK
        text status "running, completed, failed, timed_out"
        int step_count
        jsonb trace "tool calls, step by step"
        text recommendation
        jsonb citations
        timestamptz started_at
        timestamptz finished_at
    }
    remediation_actions {
        bigint id PK
        bigint incident_id FK
        bigint agent_run_id FK "nullable"
        text action_type "restart_service, rollback, other"
        text description
        text status "pending, approved, rejected, executed_simulated"
        bigint decided_by FK "empty while pending"
        timestamptz decided_at "empty while pending"
        timestamptz created_at
    }
    audit_log {
        bigint id PK
        bigint actor_id FK
        text action
        text entity_type
        bigint entity_id
        jsonb old_value
        jsonb new_value
        timestamptz created_at
    }
    postmortems {
        bigint id PK
        bigint incident_id FK "UK, nullable"
        text title
        text service
        text summary
        text root_cause
        text resolution
        text lessons
        timestamptz created_at
    }
    document_chunks {
        bigint id PK
        text doc_id "UK with chunk_index"
        text doc_type "runbook or postmortem"
        text service "hdfs, ssh or all"
        text title
        text section
        int chunk_index
        text content
        text content_hash
        vector embedding "768 numbers, HNSW index"
    }
```

## Rules worth knowing

| Rule | Where | Why |
| --- | --- | --- |
| `UNIQUE (template_id, window_start)` | anomalies | Loading the same anomalies twice cannot create duplicates (idempotent load) |
| `UNIQUE (anomaly_id, line_no)`, `ON DELETE CASCADE` | log_samples | Reloading the samples updates them in place; removing an anomaly removes its lines |
| `PRIMARY KEY (template_id, minute)` | log_events_agg | One count per template per minute |
| `created_by` may be empty | incidents | Incidents found by the detector have no human creator |
| `(status = 'pending') = (decided_by IS NULL AND decided_at IS NULL)` | remediation_actions | A decision always records who decided and when; a pending fix has neither |
| `resolved_at >= created_at` | incidents | An incident cannot be resolved before it started |
| `pipeline_template_id` with `service` is UNIQUE | log_templates | Links each row to the pipeline's Drain3 template, so reloads update instead of duplicating |
| No foreign keys | document_chunks, data_quality_results | They come from files and pipeline runs, not from other rows |
