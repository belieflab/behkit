# Yale IMPACT Behavioral Data Pipeline

Turns raw behavioral task output (PsychoPy, jsPsych, or anything else you can export to
CSV/TSV) into a standardized, BIDS-style dataset with automated quality control — via a
single `behkit` command-line tool with an interactive mapping wizard, instead of hand
column-matching or per-task scripts.

Based on the Yale IMPACT lab's BIDS-based data format standard (`guide-v0.1.2.docx`,
Blair R. K. Shevlin & Xiaosi Gu). This README summarizes that standard and documents
the tool that implements it; consult the original doc for the fully detailed spec.

## Why

Standardizing behavioral data collection and processing ensures:
- Consistency across different research teams and tasks
- Reproducibility and data-sharing capability
- Automated quality control and validation
- Simplified downstream analysis and cross-study integration

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

This installs `pandas`, `numpy`, `matplotlib`, `seaborn` (runtime) and `pytest` (dev),
and puts the `behkit` command on your `PATH` for as long as the venv stays activated
(`source .venv/bin/activate` again in any new terminal session). Every command below
assumes the venv is active.

## Quick start

```bash
# 1. First time seeing this task's raw format? Define the mapping interactively.
#    (Answers your RA gives here are saved to mappings/task-<name>.json and reused
#    automatically on every future run of this task -- no re-asking.)
behkit map raw_data.csv --task ug

# 2. Convert + QC one file
behkit run raw_data.csv --task ug --subject 001 --session 01 --study-id IRB2026-01234

# 3. Or point it at a whole folder of raw files -- and let it figure out per file
#    which task each one is, skipping anything that isn't recognizable raw data
behkit ingest raw_data_dump/ --session 01 --study-id IRB2026-01234 --report
```

## The `behkit` CLI

| Command | What it does |
|---|---|
| `behkit map <file> --task NAME` | Interactively define (or edit) a task's raw-column → BIDS-column mapping. Run once per task; saved to `mappings/task-{name}.json`. |
| `behkit preprocess <file> --task NAME --subject ID --session ID` | Convert one raw file to a BIDS `beh.tsv`. Auto-launches the wizard if the task has no mapping yet and you're at a terminal. |
| `behkit qc <beh.tsv>` | Compute QC metrics + exclusion flag for one subject, using that task's configured thresholds. |
| `behkit run <file> --task NAME ...` | `preprocess` + `qc` together for one file. |
| `behkit ingest <path> [--task NAME]` | `preprocess` + `qc` for a single file *or* every raw file in a directory — see below. |
| `behkit report <project_dir>` | Aggregate every `*_qc.tsv` under a directory into `qc_reports/` (summary table, distribution plots, exclusion list). |

Run `behkit <command> --help` for full flags.

### `behkit ingest`: auto-detect or force a task

Junk — hidden files, empty files, and the pipeline's own output — is always filtered
out first, regardless of mode.

- **No `--task`**: matches each remaining file's columns against every mapping
  config's fingerprint and processes it under whichever task matches. A file matching
  zero configs is `unrecognized`; matching more than one is `ambiguous`. Both are
  reported and skipped — never guessed. Use this on a directory that might mix
  multiple tasks, or when you're not sure what's actually in there.
- **`--task NAME`**: skips that per-file matching and forces everything under the
  given task instead — faster, and the right choice once you already know what's in
  the directory. It still checks each file has that task's required columns first, so
  a same-extension junk file (e.g. an empty placeholder export) gets skipped as
  `unrecognized` rather than blindly forced through and crashing.

Add `--dry-run` to either mode to preview the classification without writing anything.

## Data format

### Directory layout

```
project_root/                              (wherever you run `behkit` from, or --output-dir)
├── mappings/
│   └── task-{taskname}.json
└── study-{study_id}/                       (only when a study_id is resolved)
    ├── dataset_description.json
    ├── participants.tsv
    ├── task-{taskname}_events.json
    └── sub-{subject_id}/
        └── ses-{session_id}/
            └── beh/
                ├── sub-{subject_id}_ses-{session_id}_task-{taskname}_beh.tsv
                └── sub-{subject_id}_ses-{session_id}_task-{taskname}_qc.tsv
```

Matches the guide's documented BIDS tree exactly, including `dataset_description.json`
(written once, like `task-*_events.json` — hand-edits survive future runs) and
`participants.tsv` (accumulates one row per subject as files get processed, no
duplicates). If no `study_id` is available for a given run — it's `Recommended`, not
required — output falls back to flat `sub-*/ses-*/beh/` directly under `project_root/`
with no `dataset_description.json`/`participants.tsv`, since there's no id to name the
wrapper after. This applies to every command that writes output
(`preprocess`/`run`/`ingest`); pass `--study-id` (or use a mapping config with a
column-sourced `study_id`) to get the fully-compliant tree.

`behkit report`'s aggregate output (`qc_reports/`) is deliberately **not** nested under
`study-{id}/` — it's cross-subject derived output, not part of the guide's documented
raw-data tree, so it stays at `project_root/` alongside `study-{id}/`.

### File format

- Tab-separated values (`.tsv`), UTF-8, tab (`\t`) delimiter
- First row: column headers
- Missing values: literal string `NaN`
- Column names: `snake_case`, descriptive, no special characters except underscore, no
  leading digits — enforced automatically for `extra_columns` passthrough (a raw column
  like `"Q1 (revised)"` becomes `q1_revised`; one starting with a digit gets a leading
  underscore)

### Required variables (every trial, every task)

| Variable | Type | Description | Example |
|---|---|---|---|
| `subject_id` | string | Unique participant identifier | `sub-001` |
| `session_id` | string | Session identifier | `ses-01` |
| `trial_type` | string | Experimental-condition category for the trial | `choice`, `rating` |
| `trial_number` | integer | Sequential trial number | `1, 2, 3...` |
| `response_time` | float | Time from stimulus to response, **seconds** | `0.523` |
| `choice_numeric` | numeric | Raw code for the choice made | `1, 2, 3...` |
| `choice_label` | string | Human-readable label | `left`, `accept` |
| `accuracy` | integer | `1`=correct, `0`=incorrect, `-1`=no correct answer defined | `1` |

### Recommended

| Variable | Type | Description | Example |
|---|---|---|---|
| `study_id` | string | Study/IRB identifier, used for cross-study merging and the `study-{id}/` directory wrapper | `IRB2026-01234` |

### Task-specific variables

Beyond the core set, carry through whatever's relevant to a given task — stimulus
characteristics (`reward_magnitude`, `probability`), trial conditions
(`condition`, `block_number`), timing (`stimulus_onset`, `fixation_duration`), outcomes
(`reward_received`, `feedback_shown`). Declare these as `extra_columns` in the task's
mapping config (`behkit map` asks for this — none / all / a specific list).

### Coding choice labels

Rather than a hardcoded per-task function, label mapping is a lookup table in the
task's mapping config, authored via the wizard:

```json
"choice_label_map": { "3": "accept", "2": "reject" }
```

## QC

### Required metrics (per subject)

| Metric | Description |
|---|---|
| `total_trials` | Total number of trials completed |
| `missing_responses` | Number of trials with no response |
| `mean_rt` | Mean response time (seconds) |
| `rt_sd` | Standard deviation of RT |
| `fast_responses` | Responses faster than the fast-RT threshold (default 200ms) |
| `accuracy_mean` | Proportion correct, if applicable |
| `exclude_flag` | `1` = exclude, `0` = include |

Exclusion thresholds (`min_rt`, `max_rt`, `fast_rt_threshold`, `missing_threshold`,
`fast_response_threshold`, `rt_sd_min`, `accuracy_chance`) are part of each task's
mapping config — set during `behkit map`, overridable per one-off `behkit qc` run via
flags, never hidden inside code.

### `behkit report` output (`qc_reports/`)

- `all_subjects_qc.tsv` — every subject's QC row, concatenated
- `qc_distributions.png` — RT / RT-SD / missing-rate / fast-response histograms with threshold lines
- `qc_accuracy.png` — accuracy distribution (only if accuracy data exists)
- `qc_exclusions.png` — included vs. excluded bar chart
- `qc_summary_report.txt` — text summary, exclusion reasons, excluded-subject list
- `thresholds_used.json` — which thresholds were actually applied per task (reference only)

## Mapping configs

A `mappings/task-{name}.json` file is the explicit, human-authored declaration of how
one task's raw export maps to the format above — which columns mark a valid trial,
how each trial type's response/choice/accuracy columns map, unit conversions (e.g.
jsPsych's millisecond RTs → seconds), and that task's QC thresholds. Created and edited
via `behkit map`, never hand-guessed by the tool. `behkit ingest` (without `--task`)
uses each config's required columns as a structural fingerprint to figure out which
task a raw file belongs to. See `mappings/task-ug.json` (PsychoPy) and
`mappings/task-prl.json` (jsPsych) for real examples.

## Testing

```bash
pytest tests/ -v
```

Includes a byte-for-byte regression test against the golden output in
`tests/data/golden/` and structural tests against a real jsPsych sample.

## Project layout

The pipeline is `src/impact_pipeline/`. Sample raw data and golden reference output
live under `tests/data/` (`psychopy/`, `jspsych/`, `golden/`) — that's the canonical
location. `qc_reports/` at repo root is the dump for `behkit report` output.

## Resources

- BIDS Specification: https://bids-specification.readthedocs.io/
- BIDS Validator: https://github.com/bids-standard/bids-validator
- Original format guide: `guide-v0.1.2.docx`
