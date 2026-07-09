"""Tests for the interactive mapping wizard, driven via scripted `input()` responses."""

from unittest.mock import patch

from impact_pipeline.mapping.wizard import map_task

UG_WIZARD_INPUTS = [
    "n",  # dense?
    "choice_key.keys,rating",  # row-filter indicator columns
    "choice",  # trial type name
    "",  # indicator col -- blank, should default to choice_key.keys
    "choice_key.rt",  # rt col
    "",  # rt unit
    "choice_key.keys",  # choice col
    "y",  # build label map?
    "accept",  # label for 3.0
    "",  # accuracy col blank
    "rating",  # trial type name
    "",  # indicator col -- blank, only "rating" left unclaimed
    "slider_choose.rt",  # rt col
    "",  # rt unit
    "rating",  # choice col
    "n",  # build label map? for rating
    "",  # accuracy col blank
    "",  # trial type name -> stop
    "",  # extra_mode -> default none
    "",  # subject_id source -> default cli
    "",  # session_id source -> default cli
    "",  # study_id source -> default cli
    "n",  # override thresholds?
    "",  # description blank
    "",  # source_tool blank
    "y",  # save?
]


def _run_wizard_with_inputs(ug_raw_file, tmp_path, inputs, task_name="ug_wizard_test"):
    it = iter(inputs)
    with patch("builtins.input", lambda prompt="": next(it)):
        return map_task(ug_raw_file, task_name, mappings_dir=tmp_path)


def test_wizard_defaults_indicator_column_from_row_filter_list(ug_raw_file, tmp_path):
    """The per-trial-type indicator-column prompt should default to one of the columns
    already given in the row-filter step, so blank input is enough -- previously this
    was a wide-open free-text prompt asked fresh for every trial type."""
    config = _run_wizard_with_inputs(ug_raw_file, tmp_path, UG_WIZARD_INPUTS)

    assert config is not None
    assert config.trial_types[0].name == "choice"
    assert config.trial_types[0].indicator_column == "choice_key.keys"
    assert config.trial_types[1].name == "rating"
    assert config.trial_types[1].indicator_column == "rating"


def test_wizard_produces_config_matching_todays_ug_behavior(ug_raw_file, tmp_path):
    from impact_pipeline.preprocess.engine import preprocess

    config = _run_wizard_with_inputs(ug_raw_file, tmp_path, UG_WIZARD_INPUTS)
    _, df = preprocess(
        ug_raw_file, config, subject_id="001", session_id="01", output_dir=tmp_path
    )

    assert len(df) == 60
    assert (df["trial_type"] == "choice").sum() == 40
    assert (df["trial_type"] == "rating").sum() == 20
