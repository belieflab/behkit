"""Tests for auto-detecting ingestion: junk filtering (discovery.py) and structural
fingerprint matching against mapping configs (detect.py)."""

from impact_pipeline.ingest.detect import (
    guess_source_tool,
    match_configs,
    read_header_columns,
    required_columns,
)
from impact_pipeline.ingest.discovery import discover_candidates, is_junk


def test_discover_finds_real_files_and_skips_junk(tmp_path, ug_raw_file, prl_raw_file):
    (tmp_path / "sub-dump").mkdir()
    real_ug = tmp_path / "sub-dump" / "1622_ug.csv"
    real_ug.write_bytes(ug_raw_file.read_bytes())
    real_prl = tmp_path / "sub-dump" / "prl.csv"
    real_prl.write_bytes(prl_raw_file.read_bytes())

    (tmp_path / "sub-dump" / ".DS_Store").write_text("junk")
    (tmp_path / "sub-dump" / "empty.csv").write_text("")
    (tmp_path / "sub-dump" / "notes.txt").write_text("not csv")
    (tmp_path / "sub-dump" / "sub-001_ses-01_task-ug_beh.tsv").write_text("subject_id\tsub-001\n")

    # Our own output tree should be excluded entirely, even though it contains .tsv files.
    output_dir = tmp_path / "sub-dump" / "sub-999" / "ses-01" / "beh"
    output_dir.mkdir(parents=True)
    (output_dir / "sub-999_ses-01_task-ug_beh.tsv").write_text("subject_id\tsub-999\n")

    (tmp_path / "sub-dump" / "qc_reports").mkdir()
    (tmp_path / "sub-dump" / "qc_reports" / "all_subjects_qc.tsv").write_text("x\n")

    candidates = discover_candidates(tmp_path)
    names = {p.name for p in candidates}

    assert names == {"1622_ug.csv", "prl.csv"}


def test_is_junk_rejects_non_data_extensions(tmp_path):
    f = tmp_path / "notes.txt"
    f.write_text("hello")
    assert is_junk(f)


def test_single_file_path_returns_itself_if_not_junk(ug_raw_file):
    assert discover_candidates(ug_raw_file) == [ug_raw_file]


def test_single_junk_file_path_returns_empty(tmp_path):
    f = tmp_path / "empty.csv"
    f.write_text("")
    assert discover_candidates(f) == []


def test_read_header_columns_on_real_files(ug_raw_file, prl_raw_file):
    ug_cols = read_header_columns(ug_raw_file)
    assert "choice_key.keys" in ug_cols

    prl_cols = read_header_columns(prl_raw_file)
    assert "response_position" in prl_cols


def test_read_header_columns_returns_none_for_unparseable(tmp_path):
    f = tmp_path / "empty.csv"
    f.write_text("")
    assert read_header_columns(f) is None


def test_match_configs_identifies_ug_and_prl_distinctly(ug_raw_file, prl_raw_file, mappings_dir):
    ug_matches = match_configs(set(read_header_columns(ug_raw_file)), mappings_dir)
    assert ug_matches == ["ug"]

    prl_matches = match_configs(set(read_header_columns(prl_raw_file)), mappings_dir)
    assert prl_matches == ["prl"]


def test_match_configs_returns_empty_for_unrelated_columns(mappings_dir):
    matches = match_configs({"totally", "unrelated", "columns"}, mappings_dir)
    assert matches == []


def test_required_columns_excludes_extra_columns_passthrough():
    # Built directly rather than loaded from mappings/task-prl.json -- that file is
    # hand-edited by RAs via the wizard and its extra_columns can be empty at any
    # given time, so this test shouldn't depend on its current contents.
    from impact_pipeline.config.schema import (
        ExtraColumnsConfig,
        IdentitySource,
        MappingConfig,
        RowFilterConfig,
        TrialTypeConfig,
    )

    config = MappingConfig(
        task_name="synthetic",
        identity={
            "subject_id": IdentitySource(source="cli"),
            "session_id": IdentitySource(source="cli"),
        },
        row_filter=RowFilterConfig(mode="dense"),
        trial_types=[
            TrialTypeConfig(name="trial", response_time_column="rt", choice_column="choice")
        ],
        extra_columns=ExtraColumnsConfig(mode="list", columns=["reward_tally", "deck_color"]),
    )

    reqs = required_columns(config)
    assert not reqs & set(config.extra_columns.columns)


def test_guess_source_tool_psychopy(ug_raw_file):
    columns = set(read_header_columns(ug_raw_file))
    assert guess_source_tool(columns) == "psychopy"


def test_guess_source_tool_unknown_for_unrelated_columns():
    assert guess_source_tool({"foo", "bar", "baz"}) == "unknown"
