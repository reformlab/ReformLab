# Lot 17 : familles types

Conception du 31 décembre 2026, avant tout code. L'utilisateur décrit une famille, change une politique, et lit ce qu'elle reçoit et paie avant et après.

**Première ligne de l'écran, et seule fois où c'est dit** : « Une famille que vous décrivez, qui demande tout ce à quoi elle a droit. Ce n'est ni un coût, ni la moyenne des familles. »

## 1. Ce que l'utilisateur décrit

| Champ | Au départ |
|---|---|
| Adultes : un ou deux. Pour chacun : âge, salaire brut, retraite brute, handicap de 80 % ou plus | deux, 40 ans, un Smic et 0, 0, non |
| Âges des enfants, moins de 20 ans | 4 et 8 ans |
| Logement : locataire du privé, propriétaire sans emprunt, logé gratuitement. Loyer et zone | locataire, 700 €, zone 2 |

- **Jusqu'à quatre familles côte à côte.** Une seule chose varie : le salaire du premier adulte (de 0 à 3 Smic, 61 points), le loyer (de 0 à 1 500 €) ou le nombre d'enfants (de 0 à 5 ; ceux qu'on ajoute ont 10 ans, écrit à l'écran).
- **La situation est la même tous les mois depuis 2024**, comme dans les cas types de la DREES. L'écart d'OpenFisca sur les mois lus par le RSA ne joue donc pas.
- Écrit à l'écran : métropole, pas d'épargne, un parent seul ne reçoit pas de pension alimentaire. HLM, étudiants, séparations en cours de mois : absents. Une personne de 20 ans ou plus qui n'est pas l'un des deux adultes est refusée, avec la raison : les allocations familiales s'arrêtent à 20 ans, et chaque prestation la compte à sa façon.

## 2. Ce qu'on peut changer

- **Les montants déjà comparés aux textes officiels** : 118 dans `test_benefit_amounts.py`, moins ceux que ces familles n'utilisent pas. La liste quitte le test pour un fichier de données, que le test et le formulaire lisent. Une ligne par nombre : place dans OpenFisca, nom en deux langues, valeur et texte officiels.
- **Le reste vient d'OpenFisca** : valeur en vigueur et prestations touchées. Changer la base des prestations familiales en fait bouger plusieurs, et l'écran le montre.
- Les **12 nombres de l'impôt** du lot 9 gardent leur nom et leur place. Leur valeur devient celle de l'année. `check_changes` et `with_changes` servent aux deux : un nom inconnu est refusé.
- **Pourquoi pas tout OpenFisca** : pour quatre familles d'essai, il lit 542 nombres. Tous ont un nom français, 218 un nom anglais, souvent vague. En ouvrir un de plus : une ligne et son texte officiel. Un test refuse une ligne qui ne change aucun résultat.
- **On ne peut pas changer** une règle qui n'est pas un nombre (qui a droit, quels revenus comptent), créer une prestation, ni le Smic.

## 3. L'année

**Barème de novembre 2026**, celui des cas vérifiés ; impôt payé en 2026 sur les revenus de 2025. L'année est douze fois ce mois, et la rentrée scolaire et l'impôt sont divisés par douze dans le mois. Les barèmes changent le 1er janvier et le 1er avril 2027 : l'écran donne la date.

## 4. Comment c'est jugé

Les 239 chiffres et leurs tolérances sont dans [`published.csv`](../validation/example_families/published.csv), fixés avant tout calcul de l'outil sur ces cas. Aucune tolérance ne bougera, aucun cas ne disparaîtra.

1. **Les cas types de la DREES** : [*Minima sociaux et prestations de solidarité*, édition 2025](https://www.drees.solidarites-sante.gouv.fr/sites/default/files/2025-12/Drees-Pano-MS%202025.pdf), fiche 04, barème de janvier 2025. Huit familles, sans revenu puis au Smic (tableaux 3 et 4), et quatre avec le minimum vieillesse ou l'AAH (encadré 1) : **2 € par prestation, 4 € sur le revenu disponible**. La prime de Noël et la majoration pour la vie autonome, comptées par la DREES, sont retirées à la main.
2. **La courbe** : les 24 salaires où RSA, prime d'activité et aide au logement s'arrêtent (tableau 2), à **un pas de 2,5 % du Smic** près ; le revenu à mi-Smic (tableau 5) ; la baisse de 38 € quand le RSA s'arrête.
3. **Edifis, la maquette de la DREES**, sur sa propre page : une famille en juillet 2025 et en juin 2026. Edifis calcule chaque prestation avec ses propres programmes R, dont la liste est publiée. Que la fiche 04 vienne d'Edifis : non vérifié, elle ne fait que la citer.
4. **Novembre 2026** : neuf cas déjà calculés à la main et quatorze réformes calculées à la main avec la loi, à 1 € près. Le Smic net publié.
5. **Impôt** : les exemples de service-public.gouv.fr pour les revenus de 2025 (fiches F1419 et F34328), onze cas à un centime près dans `test_benefit_amounts.py`.

Hypothèses de la DREES reprises : loyer de 700 € en zone 2, au-dessus du plafond et sous le seuil où l'aide baisse ; enfants de 12 et 13 ans, pour la rentrée scolaire du collège ; un seul salaire par couple.

**État de chaque prestation, à côté du chiffre.** « Vérifié » veut dire : sous la loi actuelle, pour les familles comparées ici. Une personne handicapée avec trois enfants, par exemple, n'a jamais été comparée. Vérifiées : allocations familiales, complément familial, rentrée scolaire, Paje de base, RSA, prime d'activité, aide au logement, minimum vieillesse, AAH. Non vérifiés tant que le juge n'a pas parlé : soutien familial, impôt. Une réforme n'a pas de chiffre officiel : elle est toujours « non vérifiée ». Écarts connus, écrits avec la prestation : jumeaux de 18 ans (− 76,51 € par mois), RSA et prime avec deux enfants (− 0,76 €), très petite aide au logement (6 € au lieu de 0).

## 5. Où cela va

| Morceau | Lignes, environ |
|---|---|
| `computation/example_families.py` : familles, calcul, état des prestations | 200 |
| Données des 118 nombres (− 170 lignes dans le test), et leur lecture | 118 + 50 |
| Une adresse, `/api/families` : lire le formulaire, calculer | 90 |
| Un outil de l'assistant, qui appelle cette adresse | 35 |
| Un écran, à côté des quatre étapes : formulaire, tableau avant et après, une courbe ; textes en deux langues | 320 |
| Tests sans imitation, juge compris | 250 |

- **Réutilisé** : `Parameter`, `ParametersForm`, `with_changes`, le chargement d'OpenFisca et sa file d'attente, `Chart`. La courbe est `Points`, avec une option de 4 lignes qui relie les points : salaire en bas ; en haut, au choix, le revenu disponible, une prestation, ou ce qui reste d'un euro net gagné en plus.
- **Pas fait** : aucune sauvegarde sur le serveur (le CSV porte la famille, la réforme et les versions), aucun total, aucune population, aucun choix de l'année, ni bourses, ni prime de Noël, ni chèque énergie : leur barème de 2026 n'est pas comparé.

## 6. Temps et mémoire, mesurés

OpenFisca-France 177.1.10, un cœur. Une courbe de 61 points : **2,9 s et 222 Mo** pour une loi. Quatre familles de tailles différentes calculées ensemble, avant et après : **9,8 s et 288 Mo**, dont 0,8 s pour changer la loi. Le temps vient du nombre de mois et de variables, peu du nombre de points (301 points : 3,7 s). Le premier appel charge OpenFisca : 3 s de plus.
