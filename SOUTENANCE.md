# Soutenance · Backtesting de stratégies crypto en Python

**10 minutes de présentation, puis 10 minutes de questions sur le code et l’architecture.**
Le [sujet, p. 5](projet_POO_2026.pdf) fixe ces deux durées. Le plan proposé dure
**9 min 30** pour garder 30 secondes de marge. Ce document sert à répéter :
seules les idées de la première partie vont sur les diapositives.

[Plan minuté](#1-plan-minuté) · [Code et classes](#2-code-et-classes) · [Cas réel](#3-cas-réel) · [Calculs](#4-calculs) · [Questions](#5-questions) · [Répétitions](#6-répétitions)

## 1. Plan minuté

**Question directrice :** comment changer de stratégie sans changer de moteur,
et comment savoir si la meilleure performance est convaincante ?

### 1 · Un moteur pour six stratégies | 0:00 à 0:30

**À projeter :** titre, noms du groupe, période étudiée. Pas de sommaire séparé.

**Ouverture proposée :** « Notre stratégie momentum gagne 41,72 %, mais elle
achète le 1er mars cinq cryptos qui viennent toutes de baisser. Pour comprendre
pourquoi, nous allons suivre une décision du programme, puis regarder ce que
les résultats permettent vraiment de conclure. »

### 2 · Les six portefeuilles partent de 100 le même jour | 0:30 à 1:30

**À projeter :** une frise en trois repères : 29 janvier–28 février, 1er mars,
30 novembre 2026. Au-dessous : 20 actifs, 275 clôtures étudiées, 274 rendements.

**À dire :** « Binance fournit les clôtures en USDT. CoinGecko fournit les paires,
les catégories et les capitalisations en USD. Les 31 premières clôtures donnent
30 variations pour préparer les signaux. Elles ne comptent pas dans la performance.
Nous avons conservé les données en CSV pour pouvoir refaire l’expérience sans réseau. »

**À préciser :** la liste des actifs et des membres DeFi a été observée le
26 décembre, après la période. C’est une comparaison dans un panier fixe.

### 3 · La stratégie choisit les actifs, le moteur choisit les dates | 1:30 à 2:50

**À projeter :** cinq noms reliés : `DataSource` fournit les données à
`BacktestEngine`, qui consulte `Strategy`, met à jour `Portfolio` puis renvoie
`BacktestResult`. Garder les [deux vues UML](ETUDE.md#2-diagramme-uml-et-décisions-de-conception) en annexe.

**À dire :** « Le moteur ne sait pas calculer le momentum. Il demande des poids
à la stratégie. La stratégie ne connaît pas Binance et ne passe pas d’ordres.
Le portefeuille convertit ces poids en quantités. Cette séparation nous permet
de remplacer un calcul sans réécrire la simulation. »

**Preuve :** les deux Top 10 utilisent le même classement. Seules la pondération
et la contrainte changent. Montrer les deux lignes correspondantes de [main.py](main.py).

### 4 · Pourquoi acheter des actifs en baisse ? | 2:50 à 4:20

**À projeter :** trois dates et le seul exemple de NEAR : score au 28 février
**−14,76 %**, achat le 1er mars **20 %**, poids le 2 mars **22,47 %**.

**À dire :** « Nous classons les rendements des 20 actifs. Le meilleur, HBAR,
est déjà négatif à −0,93 %. NEAR est quatrième. Le modèle reste entièrement
investi : il achète les cinq qui ont le moins baissé. Il n’exige pas un rendement
positif. Le cours d’exécution du 1er mars n’a servi ni au classement ni au calcul
des poids cibles. » Puis refaire le calcul de quantité de la partie 3.

**Transition :** « Le même moteur peut donc suivre des règles très différentes.
Comparons-les sur les mêmes dates. »

### 5 · Ce qui change entre les six stratégies | 4:20 à 5:20

**À projeter :** ce tableau en trois colonnes. Tous les portefeuilles sauf BTC
sont rééquilibrés le premier jour du mois, à la clôture.

| Portefeuille | Sélection | Poids cibles |
|---|---|---|
| Référence | BTC seul | 100 % à l’achat, puis conservation |
| Top 10 plafonné | 10 plus grandes capitalisations du panier | Au prorata des capitalisations, maximum 20 % |
| Top 10 égal | Les mêmes 10 | 10 % chacun |
| Momentum | 5 meilleurs rendements sur 30 jours | 20 % chacun |
| Faible volatilité | 5 volatilités les plus faibles sur 30 jours | Inverse de la volatilité, puis normalisation |
| DeFi | 6 membres du thème archivé | Au prorata des capitalisations, maximum 30 % |

**À dire :** ne pas lire les six lignes. Comparer les deux Top 10 pour isoler
l’effet des poids, puis les deux stratégies quantitatives qui changent à la fois
la sélection et la pondération. La deuxième comparaison ne permet pas
d’attribuer l’écart au seul signal.

### 6 · Le momentum finit en tête, mais le gain se concentre en été | 5:20 à 6:50

**À projeter :** la [courbe des performances](outputs/study_2026/performances.png)
en plein écran. Pointer le 1er août, le 1er octobre puis la fin de période.

**À dire :** « Le momentum termine à 141,72 contre 90,63 pour Bitcoin, soit
51,10 points de rendement d’écart en utilisant les valeurs non arrondies.
La DeFi est la seule autre stratégie positive, à +10,59 %. Le momentum gagne
82,20 % entre les clôtures du 1er août et du 1er octobre, puis perd 35,02 %
jusqu’au 30 novembre. »

**Si le temps le permet :** en remplaçant seulement le rendement du 1er août
au 1er septembre par zéro, toutes les autres périodes inchangées, le gain
total tombe à +0,34 %. C’est un calcul après coup, pas une règle d’investissement.

### 7 · Le portefeuille le moins volatil n’a pas le plus petit recul | 6:50 à 8:15

**À projeter :** la [courbe des drawdowns](outputs/study_2026/drawdowns.png).
Pointer le zéro, puis le creux du momentum le 24 novembre.

**À dire :** « Le momentum passe de 226 à 140, soit −38,05 % depuis son sommet,
même si sa performance depuis le départ reste positive. La stratégie faible
volatilité affiche 32,99 % de volatilité annualisée contre 39,66 % pour Bitcoin.
Pourtant, son pire recul atteint 35,44 %, contre 31,94 % pour Bitcoin.
La volatilité décrit la dispersion des rendements ; le drawdown décrit
une perte cumulée depuis un sommet. »

### 8 · Ce que l’expérience démontre et ce qu’elle laisse ouvert | 8:15 à 9:30

**À projeter :** trois lignes : « Même moteur, six configurations » ;
« 66 tests, dont un signal ajouté sans modifier le moteur » ;
« Neuf mois, univers rétrospectif, résultats bruts ».

**À dire :** « Le point le plus solide est que nous pouvons reproduire la
comparaison et expliquer chaque ordre. Le momentum arrive premier ici,
mais la sélection rétrospective, les frais exclus du comparatif initial et la concentration des gains
limitent ce qu’on peut en déduire. Pour aller plus loin, nous fixerions les
règles avant une nouvelle période et archiverions les membres de l’univers
à chaque décision. »

**Fin :** s’arrêter ici. Garder à portée de clic le [tableau complet](outputs/study_2026/comparaison.png),
la [carte des poids du momentum](outputs/study_2026/allocation_momentum.png),
l’[analyse des frais](ETUDE.md) et le code.
Ne pas lancer une collecte API en direct.

## 2. Code et classes

### Le parcours à montrer dans VS Code

Dans chaque fichier, utiliser **⌘F** sur Mac ou **Ctrl+F** ailleurs avec le nom indiqué.
Pour une démonstration courte, ouvrir les trois premiers fichiers avant l’oral.

1. [main.py](main.py) : chercher `SCENARIOS` puis `run_study`. Le dictionnaire commun
   fixe les dates, la source CSV, la base 100 et le taux sans risque. Dans
   `common | scenario`, la valeur de droite l’emporte si une clé existe deux fois.
   Bitcoin remplace ainsi `monthly` par `once`. L’étude ajoute 31 clôtures minimales.
2. [engine.py](backtesting/engine.py) : `run_backtest(config)` valide le dictionnaire,
   crée les objets et appelle `BacktestEngine.run`. Dans la boucle, repérer
   `portfolio.get_value`, `compute_weights`, `rebalance`, puis
   `histories[asset].append(close)`. L’ordre de ces opérations protège la chronologie.
3. [strategy.py](backtesting/strategy.py) : `build_strategy` traduit les noms de la
   configuration en objets. `Strategy.compute_weights` écarte les historiques
   insuffisants, calcule les scores, sélectionne, pondère, applique les contraintes
   et vérifie que les poids sont valides.
4. [portfolio.py](backtesting/portfolio.py) : `Portfolio.rebalance` change les
   quantités. `get_value` et `get_weights` les valorisent aux prix du jour.
5. [results.py](backtesting/results.py) : `compute_metrics` calcule les indicateurs.
   `BacktestResult` stocke les sorties, `__str__` les affiche et `export_csv`
   les écrit. [visualisation.py](visualisation.py) transforme ces résultats en
   graphiques sans exécuter de nouvelle stratégie.

**Le jour J :** le moteur valorise les anciennes positions au cours de J.
Si c’est une date d’ordre, il choisit les cibles avec les informations arrêtées
à J−1, puis négocie à la clôture J. Il enregistre les poids après ordre, et seulement
ensuite ajoute la clôture J aux historiques. Les nouvelles positions gagnent ou
perdent de l’argent à partir de la variation entre J et J+1.

### Quelle notion de POO résout quel problème ?

| Notion | Exemple du projet | Explication à donner |
|---|---|---|
| Classe et instance | `Portfolio` et le portefeuille créé par `run` | La classe décrit le comportement. Chaque simulation possède sa propre instance et ses propres quantités. |
| Abstraction | [DataSource](backtesting/data.py), `ABC` et `@abstractmethod` | Le moteur attend trois opérations : obtenir l’univers, les prix et les capitalisations. Il ne connaît pas les détails HTTP. |
| Héritage et polymorphisme | `CSVSource` et `APISource` | Les deux héritent de la même base. Le même appel `source.get_prices(...)` lit un fichier ou interroge Binance selon l’objet reçu. |
| Composition | `Strategy` contient un signal, `TopN`, une pondération et des contraintes | On combine des objets au lieu de créer une sous-classe par combinaison. |
| Encapsulation | `Portfolio._quantities` | Le préfixe `_` signale une convention interne, pas une protection absolue. Passer par `rebalance` permet de contrôler les poids. |
| Dataclass | `TopN`, `Strategy`, `BacktestResult` | `@dataclass` génère notamment l’initialisation et l’égalité à partir des champs. On peut comparer un résultat API avec sa relecture CSV. |
| Décorateur | [@rate_limited(5)](backtesting/data.py) | Le décorateur enveloppe la méthode de requête et espace les appels CoinGecko de 12 secondes dans le processus. Il ne contrôle pas les autres utilisateurs de l’IP. |
| Exceptions | [BacktestError](backtesting/exceptions.py) | `ConfigurationError` : dates incohérentes ; `DataError` : clôture manquante ; `StrategyError` : plafond irréalisable. L’appelant peut traiter la famille entière ou une seule erreur. |

### Les objets qui fabriquent les poids

- [Signal](backtesting/signals.py) donne un score par actif : `AllAssets` donne 0,
  `MarketCap` prend la capitalisation, `Momentum` le rendement, `Volatility`
  l’opposé de la volatilité. Le classement va toujours du plus grand au plus petit.
- [TopN](backtesting/strategy.py) garde les N premiers, ou tous si N n’est pas fixé.
  Les égalités sont départagées par identifiant CoinGecko alphabétique.
- [Weighting](backtesting/weighting.py) normalise les valeurs brutes. `EqualWeight`
  renvoie 1, `MarketCapWeight` la capitalisation et `InverseVolatility` l’inverse
  de la volatilité. Ce dernier réutilise `Volatility.compute`.
- [Constraint](backtesting/weighting.py) définit `apply`. `MaxWeight` bloque les
  dépassements et redistribue le reliquat. La validation finale refuse les poids
  négatifs, non finis ou dont la somme diffère de 1 au-delà de la tolérance.

## 3. Cas réel

**Exercice :** retrouver la première décision momentum avec les [clôtures](data/study_2026/prices.csv),
les [cibles](outputs/study_2026/momentum/target_weights.csv) et les
[poids quotidiens](outputs/study_2026/momentum/effective_weights.csv).
Les calculs conservent leur précision jusqu’à l’affichage.

| Actif sélectionné | Score du 29 janvier au 28 février | Prix le 1er mars | Prix le 2 mars | Valeur le 2 mars pour 20 USDT investis |
|---|---:|---:|---:|---:|
| HBAR | −0,93 % | 0,09699 | 0,09801 | 20,2103 |
| TRX | −4,44 % | 0,2807 | 0,2832 | 20,1781 |
| UNI | −13,31 % | 3,748 | 3,929 | 20,9658 |
| NEAR | −14,76 % | 1,15 | 1,36 | 23,6522 |
| ADA | −16,04 % | 0,2735 | 0,2771 | 20,2633 |

1. **Signal.** NEAR passe de 1,375 à 1,172 USDT : `1,172 / 1,375 − 1 = −14,76 %`.
   Il est quatrième. Le sixième, AVAX, affiche −17,03 % et n’entre pas.
2. **Poids cible.** Cinq actifs à parts égales : `1 / 5 = 20 %` chacun.
3. **Achat.** Le 1er mars à la clôture, `100 × 0,20 / 1,15 = 17,3913` unités de NEAR.
4. **Valorisation.** Le 2 mars, elles valent `17,3913 × 1,36 ≈ 23,6522` USDT.
   Le portefeuille vaut **105,2697 USDT**, soit **+5,27 %** sur la journée.
5. **Poids effectif.** `23,6522 / 105,2697 ≈ 22,47 %`. NEAR contribue pour
   **+3,65 points d’indice**, pas +22,47 %. Aucun nouvel achat n’a eu lieu.

**Question de contrôle :** pourquoi l’indice vaut-il encore 100 le 1er mars ?
Parce que l’achat se fait à cette clôture, sans frais. Le portefeuille ne détenait
pas encore les cinq actifs pendant la variation entre le 28 février et le 1er mars.

## 4. Calculs

### Les cinq métriques du sujet

Notations : `V` est la valeur du portefeuille, `I` l’indice, `r` un rendement
quotidien, `n` le nombre de rendements. On a `I_t = 100 × V_t / V_0` et
`r_t = I_t / I_(t−1) − 1`. Avec 1 000 USDT au départ, un indice à 110
représente 1 100 USDT. Changer le capital ne change pas le rendement ici.

| Mesure | Calcul du moteur | Interprétation et piège |
|---|---|---|
| Rendement total | `I_fin / I_début − 1` | De 100 à 141,7248 : +41,72 %. On compose les rendements journaliers, on ne les additionne pas. |
| Rendement annualisé | `(I_fin / I_début)^(365/n) − 1` | `1,4172476^(365/274) − 1 ≈ 59,13 %`. Extrapolation composée, pas gain observé sur douze mois ni prévision. |
| Volatilité annualisée | `s × √365`, où `s = √[Σ(r_t − moyenne)² / (n−1)]` | Écart-type échantillonnal. 365 car les cryptos cotent tous les jours. La règle en racine du temps suppose notamment peu d’autocorrélation. |
| Sharpe annualisé | `(moyenne(r) − rf_jour) / s × √365` | `rf_jour = (1 + rf_annuel)^(1/365) − 1`. C’est la moyenne **arithmétique** des rendements quotidiens excédentaires, pas le rendement composé annualisé divisé par la volatilité. |
| Drawdown maximal | `min_t [I_t / max(I_0, …, I_t) − 1]` | De 226 à 140 : environ −38,05 %. Le sommet doit précéder le creux. Le moteur renvoie une valeur signée négative ou nulle. |

**Cas limites :** une seule clôture ne donne aucun rendement. Il faut au moins
deux rendements pour estimer l’écart-type. Si la volatilité est assimilée à zéro
(≤ 10⁻¹²), le Sharpe est indéfini et le moteur refuse une pondération inverse.
Les métriques indéfinies valent `None` et sont vides en CSV.

### Trois exercices à faire sans ordinateur

<details>
<summary>1. L’indice suit 100 → 110 → 99. Quelle performance, quel Sharpe à taux nul et quel drawdown ?</summary>

Les rendements sont +10 % puis −10 %. Leur moyenne est nulle, mais le total
est `1,10 × 0,90 − 1 = −1 %`. L’écart-type échantillonnal vaut
`√[(0,10² + 0,10²) / (2−1)] = 14,14 %` par jour. Le Sharpe vaut 0 car le
numérateur est nul. Le drawdown maximal vaut `99 / 110 − 1 = −10 %`.
Deux rendements suffisent au calcul, pas à une estimation fiable du risque.

</details>

<details>
<summary>2. Deux actifs ont des volatilités de 2 % et 4 %. Comment fonctionne la pondération inverse ?</summary>

Les poids bruts sont `1 / 0,02 = 50` et `1 / 0,04 = 25`. Diviser par 75 donne
66,67 % et 33,33 %. L’actif le moins volatil pèse deux fois plus. Cette méthode
ne tient pas compte des corrélations et ne garantit pas la variance minimale.

</details>

<details>
<summary>3. Comment plafonner 80 %, 18 %, 2 % à 40 % sans perdre de capital ?</summary>

Figer le premier à 40 %. Répartir les 60 % restants au prorata 18:2 donne
54 % et 6 %. Le deuxième dépasse à son tour : le figer à 40 % et attribuer
les 20 % restants au troisième. Résultat : **40 %, 40 %, 20 %**.
Une seule passe ne suffit pas. Avec quatre actifs à 20 % maximum, on ne peut
investir que 80 % : le programme lève `StrategyError`.

</details>

## 5. Questions

**Mode entraînement :** réponds sans ouvrir la correction, puis cite une classe,
un test ou un chiffre qui prouve ta réponse. Vise 30 à 45 secondes par question.
Ces questions sont des hypothèses d’entraînement, pas une liste annoncée par le jury.

<details>
<summary>1. Qu’est-ce qui fait de votre programme un framework et non six scripts ?</summary>

Un seul contrat, `run_backtest(config)`, un moteur et un résultat communs.
Les six scénarios changent les paramètres. On peut aussi ajouter une nouvelle
formule en implémentant une interface existante. Les titres du rapport restent
spécifiques aux six scénarios : ils ne font pas partie du contrat du moteur.

</details>

<details>
<summary>2. Le professeur demande un momentum sur 15 jours dans la DeFi. Faut-il écrire une classe ?</summary>

Non. On combine le thème et le signal existants. Pour le vérifier dans une
console Python ouverte à la racine du dépôt :

```python
from backtesting import run_backtest
from main import SCENARIOS, STUDY_DATA

resultat = run_backtest({
    "source": "csv", "data_dir": STUDY_DATA,
    "start_date": "2026-03-01", "end_date": "2026-11-30",
    "universe": SCENARIOS["defi"]["universe"],
    "strategy": {"signal": "momentum", "period": 15, "top_n": 3,
                 "weighting": "equal", "min_history": 31},
    "rebalance": "monthly", "initial_value": 100,
})
print(next(iter(resultat.target_weights.values())))
```

Le seuil d’entrée reste 31 clôtures, mais le score n’utilise que les 16 dernières.
C’est un exercice de configuration, pas un septième résultat de l’étude.

</details>

<details>
<summary>3. Et si je veux une formule de signal qui n’existe pas ?</summary>

Créer une sous-classe de `Signal`, définir les besoins en historique et la
méthode `score`, l’enregistrer dans `SIGNALS` et écrire un test. Le test
`test_new_signal_on_a_theme_without_changing_engine` dans [test_engine.py](tests/test_engine.py)
ajoute temporairement un signal de retournement. La classe du moteur ne change pas.
Une sélection entièrement différente de `TopN` nécessiterait aussi d’adapter la fabrique.

</details>

<details>
<summary>4. Quel test prouve que le moteur ne triche pas avec les données du jour ?</summary>

Dans `test_same_day_shock_only_changes_next_selection`, on change brutalement
un cours à J : la sélection à J est identique, la suivante peut changer. Le prix
de J peut modifier la quantité achetée, pas le score. Pour les capitalisations,
[test_data.py](tests/test_data.py) vérifie que celle de J ne remplace pas J−1.
Ces contrôles ne prouvent pas que l’univers est historiquement exact.

</details>

<details>
<summary>5. Pourquoi décaler les signaux ne supprime-t-il pas le biais de survivance ?</summary>

Le décalage protège la date des observations. La liste des candidats, elle,
vient du 26 décembre. Une crypto retirée avant cette date peut manquer et un
actif peut avoir changé de thème. `strict_history` vérifie les débuts de série,
pas les anciennes compositions. Il faudrait des listes archivées à chaque décision.

</details>

<details>
<summary>6. Que faites-vous si un cours ou une capitalisation manque ?</summary>

Un actif coté tardivement attend l’historique requis. Un trou dans une série
déjà commencée ou une capitalisation indispensable à une décision entraîne
une `DataError`. Pas de remplissage artificiel. Si l’historique demandé dépasse
les 365 jours de l’API CoinGecko, le moteur refuse la demande ; il faut une archive
réelle ou une période compatible. Un retrait de cote demanderait une règle de sortie.

</details>

<details>
<summary>7. Pourquoi mélanger des capitalisations USD et des prix USDT ?</summary>

Les capitalisations en USD servent à classer ou à former des proportions entre
actifs. La valorisation utilise uniquement des prix en USDT. Les montants ne sont
pas additionnés entre devises. Si la parité se rompt, un rendement en USDT n’est
pas un rendement en dollars.

</details>

<details>
<summary>8. Votre plafond de 20 % est-il faux si ETH pèse 22,56 % le 28 juillet ?</summary>

Non. Il porte sur la cible au rééquilibrage. Entre deux ordres, les quantités
sont constantes et les cours changent. Comparer les [cibles](outputs/study_2026/top10_cap/target_weights.csv)
aux [poids effectifs](outputs/study_2026/top10_cap/effective_weights.csv).
Un plafond quotidien impliquerait des transactions supplémentaires.

</details>

<details>
<summary>9. Pourquoi le Sharpe du momentum est-il de 1,05 et non de 59,13 / 63,30 ?</summary>

59,13 % est un taux composé annualisé. Le numérateur du Sharpe part de la
moyenne arithmétique des rendements quotidiens moins le taux quotidien sans
risque. L’exemple 100 → 110 → 99 montre que moyenne nulle et perte composée
peuvent coexister. Un Sharpe de 1,05 n’est pas un gain de 105 %.

</details>

<details>
<summary>10. D’où vient le gain du momentum ? Est-ce la preuve qu’il fonctionne toujours ?</summary>

ENA et AAVE apportent +28,57 et +23,23 points d’indice. Les autres positions
réunies retranchent 10,08 points. La performance est concentrée. Les neuf mois
et huit rééquilibrages après l’achat initial ne suffisent pas à établir une
supériorité durable. Il faut une autre période, avec les règles fixées à l’avance.

</details>

<details>
<summary>11. Quel serait l’effet des frais ?</summary>

Le rapport de référence est brut. Dans le [calcul de sensibilité](ETUDE.md),
la rotation moyenne du momentum est de 67,79 % par rééquilibrage. Avec une
hypothèse de 0,10 % sur les ventes et 0,10 % sur les achats, la performance
passe de +41,72 % à +40,19 %. On n’a pas inclus l’entrée initiale, la liquidation
ni le glissement. Ce n’est pas un tarif Binance observé. Le laboratoire permet
aussi de débiter les frais sur les montants réellement négociés, achat initial
compris. Avec la même hypothèse, il donne alors +40,06 % pour le momentum.

</details>

<details>
<summary>12. Quel a été le rôle de l’IA ? Quelle décision peux-tu défendre toi-même ?</summary>

Décrire honnêtement le travail réel de chacun, y compris les contributions de
l’IA. Choisir une décision que tu peux justifier, par exemple le décalage J−1.
Montrer la ligne concernée, expliquer l’erreur évitée et refaire le calcul de
NEAR sans assistance. Ne pas s’attribuer un contrôle qu’on n’a pas réalisé.

</details>

## 6. Répétitions

**Démonstration optionnelle pendant les questions (45 secondes).** Avant l'oral,
lancer `python -m streamlit run app.py --server.address 127.0.0.1`. Garder Smart
Momentum et choisir Momentum comme référence, avec les dates complètes et
0,10 % de frais. Dans « Frais et indicateurs », montrer que les deux règles
ne diffèrent que par le score : +14,90 % contre +40,06 % nets. La volatilité
annualisée baisse de 63,26 % à 59,00 %, mais le recul maximal se dégrade de
−38,15 % à −42,72 %. Une idée testable qui déçoit reste un résultat utile.
Ouvrir « Personnaliser la stratégie » pour montrer les règles de sélection et
« Méthode et configuration » pour retrouver le dictionnaire transmis au moteur.
Montrer ensuite [SmartMomentum](backtesting/signals.py) : deux objets calculent
le rendement et le risque ; la classe divise l’un par l’autre. En marché
baissier, diviser une perte par un risque élevé peut améliorer le classement.

| Séance | Deux tâches maximum | Critère de réussite |
|---|---|---|
| 1 · Construire | Préparer les huit diapositives en 16:9. Réutiliser les graphiques en plein écran. | Chaque titre exprime une idée ; aucune capture du code entier. |
| 2 · Comprendre | Tracer le chemin de `run_backtest` à `BacktestResult`. Refaire le calcul de NEAR. | Expliquer la différence entre score, cible, quantité et poids effectif sans lire. |
| 3 · Calculer | Résoudre les trois exercices. Comparer Bitcoin, momentum et faible volatilité. | Donner la formule, l’unité et une limite de chaque métrique. |
| 4 · Défendre | Répéter 10 minutes en groupe. Tirer six questions et se relancer pendant 10 minutes. | Chaque membre répond à une question de code et une question de finance. |
| 5 · Sécuriser | Refaire l’oral sans réseau. Vérifier la lisibilité et les fichiers sur l’ordinateur de présentation. | Fin avant 10 minutes, annexes accessibles même si la démo échoue. |

**Répartition proposée :** à deux, relais après la diapo 4 (4 min 20 / 5 min 10).
À trois, relais après les diapos 3 et 5 (2 min 50 / 2 min 30 / 4 min 10) :
le deuxième peut présenter le début de la diapo 6 pour équilibrer.
Dans tous les cas, chacun doit pouvoir expliquer la chronologie de J et J−1.

**Démonstration de secours, hors ligne.** Depuis la racine avec le venv activé :

```bash
python main.py
python -m pytest -q -k "new_signal or same_day_shock"
```

La première commande utilise **l’exemple fictif** et termine à 110,25. La deuxième
montre les deux tests d’extension et de chronologie. Pour régénérer l’étude réelle
avant l’oral, utiliser `python main.py --study`. Garder le [rapport déjà exporté](outputs/study_2026/etude_2026.pdf)
ouvert plutôt que de dépendre d’une exécution pendant les dix minutes.

**Dernier contrôle :** un camarade choisit au hasard une ligne de la courbe
ou une classe du diagramme. En moins d’une minute, indique ce qu’elle représente,
comment le programme la calcule ou l’utilise et une limite de cette interprétation.
