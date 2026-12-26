"""Tests for the settings saved on the user's computer."""

from vollab.data.profile import ACCENTS, Profile, load_profile, save_profile
from vollab.position import Position


def test_first_visit_gets_defaults(tmp_path):
    profile = load_profile(tmp_path / "profile.json")
    assert profile == Profile()
    assert profile.position is None


def test_round_trip(tmp_path):
    path = tmp_path / "new" / "profile.json"
    profile = Profile(
        name="Alex",
        accent="Cyan",
        density="Comfortable",
        position=Position("P", 7000.0, "19 Mar 2027 (SPX)", 3),
        notes={"SURF": "Ask about SVI"},
    )
    save_profile(path, profile)
    assert load_profile(path) == profile


def test_damaged_or_odd_file_never_breaks_the_site(tmp_path):
    path = tmp_path / "profile.json"
    path.write_text("{not json")
    assert load_profile(path) == Profile()
    path.write_text('{"name": 5, "accent": "Pink", "density": "x", "position": {"strike": -1}}')
    profile = load_profile(path)
    assert profile.accent in ACCENTS
    assert profile.density == "Compact"
    assert profile.position is None
