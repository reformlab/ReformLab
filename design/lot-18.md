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

**C'est la langue des décisions des ménages**, déplacée dans `reformlab/rules/` : mêmes nombres (une valeur, une par groupe, une colonne, `times`, `of`, `plus`, `minus`, `at_most`), mêmes conditions, mêmes classes. Ajouts, pour les deux : un plancher (`at_least`), les limites ci-dessus, et un nombre par groupe qui peut être lui-même un calcul. Deux colonnes existent toujours : `income_decile`, le dixième, et `year`, l'année simulée. Tout peut donc changer d'une année à l'autre sans mot de plus. `situations.py` reste dans `investment/`.

**Une politique écrit ses nombres directement** : ce sont ses choix. Une décision garde sa règle, une source par nombre.

**Ceux qui ne demandent pas leur aide.** Rien n'est tiré au sort. Un ménage compte pour une part qui reçoit et une part qui ne reçoit pas : les gagnants et les perdants sont donc justes. Avec plusieurs aides de ce genre, une hypothèse est affichée : ceux qui ne demandent pas l'une sont ceux qui ne demandent pas les autres. Elle ne change ni le coût ni l'effet moyen. Elle pousse les gagnants et les perdants vers les deux bouts : le plus de ménages possible ne reçoivent rien, et le plus possible reçoivent tout. Pour une seule aide, elle ne change rien et n'est pas affichée.

**Ce que les résultats disent en plus** : `transfer`, ce que chaque ménage peut attendre, `transfer_levy` pour un prélèvement, `transfer_concerned`, ceux qui remplissent les conditions, et `transfer_receivers`, ceux qui demandent l'aide ou paient. Dans un ensemble, chaque aide garde sa propre ligne, avec son nom.

## B. Un achat taxé

`purchase_aid` sait changer un prix, mais l'État ne reçoit rien. Une aide négative serait fausse : ceux qui ignorent l'aide ignoreraient le malus. Une option de décision reçoit donc un coût de plus, `tax`, payé à l'achat, compté en entier par l'acheteur et reçu par l'État. La politique l'ajoute à l'option de n'importe quelle décision, comme une aide, avec `options`.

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
options: {electric: {aid: 3000}, petrol: {tax: 1000}}
```

## Ce qui est refusé

Une colonne absente (celles qui existent sont citées), un mot que la colonne ne contient pas, un nom que rien n'utilise, des limites qui se contredisent, un montant sous 0, une part hors de 0 à 1, une ligne sans valeur dans une colonne lue, une année sans nombre. Rien d'autre.

## Ce que le format ne dira pas

Une règle qui dépend de tous les ménages à la fois (enveloppe fermée, bonus-malus équilibré, 60 % du revenu médian : l'assistant peut essayer plusieurs montants et lire le budget), d'une autre politique du même ensemble, de plusieurs années d'un même ménage, ou de chaque personne d'un ménage. Personne ne change son revenu ni son énergie à cause d'une aide annuelle.
