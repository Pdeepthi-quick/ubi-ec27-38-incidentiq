"""Database connections for the API."""

import os
from collections.abc import Iterator

import psycopg
from psycopg.rows import dict_row


def connect() -> psycopg.Connection:
    """Open a connection; rows come back as dictionaries (column -> value)."""
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=os.environ.get("POSTGRES_PORT", "5432"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
        row_factory=dict_row,
    )


def get_conn() -> Iterator[psycopg.Connection]:
    """FastAPI dependency: one connection per request, closed afterwards."""
    with connect() as conn:
        yield conn