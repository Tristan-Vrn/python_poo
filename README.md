# Backtesting de stratégies crypto en Python

Le moteur simule un portefeuille de cryptomonnaies à partir de clôtures quotidiennes.
Les stratégies sont acheteuses uniquement, sans emprunt, frais ni glissement de prix.
Le projet utilise la bibliothèque standard pour les calculs, les dates et les CSV.

## Premier essai hors ligne

Depuis la racine du dépôt avec Python 3.12, exécuter les commandes suivantes.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
python -m pytest -q
```

Sous Windows PowerShell, activer l'environnement avec `.venv\Scripts\Activate.ps1`.
Les tests utilisent des fichiers temporaires et des réponses HTTP simulées.

Les cours de `data/example` sont **fictifs**. Le portefeuille achète initialement
0,5 BTC et 0,5 ETH à 100 USDT chacun. La deuxième journée, le BTC vaut 110.
Le portefeuille vaut donc 55 + 50 = 105. Revenir à 50/50 donne 52,50 USDT
par actif. La hausse de 10 % de l'ETH le lendemain rapporte alors 5,25 USDT.

| Clôture UTC | BTC | ETH | Achat initial seul | Rééquilibrage quotidien |
|---|---:|---:|---:|---:|
| 1 janvier 2026 | 100 | 100 | 100 | 100 |
| 2 janvier 2026 | 110 | 100 | 105 | 105 |
| 3 janvier 2026 | 110 | 110 | 110 | 110,25 |

Le rendement quotidien de la dernière colonne est deux fois 5 %. Sur deux jours,
l'annualisation extrapole cette hausse sur 365 jours et donne un chiffre extrême.
La volatilité est nulle et le ratio de Sharpe est indéfini.

## Lancer un scénario

La fonction publique `run_backtest(config)` reçoit un dictionnaire et renvoie un
`BacktestResult`. Cet exemple reproduit la colonne « Achat initial seul ».

```python
from backtesting import run_backtest

config = {
    "start_date": "2026-01-01",
    "end_date": "2026-01-03",
    "initial_value": 100,
    "risk_free_rate": 0.0,
    "source": "csv",
    "data_dir": "data/example",
    "universe": {"type": "market", "assets": ["bitcoin", "ethereum"]},
    "strategy": {"signal": "all", "weighting": "equal"},
    "rebalance": "once",
}
result = run_backtest(config)
print(result)
result.export_csv("outputs/achat_initial")
```

Les dates sont obligatoires et inclusives. Les valeurs par défaut sont un capital
de 100, un taux annuel de 0, les CSV de démonstration, l'univers entier,
tous les actifs à poids égaux et un rééquilibrage mensuel.

- `rebalance` accepte `once`, `daily`, `weekly` (tous les sept jours depuis le début)
  ou `monthly` (le premier jour du mois). L'achat initial a toujours lieu le premier jour du test.
- `universe` accepte `market` avec une liste facultative d'identifiants CoinGecko
  ou `thematic` avec un identifiant `category`. Les thèmes proviennent de
  `/coins/categories/list`. Le thème `example` existe uniquement dans les données fictives.
- `signal` accepte `all`, `market_cap`, `momentum` ou `volatility`. Le classement
  privilégie les plus grosses capitalisations, les plus fortes hausses ou les risques
  les plus faibles. Les égalités sont départagées par identifiant alphabétique.
- `top_n` conserve au maximum N actifs admissibles. Omettre ce champ pour les garder tous.
- `weighting` accepte `equal`, `market_cap` ou `inverse_volatility`.
  La fenêtre `period` commune au signal et à la pondération vaut 30 jours par défaut.
- `max_weight` est une fraction de 0 exclu à 1 inclus. Après plafonnement,
  le surplus est redistribué au prorata des autres poids jusqu'à respecter la limite.
  Le plafond porte sur les poids cibles. Les poids effectifs peuvent dériver.

### Combiner les composants

Réutiliser le dictionnaire précédent pour tester les trois familles sur les mêmes CSV.

```python
marche = run_backtest(config | {
    "strategy": {"signal": "market_cap", "top_n": 2,
                 "weighting": "market_cap", "max_weight": 0.7},
})
theme = run_backtest(config | {
    "universe": {"type": "thematic", "category": "example"},
    "strategy": {"signal": "market_cap", "top_n": 2, "weighting": "equal"},
})
quant = run_backtest(config | {
    "strategy": {"signal": "momentum", "period": 2, "top_n": 1, "weighting": "equal"},
})
risque = run_backtest(config | {
    "strategy": {"signal": "volatility", "period": 2, "top_n": 2,
                 "weighting": "inverse_volatility"},
})
```

## De l'API aux CSV

Cet exemple télécharge une semaine complète de prix et les capitalisations nécessaires,
puis rejoue le calcul hors ligne. Il nécessite un accès HTTPS à `api.binance.com`
et `api.coingecko.com`. Les appels publics utilisés ne nécessitent aucune clé.

```python
from datetime import UTC, datetime, timedelta
from backtesting import run_backtest

end = datetime.now(UTC).date() - timedelta(days=2)
config = {
    "source": "api",
    "start_date": str(end - timedelta(days=6)),
    "end_date": str(end),
    "universe": {"type": "market", "assets": ["bitcoin", "ethereum"]},
    "strategy": {"signal": "market_cap", "top_n": 2,
                 "weighting": "market_cap", "max_weight": 0.7},
    "rebalance": "daily",
}
live = run_backtest(config)
print(live.data_dir)
replay = run_backtest(config | {"source": "csv", "data_dir": live.data_dir})
assert live == replay
```

Chaque collecte utilise un nouveau dossier horodaté sous `data/downloads/` ou le
chemin choisi dans `data_dir`. Les fichiers existants sont protégés contre l'écrasement.
Le mode CSV attend les mêmes colonnes UTF-8 que celles du dossier de démonstration.

| Fichier | Colonnes | Rôle |
|---|---|---|
| `universe.csv` | `coin_id,symbol,category` | Une paire USDT par actif, catégorie vide ou thèmes séparés par `|` |
| `prices.csv` | `date,coin_id,close` | Clôture Binance en USDT par jour UTC |
| `market_caps.csv` | `date,coin_id,market_cap` | Capitalisation CoinGecko en USD si nécessaire |

Les tickers sont paginés par 100 et les membres d'un thème par 250. Le décorateur
`rate_limited` espace les appels CoinGecko de 12 secondes par instance. Le quota
est partagé par adresse IP. Un univers entier peut demander des heures et rencontrer
une limite du fournisseur. Commencer par une liste courte et conserver les CSV.
La bibliothèque Binance assure la pagination des bougies. Le mode thématique
enregistre uniquement la catégorie demandée. Pour étudier un autre thème, il faut
disposer des données correspondantes.

## Chronologie et limites

1. Charger les clôtures précédant le test. Un actif devient admissible après une
   clôture au minimum ou L + 1 clôtures pour calculer L rendements. Un actif coté
   plus tard peut entrer au prochain rééquilibrage après ce délai.
2. À la clôture du jour J, valoriser les quantités détenues. Pour la sélection et les
   poids, utiliser uniquement les clôtures jusqu'à J−1 et la dernière observation
   de capitalisation du jour J−1 UTC. Le momentum est le rendement sur L jours.
   La volatilité utilise l'écart-type échantillonnal des rendements simples.
3. Exécuter les ordres à la clôture J avec des quantités fractionnaires. Les nouvelles
   positions participent au rendement suivant. Enregistrer les poids effectifs après
   les ordres. Entre deux rééquilibrages, conserver les quantités.
4. Si la stratégie exige des capitalisations antérieures à la fenêtre API de 365 jours,
   fournir des CSV historiques ou choisir une période plus récente. Le moteur refuse
   de remplacer une valeur passée par la capitalisation actuelle.

**Biais de survivance.** La liste des paires et l'appartenance aux thèmes correspondent
à la date de collecte. Des actifs disparus peuvent manquer et les thèmes ont pu évoluer.
Le moteur utilise un univers fixe et ne reconstitue pas ses anciennes compositions.

Les erreurs dérivent de `BacktestError`. `DataError` signale une erreur d'API,
un fichier invalide, une capitalisation requise manquante ou un trou de cotation après
la première observation. `ConfigurationError` signale des paramètres invalides.
`StrategyError` couvre notamment un historique insuffisant pour tout l'univers,
une volatilité à inverser nulle ou un plafond impossible.

## Lire les résultats et le code

`python main.py` écrit quatre fichiers dans `outputs/`. Chaque nouvel export
dans le même dossier remplace ces quatre fichiers.

- `track_record.csv` donne l'indice en base 100 et la valeur pour le capital choisi.
- `target_weights.csv` contient les allocations aux dates de rééquilibrage.
- `effective_weights.csv` contient les poids quotidiens. Une position absente a un poids nul.
- `metrics.csv` donne le rendement total, le rendement composé annualisé,
  la volatilité annualisée, le ratio de Sharpe et le pire recul depuis un sommet.
  Le Sharpe soustrait le taux sans risque converti en taux journalier à la moyenne
  des rendements, divise par leur écart-type et multiplie par √365.
  Les mesures indéfinies valent `None` en Python et sont vides en CSV.

Pour suivre un calcul, commencer par `run_backtest` dans `engine.py`. Le moteur
reçoit une `DataSource` et une `Strategy`. Cette dernière compose un signal, une
sélection, une pondération et des contraintes. Pour ajouter un signal, hériter de
`Signal`, préciser le nombre de clôtures `lookback`, définir `score` et enregistrer
le constructeur dans `SIGNALS` de `strategy.py`. Les tables `WEIGHTINGS` et
`CONSTRAINTS` jouent le même rôle pour les autres composants. Le portefeuille
gère ses quantités en interne et la dataclass `BacktestResult` regroupe les sorties.
