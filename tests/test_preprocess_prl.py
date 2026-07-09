"""Structural tests for the jsPsych PRL sample -- no golden file exists for this one,
so these assert the properties that prove the engine generalizes beyond PsychoPy:
dense-mode row handling, column-sourced identity, and ms->s unit conversion.
"""

from impact_pipeline.config import load_mapping_config
from impact_pipeline.preprocess.engine import preprocess
from impact_pipeline.qc.metrics import compute_qc_metrics


def test_prl_dense_mode_keeps_every_row(tmp_path, prl_raw_file, mappings_dir):
    config = load_mapping_config("prl", mappings_dir)
    _, df = preprocess(prl_raw_file, config, session_id="01", output_dir=tmp_path)

    assert len(df) == 160
    assert list(df["trial_number_in_type"]) == list(range(1, 161))


def test_prl_subject_id_from_column(tmp_path, prl_raw_file, mappings_dir):
    config = load_mapping_config("prl", mappings_dir)
    out_path, df = preprocess(prl_raw_file, config, session_id="01", output_dir=tmp_path)

    assert (df["subject_id"] == "sub-60583").all()
    assert "sub-60583" in str(out_path)


def test_prl_response_time_converted_ms_to_seconds(tmp_path, prl_raw_file, mappings_dir):
    config = load_mapping_config("prl", mappings_dir)
    _, df = preprocess(prl_raw_file, config, session_id="01", output_dir=tmp_path)

    # Raw row 0's `rt` is 1437 (ms); the engine must divide by 1000, not pass it through.
    assert df.iloc[0]["response_time"] == 1.437


def test_prl_choice_label_from_key_press(tmp_path, prl_raw_file, mappings_dir):
    # The prl mapping maps choice from the raw `key_press` codes (49/50/51) to
    # left/center/right, rather than the `response_position` column.
    config = load_mapping_config("prl", mappings_dir)
    _, df = preprocess(prl_raw_file, config, session_id="01", output_dir=tmp_path)

    assert set(df["choice_label"].unique()) <= {"left", "center", "right", ""}


def test_prl_accuracy_defaults_to_negative_one_when_unmapped(tmp_path, prl_raw_file, mappings_dir):
    # This task's mapping doesn't configure an accuracy_column, so every row should
    # get the "no correct answer defined" sentinel rather than a computed 0/1.
    config = load_mapping_config("prl", mappings_dir)
    assert config.trial_types[0].accuracy_column is None

    _, df = preprocess(prl_raw_file, config, session_id="01", output_dir=tmp_path)
    assert (df["accuracy"] == -1).all()


def test_prl_qc_mean_rt_is_plausible_seconds(tmp_path, prl_raw_file, mappings_dir):
    config = load_mapping_config("prl", mappings_dir)
    beh_path, _ = preprocess(prl_raw_file, config, session_id="01", output_dir=tmp_path)

    qc = compute_qc_metrics(beh_path, config.qc_thresholds, task_name="prl")

    # If ms->s conversion silently didn't happen, mean_rt would be in the hundreds/
    # thousands (raw ms values) instead of a plausible sub-2-second RT.
    assert 0 < qc["mean_rt"] < 2.0
