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
from backtesting.exceptions import BacktestError, ConfigurationError
from backtesting.results import drawdowns
from main import MARKET, SCENARIOS, STUDY_DATA
from visualisation import STYLES, lab_pdf, number

START, END = date(2026, 3, 1), date(2026, 11, 30)
SMART = {"strategy": {"signal": "smart_momentum", "period": 30, "top_n": 5, "weighting": "equal"}}
PRESETS: dict[str, dict] = {"smart": SMART, **SCENARIOS}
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
    state.top = strategy.get("top_n", 1)
    state.cap = int(100 * strategy.get("max_weight", 1))
    state.frequency = preset.get("rebalance", "monthly")
    state.universe = {"defi": "DeFi", "bitcoin": "Ma sélection"}.get(state.preset, "Marché")
    if state.universe == "DeFi":
        # L'indice du sujet conserve tous les membres du thème archivé.
        state.top = len(CSVSource(STUDY_DATA).get_universe(preset["universe"]["category"]))
    state.coins = ["bitcoin"]


def controls(tickers):
    st.subheader("Simulation")
    if "preset" not in st.session_state:
        st.session_state.preset = "smart"
        load_preset()
    st.selectbox("Modèle de départ", list(PRESETS), format_func=lambda k: NAMES[k],
                 key="preset", on_change=load_preset)
    reference = st.selectbox("Référence", list(PRESETS), index=1, format_func=lambda k: NAMES[k],
                             key="reference", help="Même période, même capital et même taux de frais.")
    dates = st.date_input("Période étudiée", (START, END), min_value=START, max_value=END,
                          format="DD/MM/YYYY")
    left, right = st.columns(2)
    capital = left.number_input("Capital (USDT)", 1, 1_000_000_000, 10_000, 100)
    fees = right.number_input("Frais (%)", 0.0, 10.0, 0.10, 0.05, format="%.2f", key="fee_pct",
                              help="Sur chaque achat ou vente, entrée comprise. 0,10 signifie 0,10 %.")
    with st.expander("Personnaliser la stratégie", icon=":material/tune:"):
        universe, strategy, frequency = strategy_controls(tickers, dates)
    if len(dates) != 2 or dates[0] >= dates[1]:
        raise ConfigurationError("Choisis un début et une fin distincts, dans cet ordre.")
    common = {"start_date": str(dates[0]), "end_date": str(dates[1]), "initial_value": capital,
              "source": "csv", "data_dir": STUDY_DATA, "fee_rate": round(fees, 2) / 100,
              "universe": MARKET, "rebalance": "monthly"}
    config = common | {"universe": universe, "strategy": strategy, "rebalance": frequency}
    # La référence garde ses propres règles même si on personnalise le modèle.
    benchmark = common | PRESETS[reference]
    benchmark["strategy"] = PRESETS[reference]["strategy"] | {"min_history": 31}
    return config, benchmark, NAMES[reference]


def strategy_controls(tickers, dates):
    kind = st.selectbox("Univers", ["Marché", "DeFi", "Ma sélection"], key="universe")
    universe = MARKET
    size = len(tickers)
    if kind == "DeFi":
        universe = SCENARIOS["defi"]["universe"]
        size = len(CSVSource(STUDY_DATA).get_universe(universe["category"]))
    if kind == "Ma sélection":
        coins = st.multiselect("Cryptos", list(tickers), format_func=lambda k: tickers[k],
                               key="coins", persist_state="page")
        universe = MARKET | {"assets": coins}
        size = len(coins)
    signal = st.selectbox("Signal", list(SIGNALS), format_func=lambda k: SIGNALS[k], key="signal")
    weighting = st.selectbox("Pondération", list(WEIGHTS), format_func=lambda k: WEIGHTS[k], key="weighting")
    uses_period = signal in ("smart_momentum", "momentum", "volatility") or weighting == "inverse_volatility"
    left, right = st.columns(2)
    period = left.number_input("Fenêtre (j)", 1, 305, key="period", disabled=not uses_period)
    top = right.number_input("Top N", 1, len(tickers), key="top", disabled=signal == "all",
                             help="Maximum d'actifs. Pour un modèle sans limite, tous sont retenus.")
    cap = st.slider("Poids maximal à l’ordre (%)", 1, 100, key="cap")
    frequency = st.selectbox("Rééquilibrage", list(FREQUENCIES), format_func=lambda k: FREQUENCIES[k],
                             key="frequency")
    if not size:
        raise ConfigurationError("Sélectionne au moins une crypto dans « Personnaliser la stratégie ».")
    # Le signal sur L jours requiert L+1 cours strictement avant l'achat.
    if dates and uses_period and period >= (dates[0] - date(2026, 1, 29)).days:
        raise ConfigurationError("Historique insuffisant : raccourcis la fenêtre ou décale le début du test.")

    strategy: dict = {"signal": signal, "weighting": weighting, "min_history": 31}
    if uses_period:
        strategy["period"] = period
    if signal != "all":
        strategy["top_n"] = min(top, size)
    if cap < 100:
        strategy["max_weight"] = cap / 100
    count = strategy.get("top_n", size)
    if cap * count < 100:
        raise ConfigurationError(f"Plafond impossible : {count} × {cap} % ne suffit pas pour investir 100 %.")
    st.caption(f"Sélection : {count} sur {size} · Calcul automatique")
    return universe, strategy, frequency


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
    if allocations:
        mark = alt.MarkDef(type="area", interpolate="step-after")
        dash = alt.Undefined
        colors = alt.Scale(scheme="tableau20")
        description = "Poids quotidiens par actif. Le curseur donne les valeurs détaillées à chaque clôture."
    else:
        names = list(frame.columns)
        mark = alt.MarkDef(type="line", strokeWidth=2)
        dash = alt.StrokeDash("Série:N", scale=alt.Scale(domain=names, range=[[1, 0], [7, 4], [2, 3]]))
        colors = alt.Scale(domain=names, range=["#008675", "#B44D12", "#385B9B"])
        description = label + " à la fin : " + " ; ".join(
            f"{name} : {number(frame[name].iloc[-1])}" for name in names)
    plot = alt.Chart(data, mark=mark, height=300).encode(
        strokeDash=dash,
        x=alt.X("Date:T", title=None, axis=alt.Axis(format="%d/%m", tickCount=8, labelOverlap=True)),
        y=alt.Y("Valeur:Q", title=label, stack="zero" if allocations else None,
                scale=alt.Scale(zero=allocations)),
        color=alt.Color("Série:N", scale=colors, legend=alt.Legend(title=None, orient="bottom", columns=6 if allocations else 3)),
        tooltip=[alt.Tooltip("Date:T", format="%d/%m/%Y"), "Série:N",
                 alt.Tooltip("Valeur:Q", title=label, format=".3f")],
    )
    st.altair_chart(plot, width="stretch", alt=description)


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
    st.header(title)
    st.caption(f"{rule} · Frais : {number(config['fee_rate'], True)} par transaction")
    stats = net.metrics
    final = net.initial_value * (1 + stats["total_return"])
    spread = 100 * (stats["total_return"] - base.metrics["total_return"])
    cols = st.columns(4)
    cols[0].metric("Rendement net", number(stats["total_return"], True), border=True)
    cols[1].metric("Capital final · USDT", f"{final:,.2f}".replace(",", " ").replace(".", ","), border=True)
    cols[2].metric("Recul maximal", number(stats["max_drawdown"], True), border=True)
    cols[3].metric("Sharpe annualisé", number(stats["sharpe"]), border=True)
    st.markdown(f"**{reference}** : {number(base.metrics['total_return'], True)} net "
                f" · Écart : **{number(spread)} points**")
    result_tabs(results, reference, tickers)
    st.caption("Binance et CoinGecko · Univers au 26/12/2026, après la période : biais de survivance possible.")
    with st.expander("Méthode et configuration"):
        if strategy["signal"] == "smart_momentum":
            st.markdown("Smart Momentum divise le rendement par la volatilité quotidienne. À perte égale, "
                        "un actif plus volatil obtient un score moins négatif.")
        st.caption("Actifs valorisés en USDT · Taux sans risque nul · Année de 365 jours.")
        st.json({"stratégie": config, "référence": benchmark}, expanded=1)
    with st.container(horizontal=True):
        st.download_button("CSV et configurations", lambda: archive(results, config, benchmark),
                           "backtest.zip", "application/zip", icon=":material/download:", on_click="ignore")
        st.download_button("Bilan PDF", lambda: lab_pdf(results, title, rule, reference, config["fee_rate"]),
                           "bilan.pdf", "application/pdf", icon=":material/picture_as_pdf:", on_click="ignore")


@st.fragment
def result_tabs(results, reference, tickers):
    """Changer de vue ou de clôture sans relancer les trois simulations."""
    net, gross, _ = results
    days = list(net.track_record)
    perf, positions, costs = st.tabs(["Performance", "Allocations", "Frais et indicateurs"],
                                     key="view", on_change="rerun")
    labels = ["Stratégie nette", "Stratégie brute", f"Réf. · {reference}"]
    if perf.open:
        mode = perf.segmented_control("Affichage", ["Base 100", "Drawdown (%)", "Capital (USDT)"],
                                      default="Base 100", required=True, label_visibility="collapsed",
                                      key="mode", persist_state="page")
        series = {}
        for label, result in zip(labels, results):
            values = list(result.track_record.values())
            if mode == "Drawdown (%)":
                values = [100 * value for value in drawdowns(values)]
            elif mode == "Capital (USDT)":
                values = [value * result.initial_value / 100 for value in values]
            series[label] = values
        frame = pd.DataFrame(series, index=pd.to_datetime(days))
        with perf:
            chart(frame, mode)
            st.caption(f"{days[0]:%d/%m/%Y} – {days[-1]:%d/%m/%Y} · {len(days)-1} rendements · "
                       "Même taux de frais pour la référence.")
    if positions.open:
        weights = pd.DataFrame.from_dict(net.effective_weights, orient="index").fillna(0).rename(columns=tickers)
        weights.index = pd.to_datetime(weights.index)
        with positions:
            chart(weights * 100, "Poids effectifs (%)", allocations=True)
        day = positions.select_slider("Clôture à examiner", days, value=days[-1],
                                      format_func=lambda d: d.strftime("%d/%m"))
        order = max(d for d in net.target_weights if d <= day)
        comparison = pd.DataFrame({f"Cible du {order:%d/%m}": net.target_weights[order],
                                   f"Poids du {day:%d/%m}": net.effective_weights[day]}).rename(index=tickers)
        positions.dataframe(comparison.map(lambda v: number(v, True)),
                            alt="Poids effectifs à la clôture choisie et cibles du dernier ordre.")
    if costs.open:
        costs.subheader(f"{number(sum(net.fees.values()))} USDT de commissions")
        impact = gross.metrics["total_return"] - net.metrics["total_return"]
        costs.markdown(f"Écart brut – net : **{number(impact * 100)} points**. Les frais réduisent les sommes réinvesties.")
        metrics = pd.DataFrame({label: [number(v, key != "sharpe") for key, v in r.metrics.items()]
                                for label, r in zip(labels, results)},
                               index=["Rendement", "Rendement annualisé", "Volatilité annualisée", "Sharpe", "Recul maximal"])
        costs.table(metrics, alt="Rendement, risque et Sharpe avant et après frais, comparés à la référence.")
        if net.fees:
            costs.dataframe([{"Ordre": d, "Frais (USDT)": round(f, 6)} for d, f in net.fees.items()],
                            hide_index=True, alt="Commissions en USDT par date d'ordre, entrée incluse.")
        costs.caption("Achat initial inclus dans le premier rendement. Pas de vente forcée à la fin, ni de glissement.")


def main():
    st.set_page_config(page_title="Laboratoire crypto", layout="wide", initial_sidebar_state="expanded")
    try:
        pairs = CSVSource(STUDY_DATA).get_universe()
        tickers = {coin: symbol.removesuffix("USDT") for coin, symbol in pairs.items()}
        with st.sidebar:
            config, benchmark, reference = controls(tickers)
        dashboard(config, benchmark, reference, tickers)
    except ConfigurationError as error:
        st.warning(str(error))
    except BacktestError as error:
        st.error(str(error))


if __name__ == "__main__":
    main()
