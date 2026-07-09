"""Data model for per-task mapping configs.

A MappingConfig fully describes how to turn one raw task's CSV/TSV export into the
standardized BIDS beh.tsv columns, replacing the old guesswork column-detection with an
explicit, human-authored (via the `behkit map` wizard) declaration.
"""

from __future__ import annotations

from dataclasses import dataclass, field, fields, is_dataclass
from typing import Any


@dataclass
class IdentitySource:
    """Where subject_id / session_id / study_id come from for a given task."""

    source: str  # "cli" | "column"
    column: str | None = None
    required: bool = True

    def __post_init__(self) -> None:
        if self.source not in ("cli", "column"):
            raise ValueError(f"identity source must be 'cli' or 'column', got {self.source!r}")
        if self.source == "column" and not self.column:
            raise ValueError("identity source 'column' requires a 'column' name")


@dataclass
class RowFilterConfig:
    """How to identify which raw rows are trial rows."""

    mode: str = "sparse"  # "sparse" | "dense"
    indicator_columns: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.mode not in ("sparse", "dense"):
            raise ValueError(f"row_filter mode must be 'sparse' or 'dense', got {self.mode!r}")
        if self.mode == "sparse" and not self.indicator_columns:
            raise ValueError("sparse row_filter requires at least one indicator column")


@dataclass
class TrialTypeConfig:
    """One trial type's column mapping (e.g. 'choice', 'rating', 'deck_choice')."""

    name: str
    response_time_column: str
    choice_column: str
    indicator_column: str | None = None
    response_time_unit: str = "seconds"  # "seconds" | "milliseconds"
    choice_label_map: dict[str, str] = field(default_factory=dict)
    choice_label_default: str = ""
    accuracy_column: str | None = None
    accuracy_value_map: dict[str, int] | None = None

    def __post_init__(self) -> None:
        if self.response_time_unit not in ("seconds", "milliseconds"):
            raise ValueError(
                "response_time_unit must be 'seconds' or 'milliseconds', "
                f"got {self.response_time_unit!r}"
            )


@dataclass
class ExtraColumnsConfig:
    """Which raw columns get carried through verbatim into the standardized output."""

    mode: str = "none"  # "none" | "all" | "list"
    columns: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.mode not in ("none", "all", "list"):
            raise ValueError(f"extra_columns mode must be none/all/list, got {self.mode!r}")


@dataclass
class QCThresholds:
    """Exclusion thresholds. Defaults match the original hardcoded script behavior."""

    min_rt: float = 0.2
    max_rt: float = 10.0
    fast_rt_threshold: float = 0.2
    missing_threshold: float = 0.2
    fast_response_threshold: float = 0.2
    rt_sd_min: float = 0.05
    accuracy_chance: float = 0.5

    def __post_init__(self) -> None:
        if self.min_rt >= self.max_rt:
            raise ValueError(f"min_rt ({self.min_rt}) must be < max_rt ({self.max_rt})")


@dataclass
class MappingConfig:
    """Full description of how to preprocess and QC one task's raw data."""

    task_name: str
    identity: dict[str, IdentitySource]
    row_filter: RowFilterConfig
    trial_types: list[TrialTypeConfig]
    schema_version: int = 1
    source_tool: str = ""
    description: str = ""
    drop_rows_with_missing_choice: bool = True
    extra_columns: ExtraColumnsConfig = field(default_factory=ExtraColumnsConfig)
    qc_thresholds: QCThresholds = field(default_factory=QCThresholds)

    def __post_init__(self) -> None:
        if not self.trial_types:
            raise ValueError("MappingConfig requires at least one trial type")
        names = [tt.name for tt in self.trial_types]
        if len(names) != len(set(names)):
            raise ValueError(f"trial_type names must be unique, got {names}")
        for key in ("subject_id", "session_id"):
            if key not in self.identity:
                raise ValueError(f"identity block must define '{key}'")

    # -- (de)serialization -------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return _dataclass_to_dict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MappingConfig:
        data = dict(data)
        identity = {
            key: IdentitySource(**value) for key, value in data.get("identity", {}).items()
        }
        row_filter = RowFilterConfig(**data.get("row_filter", {}))
        trial_types = [TrialTypeConfig(**tt) for tt in data.get("trial_types", [])]
        extra_columns = ExtraColumnsConfig(**data.get("extra_columns", {}))
        # Merge partial qc_thresholds over the defaults so an omitted or partially
        # specified block still behaves like today's hardcoded values.
        qc_thresholds = QCThresholds(**data.get("qc_thresholds", {}))

        return cls(
            task_name=data["task_name"],
            identity=identity,
            row_filter=row_filter,
            trial_types=trial_types,
            schema_version=data.get("schema_version", 1),
            source_tool=data.get("source_tool", ""),
            description=data.get("description", ""),
            drop_rows_with_missing_choice=data.get("drop_rows_with_missing_choice", True),
            extra_columns=extra_columns,
            qc_thresholds=qc_thresholds,
        )


def _dataclass_to_dict(obj: Any) -> Any:
    """Like dataclasses.asdict, but resolves dict-of-dataclass values (e.g. `identity`)."""
    if is_dataclass(obj) and not isinstance(obj, type):
        result = {}
        for f in fields(obj):
            result[f.name] = _dataclass_to_dict(getattr(obj, f.name))
        return result
    if isinstance(obj, dict):
        return {key: _dataclass_to_dict(value) for key, value in obj.items()}
    if isinstance(obj, list):
        return [_dataclass_to_dict(value) for value in obj]
    return obj
