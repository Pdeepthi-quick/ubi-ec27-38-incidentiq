# IncidentIQ: Intelligent IT Incident Management

UsefulBI Pre-Onboarding Engineering Challenge 2027 (UBI-EC27-38).

IncidentIQ ingests application logs, detects error spikes, groups them into incidents and helps on-call engineers diagnose and resolve them using runbooks and similar past incidents.

> Work in progress: setup and run instructions will be added as each part is built.

## Data sources

| Dataset | Lines | Source | Downloaded | Licence |
| --- | --- | --- | --- | --- |
| HDFS_v1 (labelled) | 11,175,629 | [Loghub on Zenodo](https://zenodo.org/records/8196385) | 2026-12-04 | CC BY 4.0 |
| OpenSSH | 655,146 | [Loghub on Zenodo](https://zenodo.org/records/8196385) | 2026-12-04 | CC BY 4.0 |

The raw files are not committed. To download them into `data/bronze/`, run:

    python3 pipelines/fetch_loghub.py

The script checks each file's MD5 checksum and saves 2,000-line samples to `data/sample/`, which are committed.

Loghub asks users to cite:
- Zhu et al., "Loghub: A Large Collection of System Log Datasets for AI-driven Log Analytics", ISSRE 2023 ([arXiv](https://arxiv.org/abs/2008.06448))
- Jiang et al., "A Large-scale Evaluation for Log Parsing Techniques: How Far are We?" (Loghub-2.0), ISSTA 2024
