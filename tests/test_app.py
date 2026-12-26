"""Open every page of the website, with saved data and no network."""

import sys
from pathlib import Path

import pytest

from vollab.commands import PAGES
from vollab.config import PROJECT_ROOT
from vollab.data import launch, storage
from vollab.data.profile import Profile, load_profile, save_profile
from vollab.position import Position

testing = pytest.importorskip("streamlit.testing.v1")
APP = PROJECT_ROOT / "app"
EXPIRY = "26 Mar 2027 (SPXW)"


@pytest.fixture
def site(config, monkeypatch):
    """Return a function that opens the website on the made-up market."""
    import streamlit as st

    monkeypatch.syspath_prepend(str(APP))
    monkeypatch.setattr("vollab.config.load_config", lambda: config)
    monkeypatch.setattr(launch, "refresh", launch.read_saved)
    for name in ("common", "theme"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    st.cache_resource.clear()
    st.cache_data.clear()

    def open_site():
        return testing.AppTest.from_file(str(APP / "streamlit_app.py"), default_timeout=60).run()

    yield open_site
    for name in ("common", "theme"):
        sys.modules.pop(name, None)
    st.cache_resource.clear()


def profile_file(config) -> Path:
    return config["database"].parent / "profile.json"


def go(app, text):
    """Type on the command line. The test tool only accepts listed options, so add ours."""
    box = app.selectbox(key="cmd")
    if text not in box.options:
        box.options.append(text)
    return box.set_value(text).run()


def text(app) -> str:
    """Return everything written in raw HTML, where titles and numbers are."""
    return " ".join(element.proto.body for element in app.get("html"))


@pytest.mark.parametrize("position", [None, Position("P", 95.0, EXPIRY, -2)])
def test_every_page_opens(site, config, position):
    save_profile(profile_file(config), Profile(name="Alex", position=position))
    app = site()
    for code in PAGES:
        go(app, code)
        assert not app.exception, f"{code}: {app.exception}"
        assert f"<code>{code}</code>" in text(app)
        assert "Alex" in text(app)
        assert ("-2 x 95 put" in text(app)) == (position is not None)


def test_commands_move_the_expiry_and_set_a_saved_position(site, config):
    app = site()
    go(app, "SMILE MAR27")
    assert app.selectbox(key="expiry_choice").value == EXPIRY
    go(app, "DESK")
    assert app.selectbox(key="expiry_choice").value == EXPIRY
    go(app, "POS -1 98 C MAR27")
    assert load_profile(profile_file(config)).position == Position("C", 98.0, EXPIRY, -1)
    go(app, "NONSENSE")
    assert "is not a code" in text(app)


def test_notes_are_kept_between_visits(site, config):
    app = site()
    go(app, "SURF")
    app.text_area(key="note_SURF").set_value("Ask about SVI").run()
    assert load_profile(profile_file(config)).notes == {"SURF": "Ask about SVI"}
    again = go(site(), "SURF")
    assert again.text_area(key="note_SURF").value == "Ask about SVI"


def test_a_download_without_live_bids_does_not_break_any_page(site, config):
    """After hours nearly every bid can be zero. This once crashed the hedging page."""
    with storage.connect(config["database"]) as db:
        db.execute("UPDATE raw_options SET bid = 0")
    app = site()
    for code in PAGES:
        go(app, code)
        assert not app.exception, f"{code}: {app.exception}"
