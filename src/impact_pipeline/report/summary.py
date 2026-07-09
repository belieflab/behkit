"""Text summary report. Verbatim port of generate_qc_report.generate_summary_report."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def generate_summary_report(qc_df: pd.DataFrame, output_dir: Path | str) -> Path:
    output_path = Path(output_dir)
    report_file = output_path / "qc_summary_report.txt"

    with open(report_file, "w") as f:
        f.write("=" * 80 + "\n")
        f.write("BEHAVIORAL DATA QUALITY CONTROL REPORT\n")
        f.write("=" * 80 + "\n\n")

        f.write("OVERALL STATISTICS\n")
        f.write("-" * 80 + "\n")
        f.write(f"Total subjects: {len(qc_df)}\n")
        f.write(f"Subjects excluded: {(qc_df['exclude_flag'] == 1).sum()} ")
        f.write(f"({(qc_df['exclude_flag'] == 1).sum() / len(qc_df) * 100:.1f}%)\n")
        f.write(f"Subjects included: {(qc_df['exclude_flag'] == 0).sum()} ")
        f.write(f"({(qc_df['exclude_flag'] == 0).sum() / len(qc_df) * 100:.1f}%)\n\n")

        if "study_id" in qc_df.columns and qc_df["study_id"].notna().any():
            f.write("BY STUDY (if available)\n")
            f.write("-" * 80 + "\n")
            for sid, g in qc_df.groupby("study_id"):
                f.write(
                    f"{sid}: n={len(g)}, excluded={(g['exclude_flag'] == 1).sum()} "
                    f"({(g['exclude_flag'] == 1).sum() / len(g) * 100:.1f}%)\n"
                )
            f.write("\n")

        f.write("RESPONSE TIME METRICS\n")
        f.write("-" * 80 + "\n")
        f.write(f"Mean RT (s):   {qc_df['mean_rt'].mean():.3f} ± {qc_df['mean_rt'].std():.3f}\n")
        f.write(
            f"Median RT (s): {qc_df['median_rt'].mean():.3f} ± {qc_df['median_rt'].std():.3f}\n"
        )
        f.write(f"RT SD (s):     {qc_df['rt_sd'].mean():.3f} ± {qc_df['rt_sd'].std():.3f}\n\n")

        f.write("MISSING DATA\n")
        f.write("-" * 80 + "\n")
        f.write(f"Mean missing rate: {qc_df['missing_response_rate'].mean():.2%} ± ")
        f.write(f"{qc_df['missing_response_rate'].std():.2%}\n")
        f.write(f"Subjects with >20% missing: {(qc_df['missing_response_rate'] > 0.2).sum()}\n\n")

        f.write("FAST RESPONSES (<0.2s)\n")
        f.write("-" * 80 + "\n")
        f.write(f"Mean fast response rate: {qc_df['fast_response_rate'].mean():.2%} ± ")
        f.write(f"{qc_df['fast_response_rate'].std():.2%}\n")
        f.write(f"Subjects with >20% fast: {(qc_df['fast_response_rate'] > 0.2).sum()}\n\n")

        if "accuracy_mean" in qc_df.columns and qc_df["accuracy_mean"].notna().any():
            f.write("ACCURACY METRICS\n")
            f.write("-" * 80 + "\n")
            f.write(f"Mean accuracy: {qc_df['accuracy_mean'].mean():.2%} ± ")
            f.write(f"{qc_df['accuracy_mean'].std():.2%}\n")
            f.write(f"Subjects below chance (<50%): {(qc_df['accuracy_mean'] < 0.5).sum()}\n\n")

        f.write("EXCLUSION REASONS\n")
        f.write("-" * 80 + "\n")
        excluded = qc_df[qc_df["exclude_flag"] == 1]
        if len(excluded) > 0:
            reason_counts = excluded["exclude_reasons"].value_counts()
            for reason, count in reason_counts.items():
                f.write(f"{reason}: {count}\n")
        else:
            f.write("No subjects excluded\n")
        f.write("\n")

        if len(excluded) > 0:
            f.write("EXCLUDED SUBJECTS\n")
            f.write("-" * 80 + "\n")
            for _, row in excluded.iterrows():
                f.write(f"{row['subject_id']} ({row['session_id']}): {row['exclude_reasons']}\n")

        f.write("\n" + "=" * 80 + "\n")

    print(f"Saved: {report_file}")
    return report_file
