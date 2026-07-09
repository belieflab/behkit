"""Single CLI coalescing the three original scripts into one tool with subcommands:
map, preprocess, qc, report, run, ingest.
"""

from __future__ import annotations

import argparse
import dataclasses
import re
import sys
from pathlib import Path

from .config.io import DEFAULT_MAPPINGS_DIR, load_mapping_config, mapping_exists
from .config.schema import QCThresholds
from .ingest.detect import config_matches_columns, guess_source_tool, match_configs, read_header_columns
from .ingest.discovery import discover_candidates
from .mapping.wizard import map_task
from .preprocess.engine import preprocess
from .qc.io import print_qc_summary, save_qc_file
from .qc.metrics import compute_qc_metrics
from .report.aggregate import aggregate_qc_metrics, collect_qc_files
from .report.plots import collect_thresholds_by_task, generate_qc_plots, write_thresholds_sidecar
from .report.summary import generate_summary_report
from .util.paths import parse_ids_from_filename

DEFAULT_INGEST_ID_REGEX = r"^(\d+)"

QC_THRESHOLD_FIELDS = (
    "min_rt",
    "max_rt",
    "fast_rt_threshold",
    "missing_threshold",
    "fast_response_threshold",
    "rt_sd_min",
    "accuracy_chance",
)


def _add_mappings_dir_arg(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--mappings-dir", default=str(DEFAULT_MAPPINGS_DIR))


def _add_qc_threshold_override_args(parser: argparse.ArgumentParser) -> None:
    for field in QC_THRESHOLD_FIELDS:
        parser.add_argument(f"--{field.replace('_', '-')}", type=float, default=None, dest=field)


def _apply_threshold_overrides(base: QCThresholds, args: argparse.Namespace) -> QCThresholds:
    overrides = {f: getattr(args, f) for f in QC_THRESHOLD_FIELDS if getattr(args, f) is not None}
    return dataclasses.replace(base, **overrides) if overrides else base


def _ensure_mapping_exists(
    task_name: str, mappings_dir: str, input_file: str, interactive: bool | None
) -> bool:
    """Returns True if a mapping now exists (possibly just created), False if the
    caller should abort."""
    if mapping_exists(task_name, mappings_dir):
        return True

    should_launch_wizard = interactive if interactive is not None else sys.stdin.isatty()
    if not should_launch_wizard:
        print(
            f"ERROR: no mapping config for task '{task_name}'. Run:\n"
            f"  behkit map {input_file} --task {task_name}\n"
            "first (or run this command from an interactive terminal without --no-interactive)."
        )
        return False

    print(f"No mapping config found for task '{task_name}' -- launching the mapping wizard.\n")
    config = map_task(input_file, task_name, mappings_dir)
    return config is not None


def cmd_map(args: argparse.Namespace) -> int:
    config = map_task(
        args.input_file, args.task, args.mappings_dir, edit=args.edit, force=args.force
    )
    return 0 if config is not None else 1


def cmd_preprocess(args: argparse.Namespace) -> int:
    if not _ensure_mapping_exists(args.task, args.mappings_dir, args.input_file, args.interactive):
        return 1
    config = load_mapping_config(args.task, args.mappings_dir)
    output_path, _ = preprocess(
        args.input_file,
        config,
        subject_id=args.subject,
        session_id=args.session,
        study_id=args.study_id,
        output_dir=args.output_dir,
    )
    print(f"Saved: {output_path}")
    return 0


def cmd_qc(args: argparse.Namespace) -> int:
    filename_ids = parse_ids_from_filename(args.beh_tsv_file)
    task_name = args.task or filename_ids["task_name"]

    try:
        config = load_mapping_config(task_name, args.mappings_dir)
        thresholds = config.qc_thresholds
    except FileNotFoundError:
        print(f"WARNING: no mapping config for task '{task_name}'; using default QC thresholds.")
        thresholds = QCThresholds()

    thresholds = _apply_threshold_overrides(thresholds, args)

    qc_metrics = compute_qc_metrics(args.beh_tsv_file, thresholds, task_name=task_name)
    print_qc_summary(qc_metrics)
    save_qc_file(qc_metrics, args.beh_tsv_file)
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    project_dir = Path(args.project_dir)
    qc_files = collect_qc_files(project_dir)
    if not qc_files:
        print("No QC files found. Run `behkit qc` first.")
        return 1

    qc_df = aggregate_qc_metrics(qc_files)
    if qc_df is None:
        return 1

    output_dir = Path(args.output_dir) if args.output_dir else project_dir / "qc_reports"
    output_dir.mkdir(parents=True, exist_ok=True)

    qc_summary_file = output_dir / "all_subjects_qc.tsv"
    qc_df.to_csv(qc_summary_file, sep="\t", index=False)
    print(f"Saved: {qc_summary_file}")

    task_names = sorted(qc_df["task_name"].dropna().unique().tolist()) if "task_name" in qc_df else []
    thresholds_by_task = collect_thresholds_by_task(task_names, args.mappings_dir)
    generate_qc_plots(qc_df, output_dir, thresholds_by_task)
    try:
        write_thresholds_sidecar(thresholds_by_task, output_dir)
    except OSError as e:
        # thresholds_used.json is informational only, not one of the frozen report
        # outputs -- if the output dir can't accept a new file (e.g. it's read-only
        # for anything not already present), skip it rather than losing the rest of
        # the report, which matters more.
        print(f"WARNING: could not write thresholds_used.json ({e}); continuing.")
    generate_summary_report(qc_df, output_dir)

    print(f"\nQC report complete. Files saved to: {output_dir}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    if not _ensure_mapping_exists(args.task, args.mappings_dir, args.input_file, args.interactive):
        return 1
    config = load_mapping_config(args.task, args.mappings_dir)
    beh_path, _ = preprocess(
        args.input_file,
        config,
        subject_id=args.subject,
        session_id=args.session,
        study_id=args.study_id,
        output_dir=args.output_dir,
    )
    print(f"Saved: {beh_path}")

    qc_metrics = compute_qc_metrics(beh_path, config.qc_thresholds, task_name=args.task)
    print_qc_summary(qc_metrics)
    save_qc_file(qc_metrics, beh_path)
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    """Point this at a single raw file or a directory (which may contain a mix of
    tasks, already-processed output, and unrelated files). Junk is always filtered out
    first (discover_candidates). Then, per remaining file:

    - With --task: skip auto-detection entirely and force that task's mapping --
      use this when you already know what's in the directory and don't want the
      fingerprint-matching overhead or its ambiguity checks second-guessing you.
    - Without --task: match each file's columns against every mapping config's
      structural fingerprint and process it under whichever task matches, cleanly
      skipping (not guessing) anything that matches zero or more than one.
    """
    candidates = discover_candidates(args.path, pattern=args.pattern)
    if not candidates:
        print(f"No candidate raw data files found under {args.path}")
        return 1

    print(f"Found {len(candidates)} candidate file(s) under {args.path}\n")

    forced_task = args.task
    if forced_task:
        if not mapping_exists(forced_task, args.mappings_dir):
            if args.map_first:
                config = map_task(candidates[0], forced_task, args.mappings_dir)
                if config is None:
                    print("Mapping cancelled; aborting.")
                    return 1
            else:
                print(
                    f"No mapping config for task '{forced_task}'. Run "
                    f"`behkit map {candidates[0]} --task {forced_task}` first, "
                    "or pass --map-first."
                )
                return 1

        forced_config = load_mapping_config(forced_task, args.mappings_dir)
        if forced_config.identity["subject_id"].source == "cli" and not args.id_regex:
            print(
                f"ERROR: task '{forced_task}' derives subject_id from a CLI argument, "
                "so --id-regex (with a capture group) is required to pull it from each "
                "filename."
            )
            return 1

    results: list[tuple[Path, str, str]] = []  # (path, bucket, detail)
    for f in candidates:
        columns = read_header_columns(f)
        if columns is None:
            results.append((f, "unreadable", "could not parse as CSV/TSV"))
            continue

        if forced_task:
            # --task skips choosing AMONG configs, not structural validation against
            # the one config we were given -- otherwise a junk file that merely has a
            # .csv extension (e.g. a placeholder stub with no real columns at all)
            # would sail through and crash preprocessing instead of being skipped here.
            if not config_matches_columns(forced_config, set(columns)):
                results.append(
                    (f, "unrecognized", f"doesn't have the required columns for task '{forced_task}'")
                )
                continue
            task_name = forced_task
        else:
            matches = match_configs(set(columns), args.mappings_dir)
            source_guess = guess_source_tool(set(columns))

            if len(matches) == 0:
                results.append(
                    (f, "unrecognized", f"no mapping config matches (looks like: {source_guess})")
                )
                continue
            if len(matches) > 1:
                results.append((f, "ambiguous", f"matches multiple task configs: {matches}"))
                continue
            task_name = matches[0]

        if args.dry_run:
            results.append((f, "would-process", f"task={task_name}"))
            continue

        try:
            config = load_mapping_config(task_name, args.mappings_dir)
            subject_id = None
            if config.identity["subject_id"].source == "cli":
                regex = args.id_regex or DEFAULT_INGEST_ID_REGEX
                match = re.search(regex, f.name)
                if not match:
                    raise ValueError(f"could not extract subject_id from filename using {regex!r}")
                subject_id = match.group(1)

            beh_path, _ = preprocess(
                f,
                config,
                subject_id=subject_id,
                session_id=args.session,
                study_id=args.study_id,
                output_dir=args.output_dir,
            )
            qc_metrics = compute_qc_metrics(beh_path, config.qc_thresholds, task_name=task_name)
            save_qc_file(qc_metrics, beh_path)
            results.append(
                (f, "processed", f"task={task_name}, exclude_flag={qc_metrics['exclude_flag']}")
            )
        except Exception as e:
            results.append((f, "error", str(e)))
            if not args.continue_on_error:
                _print_ingest_summary(results)
                return 1

    _print_ingest_summary(results)

    if args.report and not args.dry_run:
        report_args = argparse.Namespace(
            project_dir=args.output_dir or ".",
            output_dir=None,
            mappings_dir=args.mappings_dir,
        )
        return cmd_report(report_args)
    return 0


def _print_ingest_summary(results: list[tuple[Path, str, str]]) -> None:
    order = ["processed", "would-process", "ambiguous", "unrecognized", "unreadable", "error"]
    by_bucket: dict[str, list[tuple[Path, str]]] = {b: [] for b in order}
    for path, bucket, detail in results:
        by_bucket.setdefault(bucket, []).append((path, detail))

    print("\nIngest summary:")
    for bucket in order:
        items = by_bucket.get(bucket, [])
        if not items:
            continue
        print(f"\n  {bucket} ({len(items)}):")
        for path, detail in items:
            print(f"    {path}: {detail}")

    counts = ", ".join(f"{len(by_bucket.get(b, []))} {b}" for b in order if by_bucket.get(b))
    print(f"\n  Total: {len(results)} file(s) -- {counts}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="behkit", description="Yale IMPACT behavioral data pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_map = subparsers.add_parser("map", help="Interactively define/edit a task's mapping config")
    p_map.add_argument("input_file")
    p_map.add_argument("--task", required=True)
    _add_mappings_dir_arg(p_map)
    p_map.add_argument("--edit", action="store_true")
    p_map.add_argument("--force", action="store_true")
    p_map.set_defaults(func=cmd_map)

    p_pre = subparsers.add_parser("preprocess", help="Convert one raw file to BIDS beh.tsv")
    p_pre.add_argument("input_file")
    p_pre.add_argument("--task", required=True)
    p_pre.add_argument("--subject", "--subject-id", dest="subject")
    p_pre.add_argument("--session", "--session-id", dest="session")
    p_pre.add_argument("--study-id")
    p_pre.add_argument("--output-dir")
    _add_mappings_dir_arg(p_pre)
    interactive_group = p_pre.add_mutually_exclusive_group()
    interactive_group.add_argument("--interactive", dest="interactive", action="store_true", default=None)
    interactive_group.add_argument("--no-interactive", dest="interactive", action="store_false")
    p_pre.set_defaults(func=cmd_preprocess)

    p_qc = subparsers.add_parser("qc", help="Compute QC metrics for one beh.tsv")
    p_qc.add_argument("beh_tsv_file")
    p_qc.add_argument("--task")
    _add_mappings_dir_arg(p_qc)
    _add_qc_threshold_override_args(p_qc)
    p_qc.set_defaults(func=cmd_qc)

    p_report = subparsers.add_parser("report", help="Aggregate QC across a project directory")
    p_report.add_argument("project_dir")
    p_report.add_argument("--output-dir")
    _add_mappings_dir_arg(p_report)
    p_report.set_defaults(func=cmd_report)

    p_run = subparsers.add_parser("run", help="preprocess + qc for one file")
    p_run.add_argument("input_file")
    p_run.add_argument("--task", required=True)
    p_run.add_argument("--subject", "--subject-id", dest="subject")
    p_run.add_argument("--session", "--session-id", dest="session")
    p_run.add_argument("--study-id")
    p_run.add_argument("--output-dir")
    _add_mappings_dir_arg(p_run)
    interactive_group = p_run.add_mutually_exclusive_group()
    interactive_group.add_argument("--interactive", dest="interactive", action="store_true", default=None)
    interactive_group.add_argument("--no-interactive", dest="interactive", action="store_false")
    p_run.set_defaults(func=cmd_run)

    p_ingest = subparsers.add_parser(
        "ingest",
        help="Process a single file or a directory, auto-detecting the task per file "
        "unless --task is given",
    )
    p_ingest.add_argument("path", help="A raw data file, or a directory to search recursively")
    p_ingest.add_argument(
        "--task",
        help="Force every discovered file under this task's mapping, skipping "
        "per-file auto-detection -- use when you already know what's in the directory.",
    )
    p_ingest.add_argument(
        "--pattern",
        help="Restrict to filenames matching this glob (e.g. '*.csv'), on top of the "
        "usual junk filtering (default: no extra restriction beyond .csv/.tsv)",
    )
    p_ingest.add_argument(
        "--id-regex",
        help=f"Regex with a capture group for subject_id from filename "
        f"(default: {DEFAULT_INGEST_ID_REGEX!r}; only used for tasks with CLI-sourced identity)",
    )
    p_ingest.add_argument("--session", "--session-id", dest="session")
    p_ingest.add_argument("--study-id")
    p_ingest.add_argument(
        "--output-dir",
        help="Project root to write BIDS output under (default: current directory). "
        "When a study_id is resolved, output nests under study-{id}/ within this root.",
    )
    _add_mappings_dir_arg(p_ingest)
    p_ingest.add_argument("--report", action="store_true")
    p_ingest.add_argument("--continue-on-error", action="store_true")
    p_ingest.add_argument(
        "--map-first",
        action="store_true",
        help="With --task: if no mapping exists yet, build one from the first "
        "discovered file before processing the rest",
    )
    p_ingest.add_argument(
        "--dry-run", action="store_true", help="Classify files without processing them"
    )
    p_ingest.set_defaults(func=cmd_ingest)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
