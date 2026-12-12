"""Held-out test for the HDFS block detector: is recall 1.0 overfitting?

The block detector has two settings (rare share and common share). They
were first chosen while looking at the same labels used to measure it, so
the measured precision and recall could be too optimistic. This script
removes that doubt:

  1. Split the labelled blocks into two random halves: TUNE and TEST.
  2. Pick the best setting using only the TUNE half (highest F1).
  3. Measure that setting on the TEST half, which the choice never saw.
  4. Repeat with several different random splits.

If the TEST half scores about as well as the TUNE half, the result is not
overfitting. Labels are only used to pick and to measure the setting; the
detector itself still learns "rare" and "common" from the logs alone.

Run from the project folder (after the pipeline has run):
  python3 -m pipelines.holdout_evaluation
"""

import duckdb

from pipelines.block_anomalies import BLOCK_SCORES_SQL, SILVER_EVENTS, prepare
from pipelines.evaluate_anomalies import (
    COMMON_SHARES,
    LABELS_CSV,
    LABELS_SQL,
    RARE_SHARES,
)

SPLIT_SEEDS = ["1", "2", "3", "4", "5"]
TUNE, TEST = 0, 1

# A block's half comes from the first character of md5(block_id + seed):
# 8 of the 16 hex characters have an even character code, so the two
# halves are about the same size, and the same seed always gives the same
# split (the result can be reproduced).
CONFUSION_SQL = """
    SELECT
        count(*) FILTER (WHERE l.label = 'Anomaly' AND f.block_id IS NOT NULL),
        count(*) FILTER (WHERE l.label = 'Normal' AND f.block_id IS NOT NULL),
        count(*) FILTER (WHERE l.label = 'Anomaly' AND f.block_id IS NULL)
    FROM labels AS l
    LEFT JOIN {flags} AS f USING (block_id)
    WHERE ascii(left(md5(l.block_id || ?), 1)) % 2 = ?
"""


def scores(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    """Precision, recall and F1 (their balance) from the three counts."""
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def choose_setting(results: dict[tuple[float, float], tuple]) -> tuple[float, float]:
    """The setting with the highest F1; ties go to the higher recall."""
    return max(results, key=lambda setting: (results[setting][2], results[setting][1]))


def flag_blocks(con: duckdb.DuckDBPyConnection) -> dict[tuple[float, float], str]:
    """Score all blocks once per setting; return setting -> table of flags."""
    tables = {}
    for number, (rare, common) in enumerate(
        (rare, common) for rare in RARE_SHARES for common in COMMON_SHARES
    ):
        table = f"flags_{number}"  # our own names, never user input
        con.execute(
            f"CREATE TEMP TABLE {table} AS"
            f" SELECT block_id FROM ({BLOCK_SCORES_SQL}) WHERE score >= 1",
            {"rare": rare, "common": common},
        )
        tables[(rare, common)] = table
    return tables


def measure(con, table: str, seed: str, half: int) -> tuple[float, float, float]:
    """Precision, recall and F1 of one setting on one half of one split."""
    tp, fp, fn = con.execute(CONFUSION_SQL.format(flags=table), [seed, half]).fetchone()
    return scores(tp, fp, fn)


def label(setting: tuple[float, float]) -> str:
    rare, common = setting
    return f"rare <{rare:.1%}, common >={common:.0%}"


def main() -> None:
    con = duckdb.connect()
    print("Preparing labels and block data (this takes a little while) ...")
    con.execute(LABELS_SQL, [LABELS_CSV])
    prepare(con, SILVER_EVENTS)
    tables = flag_blocks(con)

    test_results = []
    for seed in SPLIT_SEEDS:
        tune = {s: measure(con, t, seed, TUNE) for s, t in tables.items()}
        best = choose_setting(tune)
        test = measure(con, tables[best], seed, TEST)
        test_results.append(test)
        print(
            f"\nSplit {seed}: chose {label(best)} on the TUNE half"
            f" (precision {tune[best][0]:.3f}, recall {tune[best][1]:.3f})"
            f"\n         TEST half: precision {test[0]:.3f}, recall {test[1]:.3f}"
        )

    precisions = [r[0] for r in test_results]
    recalls = [r[1] for r in test_results]
    print(
        f"\nTEST halves over {len(SPLIT_SEEDS)} splits:"
        f" precision {min(precisions):.3f} to {max(precisions):.3f},"
        f" recall {min(recalls):.3f} to {max(recalls):.3f}"
    )
    con.close()


if __name__ == "__main__":
    main()