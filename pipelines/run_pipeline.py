"""Run the whole data pipeline with one command.

Steps for each service: Bronze (download if missing) -> Silver -> Gold ->
anomaly detection -> sample log lines per anomaly -> data-quality checks. Running it again with the same parameters gives the
same output, because each step replaces only the days it writes.

Run from the project folder:
  python3 -m pipelines.run_pipeline
  python3 -m pipelines.run_pipeline --service ssh --start 2016-01-01 --end 2016-01-07
"""

import argparse
import sys
from datetime import date

from pipelines import fetch_loghub
from pipelines.anomalies import DEFAULT_THRESHOLD, build_anomalies
from pipelines.block_anomalies import build_block_anomalies
from pipelines.gold import GOLD_ROOT, build_gold
from pipelines.quality import run_quality_checks
from pipelines.samples import build_log_samples
from pipelines.silver import BRONZE_FILES, SILVER_ROOT, build_silver


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Bronze -> Silver -> Gold.")
    parser.add_argument(
        "--service", choices=["all", *sorted(BRONZE_FILES)], default="all"
    )
    parser.add_argument("--start", type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--end", type=date.fromisoformat, help="YYYY-MM-DD")
    args = parser.parse_args()
    services = sorted(BRONZE_FILES) if args.service == "all" else [args.service]

    print("Bronze: checking downloads")
    fetch_loghub.main()

    all_passed = True
    for service in services:
        print(f"\n{service}: building Silver (this is the slow step)")
        silver_stats = build_silver(
            service, BRONZE_FILES[service], SILVER_ROOT, args.start, args.end
        )
        print(f"{service}: building Gold")
        gold_stats = build_gold(service, SILVER_ROOT, GOLD_ROOT, args.start, args.end)
        gold_rows = sum(gold_stats["rows_per_day"].values())
        print(f"{service}: Gold has {gold_rows:,} template-minute rows")
        windows = build_anomalies(service, GOLD_ROOT, DEFAULT_THRESHOLD)
        print(f"{service}: {len(windows):,} anomaly windows")
        samples = build_log_samples(service, SILVER_ROOT, GOLD_ROOT)
        print(f"{service}: {samples:,} sample log lines for those windows")
        if service == "hdfs":
            print(f"hdfs: {build_block_anomalies():,} blocks flagged")
        print(f"{service}: data-quality checks")
        for check in run_quality_checks(service, silver_stats, SILVER_ROOT, GOLD_ROOT):
            status = "PASS" if check["passed"] else "FAIL"
            print(
                f"  {status}  {check['check_name']}: {check['metric_value']:g} "
                f"(threshold {check['threshold']:g})"
            )
            all_passed = all_passed and check["passed"]

    if not all_passed:
        sys.exit("At least one data-quality check failed.")
    print("\nPipeline finished: all data-quality checks passed.")


if __name__ == "__main__":
    main()
