"""Open a connection to the IncidentIQ PostgreSQL database.

Settings come from environment variables, which are read from the .env
file in the project folder when it exists. Nothing secret is written in
the code itself.
"""

import os

import psycopg
from dotenv import load_dotenv


def connect() -> psycopg.Connection:
    """Connect using POSTGRES_HOST, POSTGRES_PORT, POSTGRES_USER, etc."""
    load_dotenv()
    return psycopg.connect(
        host=os.environ.get("POSTGRES_HOST", "localhost"),
        port=os.environ.get("POSTGRES_PORT", "5432"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )