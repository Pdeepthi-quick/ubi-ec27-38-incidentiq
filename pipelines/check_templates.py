"""Mine templates from the full Bronze logs and report template coverage.

Coverage = share of lines whose template keeps at least one real word
(AC-01 target: above 95%).

Run from the project folder:  python3 -m pipelines.check_templates
"""

from collections import Counter
from pathlib import Path

from pipelines.parse_lines import parse_hdfs_line, parse_ssh_line
from pipelines.templates import has_fixed_words, make_template_miner

FILES = {
    "hdfs": (Path("data/bronze/HDFS_v1/HDFS.log"), parse_hdfs_line),
    "ssh": (Path("data/bronze/SSH/SSH.log"), parse_ssh_line),
}
TARGET = 0.95  # AC-01: parsing coverage above 95% of lines
TOP_TEMPLATES_TO_SHOW = 5


def main() -> None:
    for service, (path, parse) in FILES.items():
        miner = make_template_miner()
        lines_per_template = Counter()
        with path.open(encoding="utf-8", errors="replace") as log_file:
            for line in log_file:
                event = parse(line)
                if event is None:
                    continue
                result = miner.add_log_message(event["message"])
                lines_per_template[result["cluster_id"]] += 1

        # Templates can become more general as more lines arrive, so read the
        # final template text from the miner only after all lines are processed.
        templates = {c.cluster_id: c.get_template() for c in miner.drain.clusters}
        total = sum(lines_per_template.values())
        covered = sum(
            count
            for cluster_id, count in lines_per_template.items()
            if has_fixed_words(templates[cluster_id])
        )
        coverage = covered / total
        verdict = "PASS" if coverage >= TARGET else "FAIL"
        print(
            f"{service}: {len(templates)} templates, "
            f"coverage {covered:,} of {total:,} lines ({coverage:.2%}) {verdict}"
        )
        for cluster_id, count in lines_per_template.most_common(TOP_TEMPLATES_TO_SHOW):
            print(f"  {count:>10,}  {templates[cluster_id][:100]}")


if __name__ == "__main__":
    main()