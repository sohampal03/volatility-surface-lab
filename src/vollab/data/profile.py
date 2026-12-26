"""The user's settings, saved in one file on their own computer and never committed."""

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

from vollab.position import Position

log = logging.getLogger(__name__)

ACCENTS = ("Amber", "Cyan", "White")
DENSITIES = ("Compact", "Comfortable")


@dataclass
class Profile:
    """Name, display choices, one option position, and one note per page."""

    name: str = ""
    accent: str = ACCENTS[0]
    density: str = DENSITIES[0]
    position: Position | None = None
    notes: dict[str, str] = field(default_factory=dict)


def load_profile(path: Path) -> Profile:
    """Read the settings. Anything missing or damaged falls back to its default."""
    try:
        saved = json.loads(path.read_text())
    except FileNotFoundError:
        return Profile()
    except (OSError, ValueError) as error:
        log.warning("The settings file could not be read: %s", error)
        return Profile()

    profile = Profile()
    if isinstance(saved.get("name"), str):
        profile.name = saved["name"]
    if saved.get("accent") in ACCENTS:
        profile.accent = saved["accent"]
    if saved.get("density") in DENSITIES:
        profile.density = saved["density"]
    if isinstance(saved.get("notes"), dict):
        profile.notes = {str(page): str(text) for page, text in saved["notes"].items()}
    if saved.get("position"):
        try:
            profile.position = Position(**saved["position"])
        except (TypeError, ValueError) as error:
            log.warning("The saved position was ignored: %s", error)
    return profile


def save_profile(path: Path, profile: Profile) -> None:
    """Write the settings, replacing the old file only once the new one is complete."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(asdict(profile), indent=2))
    temporary.replace(path)
