-- Real log lines for each anomaly window: the log evidence shown on the
-- incident page and read by the Diagnosis Agent's get_log_samples tool.
-- The pipeline keeps the first 5 lines of the template inside the window
-- (pipelines/samples.py); load_to_db.py upserts them by (anomaly, line).
-- The UNIQUE key also serves as the index for "samples of these anomalies".
--
-- On a database that already exists, run this file once by hand:
--   docker compose exec -T db psql -U incidentiq -d incidentiq < infra/db/init/004_log_samples.sql

CREATE TABLE IF NOT EXISTS log_samples (
    id          bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    anomaly_id  bigint      NOT NULL REFERENCES anomalies (id) ON DELETE CASCADE,
    line_no     smallint    NOT NULL CHECK (line_no BETWEEN 1 AND 50),
    logged_at   timestamptz NOT NULL,
    level       text        NOT NULL,
    component   text,
    message     text        NOT NULL,
    UNIQUE (anomaly_id, line_no)
);
