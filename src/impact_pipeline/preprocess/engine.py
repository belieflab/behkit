"""Generic preprocessing engine: raw CSV/TSV + MappingConfig -> BIDS beh.tsv.

Replaces preprocess_behavioral_data.py's guesswork pipeline (identify_trial_rows ->
detect_trial_types -> map_trial_type_columns -> hardcoded per-task label block) with a
single config-driven pass. Output file paths/columns/conventions are unchanged.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from ..config.schema import IdentitySource, MappingConfig
from ..util.paths import beh_dir, beh_output_path, normalize_id
from .column_mapper import apply_trial_type_mapping
from .dataset_metadata import update_participants_tsv, write_dataset_description
from .events_metadata import write_events_json
from .trial_filter import apply_trial_filter


def load_raw_file(input_file: Path | str) -> pd.DataFrame:
    input_file = Path(input_file)
    # utf-8-sig strips a leading BOM if present (PsychoPy exports commonly have one on
    # the first header, e.g. '﻿team') instead of leaving it stuck to the column name.
    if input_file.suffix == ".tsv":
        return pd.read_csv(input_file, sep="\t", encoding="utf-8-sig")
    if input_file.suffix == ".csv":
        return pd.read_csv(input_file, encoding="utf-8-sig")
    raise ValueError(f"Input file must be .csv or .tsv, got {input_file.suffix!r}")


def _resolve_identity_value(
    df: pd.DataFrame, source: IdentitySource, cli_value: str | None, key_name: str
) -> str | None:
    if source.source == "cli":
        if cli_value is None:
            if source.required:
                flag = "--" + key_name.replace("_", "-")
                raise ValueError(
                    f"'{key_name}' is CLI-sourced in this task's mapping config but no "
                    f"{flag} was given."
                )
            return None
        return cli_value

    # source == "column"
    if source.column not in df.columns:
        raise ValueError(f"identity column {source.column!r} for {key_name} not in raw file")
    values = df[source.column].dropna().unique()
    if len(values) == 0:
        if source.required:
            raise ValueError(f"identity column {source.column!r} for {key_name} has no values")
        return None
    if len(values) > 1:
        raise ValueError(
            f"identity column {source.column!r} for {key_name} has multiple distinct "
            f"values {list(values)}; expected one raw file per subject/session"
        )
    return str(values[0])


def _clean_column_name(col: str) -> str:
    """snake_case, no special characters except underscore, no leading digit --
    per the ReadMe guide's naming conventions for every output column."""
    name = re.sub(r"[^0-9a-zA-Z_]+", "_", col).strip("_").lower()
    name = re.sub(r"_+", "_", name)
    if not name:
        name = "column"
    if name[0].isdigit():
        name = f"_{name}"
    return name


def _extra_column_names(df: pd.DataFrame, trial_df: pd.DataFrame, config: MappingConfig) -> list[str]:
    if config.extra_columns.mode == "none":
        return []

    if config.extra_columns.mode == "list":
        missing = [c for c in config.extra_columns.columns if c not in trial_df.columns]
        if missing:
            raise ValueError(f"extra_columns not found in raw file: {missing}")
        return list(config.extra_columns.columns)

    # mode == "all": every non-empty column not already consumed by the mapping itself
    mapped_columns: set[str] = set(config.row_filter.indicator_columns)
    for tt in config.trial_types:
        mapped_columns.update(
            c
            for c in (tt.indicator_column, tt.response_time_column, tt.choice_column, tt.accuracy_column)
            if c is not None
        )
    for source in config.identity.values():
        if source.column is not None:
            mapped_columns.add(source.column)

    return [
        col
        for col in trial_df.columns
        if col not in mapped_columns and trial_df[col].notna().sum() > 0
    ]


def preprocess(
    input_file: Path | str,
    config: MappingConfig,
    subject_id: str | None = None,
    session_id: str | None = None,
    study_id: str | None = None,
    output_dir: Path | str | None = None,
) -> tuple[Path, pd.DataFrame]:
    df = load_raw_file(input_file)

    resolved_subject = _resolve_identity_value(df, config.identity["subject_id"], subject_id, "subject_id")
    resolved_session = _resolve_identity_value(df, config.identity["session_id"], session_id, "session_id")
    resolved_study = None
    if "study_id" in config.identity:
        resolved_study = _resolve_identity_value(df, config.identity["study_id"], study_id, "study_id")

    subject_id = normalize_id(resolved_subject, "sub")
    session_id = normalize_id(resolved_session, "ses")

    trial_mask = apply_trial_filter(df, config.row_filter)
    if trial_mask.sum() == 0:
        raise ValueError("No trial rows identified — check row_filter in the mapping config.")

    unified_df, trial_df = apply_trial_type_mapping(df, trial_mask, config)

    if config.drop_rows_with_missing_choice:
        valid = unified_df["choice_numeric"].notna()
        if valid.sum() == 0:
            raise ValueError("No valid trials found! All choice_numeric values are NaN.")
        unified_df = unified_df[valid].reset_index(drop=True)
        trial_df = trial_df[valid].reset_index(drop=True)

    n_trials = len(unified_df)
    standardized_df = pd.DataFrame()
    standardized_df["subject_id"] = [subject_id] * n_trials
    standardized_df["session_id"] = [session_id] * n_trials
    if resolved_study is not None:
        standardized_df["study_id"] = [resolved_study] * n_trials
    standardized_df["trial_number"] = range(1, n_trials + 1)
    standardized_df["response_time"] = unified_df["response_time"].values
    standardized_df["choice_numeric"] = unified_df["choice_numeric"].values
    standardized_df["choice_label"] = unified_df["choice_label"].values
    standardized_df["trial_type"] = unified_df["trial_type"].values

    trial_type_counts: dict[str, int] = {}
    trial_numbers_in_type = []
    for trial_type in standardized_df["trial_type"]:
        trial_type_counts[trial_type] = trial_type_counts.get(trial_type, 0) + 1
        trial_numbers_in_type.append(trial_type_counts[trial_type])
    standardized_df["trial_number_in_type"] = trial_numbers_in_type

    standardized_df["accuracy"] = unified_df["accuracy"].values

    for col in _extra_column_names(df, trial_df, config):
        clean_name = _clean_column_name(col)
        standardized_df[clean_name] = trial_df[col].values

    standardized_df = standardized_df.fillna("NaN")

    if output_dir is None:
        output_dir = Path.cwd()
    output_dir = Path(output_dir)
    beh_dir(output_dir, subject_id, session_id, resolved_study).mkdir(parents=True, exist_ok=True)
    output_path = beh_output_path(
        output_dir, subject_id, session_id, config.task_name, resolved_study
    )
    standardized_df.to_csv(output_path, sep="\t", index=False)

    write_events_json(output_dir, config, standardized_df, resolved_study)

    if resolved_study is not None:
        write_dataset_description(output_dir, resolved_study)
        update_participants_tsv(output_dir, resolved_study, subject_id)

    return output_path, standardized_df
