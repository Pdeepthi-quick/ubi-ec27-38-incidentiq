"""Load the knowledge corpus into PostgreSQL with embeddings.

  1. Read and chunk every runbook and postmortem (app/rag/chunking.py).
  2. For each document, compare its chunks with the ones already stored.
     Unchanged documents are skipped, so a re-run embeds nothing new.
  3. Changed or new documents: embed their chunks with Ollama and replace
     their rows, in one transaction per document.
  4. Remove rows of documents that no longer exist.

Run (Ollama running, models pulled):
  cd backend && python3 -m app.rag.ingest
In Docker, the "ingest" service runs it once.
"""

import os
from collections.abc import Callable
from itertools import groupby
from pathlib import Path

import psycopg
from psycopg.rows import tuple_row

from app.db import connect
from app.rag import ollama
from app.rag.chunking import Chunk, load_corpus

# backend/app/rag/ingest.py -> the project folder is three levels up.
DEFAULT_KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "knowledge"

Embedder = Callable[[list[str]], list[list[float]]]


def to_vector(numbers: list[float]) -> str:
    """pgvector's text form of an embedding: '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{n:.7g}" for n in numbers) + "]"


def stored_hashes(conn: psycopg.Connection, doc_id: str) -> list[str]:
    """Hashes of a document's stored chunks, in order (empty if new)."""
    rows = (
        conn.cursor(row_factory=tuple_row)
        .execute(
            "SELECT content_hash FROM document_chunks"
            " WHERE doc_id = %s ORDER BY chunk_index",
            (doc_id,),
        )
        .fetchall()
    )
    return [row[0] for row in rows]


def replace_document(
    conn: psycopg.Connection, chunks: list[Chunk], embed: Embedder
) -> None:
    """Embed one document's chunks and replace its stored rows.

    nomic-embed-text expects the prefix "search_document: " for stored text
    (and "search_query: " for questions); it improves the matches.
    """
    embeddings = embed([f"search_document: {c.content}" for c in chunks])
    conn.execute("DELETE FROM document_chunks WHERE doc_id = %s", (chunks[0].doc_id,))
    conn.cursor().executemany(
        "INSERT INTO document_chunks (doc_id, doc_type, service, title, section,"
        " chunk_index, content, content_hash, embedding)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector)",
        [
            (
                c.doc_id,
                c.doc_type,
                c.service,
                c.title,
                c.section,
                c.chunk_index,
                c.content,
                c.content_hash,
                to_vector(vector),
            )
            for c, vector in zip(chunks, embeddings, strict=True)
        ],
    )
    conn.commit()  # each document is saved whole, or not at all


def ingest(conn: psycopg.Connection, chunks: list[Chunk], embed: Embedder) -> dict:
    """Store all chunks; return how many documents were embedded or skipped."""
    stats = {"documents": 0, "chunks": len(chunks), "embedded": 0, "unchanged": 0}
    doc_ids = []
    for doc_id, group in groupby(chunks, key=lambda c: c.doc_id):
        doc_chunks = list(group)
        doc_ids.append(doc_id)
        stats["documents"] += 1
        if stored_hashes(conn, doc_id) == [c.content_hash for c in doc_chunks]:
            stats["unchanged"] += 1
            continue
        replace_document(conn, doc_chunks, embed)
        stats["embedded"] += 1
    conn.execute("DELETE FROM document_chunks WHERE doc_id <> ALL(%s)", (doc_ids,))
    conn.commit()
    return stats


def main() -> None:
    folder = Path(os.environ.get("KNOWLEDGE_DIR", DEFAULT_KNOWLEDGE_DIR))
    chunks = load_corpus(folder)
    if not chunks:
        raise SystemExit(f"No documents found in {folder}")
    with connect() as conn:
        stats = ingest(conn, chunks, ollama.embed)
    print(
        f"{stats['documents']} documents, {stats['chunks']} chunks:"
        f" {stats['embedded']} documents embedded, {stats['unchanged']} unchanged"
    )


if __name__ == "__main__":
    main()
