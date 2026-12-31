from pathlib import Path

from streamlit.testing.v1 import AppTest


def test_lab_momentum_and_fees():
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=15).run()
    assert not app.exception
    app.selectbox(key="preset").set_value("momentum").run()
    assert not app.exception
    assert app.metric[0].value == "40,06 %"
    app.number_input(key="fee_pct").set_value(0.0).run()
    assert not app.exception
    assert app.metric[0].value == "41,72 %"
    assert len(app.download_button) == 2
