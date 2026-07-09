"""CLI-level tests for `behkit ingest`, covering the batch->ingest consolidation:
--task mode must still reject files that don't structurally match, not just skip the
ambiguity check -- this regresses the exact bug hit when --task blindly forced
placeholder/junk files (right extension, wrong/no real columns) through preprocessing.
"""

from impact_pipeline.cli import main


def _write_junk_stub(path):
    # Mirrors the real-world case that caused this: a .csv file that passes every
    # "is this obviously junk" check (right extension, non-empty, not our own output)
    # but has none of the columns any real task mapping needs.
    path.write_text("This is a test save")


def test_ingest_task_mode_skips_structurally_invalid_files(tmp_path, ug_raw_file, mappings_dir, capsys):
    real = tmp_path / "1622_ug.csv"
    real.write_bytes(ug_raw_file.read_bytes())
    _write_junk_stub(tmp_path / "junk_001.csv")

    exit_code = main(
        [
            "ingest",
            str(tmp_path),
            "--task",
            "ug",
            "--id-regex",
            r"^(\d+)_",
            "--session",
            "01",
            "--mappings-dir",
            str(mappings_dir),
            "--output-dir",
            str(tmp_path / "out"),
        ]
    )

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "processed (1)" in out
    assert "unrecognized (1)" in out
    beh_path = tmp_path / "out" / "sub-1622" / "ses-01" / "beh" / "sub-1622_ses-01_task-ug_beh.tsv"
    assert beh_path.exists()


def test_ingest_task_mode_dry_run_does_not_write_anything(tmp_path, ug_raw_file, mappings_dir, capsys):
    real = tmp_path / "1622_ug.csv"
    real.write_bytes(ug_raw_file.read_bytes())
    _write_junk_stub(tmp_path / "junk_001.csv")

    exit_code = main(
        [
            "ingest",
            str(tmp_path),
            "--task",
            "ug",
            "--id-regex",
            r"^(\d+)_",
            "--mappings-dir",
            str(mappings_dir),
            "--output-dir",
            str(tmp_path / "out"),
            "--dry-run",
        ]
    )

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "would-process (1)" in out
    assert "unrecognized (1)" in out
    assert not (tmp_path / "out").exists()


def test_ingest_auto_detect_mode_distinguishes_tasks_without_task_flag(
    tmp_path, ug_raw_file, prl_raw_file, mappings_dir, capsys
):
    (tmp_path / "1622_ug.csv").write_bytes(ug_raw_file.read_bytes())
    (tmp_path / "prl.csv").write_bytes(prl_raw_file.read_bytes())
    _write_junk_stub(tmp_path / "junk_001.csv")

    exit_code = main(
        [
            "ingest",
            str(tmp_path),
            "--mappings-dir",
            str(mappings_dir),
            "--output-dir",
            str(tmp_path / "out"),
            "--dry-run",
        ]
    )

    assert exit_code == 0
    out = capsys.readouterr().out
    assert "task=ug" in out
    assert "task=prl" in out
    assert "unrecognized (1)" in out
