"""Collect and aggregate per-subject QC files. Verbatim port of generate_qc_report's
collect_qc_files / aggregate_qc_metrics."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def collect_qc_files(project_dir: Path | str) -> list[Path]:
    project_path = Path(project_dir)
    all_qc_files = list(project_path.rglob("*_qc.tsv"))
    qc_files = [f for f in all_qc_files if f.name != "all_subjects_qc.tsv"]

    if not qc_files:
        print(f"No QC files found in {project_dir}")
        return []

    print(f"Found {len(qc_files)} QC files")
    return qc_files


def aggregate_qc_metrics(qc_files: list[Path]) -> pd.DataFrame | None:
    all_metrics = []
    for qc_file in qc_files:
        try:
            df = pd.read_csv(qc_file, sep="\t")
            all_metrics.append(df)
        except Exception as e:
            print(f"Error reading {qc_file}: {e}")

    if not all_metrics:
        print("No valid QC metrics found")
        return None

    return pd.concat(all_metrics, ignore_index=True)
