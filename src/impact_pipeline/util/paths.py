"""Output path helpers matching the BIDS-style layout, plus filename parsing.

Directory layout and filenames are a frozen contract (see ReadMe/Yale Impact Data Format
Guide v0.1.2.docx and the sub-001/ golden reference files) — this module is the single
place that constructs/parses those paths so the convention can't drift between
preprocess/qc/report.

Per the docx's documented tree, when a study_id is available everything nests under a
study-{study_id}/ wrapper directory (dataset_description.json, participants.tsv,
task-*_events.json, and the sub-*/ tree all live inside it). When no study_id is
resolved for a run, there's nothing sensible to name that wrapper, so output stays flat
directly under output_dir, as it always has.
"""

from __future__ import annotations

import re
from pathlib import Path

_FILENAME_RE = re.compile(
    r"^(?P<subject>sub-[^_]+)_(?P<session>ses-[^_]+)_task-(?P<task>.+)_(?:beh|qc)$"
)


def normalize_id(value: str, prefix: str) -> str:
    """Ensure an id has its BIDS prefix, e.g. normalize_id('001', 'sub') -> 'sub-001'."""
    return value if value.startswith(f"{prefix}-") else f"{prefix}-{value}"


def study_dir(output_dir: Path | str, study_id: str | None) -> Path:
    output_dir = Path(output_dir)
    if study_id is None:
        return output_dir
    return output_dir / normalize_id(study_id, "study")


def beh_dir(
    output_dir: Path | str, subject_id: str, session_id: str, study_id: str | None = None
) -> Path:
    subject_id = normalize_id(subject_id, "sub")
    session_id = normalize_id(session_id, "ses")
    return study_dir(output_dir, study_id) / subject_id / session_id / "beh"


def beh_output_path(
    output_dir: Path | str,
    subject_id: str,
    session_id: str,
    task_name: str,
    study_id: str | None = None,
) -> Path:
    subject_id = normalize_id(subject_id, "sub")
    session_id = normalize_id(session_id, "ses")
    filename = f"{subject_id}_{session_id}_task-{task_name}_beh.tsv"
    return beh_dir(output_dir, subject_id, session_id, study_id) / filename


def qc_output_path(beh_path: Path | str) -> Path:
    beh_path = Path(beh_path)
    qc_filename = beh_path.stem.replace("_beh", "_qc") + ".tsv"
    return beh_path.parent / qc_filename


def events_output_path(
    output_dir: Path | str, task_name: str, study_id: str | None = None
) -> Path:
    return study_dir(output_dir, study_id) / f"task-{task_name}_events.json"


def dataset_description_path(output_dir: Path | str, study_id: str | None = None) -> Path:
    return study_dir(output_dir, study_id) / "dataset_description.json"


def participants_tsv_path(output_dir: Path | str, study_id: str | None = None) -> Path:
    return study_dir(output_dir, study_id) / "participants.tsv"


class FilenameParseError(ValueError):
    pass


def parse_ids_from_filename(path: Path | str) -> dict[str, str]:
    """Recover subject_id/session_id/task_name from a sub-*_ses-*_task-*_beh|qc.tsv filename.

    Used as a cross-check against the values stored inside the file itself, and as the
    only source of task_name (which isn't one of the frozen output columns).
    """
    stem = Path(path).stem
    match = _FILENAME_RE.match(stem)
    if not match:
        raise FilenameParseError(
            f"Filename {stem!r} doesn't match the expected "
            "sub-{{id}}_ses-{{id}}_task-{{name}}_beh|qc.tsv convention."
        )
    return {
        "subject_id": match.group("subject"),
        "session_id": match.group("session"),
        "task_name": match.group("task"),
    }
