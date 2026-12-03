-- Runs once, the first time the database starts with an empty volume.
-- Enables pgvector so we can store embeddings for the RAG assistant.
CREATE EXTENSION IF NOT EXISTS vector;
