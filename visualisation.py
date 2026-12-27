"""Figures 16:9 de l'étude 2026, directement exportables sans interface graphique."""

from io import BytesIO
from statistics import mean

from matplotlib import dates, ticker
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from backtesting.results import drawdowns

INK = "#162C40"
MUTED = "#506678"
GRID = "#DDE5E8"
TEAL = "#006D65"
STYLES = {
    "bitcoin": ("Bitcoin", "#24344D"),
    "top10_cap": ("Top 10 plafonné", "#236BB7"),
    "top10_equal": ("Top 10 équipondéré", "#AE6196"),
    "momentum": ("Momentum", "#008675"),
    "low_vol": ("Faible volatilité", "#7751C6"),
    "defi": ("DeFi", "#D15C1B"),
}
RULES = {
    "top10_cap": "Les dix plus fortes capitalisations, pondérées par taille et plafonnées à 20 % à chaque ordre.",
    "top10_equal": "Les mêmes dix actifs que dans le Top 10 plafonné, ramenés à 10 % chacun à chaque ordre.",
    "momentum": "Les cinq meilleurs rendements sur 30 jours, à 20 % chacun à chaque ordre.",
    "low_vol": "Les cinq volatilités les plus faibles sur 30 jours, pondérées à l’inverse de leur volatilité.",
    "defi": "Six actifs DeFi pondérés par capitalisation, avec un plafond de 30 % à chaque ordre.",
}
MONTHS = ["Mars", "Avril", "Mai", "Juin", "Juil.", "Août", "Sept.", "Oct.", "Nov."]


def number(value, percent=False):
    if value is None:
        return "n.d."
    text = f"{value * 100:.2f} %" if percent else f"{value:.2f}"
    return text.replace(".", ",").replace("-", "−")


def page(title, subtitle):
    fig = Figure(figsize=(16, 9), facecolor="white")
    fig.text(.05, .93, "ÉTUDE CRYPTO    /    20 ACTIFS", size=12, weight="bold", color=TEAL)
    fig.text(.95, .93, "1ᵉʳ mars – 30 novembre 2026", ha="right", size=13, color=MUTED)
    fig.text(.05, .845, title, size=29, weight="bold", color=INK)
    fig.text(.05, .79, subtitle, size=14, color=MUTED)
    fig.text(.05, .042, "Binance et CoinGecko   •   Univers fixe observé le 26/12/2026",
             size=11, color=MUTED)
    fig.text(.95, .042, "En USDT, hors frais et glissement", ha="right", size=11, color=MUTED)
    return fig


def calendar(ax, days):
    ax.set_xticks([d for d in days if d.day == 1], MONTHS)
    ax.tick_params(length=0, pad=9, labelsize=12, colors=MUTED)
    ax.spines[:].set_visible(False)


def curves(results, drawdown=False):
    if drawdown:
        fig = page("Recul depuis le dernier sommet",
                   "Un retour à 0 % indique que le portefeuille a retrouvé ou dépassé son sommet.")
        metric, heading = "max_drawdown", "Pire recul et date du creux"
    else:
        fig = page("Évolution des six portefeuilles",
                   "Base 100 à la première clôture. Achat et conservation du bitcoin ; rééquilibrage mensuel des cinq autres portefeuilles.")
        metric, heading = "total_return", "Rendement et indice final"

    ax = fig.add_axes([.09, .16, .60, .55])
    days = list(results["bitcoin"].track_record)
    calendar(ax, days)
    ax.set_xlim(days[0], days[-1])
    ax.grid(axis="y", color=GRID)
    ax.axhline(0 if drawdown else 100, color=MUTED, lw=1, ls="--")
    if drawdown:
        ax.yaxis.set_major_formatter(ticker.PercentFormatter(1, decimals=0))

    fig.text(.73, .71, heading, size=13, color=MUTED, weight="bold")
    ordered = sorted(results, key=lambda key: results[key].metrics[metric], reverse=True)
    for i, key in enumerate(ordered):
        label, color = STYLES[key]
        result = results[key]
        levels = [result.track_record[d] for d in days]
        values = drawdowns(levels) if drawdown else levels
        style = "--" if key == "top10_equal" else "-"
        ax.plot(days, values, color=color, lw=1.7, ls=style)
        point = values.index(min(values)) if drawdown else -1
        ax.scatter(days[point], values[point], s=40, color=color, edgecolor="white",
                   linewidth=.8, clip_on=False, zorder=4)
        y = .645 - i * .092
        fig.text(.73, y, label, size=14, color=color, weight="bold")
        fig.text(.73, y - .035, number(result.metrics[metric], True), size=14, color=INK)
        detail = days[point].strftime("%d/%m") if drawdown else number(levels[-1])
        fig.text(.95, y - .035, detail, size=13, color=MUTED, ha="right")
    if drawdown:
        ax.set_ylim(top=0)
    return fig


def metric_table(results):
    fig = page("Rendement et risque",
               "275 clôtures et 274 rendements quotidiens. Taux sans risque nul, annualisation sur 365 jours.")
    columns = [
        ("total_return", "Rendement\ntotal"),
        ("annualized_return", "Rendement\nannualisé"),
        ("annualized_volatility", "Volatilité\nannualisée"),
        ("sharpe", "Ratio de\nSharpe"),
        ("max_drawdown", "Recul\nmaximal"),
    ]
    fig.text(.065, .66, "Stratégie", size=14, weight="bold", color=MUTED)
    for j, (metric, label) in enumerate(columns):
        fig.text(.415 + .13 * j, .66, label, size=13, weight="bold", ha="right", color=MUTED)
    ordered = sorted(results, key=lambda key: results[key].metrics["total_return"], reverse=True)
    for i, key in enumerate(ordered):
        y = .596 - .079 * i
        if i % 2 == 0:
            fig.add_artist(Rectangle((.05, y - .039), .9, .078, color="#F1F5F6", zorder=-1))
        name, color = STYLES[key]
        fig.text(.065, y, name, size=15, color=color, weight="bold", va="center")
        for j, (metric, _) in enumerate(columns):
            value = results[key].metrics[metric]
            fig.text(.415 + .13 * j, y, number(value, metric != "sharpe"),
                     ha="right", va="center", size=15, color=INK,
                     weight="bold" if metric == "total_return" else "normal")
    fig.text(.065, .10, "Le rendement annualisé extrapole les neuf mois observés ; il ne constitue pas une prévision.",
             color=MUTED, size=12)
    return fig


def allocation(key, result, tickers):
    name, color = STYLES[key]
    fig = page(f"Allocation quotidienne  /  {name}", RULES[key])
    fig.text(.105, .092, "Poids effectifs après les ordres. En blanc : actif absent, compté à 0 % dans la moyenne.",
             color=MUTED, size=12)
    history = result.effective_weights
    days = list(history)
    held = set().union(*history.values())
    weights = {a: [row.get(a, 0) for row in history.values()] for a in held}
    assets = sorted(held, key=lambda a: (-mean(weights[a]), a))
    ax = fig.add_axes([.105, .16, .647, .53])
    calendar(ax, days)
    ax.set_yticks(range(len(assets)), [tickers[a] for a in assets])
    # Une colonne par jour, avec les mêmes bornes de couleur pour les cinq panneaux.
    palette = LinearSegmentedColormap.from_list("poids", ["#D8EFED", "#3BABA1", "#003F49"])
    palette = palette.with_extremes(under="white")
    values = [weights[a] for a in assets]
    bounds = (dates.date2num(days[0]) - .5, dates.date2num(days[-1]) + .5, len(assets) - .5, -.5)
    image = ax.imshow(values, aspect="auto", interpolation="nearest", extent=bounds,
                      cmap=palette, vmin=1e-10, vmax=.50)
    for i in range(len(assets) + 1):
        ax.axhline(i - .5, color=GRID, lw=.8)
    for day in result.target_weights:
        ax.axvline(dates.date2num(day) - .5, color=GRID, lw=.8)

    scale = fig.add_axes([.105, .72, .29, .016])
    fig.colorbar(image, cax=scale, orientation="horizontal", ticks=[.1, .2, .3, .4, .5],
                 format=ticker.PercentFormatter(1, decimals=0))
    scale.tick_params(length=0, colors=MUTED, labelsize=10, pad=2)
    scale.spines[:].set_visible(False)
    for x, label in [(.845, "Moyenne"), (.945, "30 nov.")]:
        fig.text(x, .708, label, size=12, color=MUTED, weight="bold", ha="right")
    for i, row in enumerate(values):
        y = .69 - .53 * (i + .5) / len(assets)
        fig.text(.845, y, number(mean(row), True), color=INK, size=12, ha="right", va="center")
        final = number(row[-1], True) if row[-1] else "—"
        fig.text(.945, y, final, color=color, size=12, weight="bold", ha="right", va="center")
    return fig


def create_report(results, tickers, folder):
    # Éviter qu'une nouvelle exécution modifie le PDF versionné à cause de l'horodatage.
    with PdfPages(folder / "etude_2026.pdf", metadata={"CreationDate": None}) as pdf:
        def save(fig, name):
            pdf.savefig(fig)
            fig.savefig(folder / f"{name}.png", dpi=150)

        save(metric_table(results), "comparaison")
        save(curves(results), "performances")
        save(curves(results, drawdown=True), "drawdowns")
        # Le témoin reste investi à 100 % en BTC pendant toute l'étude.
        for key, result in results.items():
            if key != "bitcoin":
                save(allocation(key, result, tickers), f"allocation_{key}")


def lab_pdf(results, title, rule, reference, fee_rate):
    """Bilan d'une simulation interactive, distinct du rapport fixe à six scénarios."""
    net, gross, benchmark = results
    days = list(net.track_record)
    fig = Figure(figsize=(13, 8), facecolor="white")
    fig.text(.07, .93, "LABORATOIRE CRYPTO    /    SIMULATION", color=TEAL, weight="bold")
    fig.text(.94, .93, f"{days[0]:%d/%m/%Y} – {days[-1]:%d/%m/%Y}", ha="right", color=MUTED)
    fig.text(.07, .855, title, color=INK, size=24, weight="bold")
    fig.text(.07, .81, rule, color=MUTED, size=13)
    fig.text(.07, .765, f"Capital : {net.initial_value} USDT    •    Frais : {number(fee_rate, True)} par transaction"
             f"    •    Commissions : {number(sum(net.fees.values()))} USDT", color=INK, size=11)
    for x, label in zip([.07, .42, .61, .75, .93],
                        ["Indice en base 100", "Rendement", "Vol. annualisée", "Sharpe", "Recul maximal"]):
        fig.text(x, .325, label, ha="left" if x == .07 else "right", color=MUTED, weight="bold")
    ax = fig.add_axes([.075, .415, .86, .30])
    ax.set_xlim(days[0], days[-1])
    ax.set_xticks(days if len(days) <= 9 else [days[round(i * (len(days) - 1) / 8)] for i in range(9)])
    ax.xaxis.set_major_formatter(dates.DateFormatter("%d/%m"))
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, colors=MUTED, pad=6)
    ax.grid(axis="y", color=GRID)
    rows = [(net, "Stratégie nette", TEAL, "-"), (gross, "Stratégie brute", "#BD591D", "--"),
            (benchmark, "Réf. : " + reference, "#385B9B", ":")]
    for i, (result, name, color, style) in enumerate(rows):
        ax.plot(days, list(result.track_record.values()), color=color, ls=style, lw=2)
        y = .275 - .05 * i
        fig.text(.07, y, name, color=color, weight="bold", size=11)
        for x, key in zip([.42, .61, .75, .93],
                          ["total_return", "annualized_volatility", "sharpe", "max_drawdown"]):
            fig.text(x, y, number(result.metrics[key], key != "sharpe"), color=INK, ha="right", size=11)
    fig.text(.07, .09, "Entrée incluse, sans liquidation finale ni glissement. Référence au même tarif. "
             "Taux sans risque nul, base 365 jours.", color=MUTED)
    fig.text(.07, .055, "Binance et CoinGecko · Univers fixe observé le 26/12/2026 : biais de survivance possible.",
             color=MUTED)
    stream = BytesIO()
    fig.savefig(stream, format="pdf", metadata={"CreationDate": None})
    return stream.getvalue()
