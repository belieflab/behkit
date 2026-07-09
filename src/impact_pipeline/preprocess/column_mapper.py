"""Config-driven replacement for detect_trial_types() + map_trial_type_columns().

No hardcoded 'choice'/'rating' pattern dict, no hardcoded per-task label mapping
(the old `if task_name.lower() == 'ug'` block). Every trial type's column mapping,
unit, and value lookups come from the MappingConfig.
"""

from __future__ import annotations

import pandas as pd

from ..config.schema import MappingConfig, TrialTypeConfig

UNIFIED_COLUMNS = ["response_time", "choice_numeric", "choice_label", "trial_type", "accuracy"]


def _resolve_lookup(raw_value, value_map: dict, default):
    """Look up raw_value in value_map, trying both its literal str() and, for numbers
    that happen to be whole (e.g. 3.0 from a float64 column), the integer-string form —
    so a config authored with key "3" matches a raw 3.0 float the same way the old
    hardcoded `if choice == 3` comparison did.
    """
    if raw_value is None or (isinstance(raw_value, float) and pd.isna(raw_value)):
        return default
    candidates = [str(raw_value)]
    try:
        as_float = float(raw_value)
        if as_float.is_integer():
            candidates.append(str(int(as_float)))
    except (TypeError, ValueError):
        pass
    for candidate in candidates:
        if candidate in value_map:
            return value_map[candidate]
    return default


def _trial_type_row_mask(trial_df: pd.DataFrame, tt: TrialTypeConfig) -> pd.Series:
    if tt.indicator_column is None:
        return pd.Series(True, index=trial_df.index)
    return trial_df[tt.indicator_column].notna()


def apply_trial_type_mapping(
    df: pd.DataFrame, trial_mask: pd.Series, config: MappingConfig
) -> tuple[pd.DataFrame, pd.DataFrame]:
    trial_df = df[trial_mask].copy().reset_index(drop=True)
    n_trials = len(trial_df)

    unified_df = pd.DataFrame(index=range(n_trials))
    unified_df["response_time"] = pd.Series(dtype="float64")
    unified_df["choice_numeric"] = pd.Series(dtype="object")
    unified_df["choice_label"] = ""
    unified_df["trial_type"] = ""
    unified_df["accuracy"] = -1

    for tt in config.trial_types:
        type_rows = _trial_type_row_mask(trial_df, tt)
        if not type_rows.any():
            continue

        raw_rt = pd.to_numeric(trial_df.loc[type_rows, tt.response_time_column], errors="coerce")
        if tt.response_time_unit == "milliseconds":
            raw_rt = raw_rt / 1000.0
        unified_df.loc[type_rows, "response_time"] = raw_rt.values

        raw_choice = trial_df.loc[type_rows, tt.choice_column]
        unified_df.loc[type_rows, "choice_numeric"] = raw_choice.values

        labels = raw_choice.apply(
            lambda v: _resolve_lookup(v, tt.choice_label_map, tt.choice_label_default)
        )
        unified_df.loc[type_rows, "choice_label"] = labels.values

        unified_df.loc[type_rows, "trial_type"] = tt.name

        if tt.accuracy_column is not None:
            raw_acc = trial_df.loc[type_rows, tt.accuracy_column]
            if tt.accuracy_value_map:
                acc = raw_acc.apply(lambda v: _resolve_lookup(v, tt.accuracy_value_map, -1))
            else:
                acc = pd.to_numeric(raw_acc, errors="coerce").fillna(-1)
            unified_df.loc[type_rows, "accuracy"] = acc.values

    return unified_df, trial_df
