"""Find candidate raw data files in a single path (file or directory), filtering out
everything that obviously isn't raw input: hidden/system files, the pipeline's own
output files and directories, and empty files.

This is deliberately conservative -- it only excludes things we're highly confident
aren't raw data. Anything that survives this filter still has to structurally match a
known mapping config (see detect.py) before it's actually processed.
"""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

DATA_EXTENSIONS = {".csv", ".tsv"}

_SUB_DIR_RE = re.compile(r"^sub-[A-Za-z0-9]+$")
_SES_DIR_RE = re.compile(r"^ses-[A-Za-z0-9]+$")
_STUDY_DIR_RE = re.compile(r"^study-[A-Za-z0-9]+$")

# Filenames matching these patterns are pipeline OUTPUT, not raw input, even though
# some of them (*_beh.tsv, *_qc.tsv, participants.tsv) share our data extensions.
OUTPUT_FILENAME_PATTERNS = (
    "*_beh.tsv",
    "*_qc.tsv",
    "all_subjects_qc.tsv",
    "task-*_events.json",
    "thresholds_used.json",
    "participants.tsv",
    "dataset_description.json",
)

# Directory names whose entire contents are pipeline output/config, never raw input.
OUTPUT_DIRNAMES = {"qc_reports", "mappings"}


def _is_hidden(path: Path) -> bool:
    # Covers dotfiles, .DS_Store, and macOS AppleDouble sidecar files (._foo.csv).
    return path.name.startswith(".")


def _is_inside_output_tree(path: Path) -> bool:
    parts = path.parts
    if any(part in OUTPUT_DIRNAMES for part in parts):
        return True
    # A study-{id}/ directory is always pipeline-generated (see util.paths.study_dir) --
    # never something raw data would be dropped into -- so anything inside one is
    # excluded wholesale, not just its sub-*/ses-*/beh/ tree.
    if any(_STUDY_DIR_RE.match(part) for part in parts):
        return True
    # Match the literal sub-{id}/ses-{id}/beh/ triplet our own pipeline creates -- not
    # just any path component that happens to start with "sub-" (e.g. a raw dump
    # directory someone named "sub-dump" or "submissions" is not our output tree).
    # Still needed for the no-study_id flat layout, where there's no study-{id}/ prefix.
    for i in range(len(parts) - 2):
        if _SUB_DIR_RE.match(parts[i]) and _SES_DIR_RE.match(parts[i + 1]) and parts[i + 2] == "beh":
            return True
    return False


def is_junk(path: Path) -> bool:
    """True if `path` should never be treated as a raw data candidate."""
    if _is_hidden(path):
        return True
    if path.suffix.lower() not in DATA_EXTENSIONS:
        return True
    if any(fnmatch.fnmatch(path.name, pat) for pat in OUTPUT_FILENAME_PATTERNS):
        return True
    if _is_inside_output_tree(path):
        return True
    try:
        if path.stat().st_size == 0:
            return True
    except OSError:
        return True
    return False


def discover_candidates(path: Path | str, pattern: str | None = None) -> list[Path]:
    """Return raw-data candidate files under `path`. If `path` is a file, returns it
    (wrapped in a list) unless it's junk. If `path` is a directory, recursively walks
    it, applying the same junk filter to every file found. `pattern`, if given, further
    restricts matches by filename glob (e.g. "*.csv") -- the junk filter always applies
    regardless, so a pattern can't be used to accidentally re-admit our own output."""
    path = Path(path)

    def matches_pattern(p: Path) -> bool:
        return pattern is None or fnmatch.fnmatch(p.name, pattern)

    if path.is_file():
        return [] if is_junk(path) or not matches_pattern(path) else [path]

    if not path.is_dir():
        raise FileNotFoundError(f"{path} is not a file or directory")

    return sorted(p for p in path.rglob("*") if p.is_file() and not is_junk(p) and matches_pattern(p))
