"""Vérifications hors ligne des scénarios affichés et des téléchargements."""

import json
from io import BytesIO
from zipfile import ZipFile

from streamlit.testing.v1 import AppTest

from app import SMART, archive
from backtesting import run_backtest
from main import MARKET, SCENARIOS, STUDY_DATA
from visualisation import lab_pdf


def test_lab_presets_and_custom_strategy():
    app = AppTest.from_file(str(STUDY_DATA.parents[1] / "app.py"), default_timeout=15).run()
    assert not app.exception
    assert app.metric[0].value == "14,90 %"
    app.number_input(key="fee_pct").set_value(0.0).run()
    assert app.metric[0].value == "16,28 %"
    app.selectbox(key="preset").set_value("defi").run()
    assert app.metric[0].value == "10,59 %"
    app.selectbox(key="preset").set_value("momentum").run()
    assert app.metric[0].value == "41,72 %"
    app.selectbox(key="universe").set_value("Ma sélection").run()
    app.multiselect(key="coins").set_value(["bitcoin", "ethereum", "cardano"])
    app.slider(key="cap").set_value(30).run()
    assert "Plafond impossible" in app.warning[0].value
    assert not app.metric
    app.slider(key="cap").set_value(40)
    app.selectbox(key="weighting").set_value("inverse_volatility")
    app.selectbox(key="frequency").set_value("weekly")
    app.number_input(key="period").set_value(15).run()
    assert len(app.metric) == 4 and not app.exception and not app.error


def test_lab_views_and_dates():
    app = AppTest.from_file(str(STUDY_DATA.parents[1] / "app.py"), default_timeout=15).run()
    app.session_state["view"] = "Allocations"
    app.run()
    assert len(app.select_slider) == 1 and len(app.dataframe) == 1
    app.session_state["view"] = "Frais et indicateurs"
    app.run()
    assert len(app.table) == 1 and not app.select_slider
    app.number_input(key="period").set_value(31).run()
    assert "Historique insuffisant" in app.warning[0].value
    assert not app.metric and not app.download_button
    app.number_input(key="period").set_value(30).run()
    assert not app.exception and len(app.download_button) == 2


def test_lab_downloads_are_replayable():
    common = {"start_date": "2026-03-01", "end_date": "2026-03-05", "fee_rate": 0.001,
              "universe": MARKET, "data_dir": STUDY_DATA}
    config = common | SMART
    benchmark = common | SCENARIOS["bitcoin"]
    net = run_backtest(config)
    results = [net, run_backtest(config | {"fee_rate": 0}), run_backtest(benchmark)]
    with ZipFile(BytesIO(archive(results, config, benchmark))) as bundle:
        assert len(bundle.namelist()) == 14
        replay = run_backtest(json.loads(bundle.read("strategie.json")))
        assert replay.track_record == net.track_record
        assert replay.fees == net.fees
        assert b"fee_usdt" in bundle.read("net/track_record.csv")
        assert b"fee_usdt" not in bundle.read("brut/track_record.csv")
    assert lab_pdf(results, "Smart Momentum", "5 actifs", "Bitcoin", 0.001).startswith(b"%PDF-")
