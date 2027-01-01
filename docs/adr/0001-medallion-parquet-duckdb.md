# ADR-0001: Medallion layers with Parquet and DuckDB

- Status: Accepted
- Date: 2026-12-04

## Context

The two datasets have 11.8 million log lines. The anomaly detectors and the dashboard need counts per log template per minute, not raw lines. The pipeline must be re-runnable without creating duplicates (AC-06), run on an 8 GB laptop, and keep the raw data so any step can be rebuilt.

## Decision

Build the data in three layers (the medallion architecture):

- **Bronze**: the raw files, exactly as downloaded.
- **Silver**: one row per line (UTC timestamp, level, template ID, fields), stored as Parquet files partitioned by day (`date=YYYY-MM-DD`).
- **Gold**: one row per template per minute, with a count, also Parquet by day.

DuckDB builds Gold from Silver with SQL directly on the Parquet files. Each run rewrites only the day folders it touches, and only Gold-sized results (94,198 rows) are loaded into PostgreSQL.

## Alternatives considered

- **Load every raw line into PostgreSQL.** Simple, but 11.8 million rows make the database large and slow to rebuild, and the dashboard would scan raw lines.
- **pandas only.** Loading all lines into memory at once risks running out of memory on an 8 GB laptop.
- **Spark.** Built for clusters; far too heavy to start for a laptop-sized dataset.

## Consequences

- Re-running is safe: two runs give the same Gold row counts with 0 duplicate keys (AC-06).
- Each layer can be rebuilt from the one before, and the raw data is never changed.
- The dashboard reads small tables only, so it answers in about 90 ms (AC-05).
- One more tool (DuckDB) to learn, and the Parquet files live outside the database.
