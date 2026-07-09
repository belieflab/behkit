"""Interactive mapping wizard: raw CSV -> MappingConfig, with the RA answering questions
instead of the pipeline guessing. This is the direct replacement for
identify_trial_rows/detect_trial_types's pattern-matching.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..config.io import load_mapping_config, mapping_exists, mapping_path, save_mapping_config
from ..config.schema import (
    ExtraColumnsConfig,
    IdentitySource,
    MappingConfig,
    QCThresholds,
    RowFilterConfig,
    TrialTypeConfig,
)
from ..config.validate import validate_config_against_df
from ..ingest.detect import guess_source_tool
from ..preprocess.engine import load_raw_file
from .prompts import (
    WizardCancelled,
    ask_choice,
    ask_column,
    ask_columns,
    ask_float,
    ask_text,
    ask_yes_no,
    print_column_inventory,
)

QC_FIELD_DESCRIPTIONS = {
    "min_rt": "Minimum acceptable mean RT (s)",
    "max_rt": "Maximum acceptable mean RT (s)",
    "fast_rt_threshold": "RT below which a response counts as 'fast' (s)",
    "missing_threshold": "Max acceptable proportion of missing responses",
    "fast_response_threshold": "Max acceptable proportion of fast responses",
    "rt_sd_min": "Minimum acceptable RT standard deviation (s)",
    "accuracy_chance": "Chance-level accuracy cutoff",
}


def _guess_response_time_unit(raw: pd.Series) -> str:
    numeric = pd.to_numeric(raw, errors="coerce").dropna()
    if len(numeric) and numeric.median() > 30:
        return "milliseconds"
    return "seconds"


def _ask_value_map(df: pd.DataFrame, column: str, kind: str) -> dict:
    """Build a raw-value -> label/code lookup table interactively from a column's
    distinct observed values, e.g. {"3": "accept", "2": "reject"}."""
    value_counts = df[column].dropna().astype(str).value_counts()
    print(f"  Distinct values in {column!r}:")
    for value, count in value_counts.items():
        print(f"    {value!r}: {count} rows")
    value_map: dict = {}
    for value in value_counts.index:
        raw = ask_text(f"  Label for {value!r} (blank = use raw value)", allow_blank=True)
        if raw is not None:
            value_map[str(value)] = int(raw) if kind == "accuracy" and raw.lstrip("-").isdigit() else raw
    return value_map


def _ask_trial_type(
    df: pd.DataFrame,
    sparse: bool,
    name: str,
    existing: TrialTypeConfig | None,
    candidate_indicators: list[str] | None = None,
) -> TrialTypeConfig:
    indicator_column = None
    if sparse:
        # Default to whichever candidate (from the row-filter indicator list gathered
        # once up front) hasn't already been claimed by an earlier trial type -- so
        # you're not retyping the same column name for every single trial type.
        default_indicator = existing.indicator_column if existing else None
        if default_indicator is None and candidate_indicators:
            default_indicator = candidate_indicators[0]
        hint = f" (known candidates: {', '.join(candidate_indicators)})" if candidate_indicators else ""
        indicator_column = ask_column(
            f"  Indicator column (non-null marks this trial type){hint}",
            df,
            default=default_indicator,
        )

    rt_default = existing.response_time_column if existing else None
    response_time_column = ask_column("  Response time column", df, default=rt_default)
    guessed_unit = _guess_response_time_unit(df[response_time_column])
    unit_default = existing.response_time_unit if existing else guessed_unit
    print(f"    sample values: {list(df[response_time_column].dropna().unique()[:5])}")
    response_time_unit = ask_choice(
        f"  Response time unit for {response_time_column!r} (guessed: {guessed_unit})",
        ["seconds", "milliseconds"],
        default=unit_default,
    )

    choice_default = existing.choice_column if existing else None
    choice_column = ask_column("  Choice column", df, default=choice_default)

    choice_label_map = existing.choice_label_map if existing else {}
    if ask_yes_no("  Build a label lookup table for this column?", default=bool(choice_label_map)):
        choice_label_map = _ask_value_map(df, choice_column, kind="label")

    accuracy_default = existing.accuracy_column if existing else None
    accuracy_column = ask_column(
        "  Accuracy column (blank = none, defaults to -1)",
        df,
        default=accuracy_default,
        allow_blank=True,
    )
    accuracy_value_map = existing.accuracy_value_map if existing else None
    if accuracy_column and ask_yes_no(
        "  Build a value lookup table for accuracy (e.g. True/False -> 1/0)?",
        default=bool(accuracy_value_map),
    ):
        accuracy_value_map = _ask_value_map(df, accuracy_column, kind="accuracy")

    return TrialTypeConfig(
        name=name,
        indicator_column=indicator_column,
        response_time_column=response_time_column,
        response_time_unit=response_time_unit,
        choice_column=choice_column,
        choice_label_map=choice_label_map,
        choice_label_default=existing.choice_label_default if existing else "",
        accuracy_column=accuracy_column,
        accuracy_value_map=accuracy_value_map,
    )


def _ask_trial_types(
    df: pd.DataFrame, sparse: bool, existing: list[TrialTypeConfig], row_filter_indicators: list[str]
) -> list[TrialTypeConfig]:
    trial_types: list[TrialTypeConfig] = []

    def unclaimed_indicators() -> list[str]:
        claimed = {tt.indicator_column for tt in trial_types if tt.indicator_column}
        return [c for c in row_filter_indicators if c not in claimed]

    if existing:
        print(f"\nExisting trial types: {[tt.name for tt in existing]}")
        for tt in existing:
            if ask_yes_no(f"Keep trial type '{tt.name}'?", default=True):
                if ask_yes_no(f"  Edit '{tt.name}'?", default=False):
                    print(f"Editing trial type '{tt.name}':")
                    trial_types.append(
                        _ask_trial_type(
                            df, sparse, name=tt.name, existing=tt,
                            candidate_indicators=unclaimed_indicators(),
                        )
                    )
                else:
                    trial_types.append(tt)

    print("\nDefine trial types (enter a blank name when done).")
    if sparse and len(row_filter_indicators) > 1:
        print(
            f"  (You listed {len(row_filter_indicators)} indicator columns earlier -- "
            f"that's usually {len(row_filter_indicators)} trial types, one per column.)"
        )
    while True:
        remaining = unclaimed_indicators()
        if sparse and row_filter_indicators and not remaining:
            print("  All indicator columns from the row-filter step are now assigned to a trial type.")
        name = ask_text("  New trial type name (blank to stop)", allow_blank=True)
        if not name:
            break
        print(f"Defining trial type '{name}':")
        trial_types.append(
            _ask_trial_type(df, sparse, name=name, existing=None, candidate_indicators=remaining)
        )

    if not trial_types:
        raise WizardCancelled("At least one trial type is required.")
    return trial_types


def _ask_identity(df: pd.DataFrame, key: str, required: bool, existing: IdentitySource | None) -> IdentitySource:
    default_source = existing.source if existing else "cli"
    source = ask_choice(f"Where does {key} come from?", ["cli", "column"], default=default_source)
    if source == "cli":
        return IdentitySource(source="cli", required=required)
    column = ask_column(f"  {key} raw column", df, default=existing.column if existing else None)
    return IdentitySource(source="column", column=column, required=required)


def _ask_qc_thresholds(existing: QCThresholds | None) -> QCThresholds:
    thresholds = existing or QCThresholds()
    print("\nQC exclusion thresholds:")
    for field_name, description in QC_FIELD_DESCRIPTIONS.items():
        print(f"  {field_name} = {getattr(thresholds, field_name)}  ({description})")

    if not ask_yes_no("Override any thresholds?", default=False):
        return thresholds

    values = {f: getattr(thresholds, f) for f in QC_FIELD_DESCRIPTIONS}
    while True:
        for field_name, description in QC_FIELD_DESCRIPTIONS.items():
            values[field_name] = ask_float(f"  {field_name} ({description})", default=values[field_name])
        try:
            return QCThresholds(**values)
        except ValueError as e:
            print(f"  Invalid thresholds: {e}. Let's try again.")


def run_wizard(df: pd.DataFrame, task_name: str, existing: MappingConfig | None = None) -> MappingConfig:
    print_column_inventory(df)

    non_null_fraction = df.notna().mean()
    hint_dense = non_null_fraction.median() > 0.5
    print(
        f"\nHint: median non-null fraction across columns is "
        f"{non_null_fraction.median():.0%} -> looks {'dense' if hint_dense else 'sparse'}."
    )
    dense = ask_yes_no(
        "Does every row in this file represent one trial (dense)?",
        default=(existing.row_filter.mode == "dense") if existing else hint_dense,
    )

    if dense:
        row_filter = RowFilterConfig(mode="dense")
    else:
        default_indicators = existing.row_filter.indicator_columns if existing else None
        indicator_columns = ask_columns(
            "Indicator column(s) marking a valid trial row (comma-separated)",
            df,
            default=default_indicators,
        )
        row_filter = RowFilterConfig(mode="sparse", indicator_columns=indicator_columns)

    trial_types = _ask_trial_types(
        df,
        sparse=not dense,
        existing=existing.trial_types if existing else [],
        row_filter_indicators=row_filter.indicator_columns,
    )

    extra_mode = ask_choice(
        "Pass through additional raw columns?",
        ["none", "all", "list"],
        default=existing.extra_columns.mode if existing else "none",
    )
    extra_columns_list: list[str] = []
    if extra_mode == "list":
        extra_columns_list = ask_columns(
            "Which columns (comma-separated)?",
            df,
            default=existing.extra_columns.columns if existing else None,
        )
    extra_columns = ExtraColumnsConfig(mode=extra_mode, columns=extra_columns_list)

    print("\nIdentity source (subject_id / session_id are required; study_id is optional):")
    identity = {
        "subject_id": _ask_identity(df, "subject_id", True, existing.identity.get("subject_id") if existing else None),
        "session_id": _ask_identity(df, "session_id", True, existing.identity.get("session_id") if existing else None),
        "study_id": _ask_identity(df, "study_id", False, existing.identity.get("study_id") if existing else None),
    }

    qc_thresholds = _ask_qc_thresholds(existing.qc_thresholds if existing else None)

    description = ask_text(
        "Short description of this task", default=existing.description if existing else "", allow_blank=True
    ) or ""
    guessed_source_tool = guess_source_tool(set(df.columns))
    source_tool = ask_text(
        f"Source tool (e.g. psychopy, jspsych) - documentation only, guessed: {guessed_source_tool}",
        default=existing.source_tool if existing else guessed_source_tool,
        allow_blank=True,
    ) or ""

    config = MappingConfig(
        task_name=task_name,
        identity=identity,
        row_filter=row_filter,
        trial_types=trial_types,
        source_tool=source_tool,
        description=description,
        drop_rows_with_missing_choice=(
            existing.drop_rows_with_missing_choice if existing else True
        ),
        extra_columns=extra_columns,
        qc_thresholds=qc_thresholds,
    )

    problems = validate_config_against_df(config, df)
    if problems:
        print("\nWARNING: config references columns not found in this raw file:")
        for p in problems:
            print(f"  - {p}")

    return config


def map_task(
    input_file: Path | str,
    task_name: str,
    mappings_dir: Path | str = "mappings",
    edit: bool = False,
    force: bool = False,
) -> MappingConfig | None:
    """Entry point for `behkit map`: handles the existing-config menu, runs the wizard,
    and saves the result. Returns None if the user cancels."""
    df = load_raw_file(input_file)
    exists = mapping_exists(task_name, mappings_dir)

    existing_config = None
    if exists:
        existing_config = load_mapping_config(task_name, mappings_dir)
        if not edit and not force:
            print(f"A mapping config for task '{task_name}' already exists:")
            print(f"  {mapping_path(task_name, mappings_dir)}")
            choice = ask_choice("Edit, overwrite, or cancel?", ["edit", "overwrite", "cancel"], default="edit")
            if choice == "cancel":
                print("Cancelled -- no changes made.")
                return None
            edit = choice == "edit"

    try:
        config = run_wizard(df, task_name, existing=existing_config if edit else None)
    except WizardCancelled:
        print("\nCancelled -- no changes made.")
        return None

    print("\n" + "=" * 60)
    print(f"Mapping config for task '{task_name}':")
    import json

    print(json.dumps(config.to_dict(), indent=2))
    print("=" * 60)

    save_path = mapping_path(task_name, mappings_dir)
    if not ask_yes_no(f"Save to {save_path}?", default=True):
        print("Cancelled -- no changes made.")
        return None

    path = save_mapping_config(config, mappings_dir, backup_existing=True)
    print(f"Saved: {path}")
    return config
