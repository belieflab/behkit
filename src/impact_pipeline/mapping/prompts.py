"""input()-based prompt helpers for the interactive mapping wizard.

Every prompt that expects a raw column name is validated against the actual loaded
dataframe (df.columns) with difflib "did you mean" suggestions on a miss, rather than
silently accepting a typo that would only surface as a crash deep inside preprocessing.
"""

from __future__ import annotations

import difflib

import pandas as pd


class WizardCancelled(Exception):
    """Raised when the user cancels out of the wizard (e.g. Ctrl-D / Ctrl-C)."""


def _raw_input(prompt: str) -> str:
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        raise WizardCancelled() from None


def ask_text(prompt: str, default: str | None = None, allow_blank: bool = False) -> str | None:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = _raw_input(f"{prompt}{suffix}: ").strip()
        if not raw:
            if default is not None:
                return default
            if allow_blank:
                return None
            print("  A value is required.")
            continue
        return raw


def ask_int(prompt: str, default: int | None = None) -> int:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = _raw_input(f"{prompt}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        try:
            return int(raw)
        except ValueError:
            print("  Please enter a whole number.")


def ask_float(prompt: str, default: float | None = None) -> float:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = _raw_input(f"{prompt}{suffix}: ").strip()
        if not raw and default is not None:
            return default
        try:
            return float(raw)
        except ValueError:
            print("  Please enter a number.")


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    suffix = " [Y/n]" if default else " [y/N]"
    while True:
        raw = _raw_input(f"{prompt}{suffix}: ").strip().lower()
        if not raw:
            return default
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("  Please answer y or n.")


def ask_choice(prompt: str, choices: list[str], default: str | None = None) -> str:
    menu = "/".join(
        c.upper() if c == default else c for c in choices
    )
    while True:
        raw = _raw_input(f"{prompt} [{menu}]: ").strip().lower()
        if not raw and default is not None:
            return default
        if raw in choices:
            return raw
        print(f"  Please choose one of: {', '.join(choices)}")


def ask_column(
    prompt: str,
    df: pd.DataFrame,
    default: str | None = None,
    allow_blank: bool = False,
) -> str | None:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = _raw_input(f"{prompt}{suffix}: ").strip()
        if not raw:
            if default is not None:
                return default
            if allow_blank:
                return None
            print("  A column name is required.")
            continue
        if raw in df.columns:
            return raw
        suggestions = difflib.get_close_matches(raw, df.columns, n=3)
        hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
        print(f"  Column {raw!r} not found in the raw file.{hint}")


def ask_columns(
    prompt: str, df: pd.DataFrame, default: list[str] | None = None
) -> list[str]:
    default_str = ",".join(default) if default else None
    while True:
        raw = ask_text(prompt, default=default_str, allow_blank=True)
        if not raw:
            return []
        names = [n.strip() for n in raw.split(",") if n.strip()]
        missing = [n for n in names if n not in df.columns]
        if not missing:
            return names
        for name in missing:
            suggestions = difflib.get_close_matches(name, df.columns, n=3)
            hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
            print(f"  Column {name!r} not found in the raw file.{hint}")


def print_column_inventory(df: pd.DataFrame, max_samples: int = 3) -> None:
    print(f"\n{len(df.columns)} columns, {len(df)} rows:")
    print(f"{'#':>4}  {'column':<35} {'non-null':>10}  sample values")
    print("-" * 100)
    for i, col in enumerate(df.columns, start=1):
        non_null = df[col].notna().sum()
        samples = df[col].dropna().unique()[:max_samples]
        sample_str = ", ".join(str(s) for s in samples)
        print(f"{i:>4}  {col:<35} {non_null:>6}/{len(df):<5}  {sample_str}")
