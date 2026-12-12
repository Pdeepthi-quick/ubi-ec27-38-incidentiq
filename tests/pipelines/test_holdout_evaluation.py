"""Tests for the held-out evaluation helpers (no data files needed)."""

import pytest

from pipelines.holdout_evaluation import choose_setting, scores


def test_scores_from_counts():
    precision, recall, f1 = scores(tp=8, fp=2, fn=0)

    assert precision == 0.8
    assert recall == 1.0
    assert f1 == pytest.approx(2 * 0.8 * 1.0 / 1.8)


def test_scores_with_nothing_flagged_are_zero():
    assert scores(tp=0, fp=0, fn=5) == (0.0, 0.0, 0.0)


def test_the_highest_f1_is_chosen():
    results = {
        (0.01, 0.98): (0.89, 1.00, 0.94),
        (0.02, 0.99): (0.70, 1.00, 0.82),
    }

    assert choose_setting(results) == (0.01, 0.98)


def test_a_tie_on_f1_goes_to_the_higher_recall():
    results = {
        (0.01, 0.95): (0.90, 0.80, 0.85),
        (0.01, 0.98): (0.80, 0.90, 0.85),
    }

    assert choose_setting(results) == (0.01, 0.98)
    