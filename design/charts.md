# Lot 10 quater : des graphiques clairs

Écrit le 30 décembre 2026, avant l'écran ; à jour du code.

**But.** Un responsable d'administration a cinq minutes devant un résultat. Sans faire défiler la page, il lit une phrase, trois ou quatre chiffres et un graphique ; les explications sont dessous, repliées. Ensuite il pose ses questions une à une, sans apprendre à se servir d'un outil de graphiques.

**Ce qui manquait.** Le seul graphique donnait une moyenne par dixième. Avec l'exemple de l'accueil, le premier dixième gagne 73 € en moyenne, mais 26 % de ses ménages perdent, et un sur dix perd plus de 94 €. Rien à l'écran ne le montrait.

## Les neuf vues

Un choix « Regarder », dans l'ordre où les questions viennent. Le titre du graphique est la question.

| Regarder | Question en titre | Forme | Table du serveur |
| --- | --- | --- | --- |
| Effet en euros | Qui gagne et qui perd, en moyenne ? | Barres autour de zéro, avec la fourchette | `means` |
| Gagnants et perdants | Combien gagnent, combien perdent ? | Barres empilées sur 100 % | `means` |
| Effet en part du revenu | L'effet est-il important par rapport au revenu ? | Barres autour de zéro | `means` |
| Dispersion | Dans un même groupe, l'effet est-il le même pour tous ? | Trait d'au moins 80 % des ménages, rectangle de 50 %, médiane | `spread` |
| Répartition des montants | Combien gagnent ou perdent chaque montant ? | Une barre couchée par tranche de montant | `distribution` |
| Un point par ligne | À niveau de vie égal, l'effet est-il le même ? | Nuage de points, taille selon le poids | `points` |
| Qui reçoit l'aide ? | Qui reçoit l'aide ? | Une barre par groupe, pâle pour l'aide de la loi actuelle ; empilée par payeur quand il y en a deux. Seulement avec une aide à l'achat | `aid` |
| Ce que possèdent les ménages | Ce que possèdent les ménages change-t-il au fil des années ? | Un graphique par objet suivi (voitures électriques, logements au gaz…), chacun à son échelle. Pour chaque année, une barre pâle avec la loi actuelle et une avec les politiques, avec sa fourchette. Seulement quand les ménages décident | `owned` |
| Budget de l'État | Que reçoit l'État, et que gagne-t-il ou perd-il ? | Payé par les ménages, une barre pour ce que verse chaque politique, une barre pour chaque loi remplacée (pâle : au-dessous de zéro, un impôt que l'État percevait déjà ; au-dessus, une aide qu'il versait déjà), et la variation, qui est leur somme | `budget` |

**« Par »** : dixième, année (choisie d'abord pour ce que possèdent les ménages), puis chaque colonne de la population. **« Puis par »** croise avec une seconde dimension : barres groupées, ou rectangles côte à côte. L'année et le croisement sont donc des choix, pas des graphiques de plus. Pour la répartition des montants et le nuage, une colonne donne la couleur.

**Une aide à l'achat** : elle ne change pas les revenus, donc une simulation qui n'a que des aides ne montre que « Qui reçoit l'aide ? », ce que possèdent les ménages et le budget de l'État. Avant eux, chaque décision a ses chiffres et un graphique « qui choisit quoi ? », sans les politiques et avec elles (`POST /api/indicators/choices`). Une option prise par au moins 90 % de chaque groupe, sans les politiques et avec elles, n'est que dans le tableau : elle écraserait les autres.

**Une réforme de l'impôt sur le revenu** : les mêmes vues, qui parlent de foyers fiscaux. Elle ne porte que sur une année : « Par année » n'est alors pas proposé.

**Plusieurs simulations** : les mêmes vues. Sans second groupe, une couleur par simulation sur le même graphique. Avec un second groupe, et pour le nuage, la répartition et l'État, un graphique par simulation, à la même échelle et avec les mêmes tranches. Avant le graphique, l'effet sur le premier dixième est à côté de ce que chaque simulation coûte à l'État. Pour les gagnants et perdants, les barres montrent alors la part de ceux qui perdent, et le tableau donne le reste.

## Règles

- Le serveur calcule, l'écran dessine. Une vue est une table plate, `indicators/views.py`. La table du graphique, son CSV et ses barres sont la même table.
- Trois formes, trois composants, dans `components/charts/` : `Bars` (simples, groupées, empilées, groupées et empilées, debout ou couchées), `Spread` et `Points`. Un cadre commun, `Chart`, porte le titre, la légende, la table et les téléchargements. Les graphiques d'une population et ceux des décisions les utilisent aussi.
- Au plus cinq couleurs. Une colonne qui a plus de valeurs garde les quatre qui comptent le plus de ménages dans toute la simulation, et le serveur réunit les autres, en gris. Il donne cette liste (`colours`) avec chaque vue : une valeur garde sa couleur d'une vue à l'autre, même quand une autre manque. Des nombres, comme celui des voitures, sont rangés et ont cinq nuances d'un même bleu.
- Gains en vert foncé, pertes en orange : le vert et le rouge d'avant se confondent pour un daltonien (écart de 4 sur une échelle où il en faut 8). Les couleurs voisines alternent foncé et clair, et la légende suit l'ordre des barres : cela reste lisible en noir et blanc.
- Le montant est écrit au bout de la barre quand il y a la place, et la fourchette est un trait le long de la barre : on lit les deux. Zéro est toujours visible, et l'axe ne s'étire jamais sur des montants qui s'écriraient tous zéro. Les flèches du clavier parcourent les barres.
- Une moyenne de moins d'un centime est un reste d'arrondi : elle vaut zéro, comme pour les gagnants (`changes` de `groups.py`, seule fonction qui calcule les effets moyens de l'écran). La variation du budget de l'État reste, elle, la somme de ses barres.
- Une tranche de montants contient sa borne la plus proche de zéro : 50 € est dans « 50 € à moins de 100 € », pour un gain comme pour une perte. Plusieurs simulations ont les mêmes tranches, dans le même ordre.
- Un groupe de moins de 20 lignes de la population est fragile : une phrase le dit, et le tableau donne le nombre de lignes. Une population dont chaque ligne est la moyenne de nombreux ménages (`averages` dans sa recette) n'est pas concernée. Ce seuil est celui sous lequel Eurostat ne publie pas un chiffre de l'enquête sur les revenus (métadonnées de EU-SILC, 7.2).
- Sous l'effet par dixième, une ligne nomme la colonne de la population dont l'effet dépend davantage que du dixième, et un lien l'ouvre. Ses groupes expliquent au moins 5 points de plus de la variance de l'effet, une fois retiré ce que donneraient des groupes tirés au sort (moyenne et trois écarts-types). L'écart entre le groupe le plus haut et le plus bas ne suffit pas : il grandit avec le nombre de groupes. Dans l'exemple de l'accueil, le nombre de voitures explique environ 51 % de la variance, et le dixième environ 5 %. Il faut les ménages : une simulation qui n'a gardé que ses groupes ne dit rien. Les 5 points et les trois écarts-types sont un choix, pas une norme publiée.
- La note du graphique dit que le trait noir est la fourchette. Quand ses deux bouts s'écrivent de la même façon, il n'est pas dessiné.
- Le choix de la vue reste quand on ouvre une autre simulation.
- Le nuage montre au plus 2 000 points. Au-delà, le serveur les prend à intervalles réguliers le long des ménages classés : toujours les mêmes, chacun pour autant de ménages. Le graphique le dit.
- Tant que la réponse suivante n'est pas là, le graphique garde celle qu'il a, et ne lit qu'elle. Une erreur dans un graphique reste dans ce graphique, et une erreur dans une partie de la page reste dans cette partie (`Safe`).
- Une vue impossible dit pourquoi et quoi faire. Une simulation qui n'a gardé que ses groupes ne donne ni dispersion, ni répartition, ni nuage.

## Ce que j'ai choisi de ne pas faire

- **Courbes.** Des barres par année se lisent avec les mêmes règles et gardent le zéro. Pour une longue simulation, les résultats d'une année sur cinq suffisent.
- **Carte, camembert, second axe, animation.** Aucune question ne les demande.
- **Trois dimensions croisées.** Personne ne les lit. Le CSV et l'API Python les donnent.
- **Un réglage des couleurs, des tranches ou des axes.** Le CSV sert à refaire un graphique ailleurs.
- **La fourchette partout.** Elle n'est calculée que par dixième, en euros, pour les montants de l'État, et chaque année pour ce que possède l'ensemble des ménages. Ailleurs, le graphique ne l'invente pas. Elle peut demander une demi-minute : les effets s'affichent d'abord, et l'écran dit qu'elle est en cours de calcul.
