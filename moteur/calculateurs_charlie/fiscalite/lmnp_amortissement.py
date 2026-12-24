"""La grille d'amortissement d'un logement loué meublé (LMNP au réel), composant par composant.

UN PLAN PAR COMPOSANTS, EN HYPOTHÈSE ÉCRITE. Le prix de revient (prix et frais d'acquisition) se
ventile entre le terrain, qui ne s'amortit pas (seule la construction se déprécie :
BOI-BIC-AMT-10-20, éléments amortissables), et des composants amortis chacun sur sa durée
d'utilisation (art. 39 C, art. 15 bis de l'annexe II). Le mobilier s'amortit sur sept ans.
L'annuité lue sur la liasse du comptable, quand elle est connue, fait foi devant cette grille.

Le calculateur d'investissement locatif (`boite_a_outils.investissement_locatif`) lit ces
valeurs. L'amortissement ne crée pas de déficit (art. 39 C, II) : ce plafond se pose là-bas, au
calcul du résultat.
"""

from __future__ import annotations

# La part du terrain, non amortissable, dans le prix de revient (usage comptable ; aucun
# texte ne la fixe pour un logement, le calculateur la rend modifiable au formulaire).
PART_TERRAIN_PCT = 15.0
# (composant, part de la construction en %, durée en années). Somme des parts : 100 %. SOURCES :
# - les FOURCHETTES admises, BOI-ANNX-000115 du 13/10/2014 (« Méthode par composants »),
#   colonne Logements : gros œuvre plus de 50 ans et 40 à 50 % ; façades et étanchéité 20
#   à 50 ans et 5 à 20 % ; installations générales et techniques 15 à 30 ans et 20 à 30 % ;
#   agencements 5 à 15 ans et 20 à 25 % ;
# - dans ces fourchettes, les DURÉES de l'exemple de BOI-BIC-AMT-10-40-10-20131216 § 200 :
#   structure 80 ans, toiture et installations électriques 25 ans, agencements 15 ans.
COMPOSANTS: tuple[tuple[str, float, int], ...] = (
    ("Gros œuvre", 50.0, 80),
    ("Façades et étanchéité", 10.0, 25),
    ("Installations générales et techniques", 20.0, 25),
    ("Agencements intérieurs", 20.0, 15),
)
DUREE_MOBILIER_ANS = 7
