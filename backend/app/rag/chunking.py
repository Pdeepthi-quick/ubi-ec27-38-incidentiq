"""Split runbooks and postmortems into chunks for retrieval.

Strategy: one chunk per "## " section. Each section of our documents is
one complete idea (Symptoms, Diagnose, Root cause ...), so keeping it
whole keeps its meaning together, and the citation can name the exact
section ("RB-05 > Diagnose"). Our 216 chunks are 116 to 574 characters
(about 30 to 150 tokens). A longer section, if one is ever added, is split
at blank lines into pieces of at most MAX_CHARS, so no chunk becomes too
long to match precisely.

Every chunk starts with the document's title and the section name, so a
chunk still makes sense on its own when it is retrieved alone.
"""

import hashlib
from dataclasses import dataclass
from pathlib import Path

MAX_CHARS = 1500


@dataclass
class Chunk:
    doc_id: str
    doc_type: str
    service: str
    title: str
    section: str
    chunk_index: int
    content: str

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.content.encode()).hexdigest()


def parse_front_matter(text: str) -> tuple[dict, str]:
    """Read the metadata block between the first two '---' lines."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("document has no front matter")
    end = lines.index("---", 1)
    meta = {}
    for line in lines[1:end]:
        key, _, value = line.partition(":")
        meta[key.strip()] = value.strip()
    return meta, "\n".join(lines[end + 1 :])


def split_sections(body: str) -> list[tuple[str, str]]:
    """Return (section name, section text) for every '## ' heading.

    Text before the first '## ' (after the '# ' title) becomes "Overview".
    Empty sections and quote-only notes are left out.
    """
    sections = []
    name, lines = "Overview", []
    for line in body.splitlines():
        if line.startswith("# "):
            continue  # the document title; it is added to every chunk
        if line.startswith("## "):
            sections.append((name, "\n".join(lines).strip()))
            name, lines = line[3:].strip(), []
        else:
            lines.append(line)
    sections.append((name, "\n".join(lines).strip()))
    return [(name, text) for name, text in sections if text and not is_note(text)]


def is_note(text: str) -> bool:
    """True for a section made only of "> " quote lines, such as the
    "Synthetic postmortem" note: it says nothing useful to search for."""
    return all(line.startswith(">") for line in text.splitlines())


def split_long(text: str, max_chars: int = MAX_CHARS) -> list[str]:
    """Split text at blank lines into pieces of at most max_chars."""
    if len(text) <= max_chars:
        return [text]
    pieces, current = [], ""
    for paragraph in text.split("\n\n"):
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) <= max_chars or not current:
            current = candidate
        else:
            pieces.append(current)
            current = paragraph
    pieces.append(current)
    return pieces


def chunk_document(text: str) -> list[Chunk]:
    """Turn one Markdown document into its chunks, in reading order."""
    meta, body = parse_front_matter(text)
    chunks = []
    for section, section_text in split_sections(body):
        for piece in split_long(section_text):
            chunks.append(
                Chunk(
                    doc_id=meta["id"],
                    doc_type=meta["type"],
                    service=meta["service"],
                    title=meta["title"],
                    section=section,
                    chunk_index=len(chunks),
                    content=f"{meta['id']}: {meta['title']}\nSection: {section}\n\n{piece}",
                )
            )
    return chunks


def load_corpus(folder: Path) -> list[Chunk]:
    """Chunks of every .md file in the runbooks and postmortems folders."""
    chunks = []
    for path in sorted(folder.glob("*/*.md")):
        chunks.extend(chunk_document(path.read_text(encoding="utf-8")))
    return chunks
