"""Save/print QC results. Near-verbatim port of run_quality_control's I/O helpers."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from ..util.paths import qc_output_path


def save_qc_file(qc_metrics: dict, data_file: Path | str) -> Path:
    qc_path = qc_output_path(data_file)
    qc_df = pd.DataFrame([qc_metrics])
    qc_df.to_csv(qc_path, sep="\t", index=False)
    print(f"\nQC metrics saved to: {qc_path}")
    return qc_path


def print_qc_summary(qc_metrics: dict) -> None:
    print("\n" + "=" * 60)
    print("QUALITY CONTROL SUMMARY")
    print("=" * 60)
    print(f"Subject: {qc_metrics['subject_id']}")
    print(f"Session: {qc_metrics['session_id']}")
    print(f"Task: {qc_metrics['task_name']}")
    if "study_id" in qc_metrics:
        print(f"Study: {qc_metrics['study_id']}")
    print("-" * 60)

    print("\nTrial Counts:")
    print(f"  Total trials: {qc_metrics['total_trials']}")
    print(
        f"  Missing responses: {qc_metrics['missing_responses']} "
        f"({qc_metrics['missing_response_rate']:.1%})"
    )

    print("\nResponse Time Metrics:")
    if not np.isnan(qc_metrics["mean_rt"]):
        print(f"  Mean RT: {qc_metrics['mean_rt']:.3f} s")
        print(f"  Median RT: {qc_metrics['median_rt']:.3f} s")
        print(f"  RT SD: {qc_metrics['rt_sd']:.3f} s")
        print(f"  RT range: [{qc_metrics['min_rt']:.3f}, {qc_metrics['max_rt']:.3f}] s")
        print(
            f"  Fast responses (<0.2s): {qc_metrics['fast_responses']} "
            f"({qc_metrics['fast_response_rate']:.1%})"
        )
    else:
        print("  No valid RT data")

    if not np.isnan(qc_metrics["accuracy_mean"]):
        print("\nAccuracy Metrics:")
        print(f"  Mean accuracy: {qc_metrics['accuracy_mean']:.1%}")
        print(f"  Correct: {qc_metrics['n_correct']}")
        print(f"  Incorrect: {qc_metrics['n_incorrect']}")

    print("\n" + "-" * 60)
    print(f"EXCLUDE FLAG: {qc_metrics['exclude_flag']}")
    if qc_metrics["exclude_flag"] == 1:
        print(f"Reasons: {qc_metrics['exclude_reasons']}")
    else:
        print("Status: PASSED all QC checks")
    print("=" * 60 + "\n")
