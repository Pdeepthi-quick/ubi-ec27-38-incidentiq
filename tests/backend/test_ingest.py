"""Tests for loading chunks into document_chunks, with a fake embedder.

The fake embedder stands in for Ollama, so these tests run in CI without
any AI model. It counts calls, to prove that unchanged documents are not
embedded again.
"""

import pytest

from app.rag.chunking import chunk_document
from app.rag.ingest import ingest

RUNBOOK = """---
id: RB-90
type: runbook
service: hdfs
title: Disk failure
---

## Symptoms

Write errors on one DataNode.

## Fix

Replace the disk.
"""

POSTMORTEM = """---
id: PM-90
type: postmortem
service: ssh
title: Brute force
---

## Summary

Many failed logins.
"""


class FakeEmbedder:
    def __init__(self):
        self.texts = []

    def __call__(self, texts):
        self.texts.extend(texts)
        return [[0.1] * 768 for _ in texts]


@pytest.fixture
def chunks():
    return chunk_document(RUNBOOK) + chunk_document(POSTMORTEM)


def count_rows(db_conn):
    return db_conn.execute("SELECT count(*) FROM document_chunks").fetchone()[0]


def test_first_run_stores_every_chunk(db_conn, chunks):
    embed = FakeEmbedder()

    stats = ingest(db_conn, chunks, embed)

    assert stats == {"documents": 2, "chunks": 3, "embedded": 2, "unchanged": 0}
    assert count_rows(db_conn) == 3
    assert all(text.startswith("search_document: ") for text in embed.texts)


def test_a_second_run_embeds_nothing(db_conn, chunks):
    ingest(db_conn, chunks, FakeEmbedder())
    embed = FakeEmbedder()

    stats = ingest(db_conn, chunks, embed)

    assert stats["unchanged"] == 2
    assert embed.texts == []
    assert count_rows(db_conn) == 3


def test_only_a_changed_document_is_embedded_again(db_conn, chunks):
    ingest(db_conn, chunks, FakeEmbedder())
    changed = chunk_document(RUNBOOK.replace("Replace the disk.", "Swap the disk."))
    embed = FakeEmbedder()

    stats = ingest(db_conn, changed + chunk_document(POSTMORTEM), embed)

    assert stats["embedded"] == 1
    assert len(embed.texts) == 2  # the two chunks of RB-90 only


def test_a_removed_document_is_deleted(db_conn, chunks):
    ingest(db_conn, chunks, FakeEmbedder())

    ingest(db_conn, chunk_document(RUNBOOK), FakeEmbedder())

    doc_ids = db_conn.execute("SELECT DISTINCT doc_id FROM document_chunks").fetchall()
    assert doc_ids == [("RB-90",)]


def test_stored_metadata_supports_filters(db_conn, chunks):
    ingest(db_conn, chunks, FakeEmbedder())

    rows = db_conn.execute(
        "SELECT doc_id, section FROM document_chunks"
        " WHERE doc_type = 'runbook' AND service = 'hdfs' ORDER BY chunk_index"
    ).fetchall()

    assert rows == [("RB-90", "Symptoms"), ("RB-90", "Fix")]
