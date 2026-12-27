# Backtesting de stratégies crypto en Python

**Étude 2026** · [Rapport graphique (PDF)](outputs/study_2026/etude_2026.pdf) ·
[Tableau des résultats](outputs/study_2026/comparaison.png) ·
[Audit de conformité, diagramme UML et analyse financière](ETUDE.md)

Le moteur simule un portefeuille de cryptomonnaies à partir de clôtures quotidiennes.
Les stratégies sont acheteuses uniquement, sans emprunt ni glissement de prix.
Les frais de transaction sont configurables, à zéro par défaut dans le moteur.
Le projet utilise la bibliothèque standard pour les calculs, les dates et les CSV.
Matplotlib produit les rapports. Le laboratoire interactif utilise Streamlit,
pandas et Altair pour l'affichage, sans changer les calculs du moteur.

**Que mesure le backtest ?** La performance d'une règle dans un **univers fixe**.
Le classement et les poids changent aux rééquilibrages, mais une liste de paires
téléchargée aujourd'hui ne reconstitue pas les marchés passés. La date de cette
photographie et les incertitudes de cotation sont affichées avec le résultat.

## Premier essai hors ligne

Depuis la racine du dépôt avec Python 3.12, exécuter les commandes suivantes.

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
python main.py --study
python -m pytest -q
```

Sous Windows PowerShell, activer l'environnement avec `.venv\Scripts\Activate.ps1`.
Sans option, le programme lance la démonstration fictive. Avec `--study`, il
rejoue les six stratégies sur les [données archivées](data/study_2026/) et crée
le rapport `outputs/study_2026/etude_2026.pdf`. Après installation, ni ces deux
commandes ni les tests ne nécessitent de clé API ou de connexion.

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

## Laboratoire interactif

Après installation des dépendances, depuis la racine du dépôt :

```bash
python -m streamlit run app.py --server.address 127.0.0.1
```

Ouvrir l'adresse locale affichée dans le terminal. Arrêter avec Ctrl+C.
[app.py](app.py) utilise uniquement les [CSV archivés](data/study_2026/) :
aucune clé, aucune nouvelle collecte, aucun ordre réel.

1. Partir de **Smart Momentum** ou d'un des six modèles de l'étude. Un changement
   de modèle réinitialise les règles, mais conserve les dates, le capital, les
   frais et la référence. Le calcul se met à jour à chaque modification.
2. Ouvrir **Personnaliser la stratégie** pour choisir le panier de 20 actifs,
   le thème DeFi ou une liste de cryptos.
   Régler le signal, le nombre maximal de titres, la fenêtre, la pondération,
   le plafond et la fréquence. Un plafond de 100 % signifie aucune contrainte.
   Exemple : DeFi, momentum 15 jours, Top 3, inverse de la volatilité, plafond
   40 %, tous les 7 jours. Trois titres à 30 % ne suffiraient pas à investir 100 %.
3. Comparer les courbes **nette, brute et de référence** en base 100, en USDT
   ou en drawdown. La référence conserve ses propres règles sur les mêmes dates,
   avec le même capital et les mêmes frais. Dans « Allocations », déplacer le
   curseur pour comparer cible et poids effectifs. « Frais et indicateurs »
   récapitule les cinq métriques et les commissions par date d'ordre.
4. Ouvrir **Méthode et configuration** pour expliquer les règles au jury.
   Télécharger un bilan PDF ou un ZIP de trois séries de quatre CSV et des deux
   configurations JSON. Depuis la racine, après extraction, passer le contenu
   de `strategie.json` lu avec `json.load` à `run_backtest` pour rejouer le net ;
   remplacer `fee_rate` par 0 pour le brut. Aucun export n'écrase le rapport fixe.

Les dates de simulation sont comprises entre le 1er mars et le 30 novembre 2026.
L'archive commence le 29 janvier pour les cours. Une fenêtre de L jours exige
L+1 clôtures antérieures ; au 1er mars, L vaut au maximum 30. L'interface garde
un seuil d'entrée de 31 clôtures minimum. Périodes plus longues : décaler le départ.

### Smart Momentum : que change le signal ?

[SmartMomentum](backtesting/signals.py) réutilise `Momentum` et `Volatility`.
Il divise le rendement composé de la fenêtre par l'écart-type échantillonnal
des rendements quotidiens sur la même fenêtre. **Ce n'est pas le Sharpe.**
Il faut au moins deux rendements et une volatilité non nulle, sinon la simulation
est refusée. Le classement reste relatif et entièrement investi. À rendement
négatif égal, une volatilité plus élevée rend le score moins négatif :
la règle ne garantit donc pas un portefeuille défensif.

Exemple reproductible (mêmes dates, 10 000 USDT, cinq actifs à poids égaux,
30 jours, rééquilibrage mensuel, taux sans risque nul, frais de 0,10 % par côté) :

| Signal | Brut | Net | Volatilité annualisée nette | Recul maximal net | Frais payés |
|---|---:|---:|---:|---:|---:|
| Momentum | +41,72 % | +40,06 % | 63,26 % | −38,15 % | 160,99 USDT |
| Smart Momentum | +16,28 % | +14,90 % | 59,00 % | −42,72 % | 153,60 USDT |

Le score ajusté réduit ici la volatilité, mais pas la perte maximale.
Cette variante a été conçue après l'étude initiale : on la compare sur les
mêmes données, sans prétendre à une validation indépendante.

### Comment le portefeuille paie les frais

Le champ de configuration **`fee_rate`** est un taux en fraction dans [0, 1[.
Dans l'interface, le même paramètre est exprimé en pourcentage :
**0,10 % correspond à 0,001 dans le code**. Le laboratoire démarre avec ce
taux illustratif, pas un tarif constaté. Le rapport `--study` reste à frais nuls.

- À l'entrée, avec un budget V et un taux f, le montant acheté est V / (1 + f).
  Avec 101 USDT et 1 %, on investit 100 et on paie 1. L'indice démarre à
  100 avant l'achat ; les frais sont prélevés immédiatement sur les quantités
  et apparaissent dans le premier rendement. Il faut donc deux clôtures avec frais.
- Ensuite, pour des positions courantes de valeur xᵢ et des cibles wᵢ, le
  [portefeuille](backtesting/portfolio.py) cherche le capital net N tel que
  `N + f × Σ |N × wᵢ − xᵢ| = V`. V est la valeur avant l'ordre à la clôture J.
  Chaque écart représente un achat ou une vente. Les sorties intégrales comptent,
  les lignes inchangées ne coûtent rien. Une dichotomie entre 0 et V convient :
  pour f < 1, le membre de gauche est strictement croissant.
- La valeur de J après rééquilibrage inclut les frais de J. Aucune liquidation
  n'est imposée à la fin. Les frais payés sont dans `result.fees` et dans la
  colonne `fee_usdt` de `track_record.csv` si le taux est non nul. Leur somme
  diffère en général de l'écart de richesse final : les montants prélevés
  ne participent plus aux hausses ni aux baisses suivantes.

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
- `signal` accepte `all`, `market_cap`, `momentum`, `smart_momentum` ou `volatility`. Le classement
  privilégie les plus grosses capitalisations, les plus fortes hausses ou les risques
  les plus faibles. Les égalités sont départagées par identifiant alphabétique.
- `top_n` conserve au maximum N actifs admissibles. Omettre ce champ pour les garder tous.
  Le signal `all` ne distingue pas les actifs : demander un top N avec ce signal
  est refusé pour éviter une sélection purement alphabétique.
- `strategy.min_history` impose un nombre minimal de clôtures passées (1 par défaut).
  L'exigence effective est le maximum de ce minimum et des besoins du signal et de la
  pondération. Ce paramètre ne change pas la durée de calcul du signal.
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
chemin choisi dans `data_dir` (absent ou vide). Le moteur écrit d'abord dans un dossier
temporaire voisin. Il ne rend la collecte disponible sous le nom demandé qu'après le
succès du backtest. En cas d'erreur, corriger la cause et relancer : pas de mélange
avec une tentative précédente. Un dossier non vide est refusé, pas écrasé.

Les fichiers sont en UTF-8. Les trois colonnes d'origine de l'univers restent acceptées.
Chaque nom de colonne doit être unique. Si une colonne facultative figure dans
l'en-tête, les lignes doivent inclure le champ correspondant, même vide.

| Fichier | Colonnes | Rôle |
|---|---|---|
| `universe.csv` | `coin_id,symbol,category` ; en option `snapshot_date,listed_on` | Paire USDT, thèmes séparés par `\|`, date de l'univers et première cotation vérifiée si nécessaire |
| `prices.csv` | `date,coin_id,close` | Clôture Binance en USDT par jour UTC |
| `market_caps.csv` | `date,coin_id,market_cap` | Capitalisation CoinGecko en USD si nécessaire |

Les tickers sont paginés par 100 et les membres d'un thème par 250. Le décorateur
`rate_limited` espace les appels CoinGecko de 12 secondes pour toutes les instances
du même processus (environ 5 appels/minute, selon le sujet). Le quota par IP reste
partagé avec les autres processus et machines : organiser **une collecte pour le groupe**.
Un refus HTTP 429 remonte en `DataError` ; attendre avant de relancer. La bibliothèque
Binance assure la pagination des bougies.
Avant le premier appel, le programme vérifie que la fin du test est une journée UTC
terminée et, si la stratégie utilise les capitalisations, que la veille du premier
ordre à 00:00 UTC est encore accessible dans la fenêtre de 365 jours. Cette limite
ne s'applique pas à la relecture d'une archive CSV.

## Étude 2026 : données réelles du 1er mars au 30 novembre

Le dossier [data/study_2026](data/study_2026/) est indépendant de l'exemple fictif.
Il contient **20 paires au comptant choisies avant les calculs**, sans stablecoin
parmi les actifs candidats. USDT est la devise de cotation. Il ne s'agit pas des
20 premières capitalisations historiques de Binance.

| Fichier | Couverture UTC par actif | Lignes hors en-tête |
|---|---|---:|
| [Univers](data/study_2026/universe.csv) | Paires et catégorie CoinGecko observées le 26/12/2026 ; première bougie journalière de chaque paire sur Binance | 20 |
| [Clôtures](data/study_2026/prices.csv) | Binance, USDT, du 29/01 au 30/11 inclus : 31 cours de préparation puis 275 cours d'étude | 6 120 |
| [Capitalisations](data/study_2026/market_caps.csv) | CoinGecko, USD, du 28/02 au 29/11 inclus : une observation à 00:00 UTC par jour | 5 500 |

Les 31 cours antérieurs au 1er mars donnent 30 rendements pour le premier signal.
Pour une décision en J, la capitalisation de J−1 est **celle de minuit UTC**,
pas celle de la clôture Binance de J−1. Par exemple, le 1er mars, le moteur
utilise la capitalisation du 28 février à 00:00 UTC et les cours jusqu'à la
clôture du 28 février. Il n'utilise pas la capitalisation du 1er mars.

Le paramètre de collecte `universe.tag_category` étiquette les membres du thème
sans retirer les autres actifs. Dans cet échantillon, CoinGecko classe **AAVE,
ENA, INJ, LINK, ONDO et UNI** dans `decentralized-finance-defi`. C'est la
composition observée après la période, pas une preuve d'appartenance passée.
Conserver cet instantané pour reproduire l'étude : une nouvelle collecte peut
donner un univers différent.

### Audit des 20 cryptomonnaies

Les dates des deux séries sont **inclusives, en 2026 et en UTC**. La première
bougie concerne la paire Binance contre USDT, pas la création du token.
« Manques » donne le nombre de clôtures puis de capitalisations absentes.
« Commun » compte les décisions où l'actif peut concourir aux **deux top 10,
au momentum 30 jours et à la faible volatilité 30 jours**. Être admissible ne
signifie pas être retenu. Les deux dernières colonnes indiquent l'accès à
l'indice DeFi et à la référence Bitcoin Buy & Hold.

| Actif | 1re bougie | Clôtures | Capitalisations | Manques | Commun | DeFi | Référence |
|---|---|---|---|---:|---:|:---:|:---:|
| AAVE | 15/10/2020 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Oui | Non |
| ADA | 17/04/2018 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| AVAX | 22/09/2020 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| BNB | 06/11/2017 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| BTC | 17/08/2017 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Oui |
| DOGE | 05/07/2019 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| ENA | 02/04/2024 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Oui | Non |
| ETH | 17/08/2017 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| HBAR | 29/09/2019 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| INJ | 21/10/2020 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Oui | Non |
| LINK | 16/01/2019 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Oui | Non |
| LTC | 13/12/2017 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| NEAR | 14/10/2020 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| ONDO | 11/04/2025 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Oui | Non |
| SOL | 11/08/2020 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| SUI | 03/05/2023 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| TRX | 11/06/2018 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| UNI | 17/09/2020 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Oui | Non |
| XLM | 31/05/2018 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |
| XRP | 04/05/2018 | 29/01–30/11 | 28/02–29/11 | 0 / 0 | 9/9 | Non | Non |

**Contrôles effectués.** Les 20 identifiants correspondent à 20 paires distinctes.
Les 6 120 clôtures et 5 500 capitalisations sont finies, strictement positives,
sans doublon de clé (date, actif), sans date hors plage et sans trou. Sur les
6 100 variations de cours entre jours consécutifs, 30 sont nulles ; aucune série
ne présente trois clôtures identiques d'affilée. Deux cours identiques à deux
dates différentes ne sont pas un doublon.

Aux neuf premiers jours de mois du 1er mars au 1er novembre, les **180 couples
(actif, date)** disposent chacun du cours d'exécution de J, des 31 clôtures
jusqu'à J−1 et de la capitalisation de J−1. Les 180 volatilités sont non nulles
et inversibles. Les six membres DeFi satisfont les mêmes contrôles (54/54).
Le plafond de 30 % y est réalisable : quatre actifs au moins sont requis.
Le 1er mars est l'achat initial ; les huit dates suivantes sont des rééquilibrages.

**Point atypique conservé : ENA.** Entre le 5 et le 6 octobre à 00:00 UTC, la
capitalisation passe de 2,436 à 3,342 milliards USD (+37,20 %). Une seconde
lecture de CoinGecko (`/coins/ethena/market_chart/range`, USD, même période)
confirme les 275 capitalisations. Le prix USD du même fournisseur n'augmente
que de 3,31 % : le rapport capitalisation/prix passe d'environ 10,10 à 13,41
milliards de tokens (+32,80 %). C'est une variation de l'offre **implicite** ;
ces données ne permettent pas de départager une modification de l'offre et
une révision du fournisseur. Ce n'est pas un rendement de portefeuille de 37 %.
Le 6 octobre n'est pas une date de classement mensuel, mais le niveau de
capitalisation du 31 octobre peut influencer le classement du 1er novembre.

### Contrôler les CSV hors ligne sans lancer de stratégie

Depuis la racine du dépôt, exécuter ce bloc avec Python 3.12. Il ne demande
ni clé ni client d'API. L'empreinte porte sur les trois textes UTF-8 dans
l'ordre indiqué, après normalisation des fins de ligne. Elle détecte aussi
une modification de valeur qui laisserait le nombre de lignes inchangé.

```python
from datetime import date, timedelta
from hashlib import sha256
from pathlib import Path
from backtesting.data import CSVSource
from backtesting.signals import Volatility

folder = Path("data/study_2026")
digest = sha256()
for name in ("universe.csv", "prices.csv", "market_caps.csv"):
    digest.update((folder / name).read_text(encoding="utf-8").encode("utf-8"))
assert digest.hexdigest() == "f6c7f3273705e9a3a9c143454b5d80db0acc7dcb1baaeef5b44215ad61a95921"

source = CSVSource(folder)
assets = source.get_universe()
start, end = date(2026, 3, 1), date(2026, 11, 30)
day = timedelta(days=1)
prices = source.get_prices(assets, start - 31 * day, end)
caps = source.get_market_caps(assets, start - day, end - day)
assert len(assets) == 20 and not source.unverified_listings
assert source.snapshot_date == date(2026, 12, 26)
assert all(source.listed_on[a] <= start - 31 * day for a in assets)
for series, first, count in [(prices, start - 31 * day, 306), (caps, start - day, 275)]:
    assert len(series) == count
    for i in range(count):
        assert series[first + i * day].keys() == assets.keys()

risk = Volatility(30)
for month in range(3, 12):
    order = date(2026, month, 1)
    for asset in assets:
        window = [prices[order - i * day][asset] for i in range(31, 0, -1)]
        assert risk.compute(window) > 0 and caps[order - day][asset] > 0
defi = source.get_universe("decentralized-finance-defi")
assert set(defi) == {"aave", "chainlink", "ethena", "injective-protocol", "ondo-finance", "uniswap"}
print("20 actifs, 6 DeFi, 180 fenêtres mensuelles validées")
```

Deux processus Python sans accès aux sockets ni aux paquets tiers ont donné
les mêmes données et les mêmes contrôles. Cela vérifie la **relecture de cet
instantané**, pas l'identité d'une future réponse API. Le contrôle complémentaire
du prix USD d'ENA a utilisé l'API séparément ; ce prix n'est pas dans les trois CSV.

### Limites de l'étude et questions de soutenance

**1. Si aucun prix ne manque, pourquoi peut-il rester un biais de survivance ?**

La couverture est complète pour les 20 paires choisies, pas pour toutes celles
qui existaient en mars. Une paire retirée avant décembre a pu être omise. Les
résultats décrivent cet échantillon, pas tout le marché ni un indice officiel.

**2. Les six actifs appartenaient-ils déjà à la DeFi au 1er mars ?**

On ne peut pas l'affirmer. La catégorie est celle du 26 décembre. Elle sert
à définir un panier fixe rétrospectif. Pour tester une stratégie réellement
décidable à chaque date, il faudrait des archives datées des constituants,
y compris les sorties. Le mode `require_prior_snapshot` refuse cet instantané.

**3. Comment évitez-vous de profiter d'une hausse déjà observée ?**

Le 1er mars, le signal s'arrête au 28 février. On achète à la clôture du
1er mars, et le premier rendement du portefeuille est celui du 2 mars.
Les 275 valeurs de l'indice produisent donc 274 rendements. Le décalage évite
d'utiliser le cours d'exécution dans le signal, mais les CSV ne prouvent pas
à quelle heure chaque donnée CoinGecko a été publiée ou révisée.

**4. Pourquoi 31 clôtures et non 30 ?**

Trente variations nécessitent 31 niveaux de prix. La préparation, du 29 janvier
au 28 février, sert au calcul initial, sans ajouter de gains à la période étudiée.

**5. Pourquoi mélanger des prix en USDT et des capitalisations en USD ?**

Le portefeuille est valorisé en USDT. Les capitalisations en USD servent à
classer les actifs et à calculer des proportions entre montants de même devise.
On ne les additionne pas aux prix. Si l'USDT s'écarte du dollar, un rendement
en USDT n'est pas un rendement en USD. Une capitalisation mondiale ne mesure
pas non plus la liquidité disponible sur Binance.

**6. Pourquoi conserver la hausse de capitalisation d'ENA ?**

Elle a été confirmée par la source. Une capitalisation dépend à la fois du
prix et de l'offre en circulation. Remplacer le chiffre par une valeur lissée
reviendrait à inventer une donnée. La valorisation utilise les cours, pas les
variations de capitalisation.

**7. Que feriez-vous en cas de donnée manquante ou de retrait de cote ?**

Arrêter le calcul si une donnée nécessaire manque, vérifier la source et
documenter le problème. Ne pas remplacer un prix inconnu par zéro, ni
retirer rétroactivement l'actif. Un retrait de cote nécessiterait une règle
de sortie et un prix d'exécution justifiables.

**8. Que peut-on conclure sur neuf mois ?**

On peut comparer des règles sur les mêmes dates, pas établir leur supériorité
durable. La période comporte huit rééquilibrages après l'achat initial. Les
résultats sont bruts de frais et de glissement ; supposer des achats
fractionnaires au cours de clôture ne garantit pas une exécution réelle.
Une étude de robustesse devrait varier les périodes, les univers et les coûts.

## Comparaison des six stratégies

Du **1er mars au 30 novembre 2026**, les six indices partent de 100 à la première
clôture en USDT. Les 31 clôtures précédentes servent uniquement à préparer les
signaux. On obtient 275 valorisations et **274 rendements**. Le taux sans risque
est nul. Les configurations de [main.py](main.py) imposent `strict_history: True`
et `min_history: 31`. Les signaux s'arrêtent à J−1, les ordres passent à la
clôture J. Sauf pour Bitcoin, l'allocation est revue le premier de chaque mois.

| Stratégie | Sélection et pondération aux dates d'ordre |
|---|---|
| Bitcoin Buy & Hold | 100 % BTC le 1er mars, puis conservation des quantités. |
| Top 10 plafonné | Dix plus grandes capitalisations des 20 actifs, poids proportionnels aux capitalisations, plafond de 20 %. |
| Top 10 équipondéré | Exactement les mêmes dix actifs, à 10 % chacun. |
| Momentum | Cinq meilleurs rendements sur 30 jours, à 20 % chacun. |
| Faible volatilité | Cinq plus faibles volatilités sur 30 jours, poids proportionnels à l'inverse de la volatilité. |
| DeFi | Six membres du thème archivé, pondérés par capitalisation avec un plafond de 30 %. |

### Résultats sur la période

| Stratégie | Indice final | Rendement total | Rendement annualisé | Volatilité annualisée | Sharpe | Drawdown maximal |
|---|---:|---:|---:|---:|---:|---:|
| Momentum | 141,72 | +41,72 % | +59,13 % | 63,30 % | 1,05 | −38,05 % |
| DeFi | 110,59 | +10,59 % | +14,35 % | 68,47 % | 0,54 | −47,85 % |
| Bitcoin Buy & Hold | 90,63 | −9,37 % | −12,28 % | 39,66 % | −0,13 | −31,94 % |
| Faible volatilité | 86,14 | −13,86 % | −18,02 % | 32,99 % | −0,44 | −35,44 % |
| Top 10 plafonné | 85,25 | −14,75 % | −19,16 % | 42,35 % | −0,29 | −36,20 % |
| Top 10 équipondéré | 84,81 | −15,19 % | −19,70 % | 44,65 % | −0,27 | −37,21 % |

**Trois points à expliquer à l'oral :**

- Le momentum termine en tête, mais son indice passe de 226,00 le 5 octobre
  à environ 140 le 24 novembre. Son recul de 38,05 % se mesure depuis ce
  sommet, pas depuis la mise initiale. La DeFi subit le pire recul (47,85 %).
- La faible volatilité réduit la dispersion des rendements quotidiens par
  rapport au bitcoin, mais pas la pire baisse cumulée. Une succession de
  petites pertes peut produire un drawdown important.
- Le Top 10 plafonné devance l'équipondéré de 0,43 point de rendement
  (avant arrondi). Leurs constituants sont identiques aux neuf dates d'ordre :
  on isole ici l'effet des poids. Ce résultat sur neuf mois, hors coûts et
  dans un univers choisi après la période, ne prouve pas une supériorité durable.

### Lire les graphiques et retrouver les chiffres

`python main.py --study` régénère les [résultats de référence](outputs/study_2026/)
versionnés dans le dépôt. Les autres sorties locales restent ignorées par Git.
[visualisation.py](visualisation.py) utilise les
résultats du moteur sans relancer les simulations.

- `etude_2026.pdf` réunit huit pages au format 16:9. Chaque page existe
  aussi en PNG : tableau, performances en base 100, drawdowns et cinq cartes
  d'allocation. Bitcoin reste à 100 % en BTC, d'où l'absence de carte dédiée.
- Les cartes montrent les **poids effectifs** à la clôture, après les ordres.
  Une case blanche vaut zéro. Les plafonds s'appliquent aux **poids cibles** :
  entre deux ordres, les quantités sont fixes et les poids fluctuent avec les cours.
- `comparaison.csv` conserve les résultats non arrondis en fractions décimales
  (0,10 représente 10 %). Chaque stratégie a un sous-dossier avec les quatre
  [exports détaillés](#lire-les-résultats-et-le-code).
- Les [tests](tests/test_engine.py) comparent notamment l'indice Bitcoin à
  `100 × cours du jour / cours initial`, vérifient les dates et les plafonds
  des ordres et contrôlent les exports de l'étude.

## Chronologie et limites

1. Charger les clôtures précédant le test. Il faut L + 1 clôtures pour L rendements,
   ou davantage si `min_history` l'impose. Un actif nouvellement coté peut entrer
   au premier rééquilibrage où il remplit cette condition.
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

### Données absentes : cotation tardive ou trou ?

- Si la première clôture demandée manque, l'API vérifie la première bougie
  Binance de la paire et conserve sa date dans `listed_on`. Une première cotation
  vérifiée après la fin du test explique une série vide : cet actif reste hors portefeuille.
- En CSV, une observation plus ancienne, même hors de la fenêtre chargée, prouve
  qu'une paire cotait déjà. Si le cours attendu manque, le moteur s'arrête. Il refuse
  aussi les trous après la première observation et les séries vides sans justification.
  Aucun prix ni aucune capitalisation n'est interpolé ou repris d'une autre date.
- Pour les anciens CSV sans preuve de cotation, une série qui commence en retard
  est signalée dans `result.unverified_listings` et à l'affichage. Par défaut, la
  période d'observation commence au premier cours fourni. Avec
  `universe.strict_history: True`, cette ambiguïté déclenche une erreur.

### Deux biais à ne pas confondre

**Anticipation des prix :** le rendement de J ne peut pas influencer le choix
exécuté en J. Une hausse le 31 janvier peut modifier les cibles du 1er février,
mais le nouveau portefeuille n'encaisse pas rétroactivement cette hausse.

**Survivance et composition des thèmes :** les actifs retirés de Binance avant la
collecte peuvent manquer ; les membres actuels de la DeFi ne l'étaient pas forcément
au début du test. Le résultat conserve `snapshot_date` (date UTC de l'univers,
pas celle des cours). Avec `universe.require_prior_snapshot: True`, il faut une
archive datée **strictement avant** la première décision. Une collecte actuelle
ne convient donc pas pour ce mode sur une période passée. Cette option contrôle la
date déclarée, pas l'exhaustivité de l'archive ni les changements de composition.
Les deux options de contrôle sont désactivées par défaut.

Sans archive historique, présenter le résultat comme un **classement dans la liste
de référence datée**, jamais comme une reconstitution de tout Binance. Une sortie
de cote interrompt la simulation si un cours requis manque ; ne pas supprimer
après coup l'actif concerné pour obtenir une courbe complète.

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

Pour n rendements quotidiens, le rendement annualisé vaut
`(valeur_finale / valeur_initiale) ** (365 / n) - 1`. Une extrapolation hors
plage numérique est signalée sans perdre les autres métriques. La volatilité
annualisée est l'écart-type échantillonnal quotidien multiplié par √365.
Il faut au moins deux rendements pour l'estimer. Une volatilité quotidienne
inférieure ou égale à `1e-12` en rendement décimal est assimilée à zéro pour
neutraliser les erreurs d'arrondi : Sharpe indéfini et pondération inverse refusée.
Le drawdown est signé : de 120 à 90, il vaut `90 / 120 - 1 = −25 %`.

### Architecture à expliquer à l'oral

Voir le [diagramme de classes en deux vues et les justifications](ETUDE.md#2-diagramme-uml-et-décisions-de-conception).

Pour suivre un calcul, commencer par `run_backtest` dans `engine.py`. Le moteur
reçoit une `DataSource` et une `Strategy`. Cette dernière compose un signal, une
sélection, une pondération et des contraintes. Pour ajouter un signal, hériter de
`Signal`, préciser le nombre de clôtures `lookback`, définir `score` et enregistrer
le constructeur dans `SIGNALS` de `strategy.py`. Les tables `WEIGHTINGS` et
`CONSTRAINTS` jouent le même rôle pour les autres composants. Le portefeuille
gère ses quantités en interne et la dataclass `BacktestResult` regroupe les sorties.
Une source sans fichiers peut hériter de `DataSource` et fournir les trois méthodes
de lecture sans créer de dossier : `data_dir` vaut alors `None`. Le moteur détermine
**quand** décider, la stratégie **quoi** détenir, le portefeuille **combien**
d'unités conserver. C'est cette séparation qui permet de changer de stratégie
sans réécrire la simulation.
