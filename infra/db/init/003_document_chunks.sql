-- Knowledge chunks for the RAG assistant: one row per section of a runbook
-- or postmortem, with its embedding (a list of 768 numbers that describes
-- its meaning) so similar text can be found with pgvector.
--
-- 768 is the size of the nomic-embed-text embeddings. Another embedding
-- model may use another size (for example 1024); then change it here.
--
-- On a database that already exists, run this file once by hand:
--   docker compose exec -T db psql -U incidentiq -d incidentiq < infra/db/init/003_document_chunks.sql

CREATE TABLE IF NOT EXISTS document_chunks (
    id           bigserial PRIMARY KEY,
    doc_id       text NOT NULL,                 -- for example RB-05 or PM-014
    doc_type     text NOT NULL CHECK (doc_type IN ('runbook', 'postmortem')),
    service      text NOT NULL CHECK (service IN ('hdfs', 'ssh', 'all')),
    title        text NOT NULL,
    section      text NOT NULL,                 -- for example Diagnose
    chunk_index  integer NOT NULL CHECK (chunk_index >= 0),
    content      text NOT NULL,
    content_hash text NOT NULL,                 -- to skip unchanged text on re-runs
    embedding    vector(768) NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now(),
    UNIQUE (doc_id, chunk_index)
);

-- HNSW: an index that finds the nearest embeddings quickly, by cosine distance.
CREATE INDEX IF NOT EXISTS document_chunks_embedding_idx
    ON document_chunks USING hnsw (embedding vector_cosine_ops);

-- For metadata filters such as "only SSH runbooks".
CREATE INDEX IF NOT EXISTS document_chunks_filter_idx
    ON document_chunks (doc_type, service);
