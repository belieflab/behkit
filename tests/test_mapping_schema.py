"""Round-trip serialization and defaults-merging for MappingConfig."""

import pytest

from impact_pipeline.config.io import list_mapping_configs, load_mapping_config, save_mapping_config
from impact_pipeline.config.schema import (
    IdentitySource,
    MappingConfig,
    QCThresholds,
    RowFilterConfig,
    TrialTypeConfig,
)


def _minimal_config(task_name="test_task"):
    return MappingConfig(
        task_name=task_name,
        identity={
            "subject_id": IdentitySource(source="cli"),
            "session_id": IdentitySource(source="cli"),
        },
        row_filter=RowFilterConfig(mode="dense"),
        trial_types=[
            TrialTypeConfig(name="trial", response_time_column="rt", choice_column="choice")
        ],
    )


def test_round_trip_preserves_values():
    config = _minimal_config()
    restored = MappingConfig.from_dict(config.to_dict())
    assert restored.to_dict() == config.to_dict()


def test_omitted_qc_thresholds_use_defaults():
    config = _minimal_config()
    data = config.to_dict()
    del data["qc_thresholds"]
    restored = MappingConfig.from_dict(data)
    assert restored.qc_thresholds == QCThresholds()


def test_partial_qc_thresholds_merge_over_defaults():
    config = _minimal_config()
    data = config.to_dict()
    data["qc_thresholds"] = {"min_rt": 0.5}
    restored = MappingConfig.from_dict(data)
    assert restored.qc_thresholds.min_rt == 0.5
    assert restored.qc_thresholds.max_rt == QCThresholds().max_rt


def test_duplicate_trial_type_names_rejected():
    with pytest.raises(ValueError):
        MappingConfig(
            task_name="bad",
            identity={
                "subject_id": IdentitySource(source="cli"),
                "session_id": IdentitySource(source="cli"),
            },
            row_filter=RowFilterConfig(mode="dense"),
            trial_types=[
                TrialTypeConfig(name="a", response_time_column="rt", choice_column="c"),
                TrialTypeConfig(name="a", response_time_column="rt2", choice_column="c2"),
            ],
        )


def test_sparse_row_filter_requires_indicator_columns():
    with pytest.raises(ValueError):
        RowFilterConfig(mode="sparse", indicator_columns=[])


def test_column_identity_requires_column_name():
    with pytest.raises(ValueError):
        IdentitySource(source="column")


def test_save_and_load_round_trip(tmp_path):
    config = _minimal_config(task_name="roundtrip_task")
    save_mapping_config(config, mappings_dir=tmp_path)

    loaded = load_mapping_config("roundtrip_task", mappings_dir=tmp_path)
    assert loaded.to_dict() == config.to_dict()
    assert "roundtrip_task" in list_mapping_configs(mappings_dir=tmp_path)


def test_save_backs_up_existing_file(tmp_path):
    config = _minimal_config(task_name="backup_task")
    save_mapping_config(config, mappings_dir=tmp_path)
    save_mapping_config(config, mappings_dir=tmp_path)  # second save should back up the first

    backups = list(tmp_path.glob("task-backup_task.json.bak-*"))
    assert len(backups) == 1


def test_load_missing_config_raises_with_helpful_message(tmp_path):
    with pytest.raises(FileNotFoundError, match="behkit map"):
        load_mapping_config("nope", mappings_dir=tmp_path)
