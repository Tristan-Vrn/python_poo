"""Laboratoire Streamlit hors ligne. L'interface assemble des configurations, pas des ordres."""

from datetime import date
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import altair as alt
import pandas as pd
import streamlit as st

from backtesting import run_backtest
from backtesting.data import CSVSource
from backtesting.exceptions import BacktestError
from backtesting.results import drawdowns
from main import MARKET, SCENARIOS, STUDY_DATA
from visualisation import STYLES, lab_pdf, number

START, END = date(2026, 3, 1), date(2026, 11, 30)
SMART = {"strategy": {"signal": "smart_momentum", "period": 30, "top_n": 5, "weighting": "equal"}}
PRESETS = {"smart": SMART, **SCENARIOS}
NAMES = {"smart": "Smart Momentum", **{k: style[0] for k, style in STYLES.items()}}
SIGNALS = {"smart_momentum": "Smart Momentum", "momentum": "Momentum",
           "volatility": "Faible volatilité", "market_cap": "Capitalisation", "all": "Tous les actifs"}
WEIGHTS = {"equal": "Équipondération", "market_cap": "Capitalisation",
           "inverse_volatility": "Inverse de la volatilité"}
FREQUENCIES = {"monthly": "Mensuel", "weekly": "Tous les 7 jours", "daily": "Quotidien",
               "once": "Achat initial seul"}


def load_preset():
    """Un modèle remplit les contrôles modifiables sans toucher au budget ni aux dates."""
    state = st.session_state
    preset = PRESETS[state.preset]
    strategy = preset["strategy"]
    state.signal = strategy["signal"]
    state.weighting = strategy["weighting"]
    state.period = strategy.get("period", 30)
    state.top = strategy.get("top_n", 6 if state.preset == "defi" else 1)
    state.cap = int(100 * strategy.get("max_weight", 1))
    state.frequency = preset.get("rebalance", "monthly")
    state.universe = {"defi": "DeFi", "bitcoin": "Ma sélection"}.get(state.preset, "Marché")
    state.coins = ["bitcoin"]


def controls(tickers):
    st.header("Paramètres")
    if "preset" not in st.session_state:
        st.session_state.preset = "smart"
        load_preset()
    st.selectbox("Modèle de départ", list(PRESETS), format_func=NAMES.get,
                 key="preset", on_change=load_preset)
    dates = st.date_input("Période étudiée", (START, END), min_value=START, max_value=END,
                          format="DD/MM/YYYY")
    left, right = st.columns(2)
    capital = left.number_input("Capital (USDT)", 1, 1_000_000_000, 10_000, 100)
    fees = right.number_input("Frais (%)", 0.0, 10.0, 0.10, 0.05, format="%.2f", key="fee_pct",
                              help="Sur chaque achat ou vente, entrée comprise. 0,10 signifie 0,10 %.")
    reference = st.selectbox("Référence", list(PRESETS), index=1, format_func=NAMES.get)

    st.subheader("Construire la stratégie")
    kind = st.selectbox("Univers", ["Marché", "DeFi", "Ma sélection"], key="universe")
    universe = MARKET
    size = len(tickers)
    if kind == "DeFi":
        universe = SCENARIOS["defi"]["universe"]
        size = len(CSVSource(STUDY_DATA).get_universe(universe["category"]))
    if kind == "Ma sélection":
        coins = st.multiselect("Cryptos", list(tickers), format_func=tickers.get, key="coins")
        universe = MARKET | {"assets": coins}
        size = len(coins)
    signal = st.selectbox("Signal", list(SIGNALS), format_func=SIGNALS.get, key="signal")
    weighting = st.selectbox("Pondération", list(WEIGHTS), format_func=WEIGHTS.get, key="weighting")
    uses_period = signal in ("smart_momentum", "momentum", "volatility") or weighting == "inverse_volatility"
    left, right = st.columns(2)
    period = left.number_input("Fenêtre (j)", 1, 305, key="period", disabled=not uses_period)
    top = right.number_input("Top N", 1, len(tickers), key="top", disabled=signal == "all",
                             help="Maximum d'actifs. Pour un modèle sans limite, tous sont retenus.")
    cap = st.slider("Poids maximal à l’ordre (%)", 1, 100, key="cap")
    frequency = st.selectbox("Rééquilibrage", list(FREQUENCIES), format_func=FREQUENCIES.get,
                             key="frequency")
    if len(dates) != 2 or dates[0] >= dates[1]:
        st.warning("Choisis un début et une fin distincts, dans cet ordre.")
        st.stop()
    if not size:
        st.warning("Sélectionne au moins une crypto.")
        st.stop()
    if uses_period and period >= (dates[0] - date(2026, 1, 29)).days:
        st.warning("Historique insuffisant : raccourcis la fenêtre ou décale le début du test.")
        st.stop()

    strategy = {"signal": signal, "weighting": weighting, "min_history": 31}
    if uses_period:
        strategy["period"] = period
    if signal != "all":
        strategy["top_n"] = min(top, size)
    if cap < 100:
        strategy["max_weight"] = cap / 100
    count = strategy.get("top_n", size)
    if cap * count < 100:
        st.warning(f"Plafond impossible : {count} × {cap} % ne suffit pas pour investir 100 %.")
        st.stop()
    st.caption(f"Sélection : {count} sur {size} · Calcul automatique")
    common = {"start_date": str(dates[0]), "end_date": str(dates[1]), "initial_value": capital,
              "source": "csv", "data_dir": STUDY_DATA, "fee_rate": round(fees, 2) / 100,
              "universe": MARKET, "rebalance": "monthly"}
    config = common | {"universe": universe, "strategy": strategy, "rebalance": frequency}
    benchmark = common | PRESETS[reference]
    benchmark["strategy"] = benchmark["strategy"] | {"min_history": 31}
    return config, benchmark, NAMES[reference]


def archive(results, config, benchmark):
    """Utiliser les mêmes exports que le moteur, sans écraser l'étude de référence."""
    buffer = BytesIO()
    with TemporaryDirectory() as temp, ZipFile(buffer, "w", ZIP_DEFLATED) as bundle:
        for name, result in zip(("net", "brut", "reference"), results):
            result.export_csv(Path(temp) / name)
        for path in sorted(Path(temp).glob("*/*.csv")):
            bundle.write(path, path.relative_to(temp))
        for name, settings in (("strategie", config), ("reference", benchmark)):
            portable = settings | {"data_dir": "data/study_2026"}
            bundle.writestr(name + ".json", json.dumps(portable, indent=2))
    return buffer.getvalue()


def chart(frame, label, allocations=False):
    """Un point par clôture UTC ; les survols affichent la date et la valeur exactes."""
    data = frame.rename_axis("Date").reset_index().melt("Date", var_name="Série", value_name="Valeur")
    plot = alt.Chart(data)
    if allocations:
        plot = plot.mark_area(interpolate="step-after")
        colors = alt.Scale(scheme="tableau20")
    else:
        plot = plot.mark_line(strokeWidth=2)
        colors = alt.Scale(domain=list(frame.columns), range=["#008675", "#CF6C24", "#385B9B"])
    plot = plot.encode(
        x=alt.X("Date:T", title=None, axis=alt.Axis(format="%d/%m", tickCount=8, labelOverlap=True)),
        y=alt.Y("Valeur:Q", title=label, stack="zero" if allocations else None,
                scale=alt.Scale(zero=allocations)),
        color=alt.Color("Série:N", scale=colors, legend=alt.Legend(title=None, orient="bottom", columns=6 if allocations else 3)),
        tooltip=[alt.Tooltip("Date:T", format="%d/%m/%Y"), "Série:N",
                 alt.Tooltip("Valeur:Q", title=label, format=".3f")],
    ).properties(height=310)
    st.altair_chart(plot, width="stretch")


def dashboard(config, benchmark, reference, tickers):
    net = run_backtest(config)
    gross = run_backtest(config | {"fee_rate": 0}) if config["fee_rate"] else net
    base = run_backtest(benchmark)
    results = [net, gross, base]
    strategy = config["strategy"]
    title = SIGNALS[strategy["signal"]]
    if config["universe"].get("assets") == ["bitcoin"] and strategy["signal"] == "all":
        title = "Bitcoin"
    elif config["universe"]["type"] == "thematic":
        title += " · DeFi"
    elif "assets" in config["universe"]:
        title += " · Sélection libre"
    days = list(net.track_record)
    count = len(net.target_weights[days[0]])
    period = f" · {strategy['period']} jours" if "period" in strategy else ""
    rule = (f"{count} actif{'s' if count > 1 else ''}{period} · {WEIGHTS[strategy['weighting']]} "
            f"· {FREQUENCIES[config['rebalance']]}")
    if "max_weight" in strategy:
        rule += f" · Plafond {strategy['max_weight']:.0%}"
    st.caption("LABORATOIRE CRYPTO   /   BINANCE + COINGECKO   /   2026")
    st.title(title)
    st.write(rule)
    stats = net.metrics
    final = net.initial_value * (1 + stats["total_return"])
    spread = 100 * (stats["total_return"] - base.metrics["total_return"])
    cols = st.columns(4)
    cols[0].metric("Rendement net", number(stats["total_return"], True), border=True)
    cols[1].metric("Capital final · USDT", f"{final:,.2f}".replace(",", " ").replace(".", ","), border=True)
    cols[2].metric("Recul maximal", number(stats["max_drawdown"], True), border=True)
    cols[3].metric("Sharpe annualisé", number(stats["sharpe"]), border=True)
    st.write(f"Écart avec **{reference}** : **{number(spread)} points** de rendement "
             f"· Frais de {number(config['fee_rate'], True)} par achat ou vente")

    perf, positions, costs = st.tabs(["Performance", "Allocations", "Frais et indicateurs"])
    labels = ["Stratégie nette", "Stratégie brute", f"Réf. · {reference}"]
    with perf:
        mode = st.segmented_control("Affichage", ["Base 100", "Drawdown (%)", "Capital (USDT)"],
                                    default="Base 100", required=True, label_visibility="collapsed")
        series = {}
        for label, result in zip(labels, results):
            values = list(result.track_record.values())
            if mode == "Drawdown (%)":
                values = [100 * value for value in drawdowns(values)]
            elif mode == "Capital (USDT)":
                values = [value * result.initial_value / 100 for value in values]
            series[label] = values
        frame = pd.DataFrame(series, index=pd.to_datetime(days))
        chart(frame, mode)
        st.caption(f"{days[0]:%d/%m/%Y} – {days[-1]:%d/%m/%Y} · {len(days)-1} rendements · "
                   "La référence paie le même taux de frais. Les courbes identiques se superposent.")
    with positions:
        weights = pd.DataFrame.from_dict(net.effective_weights, orient="index").fillna(0).rename(columns=tickers)
        weights.index = pd.to_datetime(weights.index)
        chart(weights * 100, "Poids effectifs (%)", allocations=True)
        day = st.select_slider("Clôture à examiner", days, value=days[-1], format_func=lambda d: d.strftime("%d/%m"))
        order = max(d for d in net.target_weights if d <= day)
        comparison = pd.DataFrame({f"Cible du {order:%d/%m}": net.target_weights[order],
                                   f"Poids du {day:%d/%m}": net.effective_weights[day]}).rename(index=tickers)
        st.dataframe(comparison.map(lambda v: number(v, True)), width="stretch")
    with costs:
        st.subheader(f"{number(sum(net.fees.values()))} USDT de commissions")
        impact = gross.metrics["total_return"] - stats["total_return"]
        st.write(f"Écart brut – net : **{number(impact * 100)} points**. Les frais réduisent aussi les sommes réinvesties.")
        metrics = pd.DataFrame({label: [number(v, key != "sharpe") for key, v in r.metrics.items()]
                                for label, r in zip(labels, results)},
                               index=["Rendement", "Rendement annualisé", "Volatilité annualisée", "Sharpe", "Recul maximal"])
        st.table(metrics)
        if net.fees:
            st.dataframe([{"Ordre": d, "Frais (USDT)": round(f, 6)} for d, f in net.fees.items()],
                         hide_index=True)
        st.caption("Achat initial inclus dans le premier rendement. Pas de vente forcée à la fin, ni de glissement.")
    if strategy["signal"] == "smart_momentum":
        st.info("Smart Momentum = rendement de la fenêtre / volatilité quotidienne. À perte égale, "
                "un actif plus volatil obtient un score moins négatif. Le portefeuille reste entièrement investi.")
    st.caption("Univers observé le 26/12/2026 après la période : biais de survivance possible. "
               "Cours en USDT · Taux sans risque nul · Annualisation sur 365 jours.")
    with st.expander("Configurations du moteur"):
        st.json({"stratégie": config, "référence": benchmark}, expanded=2)
    left, right = st.columns(2)
    left.download_button("Télécharger les CSV et configurations", lambda: archive(results, config, benchmark),
                         "backtest.zip", "application/zip", icon=":material/download:", on_click="ignore")
    right.download_button("Télécharger le bilan PDF",
                          lambda: lab_pdf(results, title, rule, reference, config["fee_rate"]),
                          "bilan.pdf", "application/pdf", icon=":material/picture_as_pdf:", on_click="ignore")


def main():
    st.set_page_config(page_title="Laboratoire crypto", layout="wide", initial_sidebar_state="expanded")
    try:
        pairs = CSVSource(STUDY_DATA).get_universe()
        tickers = {coin: symbol.removesuffix("USDT") for coin, symbol in pairs.items()}
        with st.sidebar:
            config, benchmark, reference = controls(tickers)
        dashboard(config, benchmark, reference, tickers)
    except BacktestError as error:
        st.error(str(error))


if __name__ == "__main__":
    main()
