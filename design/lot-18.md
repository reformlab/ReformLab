# Lot 18 : une aide ciblée générale

31 décembre 2026. Demande de Lucas : « être capable de tout pouvoir modéliser ». Le mécanisme passe avant les données.

## A. Une aide ou un prélèvement chaque année : le type `transfer`

| Champ | Ce qu'il dit | Sans lui |
|---|---|---|
| `who` | Les conditions : valeurs acceptées d'une colonne, ou limites (`at_least`, `above`, `at_most`, `below`) | Tous les ménages |
| `amount` | Le montant par an et par ménage, en euros, 0 ou plus | Refusé |
| `take_up` | La part de ceux qui y ont droit et la reçoivent, de 0 à 1 | Tous |
| `paid_by` | `state` : une aide. `households` : un prélèvement | `state` |
| `values` | Des nombres nommés, avec unité et source. Un nombre peut en nommer un autre, une condition aussi | Aucun |
| `classes` | Des groupes faits par des conditions, comme des tranches de revenu : le premier rempli compte | Aucun |
| `replaces` | Ce que la politique remplace : `energy_voucher`, `carbon_tax`, ou d'autres règles écrites pareil | Rien : comparée à rien |
| `variants` | D'autres valeurs possibles d'une hypothèse : elles font la fourchette | Aucune |
| `source` | Le texte officiel | Le résultat dit que c'est un choix de l'utilisateur |

**Le plus court** : « 200 € par an pour les trois premiers dixièmes chauffés au gaz » tient en deux lignes, tout le reste a une valeur par défaut (`aid-gas-homes.yaml`).

```yaml
who: {income_decile: {at_most: 3}, heating: [gas]}
amount: 200
```

**C'est la langue des décisions des ménages**, déplacée dans `reformlab/rules/` : mêmes nombres (une valeur, une par groupe, une colonne, `times`, `of`, `plus`, `minus`, `at_most`), mêmes conditions, mêmes classes. Ajouts, pour les deux : un plancher (`at_least`), les limites ci-dessus, et un nombre par groupe qui peut être lui-même un calcul. Deux colonnes existent toujours : `income_decile`, le dixième, et `year`, l'année simulée. Tout peut donc changer d'une année à l'autre sans mot de plus.

**Une politique écrit ses nombres directement** : ce sont ses choix. Une décision garde sa règle, une source par nombre.

**Ceux qui ne demandent pas leur aide.** Rien n'est tiré au sort. Un ménage compte pour une part qui reçoit et une part qui ne reçoit pas : les gagnants et les perdants sont donc justes. Avec plusieurs aides de ce genre, une hypothèse est affichée : ceux qui ne demandent pas l'une sont ceux qui ne demandent pas les autres. Elle ne change ni le coût ni l'effet moyen. Elle pousse les gagnants et les perdants vers les deux bouts : le plus de ménages possible ne reçoivent rien, et le plus possible reçoivent tout. Pour une seule aide, elle ne change rien et n'est pas affichée.

**Ce que les résultats disent en plus** : `transfer`, ce que chaque ménage peut attendre, `transfer_levy` pour un prélèvement, `transfer_concerned`, ceux qui ont droit à plus de 0 € ou doivent plus de 0 €, et `transfer_receivers`, ceux qui demandent l'aide ou paient. Dans un ensemble, chaque aide garde sa propre ligne, avec son nom.

## B. Un achat taxé

`purchase_aid` savait changer un prix, mais l'État ne recevait rien. Une aide négative serait fausse : ceux qui ignorent l'aide ignoreraient le malus. Une option de décision a donc un coût de plus, `tax`, payé à l'achat, compté en entier par l'acheteur et reçu par l'État.

Une politique ajoute une taxe, ou une aide de l'État, à l'option de n'importe quelle décision, dans le `changes` qui existait déjà : `<option>.tax`, `<option>.aid`, et `<marché>.<option>.tax` quand la décision a plusieurs marchés, comme le neuf et l'occasion. Rien n'est à prévoir dans la décision. Le montant est un nombre de la même langue. Avec `who`, il ne vaut que pour certains. Plusieurs règles s'ajoutent, et chacune peut changer avec `year`.

**Dans les résultats**, la taxe est comptée comme une aide, avec un payeur de plus, les acheteurs : `purchase_tax`, avec sa fourchette, ce que chaque groupe paie, ce qui est pris à ceux qui achètent la même chose quand même. Elle est dans la recette et le budget de l'État. Elle n'est pas dans l'effet sur les revenus, comme le prix et l'aide n'y sont pas : l'écran le dit. Le coût pour l'État d'un achat de plus compte l'aide moins la taxe de la même décision.

L'exemple `next_car` est inventé : trois voitures, avec des parts, des prix et une réaction déclarés comme hypothèses, chacun avec sa fourchette. Pour la France, `car` a deux marchés, sans dire le poids ni le CO2 des voitures : un malus sur ces critères attend des ventes par CO2 et par masse.

## C. Ce qui dépend des autres ménages, des autres politiques et des choix

Quatre mots de plus, dans la même langue. Ils valent partout où un nombre ou une colonne est attendu.

| Ce qu'on veut dire | Comment on l'écrit |
|---|---|
| Ce que le ménage a choisi pendant la simulation | La colonne que la décision remplit : `who: {car: [electric]}`. `heating_at_first` garde ce qu'il avait au début : `who: {heating_at_first: [gas], heating: [heat pump]}`, ceux qui ont quitté le gaz |
| Le tiers le plus pauvre, les premiers 5 % | `income_rank`, la place du ménage de 0 à 100, qui existe toujours comme `income_decile` : `who: {income_rank: {below: 5}}` |
| 60 % du revenu médian | `median_of`, la médiane d'un nombre parmi tous les ménages : `{median_of: {column: income, of: {column: consumption_units}}, times: 0.6}` |
| La moitié de la taxe carbone payée | `policy`, ce que le ménage paie ou reçoit pour une autre politique de l'ensemble : `amount: {policy: carbon_tax, times: 0.5}` |
| Une enveloppe entièrement partagée | `budget`, en euros par an : `budget: 1000000000`. `amount` dit alors comment la partager : autant pour chacun si rien n'est écrit, `{column: persons}` pour autant par personne |
| La taxe carbone rendue | Le même mot `policy` dans `budget` y est le total de tous les ménages : `budget: {policy: carbon_tax, times: 0.8}` |
| Une enveloppe fermée | `budget: {at_most: 1000000000}` : chacun reçoit `amount` en euros, réduit pour tous dans la même proportion quand le total dépasse |

**La date.** Une aide de l'année N se lit sur ce que le ménage possède et consomme au 1er janvier de N, donc après les choix de N-1, comme les colonnes `own_…` des résultats. Un ménage électrique à 30 % reçoit 30 % de l'aide, et il compte pour 30 % dans une enveloppe.

**Ce que cela ne fait pas.** `policy` ne voit que les politiques placées avant elle dans l'ensemble, donc jamais deux politiques qui se paient l'une l'autre. Une enveloppe ne sert pas les premiers arrivés : elle réduit tout le monde. Une ligne du tableau est tout entière d'un côté d'un rang. Un ménage de deux voitures compte comme si elles étaient pareilles.

## Cinq exemples

```yaml
# 1. Une aide qui baisse quand le revenu monte : 300 €, moins 10 % de ce qui dépasse 10 000 € par unité
who: {per_unit: {below: 13000}}
values: [{name: per_unit, column: income, of: {column: consumption_units}}]
amount: {value: 300, minus: {value: 0.1, times: {value: per_unit, minus: 10000}}, at_least: 0, at_most: 300}

# 2. Le chèque énergie de 2025 (une taille sur trois) : l'épreuve du format
values: [{name: per_unit, column: tax_income, of: {column: tax_units}}]
classes:
  band: [{name: "1", who: {per_unit: {below: 5700}}}, {name: "2", who: {per_unit: {below: 6800}}}, …, {name: none}]
  size: [{name: one, who: {tax_units: {at_most: 1}}}, …]
amount: {by: size, value: {one: {by: band, value: {"1": 194, "2": 146, "3": 98, "4": 48, none: 0}}, …}}

# 3. Une part de la facture, au plus 400 €, demandée par 60 % des propriétaires et 80 % des autres
amount: {value: 0.25, times: bill, at_most: 400}
take_up: {by: tenure, value: {owner: 0.6, tenant: 0.8}}

# 4. Un prélèvement sur les trois derniers dixièmes, plus élevé en 2027
paid_by: households
who: {income_decile: {at_least: 8}}
amount: {by: year, value: {2026: 100, 2027: 150}}

# 5. Un bonus et un malus à l'achat d'une voiture (partie B)
policy_type: purchase_aid
decision: next_car
changes:
  electric.aid: {amount: 4000, who: {income_decile: {at_most: 5}}}
  heavy.tax: {by: year, value: {2026: 1000, 2027: 2000}}
```

## Ce qui est refusé

Une colonne absente (celles qui existent sont citées), un mot que la colonne ne contient pas, un nom que rien n'utilise, des limites qui se contredisent, un montant sous 0, une part hors de 0 à 1, une ligne sans valeur dans une colonne lue, une année sans nombre. Rien d'autre.

## Ce que le format ne dira pas

Une règle qui dépend de tous les ménages à la fois (enveloppe fermée, bonus-malus équilibré, 60 % du revenu médian : l'assistant peut essayer plusieurs montants et lire le budget), d'une autre politique du même ensemble, de plusieurs années d'un même ménage, ou de chaque personne d'un ménage. Personne ne change son revenu ni son énergie à cause d'une aide annuelle.

## Où reprendre

- **Fait** : une aide se lit chaque année sur ce que le ménage possède et consomme, et sa fourchette aussi.
- **À écrire** : `income_rank`, `median_of`, `policy` et `budget`, décrits en C. Le code n'en a encore aucun.
- **À trancher avec un test chacun** : `policy: carbon_tax` est tout ce que la taxe prend, un autre mot dit ce qu'elle ajoute à la loi. La médiane dit si elle compte les ménages ou les personnes. Un rang met les revenus égaux du même côté. Une politique absente, placée après, ou qui ne rapporte rien une année est refusée ou signalée. L'enveloppe dit chaque année de combien elle réduit le montant.
- **Où** : `orchestrator/steps.py` et `_simulate` de `templates/sensitivity.py` calculent les politiques une à une sans se passer leurs résultats. `Context` de `templates/context.py` est fait pour les porter.
- **Ensuite** : le bonus que son malus finance, `electric.aid: {amount: 1, budget: {policy: purchase_aid}}`, cherché chaque année dans `investment/model.py`. Puis l'écran.
