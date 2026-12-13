"""Find the chunks closest in meaning to a question (top-k with filters).

pgvector's <=> operator is the cosine distance between two embeddings:
0 means the same direction (same meaning), 2 the opposite. Similarity is
1 - distance, so 1.0 is a perfect match. The HNSW index makes the ORDER BY
fast. Filters keep only one document type or one service; documents for
"all" services match every service filter.
"""

import psycopg
from psycopg.rows import dict_row

from app.rag.ingest import to_vector

SEARCH_SQL = """
    SELECT doc_id, doc_type, service, title, section, content,
           1 - (embedding <=> %(vector)s::vector) AS similarity
    FROM document_chunks
    WHERE (%(doc_type)s::text IS NULL OR doc_type = %(doc_type)s)
      AND (%(service)s::text IS NULL OR service IN (%(service)s, 'all'))
    ORDER BY embedding <=> %(vector)s::vector
    LIMIT %(k)s
"""


def search(
    conn: psycopg.Connection,
    vector: list[float],
    k: int,
    doc_type: str | None = None,
    service: str | None = None,
) -> list[dict]:
    """The k most similar chunks, best first, each with its similarity."""
    params = {
        "vector": to_vector(vector),
        "k": k,
        "doc_type": doc_type,
        "service": service,
    }
    return conn.cursor(row_factory=dict_row).execute(SEARCH_SQL, params).fetchall()
