"""Per-subject QC metrics. Ported math from run_quality_control.compute_qc_metrics,
with thresholds now real parameters (QCThresholds) instead of two bare literals
(rt_sd < 0.05, accuracy < 0.5) buried in the exclusion logic.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..config.schema import QCThresholds
from ..util.missing import is_missing_response
from ..util.paths import parse_ids_from_filename


def compute_qc_metrics_from_df(
    df: pd.DataFrame,
    subject_id: str,
    session_id: str,
    task_name: str,
    thresholds: QCThresholds,
) -> dict:
    qc_metrics: dict = {
        "subject_id": subject_id,
        "session_id": session_id,
        "task_name": task_name,
    }

    if "study_id" in df.columns and df["study_id"].notna().any():
        qc_metrics["study_id"] = str(df["study_id"].iloc[0])

    qc_metrics["total_trials"] = len(df)

    if "response_time" in df.columns:
        missing_mask = is_missing_response(df["response_time"])
        qc_metrics["missing_responses"] = int(missing_mask.sum())
        qc_metrics["missing_response_rate"] = float(missing_mask.sum() / len(df))

        valid_rt = pd.to_numeric(df["response_time"], errors="coerce")
        valid_rt = valid_rt[~valid_rt.isna()]

        if len(valid_rt) > 0:
            qc_metrics["mean_rt"] = float(valid_rt.mean())
            qc_metrics["rt_sd"] = float(valid_rt.std())
            qc_metrics["median_rt"] = float(valid_rt.median())

            fast_responses = (valid_rt < thresholds.fast_rt_threshold).sum()
            qc_metrics["fast_responses"] = int(fast_responses)
            qc_metrics["fast_response_rate"] = float(fast_responses / len(valid_rt))

            qc_metrics["min_rt"] = float(valid_rt.min())
            qc_metrics["max_rt"] = float(valid_rt.max())
        else:
            qc_metrics.update(
                mean_rt=np.nan, rt_sd=np.nan, median_rt=np.nan,
                fast_responses=0, fast_response_rate=np.nan,
                min_rt=np.nan, max_rt=np.nan,
            )
    else:
        qc_metrics.update(
            missing_responses=np.nan, missing_response_rate=np.nan,
            mean_rt=np.nan, rt_sd=np.nan, median_rt=np.nan,
            fast_responses=np.nan, fast_response_rate=np.nan,
        )

    if "accuracy" in df.columns:
        acc_values = pd.to_numeric(df["accuracy"], errors="coerce")
        valid_acc = acc_values[acc_values != -1]

        if len(valid_acc) > 0:
            qc_metrics["accuracy_mean"] = float(valid_acc.mean())
            qc_metrics["accuracy_sd"] = float(valid_acc.std())
            qc_metrics["n_correct"] = int((valid_acc == 1).sum())
            qc_metrics["n_incorrect"] = int((valid_acc == 0).sum())
        else:
            qc_metrics.update(
                accuracy_mean=np.nan, accuracy_sd=np.nan, n_correct=np.nan, n_incorrect=np.nan
            )
    else:
        qc_metrics["accuracy_mean"] = np.nan
        qc_metrics["accuracy_sd"] = np.nan

    exclude_reasons = []

    if qc_metrics.get("missing_response_rate") is not None and not np.isnan(
        qc_metrics["missing_response_rate"]
    ):
        if qc_metrics["missing_response_rate"] > thresholds.missing_threshold:
            exclude_reasons.append(
                f"high_missing_rate ({qc_metrics['missing_response_rate']:.2%})"
            )

    if not np.isnan(qc_metrics["mean_rt"]):
        if qc_metrics["mean_rt"] < thresholds.min_rt:
            exclude_reasons.append(f"mean_rt_too_low ({qc_metrics['mean_rt']:.3f}s)")
        if qc_metrics["mean_rt"] > thresholds.max_rt:
            exclude_reasons.append(f"mean_rt_too_high ({qc_metrics['mean_rt']:.3f}s)")

    if not np.isnan(qc_metrics["rt_sd"]):
        if qc_metrics["rt_sd"] < thresholds.rt_sd_min:
            exclude_reasons.append(f"low_rt_variability ({qc_metrics['rt_sd']:.3f}s)")

    if not np.isnan(qc_metrics["fast_response_rate"]):
        if qc_metrics["fast_response_rate"] > thresholds.fast_response_threshold:
            exclude_reasons.append(
                f"high_fast_response_rate ({qc_metrics['fast_response_rate']:.2%})"
            )

    if not np.isnan(qc_metrics["accuracy_mean"]):
        if qc_metrics["accuracy_mean"] < thresholds.accuracy_chance:
            exclude_reasons.append(f"below_chance_accuracy ({qc_metrics['accuracy_mean']:.2%})")

    qc_metrics["exclude_flag"] = 1 if exclude_reasons else 0
    qc_metrics["exclude_reasons"] = "; ".join(exclude_reasons) if exclude_reasons else "none"

    return qc_metrics


def compute_qc_metrics(
    data_file: Path | str,
    thresholds: QCThresholds,
    task_name: str | None = None,
) -> dict:
    data_file = Path(data_file)
    df = pd.read_csv(data_file, sep="\t")

    filename_ids = parse_ids_from_filename(data_file)
    task_name = task_name or filename_ids["task_name"]

    subject_id = str(df["subject_id"].iloc[0]) if "subject_id" in df.columns else filename_ids["subject_id"]
    session_id = str(df["session_id"].iloc[0]) if "session_id" in df.columns else filename_ids["session_id"]

    if subject_id != filename_ids["subject_id"] or session_id != filename_ids["session_id"]:
        print(
            f"WARNING: subject/session in {data_file.name} "
            f"({subject_id}/{session_id}) don't match the filename "
            f"({filename_ids['subject_id']}/{filename_ids['session_id']})"
        )

    return compute_qc_metrics_from_df(df, subject_id, session_id, task_name, thresholds)
