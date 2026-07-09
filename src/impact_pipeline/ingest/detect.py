"""Match a candidate raw file to a known mapping config by structural fingerprint, and
(purely for human-readable logging) guess whether a file looks like PsychoPy or jsPsych
output.

This is NOT a return to the old guesswork column-detection. The old
identify_trial_rows/detect_trial_types tried to infer what a column *means* by name
pattern-matching, with a silent "use everything" fallback -- that's what produced wrong
output. This module only ever checks whether a file contains the exact columns that a
human already declared (via the wizard) a given task's config needs. Zero matches or
multiple ambiguous matches are reported and skipped, never silently guessed.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..config.io import list_mapping_configs, load_mapping_config
from ..config.schema import MappingConfig


def read_header_columns(path: Path | str) -> list[str] | None:
    """Read just the header row of a candidate file. Returns None if it can't be
    parsed as CSV/TSV at all (a real "exclude this bullshit" case, distinct from
    "parses fine but doesn't match any known task")."""
    path = Path(path)
    sep = "\t" if path.suffix.lower() == ".tsv" else ","
    try:
        df = pd.read_csv(path, sep=sep, encoding="utf-8-sig", nrows=0)
    except Exception:
        return None
    if len(df.columns) == 0:
        return None
    return list(df.columns)


def required_columns(config: MappingConfig) -> set[str]:
    """Every raw column name a config's core logic depends on -- i.e. its structural
    fingerprint. Deliberately excludes extra_columns (optional passthrough, not
    identifying) so an unrelated file that happens to share a passthrough column name
    doesn't false-positive match."""
    columns: set[str] = set(config.row_filter.indicator_columns)
    for tt in config.trial_types:
        columns.update(
            c
            for c in (tt.indicator_column, tt.response_time_column, tt.choice_column, tt.accuracy_column)
            if c is not None
        )
    for source in config.identity.values():
        if source.column is not None:
            columns.add(source.column)
    return columns


def config_matches_columns(config: MappingConfig, columns: set[str]) -> bool:
    return required_columns(config).issubset(columns)


def match_configs(columns: set[str], mappings_dir: Path | str = "mappings") -> list[str]:
    """Task names whose mapping config's required columns are all present in `columns`.
    Normally 0 (unrecognized), 1 (confident match), or >1 (ambiguous -- e.g. two very
    similar task configs) tasks."""
    matches = []
    for task_name in list_mapping_configs(mappings_dir):
        config = load_mapping_config(task_name, mappings_dir)
        if config_matches_columns(config, columns):
            matches.append(task_name)
    return matches


# Column-name conventions distinctive enough to guess a source tool, for logging/wizard
# defaults only -- never used to change how a file is actually parsed.
_PSYCHOPY_HINT_COLUMNS = {"psychopyVersion", "frameRate", "expName", "expInfo"}
_PSYCHOPY_HINT_SUFFIXES = (".started", ".stopped", ".rt", ".keys", "thisRepN", "thisTrialN")
_JSPSYCH_HINT_COLUMNS = {"trial_index", "time_elapsed", "internal_node_id", "rt"}


def guess_source_tool(columns: set[str]) -> str:
    if columns & _PSYCHOPY_HINT_COLUMNS:
        return "psychopy"
    if any(col.endswith(_PSYCHOPY_HINT_SUFFIXES) for col in columns):
        return "psychopy"
    if len(columns & _JSPSYCH_HINT_COLUMNS) >= 2:
        return "jspsych"
    return "unknown"
