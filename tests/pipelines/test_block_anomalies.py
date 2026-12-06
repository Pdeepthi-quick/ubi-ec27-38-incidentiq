"""Tests for pipelines/block_anomalies.py, on made-up Silver events."""

from datetime import UTC, datetime

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from pipelines.block_anomalies import prepare, score_blocks
from pipelines.silver import EVENT_SCHEMA

TIME = datetime(2008, 11, 9, 20, 0, tzinfo=UTC)


def event(block_id, template_id):
    return {
        "timestamp": TIME,
        "level": "INFO",
        "component": "dfs.DataNode",
        "message": f"made-up message about {block_id}",
        "template_id": template_id,
    }


def flagged_blocks(tmp_path, rows):
    path = tmp_path / "events.parquet"
    pq.write_table(pa.Table.from_pylist(rows, EVENT_SCHEMA), path)
    con = duckdb.connect()
    prepare(con, str(path))
    result = score_blocks(con, rare_share=0.01, common_share=0.98)
    flagged = {row[0] for row in result.filter("score >= 1").fetchall()}
    con.close()
    return flagged


def test_missing_common_and_present_rare_messages_are_flagged(tmp_path):
    # 100 normal blocks each log templates 1, 2 and 3.
    rows = [event(f"blk_{n}", t) for n in range(100) for t in (1, 2, 3)]
    # blk_900 never logs template 3, which 99% of blocks have.
    rows += [event("blk_900", 1), event("blk_900", 2)]
    # blk_901 logs template 9, which under 1% of blocks have.
    rows += [event("blk_901", t) for t in (1, 2, 3, 9)]

    assert flagged_blocks(tmp_path, rows) == {"blk_900", "blk_901"}


def test_every_block_id_in_a_message_is_counted(tmp_path):
    rows = [event(f"blk_{n}", t) for n in range(300) for t in (1, 2)]
    two_blocks = event("blk_1", 7)
    two_blocks["message"] = "ask 10.0.0.1 to delete blk_1 blk_2"
    rows.append(two_blocks)

    # Template 7 is rare (2 of 300 blocks), so both blocks are flagged.
    assert flagged_blocks(tmp_path, rows) == {"blk_1", "blk_2"}