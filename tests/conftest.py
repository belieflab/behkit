from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TEST_DATA = Path(__file__).resolve().parent / "data"


@pytest.fixture
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture
def mappings_dir() -> Path:
    return REPO_ROOT / "mappings"


@pytest.fixture
def ug_raw_file() -> Path:
    return TEST_DATA / "psychopy" / "1622_UG2-2021_2025_Apr_08_1512.csv"


@pytest.fixture
def prl_raw_file() -> Path:
    return TEST_DATA / "jspsych" / "prl_60583.csv"


@pytest.fixture
def ug_golden_beh() -> Path:
    return TEST_DATA / "golden" / "sub-001" / "ses-01" / "beh" / "sub-001_ses-01_task-ug_beh.tsv"


@pytest.fixture
def ug_golden_qc() -> Path:
    return TEST_DATA / "golden" / "sub-001" / "ses-01" / "beh" / "sub-001_ses-01_task-ug_qc.tsv"
