"""Load/save mapping config JSON files under a mappings/ directory."""

from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path

from .schema import MappingConfig

DEFAULT_MAPPINGS_DIR = Path("mappings")


def mapping_path(task_name: str, mappings_dir: Path | str = DEFAULT_MAPPINGS_DIR) -> Path:
    return Path(mappings_dir) / f"task-{task_name}.json"


def mapping_exists(task_name: str, mappings_dir: Path | str = DEFAULT_MAPPINGS_DIR) -> bool:
    return mapping_path(task_name, mappings_dir).exists()


def load_mapping_config(
    task_name: str, mappings_dir: Path | str = DEFAULT_MAPPINGS_DIR
) -> MappingConfig:
    path = mapping_path(task_name, mappings_dir)
    if not path.exists():
        raise FileNotFoundError(
            f"No mapping config for task '{task_name}' at {path}. "
            f"Run `behkit map <input_file> --task {task_name}` first."
        )
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return MappingConfig.from_dict(data)


def save_mapping_config(
    config: MappingConfig,
    mappings_dir: Path | str = DEFAULT_MAPPINGS_DIR,
    backup_existing: bool = True,
) -> Path:
    mappings_dir = Path(mappings_dir)
    mappings_dir.mkdir(parents=True, exist_ok=True)
    path = mapping_path(config.task_name, mappings_dir)

    if backup_existing and path.exists():
        timestamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        backup_path = path.with_name(f"{path.name}.bak-{timestamp}")
        path.replace(backup_path)

    # Write atomically: temp file + rename, so a crash mid-write can't corrupt the config.
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(config.to_dict(), f, indent=2)
        f.write("\n")
    os.replace(tmp_path, path)
    return path


def list_mapping_configs(mappings_dir: Path | str = DEFAULT_MAPPINGS_DIR) -> list[str]:
    mappings_dir = Path(mappings_dir)
    if not mappings_dir.exists():
        return []
    task_names = []
    for path in sorted(mappings_dir.glob("task-*.json")):
        task_names.append(path.stem.removeprefix("task-"))
    return task_names
