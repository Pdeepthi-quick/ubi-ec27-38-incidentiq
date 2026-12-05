"""Measure how many raw log lines the parsers can read (target: at least 99%).

Run from the project folder:  python3 -m pipelines.check_parse_rate
"""

from pathlib import Path

from pipelines.parse_lines import parse_hdfs_line, parse_ssh_line

FILES = {
    "hdfs": (Path("data/bronze/HDFS_v1/HDFS.log"), parse_hdfs_line),
    "ssh": (Path("data/bronze/SSH/SSH.log"), parse_ssh_line),
}
TARGET = 0.99  # Section 6.4: timestamp parse rate of at least 99%
EXAMPLES_TO_SHOW = 3


def main() -> None:
    for service, (path, parse) in FILES.items():
        total = 0
        parsed = 0
        failed_examples = []
        with path.open(encoding="utf-8", errors="replace") as log_file:
            for line in log_file:
                total += 1
                if parse(line) is not None:
                    parsed += 1
                elif len(failed_examples) < EXAMPLES_TO_SHOW:
                    failed_examples.append(line.rstrip())
        rate = parsed / total
        result = "PASS" if rate >= TARGET else "FAIL"
        print(f"{service}: {parsed:,} of {total:,} lines parsed ({rate:.4%}) {result}")
        for example in failed_examples:
            print(f"  could not parse: {example[:120]}")


if __name__ == "__main__":
    main()