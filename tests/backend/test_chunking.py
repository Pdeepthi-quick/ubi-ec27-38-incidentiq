"""Tests for splitting runbooks and postmortems into chunks (no database)."""

from pathlib import Path

import pytest

from app.rag.chunking import (
    MAX_CHARS,
    chunk_document,
    load_corpus,
    parse_front_matter,
    split_long,
    split_sections,
)

DOC = """---
id: RB-99
type: runbook
service: ssh
title: Test runbook
---

# Test runbook

Use this runbook for tests.

## Symptoms

- Many failed logins.

## Empty

## Fix

Block the address.
"""


def test_front_matter_is_read():
    meta, body = parse_front_matter(DOC)

    assert meta == {
        "id": "RB-99",
        "type": "runbook",
        "service": "ssh",
        "title": "Test runbook",
    }
    assert body.lstrip().startswith("# Test runbook")


def test_a_document_without_front_matter_is_refused():
    with pytest.raises(ValueError):
        parse_front_matter("# No metadata here")


def test_sections_follow_the_headings_and_skip_empty_ones():
    _, body = parse_front_matter(DOC)

    sections = split_sections(body)

    assert [name for name, _ in sections] == ["Overview", "Symptoms", "Fix"]
    assert sections[2][1] == "Block the address."


def test_short_text_is_not_split():
    assert split_long("one paragraph", max_chars=50) == ["one paragraph"]


def test_long_text_is_split_at_blank_lines():
    text = "\n\n".join(["a" * 40, "b" * 40, "c" * 40])

    pieces = split_long(text, max_chars=90)

    assert pieces == [f"{'a' * 40}\n\n{'b' * 40}", "c" * 40]


def test_each_chunk_names_its_document_and_section():
    chunks = chunk_document(DOC)

    assert [c.chunk_index for c in chunks] == [0, 1, 2]
    assert chunks[1].content.startswith("RB-99: Test runbook\nSection: Symptoms")
    assert chunks[1].service == "ssh"


def test_the_real_corpus_is_chunked_by_section():
    chunks = load_corpus(Path("knowledge"))

    doc_ids = {c.doc_id for c in chunks}
    assert len(doc_ids) == 27  # 7 runbooks + 20 postmortems
    assert {c.doc_type for c in chunks} == {"runbook", "postmortem"}
    assert all(len(c.content) < MAX_CHARS + 200 for c in chunks)
    assert any(c.doc_id == "RB-05" and c.section == "Diagnose" for c in chunks)


def test_a_quote_only_overview_is_left_out():
    body = "# Title\n\n> Synthetic postmortem.\n\n## Summary\n\nText."

    assert split_sections(body) == [("Summary", "Text.")]
