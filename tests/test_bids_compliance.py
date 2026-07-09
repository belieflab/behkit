"""Tests for the docx-documented BIDS tree elements added for full compliance:
study-{id}/ wrapper, dataset_description.json, participants.tsv, and tightened
extra-column name cleaning."""

import json

from impact_pipeline.config import load_mapping_config
from impact_pipeline.preprocess.engine import _clean_column_name, preprocess


def test_study_wrapper_nests_full_tree_when_study_id_given(tmp_path, ug_raw_file, mappings_dir):
    config = load_mapping_config("ug", mappings_dir)
    out_path, _ = preprocess(
        ug_raw_file,
        config,
        subject_id="001",
        session_id="01",
        study_id="IRB2026-01234",
        output_dir=tmp_path,
    )

    study_root = tmp_path / "study-IRB2026-01234"
    assert out_path == study_root / "sub-001" / "ses-01" / "beh" / "sub-001_ses-01_task-ug_beh.tsv"
    assert (study_root / "dataset_description.json").exists()
    assert (study_root / "participants.tsv").exists()
    assert (study_root / "task-ug_events.json").exists()


def test_no_study_id_stays_flat(tmp_path, ug_raw_file, mappings_dir):
    config = load_mapping_config("ug", mappings_dir)
    out_path, _ = preprocess(
        ug_raw_file, config, subject_id="001", session_id="01", output_dir=tmp_path
    )

    assert out_path == tmp_path / "sub-001" / "ses-01" / "beh" / "sub-001_ses-01_task-ug_beh.tsv"
    assert not (tmp_path / "dataset_description.json").exists()
    assert not (tmp_path / "participants.tsv").exists()


def test_dataset_description_content(tmp_path, ug_raw_file, mappings_dir):
    config = load_mapping_config("ug", mappings_dir)
    preprocess(
        ug_raw_file, config, subject_id="001", session_id="01",
        study_id="IRB2026-01234", output_dir=tmp_path,
    )

    with open(tmp_path / "study-IRB2026-01234" / "dataset_description.json") as f:
        description = json.load(f)

    assert description["BIDSVersion"]
    assert "IRB2026-01234" in description["Name"]


def test_dataset_description_written_once_not_overwritten(tmp_path, ug_raw_file, mappings_dir):
    config = load_mapping_config("ug", mappings_dir)
    path = tmp_path / "study-IRB2026-01234" / "dataset_description.json"

    preprocess(
        ug_raw_file, config, subject_id="001", session_id="01",
        study_id="IRB2026-01234", output_dir=tmp_path,
    )
    custom = {"Name": "hand-edited", "BIDSVersion": "1.8.0", "DatasetType": "raw"}
    with open(path, "w") as f:
        json.dump(custom, f)

    preprocess(
        ug_raw_file, config, subject_id="002", session_id="01",
        study_id="IRB2026-01234", output_dir=tmp_path,
    )
    with open(path) as f:
        assert json.load(f) == custom


def test_participants_tsv_accumulates_without_duplicates(tmp_path, ug_raw_file, mappings_dir):
    import pandas as pd

    config = load_mapping_config("ug", mappings_dir)
    path = tmp_path / "study-IRB2026-01234" / "participants.tsv"

    preprocess(
        ug_raw_file, config, subject_id="001", session_id="01",
        study_id="IRB2026-01234", output_dir=tmp_path,
    )
    preprocess(
        ug_raw_file, config, subject_id="002", session_id="01",
        study_id="IRB2026-01234", output_dir=tmp_path,
    )
    # Re-process sub-001 again -- must not create a duplicate row.
    preprocess(
        ug_raw_file, config, subject_id="001", session_id="02",
        study_id="IRB2026-01234", output_dir=tmp_path,
    )

    participants = pd.read_csv(path, sep="\t")
    assert list(participants.columns) == ["participant_id"]
    assert sorted(participants["participant_id"]) == ["sub-001", "sub-002"]


def test_clean_column_name_strips_special_characters_and_leading_digit():
    assert _clean_column_name("Q1 (revised)") == "q1_revised"
    assert _clean_column_name("choice_key.keys") == "choice_key_keys"
    assert _clean_column_name("1st_response") == "_1st_response"
    assert _clean_column_name("already_snake_case") == "already_snake_case"
    assert _clean_column_name("[weird][name]") == "weird_name"
