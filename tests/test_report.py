"""Run the whole report on a small made-up market, saved in a temporary database."""

import numpy as np
import pytest

from vollab.config import load_config
from vollab.report import build_report, gamma_theta_proof


def test_report_and_every_figure(config):
    plots = pytest.importorskip("vollab.plots")
    report = build_report(config)
    assert len(report.slices) == 2
    assert 0 < report.atm_30 < report.whole_smile_30 < 1
    assert report.atm_to_vix == pytest.approx(report.atm_30 / 0.17)
    assert report.premium["count"] == len(report.months) == len(report.backtest.trades)
    assert report.by_multiplier["mean"].is_monotonic_increasing
    for draw in plots.FIGURES.values():
        figure = draw(report)
        assert figure.axes
        plots.plt.close(figure)


def test_report_needs_saved_data(tmp_path):
    with pytest.raises(RuntimeError, match="Launch the website"):
        build_report(load_config() | {"database": tmp_path / "empty.duckdb"})


def test_proof_table_follows_the_formula():
    table = gamma_theta_proof(paths=4000)
    # Daily steps leave a gap of a few percent. test_hedging_sim.py shows that it vanishes.
    np.testing.assert_allclose(table["simulated"], table["formula"], rtol=0.06, atol=0.05)
    equal = table[np.isclose(table["realised"], 0.20)].iloc[0]
    assert equal["formula"] == pytest.approx(0, abs=1e-9)
