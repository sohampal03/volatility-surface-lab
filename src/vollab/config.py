"""Load the project settings from ``config.yaml``."""

from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_config(path: Path = PROJECT_ROOT / "config.yaml") -> dict[str, Any]:
    """Return the settings, with the database path made absolute."""
    config = yaml.safe_load(path.read_text())
    config["database"] = path.parent / config["database"]
    return config
