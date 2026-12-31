# Backtesting de stratégies crypto en Python

Ce framework compare six stratégies sur 20 cryptomonnaies cotées en USDT sur Binance,
du **1er mars au 30 novembre 2026**. Les portefeuilles sont entièrement investis,
sans emprunt ni vente à découvert.

[Rapport graphique (PDF)](outputs/study_2026/etude_2026.pdf) · [Résultats non arrondis (CSV)](outputs/study_2026/comparaison.csv)

## Installation et exécution

Depuis la racine du projet, avec Python 3.12 :

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Sous Windows PowerShell, utiliser `py -3.12 -m venv .venv` puis `.venv\Scripts\Activate.ps1`.
Après installation, l'étude, l'interface et les tests fonctionnent **hors ligne**.

| Commande | Résultat |
|---|---|
| `python main.py` ou `python main.py --study` | Compare les six stratégies et régénère le rapport, les graphiques PNG et les CSV dans [outputs/study_2026](outputs/study_2026/). |
| `python -m streamlit run app.py` | Permet de modifier les dates, les actifs, les règles, les frais et la référence, puis d'exporter la comparaison en PDF ou ZIP. |
| `python -m pytest -q` | Vérifie les calculs, les données, les six scénarios et l'interface. Les requêtes API sont simulées. |

Le petit jeu [data/example](data/example/) sert à vérifier les calculs des tests à la main
(`python main.py --example`). Ses prix fictifs ne sont jamais utilisés dans l'étude.

## Résultats

Chaque indice part de 100. Les 275 clôtures donnent 274 rendements quotidiens.
Les stratégies sont rééquilibrées le premier jour du mois, sauf Bitcoin, acheté puis conservé.
Les frais et le taux sans risque sont nuls dans cette comparaison.

| Stratégie | Règle de portefeuille | Rendement total | Volatilité annualisée | Sharpe | Drawdown maximal |
|---|---|---:|---:|---:|---:|
| Bitcoin | 100 % BTC | −9,37 % | 39,66 % | −0,13 | −31,94 % |
| Top 10 plafonné | Dix plus grandes capitalisations du panier, pondérées par capitalisation, plafond de 20 % | −14,75 % | 42,35 % | −0,29 | −36,20 % |
| Top 10 équipondéré | Même sélection, 10 % par actif | −15,19 % | 44,65 % | −0,27 | −37,21 % |
| Momentum | Cinq meilleurs rendements sur 30 jours, 20 % par actif | +41,72 % | 63,30 % | 1,05 | −38,05 % |
| Faible volatilité | Cinq volatilités les plus faibles sur 30 jours, poids inverses à la volatilité | −13,86 % | 32,99 % | −0,44 | −35,44 % |
| DeFi | Six actifs du thème, pondérés par capitalisation, plafond de 30 % | +10,59 % | 68,47 % | 0,54 | −47,85 % |

Le momentum obtient le meilleur rendement et le meilleur Sharpe, mais son indice
passe de 226 le 5 octobre à 140 le 24 novembre. À l'inverse, la stratégie faible
volatilité réduit la dispersion des rendements par rapport à Bitcoin sans réduire
la perte maximale. Les deux Top 10 détiennent les mêmes actifs à chaque ordre :
leur écart de 0,43 point avant arrondi vient de la pondération.

## Configurer un scénario

[run_backtest](backtesting/engine.py) reçoit un dictionnaire et renvoie un
[BacktestResult](backtesting/results.py). Exemple reproduisant le Top 10 plafonné :

```python
from backtesting import run_backtest

config = {
    "start_date": "2026-03-01",
    "end_date": "2026-11-30",
    "source": "csv",
    "data_dir": "data/study_2026",
    "universe": {"type": "market", "strict_history": True},
    "strategy": {
        "signal": "market_cap", "top_n": 10, "min_history": 31,
        "weighting": "market_cap", "max_weight": 0.20,
    },
    "rebalance": "monthly",
    "initial_value": 100,
    "risk_free_rate": 0.0,
    "fee_rate": 0.0,
}
result = run_backtest(config)
print(result)
result.export_csv("outputs/mon_indice")
```

Les dates sont inclusives. Pour changer de stratégie, remplacer les composantes
du dictionnaire, sans modifier le moteur :

```python
# Les trois plus grandes capitalisations DeFi, à poids égaux.
defi = run_backtest(config | {
    "universe": {"type": "thematic", "category": "decentralized-finance-defi"},
    "strategy": {"signal": "market_cap", "top_n": 3, "weighting": "equal"},
})

# Momentum sur 30 jours, pondéré par l'inverse de la volatilité.
momentum = run_backtest(config | {
    "strategy": {"signal": "momentum", "period": 30, "top_n": 5,
                 "weighting": "inverse_volatility"},
})
```

| Paramètre | Valeurs et conventions |
|---|---|
| `universe` | `market` avec une liste facultative `assets` d'identifiants CoinGecko, ou `thematic` avec `category`. |
| `strategy.signal` | `all` (sans classement), `market_cap`, `momentum`, `volatility` (risques les plus faibles) ou `smart_momentum`. |
| `strategy.top_n` | Nombre maximal d'actifs après classement. Omettre pour conserver tous les actifs admissibles. Incompatible avec `all`. |
| `strategy.period` | Fenêtre du signal et de la pondération en jours (30 par défaut). |
| `strategy.min_history` | Nombre minimal de clôtures antérieures, en plus du respect de la fenêtre nécessaire au calcul. |
| `strategy.weighting` | `equal`, `market_cap` ou `inverse_volatility`. |
| `strategy.max_weight` | Plafond à l'ordre, entre 0 exclu et 1 inclus. Le surplus est redistribué au prorata jusqu'au respect de la limite. |
| `rebalance` | `once`, `daily`, `weekly` (tous les sept jours) ou `monthly` (par défaut). |
| `initial_value` | Capital initial en USDT, 100 par défaut. L'indice reste en base 100. |
| `risk_free_rate`, `fee_rate` | Taux annuel sans risque et frais par achat ou vente, en fractions décimales, nuls par défaut. |

## Données et limites

Les [CSV de l'étude](data/study_2026/) contiennent 6 120 clôtures Binance en USDT
du 29 janvier au 30 novembre et 5 500 capitalisations CoinGecko en USD du 28 février
au 29 novembre. Les 31 clôtures précédant le 1er mars permettent de calculer
30 rendements sans inclure la période de préparation dans la performance.

- **Décision à J.** Les signaux utilisent les cours jusqu'à J−1 et les capitalisations
  de J−1 (à 00:00 UTC dans l'archive). Les positions sont ajustées à la clôture J.
  Elles participent au rendement suivant. Entre deux ordres, les quantités restent
  fixes : les poids effectifs peuvent dépasser les plafonds.
- **Historique incomplet.** Un actif entre au premier ordre où il possède assez de
  clôtures. Une donnée requise manquante après le début de cotation lève une
  `DataError`, sans interpolation. `strict_history` refuse les débuts de cotation
  non vérifiés.
- **Biais de survivance.** Les 20 paires et les six membres DeFi ont été relevés
  le 26 décembre 2026, après l'étude. Des actifs retirés peuvent manquer et les
  catégories ont pu changer. Le classement porte sur ce panier fixe, pas sur tout
  Binance à chaque date. Dans `universe`, `require_prior_snapshot=True` refuse
  une archive non datée ou non antérieure au départ, donc celle-ci.

### Collecte par API

La [source API](backtesting/data.py) utilise les paires et catégories CoinGecko,
les capitalisations historiques de CoinGecko et les clôtures Binance.
Cet exemple nécessite une connexion, sans clé, puis rejoue les CSV sauvegardés :

```python
from datetime import UTC, datetime, timedelta
from backtesting import run_backtest

end = datetime.now(UTC).date() - timedelta(days=2)
params = {
    "source": "api",
    "start_date": str(end - timedelta(days=6)),
    "end_date": str(end),
    "universe": {"type": "market", "assets": ["bitcoin", "ethereum"]},
    "strategy": {"signal": "market_cap", "weighting": "market_cap"},
    "rebalance": "daily",
}
live = run_backtest(params)
replay = run_backtest(params | {"source": "csv", "data_dir": live.data_dir})
assert live == replay
```

Les collectes réussies sont enregistrées dans un nouveau dossier sous
`data/downloads/` ou dans un `data_dir` vide. Le décorateur `rate_limited`
espace les appels CoinGecko de 12 secondes par processus. Le quota reste partagé
par adresse IP. Les erreurs API et les demandes de capitalisations au-delà des
365 jours disponibles lèvent une `DataError`. Aucune capitalisation actuelle
ne remplace une observation historique.

## Calculs et exports

Chaque scénario exporte l'indice et la valeur (`track_record.csv`), les poids
cibles aux ordres (`target_weights.csv`), les poids quotidiens après ordres
(`effective_weights.csv`) et les cinq indicateurs (`metrics.csv`).

- **Rendement total** : valeur finale divisée par la valeur initiale, moins 1.
  Sur n rendements quotidiens, le taux annualisé vaut `(1 + rendement total) ** (365/n) - 1`.
- **Volatilité annualisée** : écart-type échantillonnal des rendements simples × √365.
- **Sharpe** : moyenne des rendements quotidiens moins le taux journalier
  `(1 + risk_free_rate) ** (1/365) - 1`, divisée par la volatilité quotidienne,
  puis multipliée par √365. Le ratio est indéfini si la volatilité est nulle.
- **Drawdown maximal** : minimum de `valeur / plus haut atteint jusque-là - 1`.

Dans [Streamlit](app.py), le signal Smart Momentum divise le rendement cumulé
par la volatilité quotidienne de la fenêtre. Ce n'est pas le ratio de Sharpe.
Les frais par défaut de l'interface sont de 0,10 % (`fee_rate=0.001`).
À l'entrée, le montant investi est `capital / (1 + fee_rate)`. Ensuite, le
[portefeuille](backtesting/portfolio.py) calcule par dichotomie le capital net
qui finance les positions et les commissions sur les montants réellement échangés.
Sans liquidation finale ni glissement de prix, le momentum passe de +41,72 % brut
à +40,06 % net, contre +16,28 % brut et +14,90 % net pour Smart Momentum.

## Architecture

```mermaid
classDiagram
    DataSource <|-- CSVSource
    DataSource <|-- APISource
    BacktestEngine --> DataSource
    BacktestEngine --> Strategy
    Strategy *-- Signal
    Strategy *-- TopN
    Strategy *-- Weighting
    Strategy o-- Constraint
    BacktestEngine ..> Portfolio : crée
    BacktestEngine ..> BacktestResult : renvoie
```

Le [moteur](backtesting/engine.py) fixe les dates de décision. La
[stratégie](backtesting/strategy.py) classe les actifs, sélectionne les titres
et applique la pondération puis les contraintes. Le portefeuille conserve les
quantités. Cette séparation permet de remplacer la source ou la règle de calcul
sans réécrire la simulation.

Pour ajouter un signal, hériter de [Signal](backtesting/signals.py), définir
`lookback` et `score`, puis enregistrer le constructeur dans `SIGNALS`.
Les registres `WEIGHTINGS` et `CONSTRAINTS` suivent le même principe.
Un [test d'extension](tests/test_engine.py) illustre cette démarche.
