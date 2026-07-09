"""Build and write task-{name}_events.json, matching the original script's structure."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ..config.schema import MappingConfig


def build_events_metadata(config: MappingConfig, standardized_df: pd.DataFrame) -> dict:
    trial_type_counts = {
        tt.name: int((standardized_df["trial_type"] == tt.name).sum())
        for tt in config.trial_types
    }
    return {
        "TaskName": config.task_name,
        "Description": config.description or "Behavioral data preprocessed with impact_pipeline",
        "TrialTypes": trial_type_counts,
        "Columns": {
            col: {
                "Description": "Add description here",
                "OriginalColumn": "Multiple" if col in ("response_time", "choice_numeric") else col,
            }
            for col in standardized_df.columns
        },
        "MissingValues": "NaN",
    }


def write_events_json(
    output_dir: Path | str,
    config: MappingConfig,
    standardized_df: pd.DataFrame,
    study_id: str | None = None,
) -> Path:
    from ..util.paths import events_output_path

    path = events_output_path(output_dir, config.task_name, study_id)
    if path.exists():
        return path
    metadata = build_events_metadata(config, standardized_df)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)
    return path
