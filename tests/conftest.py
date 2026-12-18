"""Settings and fixtures shared by all tests (backend and pipelines).

pytest loads this file before any test, so the test-only settings below
are in place before the app code is imported.
"""

import os
import uuid
from pathlib import Path

import psycopg
import pytest

# Test-only values. The real ones live in .env, which is never committed.
os.environ.setdefault("JWT_SECRET", "test-only-secret-not-used-anywhere-else")

# The same SQL the database runs on its first start (except 001, which
# creates the pgvector extension once for the whole database).
SCHEMA_SQL = "\n".join(
    Path(f"infra/db/init/{name}").read_text()
    for name in ("002_schema.sql", "003_document_chunks.sql", "004_log_samples.sql")
)


@pytest.fixture
def db_conn():
    """A database connection whose tables live in a fresh, temporary schema.

    Skips the test when TEST_DATABASE_URL is not set (CI sets it). The
    schema is dropped afterwards, so tests never touch real tables.
    """
    url = os.environ.get("TEST_DATABASE_URL")
    if url is None:
        pytest.skip("TEST_DATABASE_URL is not set")
    schema = f"test_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(url) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.execute(f"CREATE SCHEMA {schema}")
        # public stays on the path, because the vector type lives there.
        conn.execute(f"SET search_path TO {schema}, public")
        conn.execute(SCHEMA_SQL)
        conn.commit()
        yield conn
        conn.rollback()
        conn.execute(f"DROP SCHEMA {schema} CASCADE")
        conn.commit()
