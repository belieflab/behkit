"""Row-filtering: which raw rows are trial rows.

Replaces the old identify_trial_rows() guesswork (hardcoded indicator-column candidates,
fuzzy substring fallback, silent "use all rows" fallback) with an explicit decision
recorded in the mapping config.
"""

from __future__ import annotations

import pandas as pd

from ..config.schema import RowFilterConfig


def apply_trial_filter(df: pd.DataFrame, row_filter: RowFilterConfig) -> pd.Series:
    if row_filter.mode == "dense":
        return pd.Series(True, index=df.index)

    missing = [c for c in row_filter.indicator_columns if c not in df.columns]
    if missing:
        raise ValueError(f"row_filter indicator column(s) not found in raw file: {missing}")

    return df[row_filter.indicator_columns].notna().any(axis=1)
