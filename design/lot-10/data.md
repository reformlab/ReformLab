# Ce qui manque aux prochains lots : données trouvées, 30 décembre 2026

« Ouvert » : j'ai lu le fichier ou la page. Tout téléchargement, avec son adresse et son SHA-256 entier, est dans [`sources.tsv`](sources.tsv) ; ici, les 12 premiers caractères.

## En bref

| Besoin | Réponse |
|---|---|
| Voitures neuves par CO2 **et** masse (malus) | **Toujours rien.** Le site de l'EEA est en panne, sans copie officielle trouvée. Le malus attend |
| Loyers | **Trouvé** : privé par commune, social par commune, loyers observés dans 59 agglomérations, bénéficiaires et montants d'aides par zone |
| MaPrimeRénov' 2024 | **Trouvé** : barème complet. L'aide par geste a pris fin le 10 décembre 2026 |
| RSA, prime d'activité, familles, logement en 2026 | **Trouvé, et déjà dans OpenFisca-France 177.1.10**, la version du projet |
| Droit de réutiliser l'INSEE | **Oui**, Licence Ouverte 2.0. Une réserve sur la copie de data.gouv.fr |

## 1. Voitures neuves par CO2 et masse

| Source | Ce que j'ai lu | Utile au malus ? |
|---|---|---|
| Agence européenne (EEA), `eea.europa.eu/en/datahub/datahubitem-view/fa8b1229-3db6-495d-b18e-9c9b3267c02b` | La page s'ouvre : 2025 provisoire, publié le 25/06/2026. **Les données, non** : `discodata` et `sdi` répondent 503 (« Temporary disruption »), essayés deux fois le 30/12 ; `co2cars.apps` ne répond pas | Oui, c'est la seule source connue. À réessayer |
| data.europa.eu | Fiches 2010 à 2025, dont les liens mènent tous à `sdi.eea.europa.eu` | Pas une copie |
| Eurostat `road_eqr_unlweig`, `17b2e938bb05`, réutilisation libre avec source (page lue) | France, par an, 4 classes de masse à vide ; la dernière est « 1 500 kg et plus » : 727 216 voitures sur 1 750 338 en 2025 | Non : classe trop large, pas de CO2 |
| SDES, immatriculations de novembre 2026, `media/9923`, `8647d7b63aac`, licence non lue | Par mois depuis 2011, **par énergie seulement** | Non |
| data.gouv.fr | CO2 moyen seulement | Non |

Dès que l'EEA revient : `https://discodata.eea.europa.eu/sql?query=…` sait compter par CO2 et masse pour la France, donc un petit fichier. Je n'ai pas pu l'essayer.

**À savoir pour `investment.json`.** Selon ce fichier du SDES, l'électrique fait 19,9 % des voitures neuves en 2025, **33,7 % de janvier à novembre 2026** et 46,4 % en novembre. `fr-deciles-2017/investment.json` part de 20,79 % en 2025 : il sous-estime sans doute 2026.

## 2. Loyers

| Source, licence | Colonnes lues | Limites |
|---|---|---|
| **Carte des loyers 2025**, ministère et ANIL, data.gouv.fr `693aa2feed1bf4da603faa49`, Licence Ouverte 2.0. 4 CSV : appartement `eda84e03a269`, T1-T2 `363baef0ce89`, T3 et plus `fb35d4238de2`, maison `fd4f5e33ec1d` | `INSEE_C`, `DEP`, `REG`, `EPCI`, `loypredm2` (€/m², **charges comprises**), `lwr.IPm2`, `upr.IPm2`, `TYPPRED`, `nbobs_com`, `nbobs_mail`, `R2_adj`. 34 900 communes ; médiane des communes 10,0 €/m² | **Loyers d'annonce**, non meublés, pour un bien type (52 m²). Le guide le dit : loyers de flux, pas du parc. Millésimes non comparables |
| La même, **2018**, `5fc7bd499a1944cb674fd064`, Licence Ouverte 2.0. Appartement `c4b74690d29f`, maison `df3fe805b447` | Mêmes colonnes. 35 441 communes ; médiane 8,6 €/m² ; 662 communes fragiles (R² < 0,5 ou moins de 30 annonces) | **La plus proche de notre population de 2019** |
| **Observatoires locaux des loyers**, data.gouv.fr `56fd90e8c751df174ac485cb`, Licence Ouverte 2.0 ; lu : Lille 2025 `b2253d39c31b` | Loyers **observés**, hors charges selon moi (à vérifier) : déciles, médiane et moyenne au m² et par mois, surface, par zone, époque, pièces, ancienneté du locataire | 50 agglomérations en 2019, 59 en 2025 : pas la France entière |
| **Parc social (RPLS) 2025**, SDES `media/8938`, `5228df69be12`, licence non lue | `loymoy` 2016 à 2025, dont **2019**, par région, département, EPCI, commune | Loyer moyen de toute la commune, sans la taille |
| **CNAF**, data.caf.fr, Licence Ouverte 2.0, par mois jusqu'à juin 2026 | Aides au logement par zone, parc, type de logement, statut étudiant : foyers et montants. Aussi RSA par tranche de revenu et de montant, ASF, allocations familiales par tranche | **Aucun loyer** : sert à vérifier, pas à construire |

Juin 2026, aides au logement : zone 1, 998 175 foyers ; zone 2 (et outre-mer), 2 719 659 ; zone 3, 1 807 664. Parc public 2 467 003 foyers et 617 M€ ; privé 3 060 615 et 743 M€. **L'ASF, sans laquelle le lot 14 se trompe pour les parents seuls : 970 330 foyers.**

**Conseil pour le lot 15** : social = RPLS 2019 par département ; privé = carte de 2018 par commune, ramenée au niveau du parc avec les observatoires. Ce dernier rapport sera une hypothèse, avec sa fourchette.

## 3. MaPrimeRénov' par geste : 2024 contre septembre 2026

**Ces aides ont pris fin le 10 décembre 2026** : voir [`lot-10.md`](../lot-10.md), 5.10. Cette partie garde les deux derniers barèmes.

Guide de l'Anah de février 2024, sur le site de la préfecture du Cantal, `359e64f0b862` (62 p.). Guide de septembre 2026, anah.gouv.fr, `7cc1eb26dd88` (65 p.). Licences non lues. L'arrêté lui-même : non ouvert, Légifrance refuse.

Primes en €, ménages très modestes / modestes / intermédiaires ; rien pour les supérieurs :

| Geste | 2024 | Septembre 2026 |
|---|---|---|
| Pompe air/eau | 5 000 / 4 000 / 3 000 | **Pareil**, plafond de dépense 12 000 € les deux années, **mais plus d'hybride** gaz ou fioul |
| Pompe géothermique | 11 000 / 9 000 / 6 000 | Pareil |
| Réseau de chaleur ; cuve à fioul | 1 200 / 800 / 400 | Pareil |
| Audit | 500 / 400 / 300 | Pareil |
| Chauffe-eau thermodynamique ; solaire | 1 200 / 800 / 400 ; 4 000 / 3 000 / 2 000 | Supprimé |
| Chauffage solaire combiné | 10 000 / 8 000 / 4 000 | Supprimé |
| Poêle à bûches ; à granulés (avril 2024) | 1 800 / 1 500 / 700 ; 1 800 / 1 500 / 1 000 | Supprimé |
| Chaudière à bûches ; à granulés (avril 2024) | 5 500 / 4 500 / 2 000 ; 7 000 / 5 500 / 3 000 | Supprimé |
| Murs dehors ; dedans ; combles ; fenêtre | 75 / 60 / 40 ; 25 / 20 / 15 ; 25 / 20 / 15 par m² ; 100 / 80 / 40 l'une | Supprimé |
| Ventilation double flux | 2 500 / 2 000 / 1 500 | Supprimé |

Plafonds de revenu, une personne hors Île-de-France : 17 009 / 21 805 / 30 549 € en 2024 ; 17 363 / 22 259 / 31 185 € en 2026.

**Ce qui restait en septembre 2026 des dossiers de 2024** (SDES `media/9635`, `a353664065e2`, tableaux 2 et 7 ; dossiers soldés, hors rénovation d'ampleur, France hors outre-mer) :

- Pompes à chaleur : 66 600 gestes sur 295 500, soit **22,5 %**. Avec toute la ligne « Autres » (22 100), où se cachent réseau, cuve et audit : **30,0 % au plus**.
- En argent : **32 %** des aides (247 sur 774 M€) et 34 % des travaux. Mes calculs : nombre × moyenne arrondie.
- C'est un maximum pour les pompes air/eau : je n'ai pas trouvé combien de celles de 2024 étaient hybrides.

**Conséquence pour le lot 12** : la comparaison avec 2024 se fait avec le barème de 2024, geste par geste. La règle d'aujourd'hui, elle, ne compte plus que des certificats.

## 4. Prestations votées pour 2026, et 2027

| | Valeur | Source ouverte |
|---|---|---|
| Base des allocations familiales (BMAF) | 474,37 puis **478,16 €** au 1/04/2026 | solidarites.gouv.fr, 31/03/2026, `550c0f1f4990` |
| RSA, une personne | 646,52 puis **651,69 €** | La même |
| Prime d'activité, montant de base | 633,21 puis **638,28 €** | La même |
| **Bonification de la prime, réformée au 1/04/2026** | Jusqu'à **240,63 €** à partir de 1 726,38 € de salaire ; début à 738,09 € | service-public F2882, vérifié le 1/12/2026, `62a4b4494852` ; caf.fr |
| **Majoration des allocations familiales pour l'âge** | **18 ans** au lieu de 14, enfants nés à partir du 1/03/2012 | service-public F13213, `e6c74e9a4512` ; caf.fr |
| ASF | 200,78 € par enfant et par mois | service-public F815, `253ef4b337d1` |
| Congé supplémentaire de naissance | 1 à 2 mois, depuis le 1/07/2026 | service-public A18939 |
| Aides au logement, étudiants hors UE | Depuis le 1/07/2026 : boursier, salarié ou apprenti seulement | service-public F12006, `8305ba98a8af` |
| Aides au logement, barème | **+1,15 %** au 1/10/2026 (arrêté du 28/09/2026) | weblex.fr, source secondaire. Arrêté non ouvert |

**OpenFisca-France 177.1.10** (PyPI, 29/12/2026, `4f8a9f5abfc9`), lu sans l'exécuter : RSA 651,69, prime 638,28 et bonification 0,377 à 138 Smic horaires (soit 240,63 €), BMAF 478,16, âge 18, plafonds de loyer d'octobre 2026. Il a donc tout ce tableau, sauf ce que je n'ai pas cherché dans son code : congé de naissance et étudiants hors UE. Le chèque énergie y est resté à 2021 : notre barème reste le nôtre.
**Changer de version avant le lot 14.** Deux numéros majeurs plus loin : je n'ai pas lu ses ruptures ; les tests de l'impôt devront repasser.

**2027, à revérifier avant chaque lot.** Budget adopté le 18/12/2026 par 49.3 (Gazette France, MoneyVox). Je n'ai trouvé ni décision du Conseil constitutionnel ni promulgation au 30/12.
- Aides au logement et prime d'activité **gelées** en 2027, avec possibilité de revenir dessus par décret (MoneyVox, article 74 du projet de loi).
- Prestations familiales maintenues à leur niveau, allocation de rentrée à réformer : dossier de presse du 30/09/2026, `6091f9507463`. C'est le **projet**, pas le texte voté.
- Chèque énergie : 700 M€, 5,1 millions de ménages, même dossier. Aucun changement de barème annoncé dans ce que j'ai lu.
- L'allocation sociale unifiée (RSA, prime, logement) : projet reporté selon la presse. Seulement vu dans un résumé de recherche.

## 5. Réutiliser l'INSEE

- **insee.fr, « Mentions légales et crédits »** (`information/2008466`, `befc10bda992`) : sauf mention contraire, tout ce qui est diffusé sur le site est sous **Licence Ouverte 2.0**, usage commercial compris. À faire : écrire « Source : Insee », donner la date de mise à jour, ne pas déformer le sens.
- Page du **recensement 2020** (`statistiques/7706119`) et page de **Filosofi 2019** (`statistiques/6036907`) : aucune clause particulière. Filosofi : certaines cases sont vides, par secret statistique.
- **Réserve** : notre script lit la copie du recensement sur data.gouv.fr, dont la fiche dit « licence non spécifiée ». L'éditeur est bien l'INSEE. Conseil : citer la page d'insee.fr comme source.
- On peut donc publier une table faite avec ces deux sources. Je ne suis pas juriste.

## 6. Refus et pannes

Pas contournés : Légifrance (403), budget.gouv.fr (Incapsula), Assemblée nationale (maintenance), info.gouv.fr (403), touteleurope.eu (429), politique.pappers.fr (403), une page de banquedesterritoires.fr (502), EEA (503).
