# ADR-0002: Two anomaly detectors

- Status: Accepted
- Date: 2026-12-06

## Context

AC-02 requires precision and recall on the HDFS labels, with recall of at least 0.6. A single "sudden spike" detector was tried first: it found when things happened, but on HDFS blocks its precision was only 0.029, because HDFS traffic is bursty (busy is not broken). HDFS also has no ERROR lines, so counting errors finds nothing. SSH has no labels and no block IDs.

## Decision

Use two detectors with different jobs:

- **Detector A (spike detector)** scores every template-minute as (count − expected) / spread, where the spread is the larger of √expected and 1.4826 × MAD. Minutes scoring 50 or more become anomaly windows. It is used for incident timing and for SSH.
- **Detector B (block detector)** flags an HDFS block that contains a rare template (seen in fewer than 1% of blocks) or misses a common one (seen in at least 98%). It learns rare and common from the logs; the labels are used only to measure it.

The threshold of 50 was chosen by window counts (2,349 windows at 10, 212 at 50), because SSH has no labels.

## Alternatives considered

- **Detector A alone.** Precision 0.029 on HDFS blocks: almost every alarm would be false.
- **A supervised model trained on the labels** (for example a classifier per block). It needs labels that SSH does not have, and it would be harder to explain.
- **Static rules per message** ("alert on BlockInfo not found"). They miss problems shown by missing messages, which are about 6,200 of the anomalous blocks.

## Consequences

- HDFS: precision 0.893 and recall 1.000. A held-out test (choose settings on one random half of the blocks, measure on the other, 5 splits) gives precision 0.890 to 0.896 and recall 1.000, so the result is not overfitting.
- Two detectors to explain and maintain.
- Detector B works only where logs have an ID that groups lines (HDFS block IDs); SSH relies on Detector A.
