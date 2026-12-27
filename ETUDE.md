# Étude 2026 · conformité, architecture et analyse financière

[Mode d'emploi](README.md) · [Sujet](projet_POO_2026.pdf) · [Rapport graphique](outputs/study_2026/etude_2026.pdf) · [Chiffres non arrondis](outputs/study_2026/comparaison.csv)

## 1. Audit de conformité

**Bilan technique :** les trois familles fonctionnent avec le même moteur. Les tests
vérifient le contrat et les cas d'erreur, pas la disponibilité actuelle des services
distants. Les tests vérifient notamment qu'une période hors des limites de
l'API est refusée avant toute requête, et que les variantes plafonnée et
équipondérée d'un Top 3 DeFi utilisent le même classement à J−1.
L'étude mesure la performance dans un panier fixe, pas celle d'un indice
Binance historiquement reconstitué.

| Sujet | Vérification | Preuve et portée |
|---|---|---|
| p. 1 et 4 · Achat uniquement | Conforme | [Portfolio](backtesting/portfolio.py) refuse les poids négatifs ou de somme différente de 1. Pas d'emprunt ni de vente à découvert. |
| p. 2 · Identifiants, paires et thèmes | Conforme | [APISource](backtesting/data.py) lit les tickers Binance de CoinGecko par pages de 100, filtre USDT, vérifie les catégories et interroge les marchés par thème. Les capitalisations actuelles ne servent pas au classement passé. |
| p. 2 · Prix et capitalisations | Conforme | Clôtures UTC via `get_historical_klines` ; historique USD via `market_chart/range` comme dans [l'exemple fourni](project_helper.py). La pagination des bougies est déléguée à python-binance. |
| p. 2 · Limites gratuites | Conforme, dans un processus | Appels CoinGecko espacés de 12 s, sans clé ; refus explicite au-delà de 365 jours en API. Les autres utilisateurs de la même IP peuvent aussi consommer le quota. [Tests du quota et des erreurs 429 et 503](tests/test_data.py). |
| p. 2 · Cotations tardives | Conforme | Le seuil est le maximum des besoins du signal, de la pondération et de `min_history`. Entrée à la première décision admissible. Dans l'étude : 31 cours antérieurs pour tous. Un trou après la première observation bloque le calcul. |
| p. 3 · Sources et exceptions | Conforme | `APISource` et `CSVSource` implémentent `DataSource`. Publication des CSV après succès ; relecture comparée à la collecte simulée. [DataError](backtesting/exceptions.py) pour les données requises absentes ou les erreurs de requête. |
| p. 3 · Contrat et configuration | Conforme | [run_backtest](backtesting/engine.py) reçoit dates, univers, stratégie, fréquence, capital, source et taux sans risque ; renvoie un [BacktestResult](backtesting/results.py). [Exemples complets](README.md#lancer-un-scénario). L'option `--study` appelle ce même contrat six fois. |
| p. 3 · Sorties | Conforme | Indice quotidien base 100, valeur selon le capital choisi, cibles aux ordres et poids effectifs quotidiens. Affichage par `__str__` et quatre CSV par scénario. [Exemple réel](outputs/study_2026/momentum/). |
| p. 3 · Cinq métriques | Conforme | Rendements total et composé annualisé, volatilité échantillonnale annualisée, Sharpe avec taux annuel configurable (0 par défaut), drawdown maximal signé. [Contrôles manuels et cas limites](tests/test_engine.py) : taux non nul, volatilité nulle, nouveau sommet. |
| p. 4 · Marché et thèmes | Conforme | Classement par capitalisation à chaque ordre avec J−1, plafond redistribué itérativement. La catégorie filtre l'univers avant sélection ; l'équipondération est aussi disponible. [Tests de redistribution](tests/test_strategy.py) et [exemples](README.md#combiner-les-composants). |
| p. 4 · Quantitatif et combinaisons | Conforme | Momentum et faible volatilité sur L jours, sélection Top N, poids égaux ou inverse du risque. [Test d'extension](tests/test_engine.py) : un nouveau signal combiné à un thème fonctionne sans toucher au moteur. |
| p. 4 · POO et documentation | Conforme | Classes abstraites, héritage, dataclasses, exceptions propres et décorateur de limitation. Diagrammes ci-dessous, tests et README fournis. |
| p. 1, 4 et 5 · Rendu | À vérifier par le groupe | Dépôt GitHub ou ZIP avant l'échéance du 31/12/2026. Vérifier l'accès du professeur à la branche `dev`. Groupe de 2 ou 3 ; début janvier, 10 min de résultats puis 10 min de questions sur le code. L'audit ne certifie ni la composition du groupe ni la remise. |

**Deux risques à ne pas confondre.** Les tests modifient un cours de J et vérifient
qu'il ne change pas la sélection du jour. Une capitalisation future ne remplace
jamais celle de J−1. En revanche, la liste des 20 actifs et les six étiquettes DeFi
ont été observées **le 26 décembre, après le test**. Des actifs disparus peuvent
manquer. `strict_history` contrôle les cours, pas la composition passée.
`require_prior_snapshot=True` refuserait cette archive ; même une photographie
antérieure ne reconstituerait pas tous les changements de membres.

## 2. Diagramme UML et décisions de conception

### Qui pilote une simulation ?

`run_backtest(config)` est une fonction, pas une classe. Elle valide la configuration,
choisit la source et construit la stratégie avant d'instancier le moteur.

```mermaid
classDiagram
    direction TB
    class BacktestEngine {
        +run() BacktestResult
    }
    class DataSource {
        <<abstract>>
        +get_universe()
        +get_prices()
        +get_market_caps()
    }
    class Strategy {
        +lookback
        +needs_caps
        +compute_weights()
    }
    class Portfolio {
        -_quantities
        +get_value()
        +get_weights()
        +rebalance()
    }
    class BacktestResult {
        +track_record
        +target_weights
        +effective_weights
        +metrics
        +export_csv()
    }
    BacktestEngine --> DataSource : lit
    DataSource <|-- CSVSource
    DataSource <|-- APISource
    BacktestEngine --> Strategy : consulte
    BacktestEngine ..> Portfolio : crée par simulation
    BacktestEngine ..> BacktestResult : renvoie
```

Le triangle pointe vers la classe mère. Une flèche pleine désigne une référence
conservée ; une flèche pointillée, une utilisation ponctuelle. Le moteur reçoit ses
dépendances : remplacer l'API par un CSV ne modifie ni les dates de décision ni
les calculs. Le portefeuille est recréé à chaque simulation pour ne pas partager
les positions d'un scénario à l'autre.

### Comment assembler une stratégie ?

```mermaid
classDiagram
    direction LR
    class Signal {
        <<abstract>>
        +score()
    }
    class TopN {
        +select()
    }
    class Weighting {
        <<abstract>>
        +raw()
        +compute()
    }
    class Constraint {
        <<abstract>>
        +apply()
    }
    class Strategy {
        +signal
        +selection
        +weighting
        +constraints
        +compute_weights()
    }
    Strategy o-- "1" Signal
    Strategy o-- "1" TopN
    Strategy o-- "1" Weighting
    Strategy o-- "0..*" Constraint
    Signal <|-- AllAssets
    Signal <|-- MarketCap
    Signal <|-- Momentum
    Signal <|-- SmartMomentum
    Signal <|-- Volatility
    Weighting <|-- EqualWeight
    Weighting <|-- MarketCapWeight
    Weighting <|-- InverseVolatility
    Constraint <|-- MaxWeight
    InverseVolatility *-- Volatility : calcule le risque
    SmartMomentum *-- Momentum
    SmartMomentum *-- Volatility
```

- **Composition plutôt qu'une sous-classe par scénario.** Les losanges vides
  indiquent des objets fournis à `Strategy`. Le signal note, `TopN` sélectionne,
  la pondération répartit, les contraintes ajustent. Pour passer d'un Top 10
  plafonné à un Top 10 équipondéré, on conserve le classement et on change
  uniquement la pondération et la contrainte. Le losange plein indique que
  `InverseVolatility` crée et conserve son propre calculateur `Volatility`.
- **Héritage là où il évite une duplication.** `Weighting.compute` normalise
  une seule fois les contributions brutes. Ses sous-classes ne redéfinissent
  que `raw` : 1, capitalisation ou inverse de la volatilité. Les classes
  abstraites fixent les méthodes attendues, pas les formules.
- **Encapsulation.** Le portefeuille stocke les quantités, pas des pourcentages
  constants. Si deux positions à 50/50 valent ensuite 55 et 50, la première
  pèse 55/105 avant le prochain ordre. Maintenir 50 % chaque jour simulerait
  à tort un rééquilibrage quotidien.
- **Dataclasses, décorateur et exceptions.** `Strategy`, `TopN` et `BacktestResult`
  regroupent des champs explicites ; l'égalité des résultats facilite le test
  API/CSV. `@rate_limited(5)` centralise l'attente. `BacktestError` permet de
  traiter ensemble ou séparément `ConfigurationError`, `DataError` et `StrategyError`.
- **Frontière de l'extensibilité.** Un scénario utilise les briques existantes par
  configuration. Pour une nouvelle formule, écrire une classe et l'enregistrer
  dans [strategy.py](backtesting/strategy.py). Le test
  `test_new_signal_on_a_theme_without_changing_engine` introduit un signal
  de retournement, sans le livrer comme septième stratégie. Une toute nouvelle
  règle de sélection autre que `TopN` demanderait aussi d'adapter la fabrique.
  Les couleurs et titres du [rapport](visualisation.py) sont propres aux six scénarios.

**Exemple à suivre dans le code :** le 1er mars, `BacktestEngine.run` fournit les
31 clôtures du 29 janvier au 28 février. `Momentum.score` calcule le rapport des
deux cours extrêmes moins 1. `TopN` retient ADA, HBAR, NEAR, TRX et UNI ;
`EqualWeight` donne 20 % à chacun. `Portfolio.rebalance` achète à la clôture du
1er mars. La première variation de l'indice est donc celle du 2 mars.
[Ordres](outputs/study_2026/momentum/target_weights.csv) · [Indice](outputs/study_2026/momentum/track_record.csv)

## 3. Analyse financière

**Le momentum termine à 141,72 contre 90,63 pour Bitcoin, soit 51,10 points de
rendement d'écart avant arrondi des indices.** Son Sharpe de 1,05 est le meilleur
de l'échantillon. Ce résultat dépend toutefois de quelques positions et de deux
périodes de forte hausse. Le Top 10 et la faible volatilité ne battent pas Bitcoin.

![Indices des six stratégies en base 100](outputs/study_2026/performances.png)

### Quand les écarts apparaissent-ils ?

Rendements en %, entre deux **clôtures de décision** : « Mars » va du 1er mars
au 1er avril, pas jusqu'au 31 mars. La dernière période se termine le 30 novembre.
Chaque rendement quotidien est compté une seule fois.

| Départ | BTC | Top 10 plafonné | Top 10 égal | Momentum | Faible vol. | DeFi |
|---|---:|---:|---:|---:|---:|---:|
| Mars | +3,55 | +2,90 | +2,61 | −1,36 | +7,14 | −3,18 |
| Avril | +14,85 | +6,11 | +4,61 | +3,82 | +2,07 | −1,08 |
| Mai | −8,72 | −2,91 | +2,52 | +33,56 | +0,36 | +3,51 |
| Juin | −15,94 | −17,27 | −18,73 | −23,10 | −15,36 | −12,58 |
| Juillet | +4,66 | +4,31 | +2,63 | +13,81 | +2,60 | +18,55 |
| Août | +23,26 | +24,08 | +21,09 | +41,25 | +14,84 | +33,65 |
| Septembre | +9,61 | +12,37 | +16,08 | +28,99 | +15,20 | +41,73 |
| Octobre | −7,69 | −13,25 | −15,98 | −19,90 | −9,90 | −20,08 |
| Novembre | −23,92 | −22,96 | −21,76 | −18,87 | −24,18 | −28,90 |
| **Total composé** | **−9,37** | **−14,75** | **−15,19** | **+41,72** | **−13,86** | **+10,59** |

Du 1er août au 1er octobre, le momentum gagne **82,20 %** et la DeFi **89,43 %**,
contre 35,11 % pour BTC. Les hausses se composent : pour le momentum,
`(1 + 0,4125) × (1 + 0,2899) − 1`, à l'arrondi près. Du 1er octobre à la fin,
ces deux stratégies reperdent respectivement **35,02 %** et **43,18 %**.

**Sensibilité à la période.** Si l'on remplace seulement le rendement du 1er août
au 1er septembre par zéro, en conservant tous les autres facteurs de croissance,
le momentum termine à **+0,34 %**, contre −26,48 % pour BTC. En neutralisant aussi
septembre, il termine à **−22,21 %**, contre −32,92 % pour BTC. La première place
face à BTC résiste à ces deux calculs, pas le signe du rendement absolu.
Ces périodes ont été choisies après observation : ce n'est ni une règle négociable
ni une validation hors échantillon.

### Quels actifs expliquent la performance ?

Entre deux ordres, la contribution d'un actif en points d'indice est
`indice de départ × poids de départ × (prix final / prix initial − 1)`.
Les quantités étant fixes, la somme de toutes les contributions sur tous les
intervalles donne exactement l'indice final moins 100, avant arrondi.

- **Momentum.** ENA apporte +28,57 points et AAVE +23,23. Les autres actifs
  réunis retranchent 10,08 points. ENA apporte à lui seul +24,24 points entre
  le 1er août et le 1er septembre, puis coûte 10,76 points entre le 1er octobre
  et le 1er novembre. Ce sont des contributions, pas les rendements des jetons.
- **DeFi.** UNI contribue pour +7,25 points, tandis qu'ENA retranche 2,64 points.
  Le même actif peut peser différemment selon les dates et les poids d'entrée.
  Les six jetons étiquetés DeFi contribuent ensemble pour +74,08 points au
  momentum, contre −32,35 pour les autres (arrondis séparément). Les deux
  portefeuilles gagnants ne constituent donc pas deux paris indépendants.
- **Top 10.** Les mêmes dix titres sont retenus aux neuf ordres. Le plafonné
  gagne seulement 0,43 point sur l'équipondéré et reste derrière BTC. Il perd
  moins sur ADA (−1,06 contre −5,53 points) mais davantage sur XRP (−5,79
  contre −3,52). On compare deux répartitions, pas deux méthodes de sélection.

### Quel risque a été pris ?

![Recul quotidien depuis le plus haut atteint](outputs/study_2026/drawdowns.png)

- **Volatilité et perte maximale répondent à deux questions différentes.**
  La stratégie faible volatilité réduit la dispersion annualisée à 32,99 %
  contre 39,66 % pour BTC. Son pire recul reste plus profond (−35,44 % contre
  −31,94 %). Elle classe les risques individuels passés, sans optimiser les
  corrélations. TRX atteint 45,57 % du portefeuille le 29 mars ; cinq actifs
  n'impliquent pas cinq expositions égales.
- **Un gain final peut masquer une forte baisse.** Le momentum passe de 226,00
  le 5 octobre à 140,00 le 24 novembre (−38,05 %). La DeFi subit le plus fort
  recul, −47,85 %, entre le 27 septembre et le 20 novembre. Aucune des deux
  stratégies n'a retrouvé son sommet au 30 novembre.
- **Plafond à l'ordre, pas garantie quotidienne.** ETH atteint 22,56 % du
  [Top 10 plafonné](outputs/study_2026/allocation_top10_cap.png) le 28 juillet ;
  LINK atteint 36,80 % de la [DeFi](outputs/study_2026/allocation_defi.png)
  le 19 août. Ramener immédiatement ces poids à 20 % et 30 % changerait
  la fréquence de négociation et donc les résultats.

### Quelle sensibilité aux frais ?

**Périmètre :** cette section conserve le calcul approximatif de l'étude
initiale, hors achat de départ. Le [laboratoire interactif](README.md#laboratoire-interactif)
propose désormais un second calcul, directement dans le portefeuille, entrée
comprise. À 0,10 % par transaction, on obtient +40,06 % pour le momentum
avec ce modèle, contre +40,19 % dans l'approximation ci-dessous.

L'étude principale est **brute**. Pour isoler le coût des huit rééquilibrages,
on reconstitue les poids juste avant chaque ordre aux cours de J. La rotation
est la moitié de la somme des écarts absolus entre ces poids et les cibles,
entrées et sorties comprises. Si elle vaut 60 %, on vend 60 % du portefeuille
et on rachète autant. Le coût indicatif à 0,10 % par achat ou vente est de
0,12 % de la valeur. Ce taux est une **hypothèse**, pas un tarif observé.

| Stratégie | Rotation moyenne par ordre | Brut | Après coût simulé |
|---|---:|---:|---:|
| Bitcoin | 0,00 % | −9,37 % | −9,37 % |
| Top 10 plafonné | 1,62 % | −14,75 % | −14,78 % |
| Top 10 équipondéré | 3,54 % | −15,19 % | −15,24 % |
| Momentum | 67,79 % | +41,72 % | +40,19 % |
| Faible volatilité | 33,32 % | −13,86 % | −14,32 % |
| DeFi | 2,57 % | +10,59 % | +10,54 % |

On multiplie l'indice final par les huit facteurs `1 − 2 × 0,001 × rotation`.
Cette approximation à poids inchangés exclut l'achat initial, la liquidation
finale, les écarts achat-vente et l'impact de marché. Le momentum perd environ
1,53 point ; le classement reste inchangé pour cette hypothèse.

**Conclusion.** Sur 274 rendements quotidiens en USDT, le momentum combine
le meilleur rendement et le meilleur Sharpe, mais le gain est concentré dans
le temps et sur quelques titres. Une étude de robustesse devrait figer les règles
avant une nouvelle période, reconstruire l'univers à chaque date et tester des
coûts liés à la liquidité. Annualiser neuf mois ne crée pas une année de données.

<details>
<summary>Reproduire les calculs complémentaires hors ligne (Python, depuis la racine)</summary>

Le script utilise les données du dépôt et ne modifie aucun fichier. Les poids
de fin sont recalculés avant l'ordre : prendre directement les poids effectifs
publiés pour le jour de l'ordre donnerait à tort une rotation nulle.

```python
from main import run_study, STUDY_DATA
from backtesting.data import CSVSource
from collections import defaultdict
from math import prod, isclose

results = run_study()
source = CSVSource(STUDY_DATA)
pairs = source.get_universe()
days = list(results["bitcoin"].track_record)
prices = source.get_prices(pairs, days[0], days[-1])
dates = [d for d in days if d.day == 1] + [days[-1]]

for name, result in results.items():
    levels = result.track_record
    returns, rotations = [], []
    contributions = defaultdict(float)
    for start, end in zip(dates, dates[1:]):
        weights = result.effective_weights[start]
        growth = levels[end] / levels[start]
        returns.append(growth - 1)
        before = {}
        for coin, weight in weights.items():
            ratio = prices[end][coin] / prices[start][coin]
            contributions[pairs[coin]] += levels[start] * weight * (ratio - 1)
            before[coin] = weight * ratio / growth
        if end != days[-1]:
            after = result.effective_weights[end]
            trades = sum(abs(after.get(c, 0) - before.get(c, 0)) for c in pairs)
            rotations.append(trades / 2)
    assert isclose(sum(contributions.values()), levels[days[-1]] - 100, abs_tol=1e-9)
    net = levels[days[-1]] * prod(1 - 0.002 * r for r in rotations) - 100
    for n in (1, 2):
        neutral = levels[days[-1]] / prod(1 + r for r in returns[5:5+n]) - 100
        print(name, "périodes neutralisées depuis août", n, round(neutral, 2))
    print(name, "rendements (%)", [round(100 * r, 2) for r in returns])
    print("rotation moyenne (%)", round(100 * sum(rotations) / 8, 2), "net simulé (%)", round(net, 2))
    print("contributions (points)", {k: round(v, 2) for k, v in sorted(contributions.items(), key=lambda p: -p[1])})
```

</details>
