"""QC visualization plots. Ported from generate_qc_report.generate_qc_plots.

Thresholds are now per-task/config-driven (see config.schema.QCThresholds) rather than
literal constants, so a report spanning multiple tasks with different overrides can't
always draw one fixed threshold line per metric. When every task present in the
aggregated data shares the same value for a given threshold, we draw a single line
exactly as before. When they differ, we draw one line per distinct value. Either way,
the actual thresholds used are also written to a non-contractual sidecar file,
qc_reports/thresholds_used.json, for reference/reproducibility -- this is additive and
does not change any of the four frozen output files (all_subjects_qc.tsv,
qc_distributions.png, qc_accuracy.png, qc_exclusions.png, qc_summary_report.txt).
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from ..config.io import load_mapping_config
from ..config.schema import QCThresholds


def collect_thresholds_by_task(
    task_names: list[str], mappings_dir: Path | str = "mappings"
) -> dict[str, QCThresholds]:
    thresholds_by_task: dict[str, QCThresholds] = {}
    for task_name in task_names:
        try:
            config = load_mapping_config(task_name, mappings_dir)
            thresholds_by_task[task_name] = config.qc_thresholds
        except FileNotFoundError:
            print(
                f"WARNING: no mapping config found for task '{task_name}' -- "
                "falling back to default QC thresholds for its plot lines."
            )
            thresholds_by_task[task_name] = QCThresholds()
    return thresholds_by_task


def _distinct_values(thresholds_by_task: dict[str, QCThresholds], field_name: str) -> list[float]:
    values = {getattr(t, field_name) for t in thresholds_by_task.values()}
    return sorted(values)


def write_thresholds_sidecar(
    thresholds_by_task: dict[str, QCThresholds], output_dir: Path | str
) -> Path:
    output_path = Path(output_dir) / "thresholds_used.json"
    data = {task: t.__dict__ for task, t in thresholds_by_task.items()}
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    return output_path


def _draw_threshold_lines(ax, values: list[float], label_prefix: str) -> None:
    for value in values:
        label = f"{label_prefix} ({value:g})" if len(values) > 1 else label_prefix
        ax.axvline(value, color="r", linestyle="--", label=label)


def generate_qc_plots(
    qc_df: pd.DataFrame, output_dir: Path | str, thresholds_by_task: dict[str, QCThresholds]
) -> None:
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    sns.set_style("whitegrid")

    fig, axes = plt.subplots(2, 2, figsize=(12, 10))

    axes[0, 0].hist(qc_df["mean_rt"].dropna(), bins=30, edgecolor="black", alpha=0.7)
    _draw_threshold_lines(axes[0, 0], _distinct_values(thresholds_by_task, "min_rt"), "Min threshold")
    _draw_threshold_lines(axes[0, 0], _distinct_values(thresholds_by_task, "max_rt"), "Max threshold")
    axes[0, 0].set_xlabel("Mean RT (s)")
    axes[0, 0].set_ylabel("Count")
    axes[0, 0].set_title("Distribution of Mean Response Times")
    axes[0, 0].legend()

    axes[0, 1].hist(qc_df["rt_sd"].dropna(), bins=30, edgecolor="black", alpha=0.7)
    _draw_threshold_lines(axes[0, 1], _distinct_values(thresholds_by_task, "rt_sd_min"), "Min threshold")
    axes[0, 1].set_xlabel("RT SD (s)")
    axes[0, 1].set_ylabel("Count")
    axes[0, 1].set_title("Distribution of RT Standard Deviations")
    axes[0, 1].legend()

    axes[1, 0].hist(qc_df["missing_response_rate"].dropna(), bins=30, edgecolor="black", alpha=0.7)
    _draw_threshold_lines(
        axes[1, 0], _distinct_values(thresholds_by_task, "missing_threshold"), "Max threshold"
    )
    axes[1, 0].set_xlabel("Missing Response Rate")
    axes[1, 0].set_ylabel("Count")
    axes[1, 0].set_title("Distribution of Missing Response Rates")
    axes[1, 0].legend()

    axes[1, 1].hist(qc_df["fast_response_rate"].dropna(), bins=30, edgecolor="black", alpha=0.7)
    _draw_threshold_lines(
        axes[1, 1], _distinct_values(thresholds_by_task, "fast_response_threshold"), "Max threshold"
    )
    axes[1, 1].set_xlabel("Fast Response Rate")
    axes[1, 1].set_ylabel("Count")
    axes[1, 1].set_title("Distribution of Fast Response Rates (<0.2s)")
    axes[1, 1].legend()

    plt.tight_layout()
    plt.savefig(output_path / "qc_distributions.png", dpi=300, bbox_inches="tight")
    print(f"Saved: {output_path / 'qc_distributions.png'}")
    plt.close(fig)

    if "accuracy_mean" in qc_df.columns and qc_df["accuracy_mean"].notna().any():
        fig, ax = plt.subplots(figsize=(10, 6))
        ax.hist(qc_df["accuracy_mean"].dropna(), bins=30, edgecolor="black", alpha=0.7)
        _draw_threshold_lines(ax, _distinct_values(thresholds_by_task, "accuracy_chance"), "Chance level")
        ax.set_xlabel("Mean Accuracy")
        ax.set_ylabel("Count")
        ax.set_title("Distribution of Mean Accuracy")
        ax.legend()
        plt.tight_layout()
        plt.savefig(output_path / "qc_accuracy.png", dpi=300, bbox_inches="tight")
        print(f"Saved: {output_path / 'qc_accuracy.png'}")
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 6))
    exclude_counts = qc_df["exclude_flag"].value_counts()
    labels = ["Included", "Excluded"]
    colors = ["green", "red"]
    values = [exclude_counts.get(0, 0), exclude_counts.get(1, 0)]
    ax.bar(labels, values, color=colors, alpha=0.7)
    ax.set_ylabel("Count")
    ax.set_title("Subject Exclusion Summary")
    for i, v in enumerate(values):
        ax.text(i, v + 0.5, str(v), ha="center", va="bottom", fontweight="bold", fontsize=14)

    max_value = max(values)
    ax.set_ylim(0, max_value * 1.05 + 1)

    plt.tight_layout()
    plt.savefig(output_path / "qc_exclusions.png", dpi=300, bbox_inches="tight")
    print(f"Saved: {output_path / 'qc_exclusions.png'}")
    plt.close(fig)
