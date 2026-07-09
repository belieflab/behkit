"""Single shared definition of "missing" for response_time values.

Previously duplicated independently in preprocessing's NaN-fill and QC's missing-rate
detection (run_quality_control.py); kept in one place here so they can't drift apart.
"""

from __future__ import annotations

import pandas as pd

MISSING_STRING_VALUES = ("n/a", "NaN", "nan", "")


def is_missing_response(series: pd.Series) -> pd.Series:
    return series.isna() | series.isin(MISSING_STRING_VALUES)
