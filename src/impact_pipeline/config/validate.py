"""Validate a MappingConfig's column references against an actual loaded raw dataframe.

Used both by the wizard (reject a typo'd column name before it's saved) and by
`preprocess` (fail fast with a clear message if a raw file doesn't match its config,
rather than crashing deep inside pandas indexing).
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass

import pandas as pd

from .schema import MappingConfig


@dataclass
class Problem:
    field: str
    message: str

    def __str__(self) -> str:
        return f"{self.field}: {self.message}"


def _check_column(df: pd.DataFrame, column: str | None, field_name: str) -> Problem | None:
    if column is None:
        return None
    if column in df.columns:
        return None
    suggestions = difflib.get_close_matches(column, df.columns, n=3)
    hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
    return Problem(field_name, f"column {column!r} not found in raw file.{hint}")


def validate_config_against_df(config: MappingConfig, df: pd.DataFrame) -> list[Problem]:
    problems: list[Problem] = []

    for key, source in config.identity.items():
        if source.source == "column":
            p = _check_column(df, source.column, f"identity.{key}")
            if p:
                problems.append(p)

    if config.row_filter.mode == "sparse":
        for col in config.row_filter.indicator_columns:
            p = _check_column(df, col, "row_filter.indicator_columns")
            if p:
                problems.append(p)

    for tt in config.trial_types:
        for field_name, col in (
            (f"trial_types[{tt.name}].indicator_column", tt.indicator_column),
            (f"trial_types[{tt.name}].response_time_column", tt.response_time_column),
            (f"trial_types[{tt.name}].choice_column", tt.choice_column),
            (f"trial_types[{tt.name}].accuracy_column", tt.accuracy_column),
        ):
            p = _check_column(df, col, field_name)
            if p:
                problems.append(p)

    if config.extra_columns.mode == "list":
        for col in config.extra_columns.columns:
            p = _check_column(df, col, "extra_columns.columns")
            if p:
                problems.append(p)

    return problems
