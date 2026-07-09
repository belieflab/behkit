"""Regression test: the new engine must reproduce the committed golden UG output exactly."""

from impact_pipeline.config import load_mapping_config
from impact_pipeline.preprocess.engine import preprocess
from impact_pipeline.qc.io import save_qc_file
from impact_pipeline.qc.metrics import compute_qc_metrics


def _read_normalized(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def test_ug_beh_matches_golden(tmp_path, ug_raw_file, mappings_dir, ug_golden_beh):
    config = load_mapping_config("ug", mappings_dir)
    out_path, df = preprocess(
        ug_raw_file,
        config,
        subject_id="001",
        session_id="01",
        study_id="IRB2026-01234",
        output_dir=tmp_path,
    )

    assert _read_normalized(out_path) == _read_normalized(ug_golden_beh)


def test_ug_qc_matches_golden(tmp_path, ug_raw_file, mappings_dir, ug_golden_beh, ug_golden_qc):
    config = load_mapping_config("ug", mappings_dir)
    beh_path, _ = preprocess(
        ug_raw_file,
        config,
        subject_id="001",
        session_id="01",
        study_id="IRB2026-01234",
        output_dir=tmp_path,
    )

    qc_metrics = compute_qc_metrics(beh_path, config.qc_thresholds, task_name="ug")
    qc_path = save_qc_file(qc_metrics, beh_path)

    assert _read_normalized(qc_path) == _read_normalized(ug_golden_qc)


def test_ug_trial_counts(tmp_path, ug_raw_file, mappings_dir):
    config = load_mapping_config("ug", mappings_dir)
    _, df = preprocess(
        ug_raw_file, config, subject_id="001", session_id="01", output_dir=tmp_path
    )

    assert len(df) == 60
    assert (df["trial_type"] == "choice").sum() == 40
    assert (df["trial_type"] == "rating").sum() == 20
    # Every surviving row has a real response -- the "CRITICAL FIX" filter from the
    # original script, now expressed as drop_rows_with_missing_choice.
    assert (df["choice_numeric"] != "NaN").all()
