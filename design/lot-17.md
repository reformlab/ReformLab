# Lot 17 : familles types

Conception du 31 décembre 2026. **Fait** : juge, calcul, adresse, outil de l'assistant, écran. L'utilisateur décrit une famille, change une politique, et lit ce qu'elle reçoit et paie avant et après.

**Première ligne de l'écran, et seule fois où c'est dit** : « Une famille que vous décrivez, qui demande tout ce à quoi elle a droit. Ce n'est ni un coût, ni la moyenne des familles. »

## 1. Ce que l'utilisateur décrit

| Champ | Au départ |
|---|---|
| Adultes : un ou deux. Pour chacun : âge, salaire brut, retraite brute, handicap de 80 % ou plus | deux, 40 ans, un Smic et 0, 0, non |
| Âges des enfants, moins de 20 ans | 4 et 8 ans |
| Logement : locataire du privé, propriétaire sans emprunt, logé gratuitement. Loyer et zone | locataire, 700 €, zone 2 |

- **Jusqu'à quatre familles côte à côte.** Une seule chose varie : le salaire du premier adulte (de 0 à 3 Smic, 61 points), le loyer (de 0 à 1 500 €) ou le nombre d'enfants (de 0 à 5 ; ceux qu'on ajoute ont 10 ans, écrit à l'écran).
- **La situation est la même tous les mois depuis 2024**, comme dans les cas types de la DREES. L'écart d'OpenFisca sur les mois lus par le RSA ne joue donc pas.
- Écrit à l'écran : métropole, pas d'épargne, un parent seul ne reçoit pas de pension alimentaire. HLM, chômage, pension d'invalidité, étudiants, séparations en cours de mois : absents. Une personne de 20 ans ou plus qui n'est pas l'un des deux adultes est refusée, avec la raison : les allocations familiales s'arrêtent à 20 ans, et chaque prestation la compte à sa façon.

## 2. Ce qu'on peut changer

- **Les montants déjà comparés aux textes officiels**, dans `templates/benefit_amounts.json` : 131, dont 13 de l'impôt. Une ligne par nombre : place dans OpenFisca, valeur à chaque date, texte officiel. Le test les compare tous. **116 ont un nom et peuvent être changés**, et un test vérifie que chacun change un chiffre. Les autres ne servent pas à ces familles (prime de naissance, congé parental, APL, Smic), ou OpenFisca ne les lit pas : il prend la moitié du taux plein de la Paje au lieu du taux partiel.
- **Le reste vient d'OpenFisca** : valeur en vigueur et prestations touchées. Changer la base des prestations familiales en fait bouger plusieurs, et l'écran le montre.
- Les **nombres de l'impôt** du lot 9 gardent leur nom et leur place, avec la valeur de 2026. La réduction pour revenus modestes n'existe plus : elle n'y est pas. Les deux plafonds du quotient familial s'ajoutent. `check_changes` et `with_changes` servent aux deux : un nom inconnu est refusé. Deux limites dans le mauvais ordre et un loyer plafond à zéro le sont aussi : OpenFisca paierait deux montants à la fois, ou diviserait par zéro.
- **Pourquoi pas tout OpenFisca** : pour quatre familles d'essai, il lit 542 nombres. Tous ont un nom français, 218 un nom anglais, souvent vague. En ouvrir un de plus : une ligne et son texte officiel. Un test refuse une ligne qui ne change aucun résultat.
- **On ne peut pas changer** une règle qui n'est pas un nombre (qui a droit, quels revenus comptent), créer une prestation, ni le Smic.

## 3. L'année

**Barème de novembre 2026**, celui des cas vérifiés, appliqué à tous les mois d'avant, comme si les prestations l'avaient toujours eu ; impôt payé en 2026 sur les revenus de 2025. L'année est douze fois ce mois, et la rentrée scolaire et l'impôt sont divisés par douze dans le mois. Les barèmes changent le 1er janvier et le 1er avril 2027 : l'écran donne la date.

## 4. Comment c'est jugé

Les 239 chiffres et leurs tolérances sont dans [`published.csv`](../validation/example_families/published.csv), fixés avant tout calcul de l'outil sur ces cas. Aucune tolérance ne bougera, aucun cas ne disparaîtra.

1. **Les cas types de la DREES** : [*Minima sociaux et prestations de solidarité*, édition 2025](https://www.drees.solidarites-sante.gouv.fr/sites/default/files/2025-12/Drees-Pano-MS%202025.pdf), fiche 04, barème de janvier 2025. Huit familles, sans revenu puis au Smic (tableaux 3 et 4), et quatre avec le minimum vieillesse ou l'AAH (encadré 1) : **2 € par prestation, 4 € sur le revenu disponible**. La prime de Noël et la majoration pour la vie autonome, comptées par la DREES, sont retirées à la main.
2. **La courbe** : les 24 salaires où RSA, prime d'activité et aide au logement s'arrêtent (tableau 2), à **un pas de 2,5 % du Smic** près ; le revenu à mi-Smic (tableau 5) ; la baisse de 38 € quand le RSA s'arrête.
3. **Edifis, la maquette de la DREES**, sur sa propre page : une famille en juillet 2025 et en juin 2026. Edifis calcule chaque prestation avec ses propres programmes R, dont la liste est publiée. Que la fiche 04 vienne d'Edifis : non vérifié, elle ne fait que la citer.
4. **Novembre 2026** : neuf cas déjà calculés à la main et quatorze réformes calculées à la main avec la loi, à 1 € près. Le Smic net publié.
5. **Impôt** : les exemples de service-public.gouv.fr pour les revenus de 2025 (fiches F1419 et F34328), onze cas à un centime près dans `test_benefit_amounts.py`.

Hypothèses de la DREES reprises : loyer de 700 € en zone 2, au-dessus du plafond et sous le seuil où l'aide baisse ; enfants de 12 et 13 ans, pour la rentrée scolaire du collège ; un seul salaire par couple.

**Résultat : 165 des 167 chiffres qui disent quelque chose sont dans leur tolérance**, et les onze exemples de l'impôt, arrondis à l'euro. Pour les 72 autres, zéro est attendu et zéro est obtenu. Hors tolérance : une coquille de la DREES (195 % imprimé à côté de 2 853 €, qui font 200 %) et le RSA de juin 2026 (− 3,69 €), dont la moitié seulement est expliquée. Tout est dans [`validation/README.md`](../validation/README.md).

**Ce qu'aucun chiffre publié ne montre : les droits qui ne s'ajoutent pas.** Quarante-cinq familles calculées à la main avec le texte de loi : AAH avec un salaire, une pension ou le minimum vieillesse, seul ou en couple, RSA avec l'AAH, Paje avec le complément familial, jumeaux, âges au bord d'un droit, aide au logement avec un loyer élevé et l'AAH. OpenFisca en calculait mal sept sortes. Les règles de l'AAH sont corrigées par ses propres entrées, celles des enfants dans `computation/openfisca_corrections.py`, pour tous les calculs : voir [`benefits-2026.md`](benefits-2026.md), section 3.

**Vérifié ou non, famille par famille.** « Vérifié » veut dire : avec la loi en vigueur, pour une famille d'une sorte comparée ici. Pour chaque famille, la réponse donne les montants jamais comparés à un chiffre publié, et ce qui en est la cause : deux salaires, une retraite, un handicap avec un revenu ou un enfant, plus de trois enfants, des jumeaux de moins de 3 ans, un loyer hors de 400 à 700 € en zone 2. Un test compare cette liste à `published.csv`. Une réforme n'a pas de chiffre officiel : après elle, rien n'est vérifié.

**Ce que la réponse demande ou signale** : un revenu de plus de 10 000 € par mois, qui est peut-être celui d'une année ; le RSA qui commence à 25 ans, si tous les adultes sont plus jeunes ; le minimum vieillesse, qui ne monte que si son montant et son plafond montent ensemble. Un locataire sans loyer est refusé.

Écarts connus, écrits avec la prestation :

- RSA et prime d'activité : trop bas de 0,5 % des prestations familiales, soit 0,76 € avec deux enfants ;
- la rentrée scolaire suit l'âge donné : un anniversaire en fin d'année peut donner droit à plus ;
- une aide au logement de 5 à 10 €, que la loi ne verse pas ;
- avec un salaire : minimum vieillesse trop haut de 13 € au plus, 22 € pour un couple ;
- AAH avec un salaire : non vérifiée, aucun montant publié. Avec une retraite et un salaire, une remarque donne aussi l'AAH de l'autre lecture de la loi, et ce que le revenu disponible y perd.

## 5. Où cela va

| Morceau | Lignes |
|---|---|
| `computation/example_families.py` : familles, refus, calcul | 393 |
| `computation/example_family_notes.py` : limites, ce qui n'a pas été comparé, remarques | 249 |
| `templates/benefit_amounts.json` et `benefits.py` : 131 nombres, leur lecture, état des prestations (− 268 lignes dans le test) | 147 + 166 |
| Une adresse, `/api/families` : lire le formulaire, calculer | 90 |
| Un outil de l'assistant, `example_families`, qui appelle cette adresse | 65 |
| Tests sans imitation, juge compris | 620 |
| Un écran, « Familles types », à côté des quatre étapes : formulaire, tableau avant et après, une courbe. `FamiliesScreen.tsx`, `components/families/`, `utils/families.ts`, `api/families.ts` | 605 |
| Tests de l'écran, sur les réponses enregistrées du vrai serveur | 151 |

- **Réutilisé** : `Parameter`, `ParametersForm`, `with_changes`, le chargement d'OpenFisca et sa file d'attente, `Chart`. La courbe est `Points`, avec une option de 4 lignes qui relie les points : salaire en bas ; en haut, au choix, le revenu disponible, une prestation, ou ce qui reste d'un euro net gagné en plus.
- **Pas fait** : aucune sauvegarde sur le serveur (le CSV porte la famille, la réforme et les versions), aucun total, aucune population, aucun choix de l'année, ni bourses, ni prime de Noël, ni chèque énergie : leur barème de 2026 n'est pas comparé.

## 6. Temps et mémoire, mesurés

OpenFisca-France 177.1.10, un cœur. Une famille avec la loi en vigueur : **5 à 6 s de processeur**. Avec une réforme, d'une famille à quatre et leur courbe de 61 salaires : **10 à 13 s**, et 383 Mo au plus. Le temps vient du nombre de mois et de variables, peu du nombre de points. Sur une machine partagée avec quinze autres calculs, la même demande a attendu 26 à 33 s : je n'ai pas pu la mesurer sur une machine libre. Un seul calcul à la fois : une seconde demande attend. Le premier appel charge OpenFisca : 3 s de plus.
