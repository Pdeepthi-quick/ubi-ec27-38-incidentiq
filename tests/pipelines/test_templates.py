"""Tests for pipelines/templates.py."""

from pipelines.templates import has_fixed_words, make_template_miner


def test_messages_that_differ_only_in_values_share_a_template():
    miner = make_template_miner()

    first = miner.add_log_message("Failed password for root from 10.0.0.1 port 22 ssh2")
    second = miner.add_log_message(
        "Failed password for admin from 192.168.1.50 port 2222 ssh2"
    )

    assert first["cluster_id"] == second["cluster_id"]
    assert second["template_mined"] == "Failed password for <*> from <*> port <*> ssh2"


def test_hdfs_block_ids_and_addresses_are_masked():
    miner = make_template_miner()

    result = miner.add_log_message(
        "Receiving block blk_-1608999687919862906 "
        "src: /10.250.19.102:54106 dest: /10.250.19.102:50010"
    )

    assert result["template_mined"] == "Receiving block <*> src: <*> dest: <*>"


def test_different_messages_get_different_templates():
    miner = make_template_miner()

    login = miner.add_log_message("Accepted password for root from 10.0.0.1 port 22")
    block = miner.add_log_message("Deleting block blk_123 file /data/blk_123")

    assert login["cluster_id"] != block["cluster_id"]


def test_has_fixed_words():
    assert has_fixed_words("Receiving block <*> src: <*>")
    assert not has_fixed_words("<*> <*> <*>")