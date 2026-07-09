"""Unit tests for QC exclusion-threshold math, including the two thresholds
(rt_sd_min, accuracy_chance) that used to be bare literals in the original script."""

import pandas as pd
import pytest

from impact_pipeline.config.schema import QCThresholds
from impact_pipeline.qc.metrics import compute_qc_metrics_from_df


def _beh_df(response_times, accuracy=None):
    n = len(response_times)
    data = {
        "subject_id": ["sub-001"] * n,
        "session_id": ["ses-01"] * n,
        "response_time": response_times,
    }
    if accuracy is not None:
        data["accuracy"] = accuracy
    return pd.DataFrame(data)


def test_passing_subject_not_excluded():
    df = _beh_df([1.0, 1.5, 2.0, 1.2, 1.8, 0.9, 1.3])
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", QCThresholds())
    assert metrics["exclude_flag"] == 0
    assert metrics["exclude_reasons"] == "none"


def test_high_missing_rate_excluded():
    df = _beh_df([1.0, "NaN", "NaN", "NaN", 1.0])
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", QCThresholds())
    assert metrics["exclude_flag"] == 1
    assert "high_missing_rate" in metrics["exclude_reasons"]


def test_mean_rt_too_low_excluded():
    df = _beh_df([0.05, 0.06, 0.07])
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", QCThresholds())
    assert metrics["exclude_flag"] == 1
    assert "mean_rt_too_low" in metrics["exclude_reasons"]


def test_mean_rt_too_high_excluded():
    df = _beh_df([12.0, 15.0, 20.0])
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", QCThresholds())
    assert metrics["exclude_flag"] == 1
    assert "mean_rt_too_high" in metrics["exclude_reasons"]


def test_low_rt_variability_excluded():
    # Every RT identical -> rt_sd == 0 < default rt_sd_min (0.05).
    df = _beh_df([1.0, 1.0, 1.0, 1.0])
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", QCThresholds())
    assert metrics["exclude_flag"] == 1
    assert "low_rt_variability" in metrics["exclude_reasons"]


def test_rt_sd_min_is_a_real_override():
    df = _beh_df([1.0, 1.0, 1.0, 1.0])
    thresholds = QCThresholds(rt_sd_min=-1)  # disables the low-variability check
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", thresholds)
    assert "low_rt_variability" not in metrics["exclude_reasons"]


def test_high_fast_response_rate_excluded():
    df = _beh_df([0.1, 0.1, 0.1, 2.0])
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", QCThresholds())
    assert metrics["exclude_flag"] == 1
    assert "high_fast_response_rate" in metrics["exclude_reasons"]


def test_below_chance_accuracy_excluded():
    df = _beh_df([1.0, 1.5, 2.0, 1.2], accuracy=[0, 0, 0, 1])
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", QCThresholds())
    assert metrics["exclude_flag"] == 1
    assert "below_chance_accuracy" in metrics["exclude_reasons"]


def test_accuracy_chance_is_a_real_override():
    df = _beh_df([1.0, 1.5, 2.0, 1.2], accuracy=[0, 0, 0, 1])
    thresholds = QCThresholds(accuracy_chance=0.0)  # disables the below-chance check
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", thresholds)
    assert "below_chance_accuracy" not in metrics["exclude_reasons"]


def test_accuracy_of_negative_one_excluded_from_accuracy_stats():
    # -1 means "no correct answer for this trial", not "incorrect" -- must not drag
    # accuracy_mean down.
    df = _beh_df([1.0, 1.5, 2.0, 1.2], accuracy=[1, 1, -1, -1])
    metrics = compute_qc_metrics_from_df(df, "sub-001", "ses-01", "task", QCThresholds())
    assert metrics["accuracy_mean"] == 1.0
    assert metrics["n_correct"] == 2
    assert metrics["n_incorrect"] == 0


def test_min_rt_must_be_less_than_max_rt():
    with pytest.raises(ValueError):
        QCThresholds(min_rt=5.0, max_rt=1.0)
