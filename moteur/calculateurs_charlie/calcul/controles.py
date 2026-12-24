"""Les contrôles communs à tous les calculateurs.

Trois règles : une valeur démesurée se refuse en nommant son champ ; une valeur négative aussi,
là où elle n'a pas de sens ; une année dont le barème n'est pas encore publié prend le dernier
barème publié, et le résultat le dit.
"""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.catalogue import ChampInfo, info_calculateur
from calculateurs_charlie.boite_a_outils.dirigeant import millesimes_dirigeant
from calculateurs_charlie.calcul.saisie import CalculRefuse, lire_entier
from calculateurs_charlie.fiscalite.cession_titres import millesimes_cession
from calculateurs_charlie.fiscalite.diagnostic_ir import millesimes_diagnostic
from calculateurs_charlie.fiscalite.ifi import millesimes_ifi
from calculateurs_charlie.fiscalite.impot_revenu import millesimes_impot
from calculateurs_charlie.fiscalite.impot_societes import millesimes_impot_societes
from calculateurs_charlie.fiscalite.per_deduction import PASS
from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements
from calculateurs_charlie.fiscalite.rente_viagere import millesimes_abattement_pension

# Les grandeurs plausibles : au-delà, c'est une faute de frappe.
_MONTANT_MAX = 1e12
_TAUX_MAX_PCT = 1000.0
_DUREE_PRET_MAX_ANS = 50
_DUREE_MAX_ANS = 100
_AGE_MAX = 130
_ANNEE_MAX = 9999
_MOIS_MAX = 1200
_JOURS_MAX = 36_500
_TRIMESTRES_MAX = 400
_PERSONNES_MAX = 100
# Un entier qui compte des personnes : le calcul en fait une boucle.
_COMPTE_DES_PERSONNES = (
    "enfants",
    "petits_enfants",
    "personnes",
    "locataire_personnes",
    "heritiers",
    "donataires",
    "nombre_cedants",
    "renoncants",
    "parents_vivants",
    "freres_soeurs",
)
_CALCULS_DE_PRET = frozenset(
    {
        "credit",
        "tableau_amortissement",
        "capacite_acquisition",
        "investissement_locatif",
        "lissage_prets",
    }
)


def _est_un_taux(cle: str) -> bool:
    """Un pourcentage : `taux_annuel_pct`, ou `recu_variation_france_pct_client` par personne."""
    return "_pct" in cle


def _borne(calcul: str, champ: ChampInfo) -> tuple[float, str]:
    """La borne d'un champ numérique, et cette borne en mots."""
    cle = champ.cle
    if champ.genre == "entier":
        if cle.startswith(_COMPTE_DES_PERSONNES):
            return _PERSONNES_MAX, f"{_PERSONNES_MAX} personnes au plus"
        if cle.startswith(("annee", "naissance_")):
            return _ANNEE_MAX, "une année sur quatre chiffres"
        if cle == "mois_debut_activite":
            return 12, "un mois de 1 à 12"
        if cle == "mois_anticipe" or cle.endswith("_mois"):
            return _MOIS_MAX, f"{_MOIS_MAX} mois au plus"
        if cle.endswith(("_jours", "_jour")):
            return _JOURS_MAX, f"{_JOURS_MAX} jours au plus"
        if cle.startswith("trimestres"):
            return _TRIMESTRES_MAX, f"{_TRIMESTRES_MAX} trimestres au plus"
    if _est_un_taux(cle):
        return _TAUX_MAX_PCT, f"{int(_TAUX_MAX_PCT)} % au plus"
    if cle.startswith("age_"):
        return _AGE_MAX, f"{_AGE_MAX} ans au plus"
    if cle == "duree_ans" and calcul in _CALCULS_DE_PRET:
        return _DUREE_PRET_MAX_ANS, f"{_DUREE_PRET_MAX_ANS} ans au plus"
    if "duree" in cle or cle.endswith("_ans"):
        return _DUREE_MAX_ANS, f"{_DUREE_MAX_ANS} ans au plus"
    if champ.genre == "entier":
        return _MONTANT_MAX, "mille milliards au plus"
    return _MONTANT_MAX, "mille milliards d'euros au plus"


def refus_hors_bornes(calcul: str, p: dict) -> CalculRefuse | None:
    """Le refus de la première valeur démesurée, nommée par son libellé.

    Les genres sont déjà vérifiés contre le catalogue : tout nombre est fini, toute clé connue.
    """
    champs = {ch.cle: ch for ch in info_calculateur(calcul).champs}
    for cle, v in p.items():
        champ = champs[cle]
        if champ.genre not in ("nombre", "entier"):
            continue
        borne, en_mots = _borne(calcul, champ)
        # Un taux de -100 % efface la valeur : en deçà, aucune puissance ne se calcule.
        if _est_un_taux(cle) and v <= -100:
            return CalculRefuse(f"« {champ.libelle} » : un taux est supérieur à -100 %.")
        if abs(v) > borne:
            return CalculRefuse(
                f"« {champ.libelle} » : la valeur saisie est hors des bornes du calcul ({en_mots})."
            )
    return None


# Ce qui peut baisser : un rendement, un prix, un revenu ; et un solde ou un patrimoine net.
_TAUX_SIGNES = ("rendement", "revalorisation", "indexation", "evolution", "inflation", "variation")
_CHAMPS_SIGNES = {
    "projection_patrimoine": frozenset(
        {
            "tresorerie",
            "taux_immobilier_pct",
            "taux_financier_pct",
            "taux_professionnel_pct",
            "taux_tresorerie_pct",
        }
    ),
    "epargne": frozenset({"taux_annuel_pct"}),
    "diagnostic_succession": frozenset(
        {
            "biens_communs",
            "biens_propres_client",
            "biens_propres_conjoint",
            "acquets_client",
            "acquets_conjoint",
            "originaire_a_indexer_client",
            "originaire_a_indexer_conjoint",
        }
    ),
}


def _peut_etre_negatif(calcul: str, champ: ChampInfo) -> bool:
    if champ.cle in _CHAMPS_SIGNES.get(calcul, ()):
        return True
    if calcul == "diagnostic_ir":
        # Ce moteur compte un montant négatif pour zéro, et son résultat le dit.
        return champ.genre == "nombre"
    return _est_un_taux(champ.cle) and any(mot in champ.cle for mot in _TAUX_SIGNES)


def refus_d_un_negatif(calcul: str, p: dict) -> CalculRefuse | None:
    """Le refus de la première valeur négative qui n'a pas de sens, nommée par son libellé."""
    for champ in info_calculateur(calcul).champs:
        v = p.get(champ.cle)
        if champ.genre not in ("nombre", "entier") or v is None or v >= 0:
            continue
        if not _peut_etre_negatif(calcul, champ):
            return CalculRefuse(f"« {champ.libelle} » : la valeur ne peut pas être négative.")
    return None


def refus_d_une_annee(calcul: str, p: dict) -> CalculRefuse | None:
    """Le refus de la première année hors de 1900 à 2200, quand le calcul n'a pas abouti."""
    for champ in info_calculateur(calcul).champs:
        annee = p.get(champ.cle)
        if champ.genre == "entier" and champ.cle.startswith("annee") and annee is not None:
            if not 1900 <= annee <= 2200:
                return CalculRefuse(f"« {champ.libelle} » : l'année {annee} n'est pas plausible.")
    return None


# Au-delà de dix ans après le dernier barème, l'année est une faute de frappe et se refuse,
# comme une année antérieure au premier barème chargé.
_ECART_MAX_PUBLIE = 10
# Le millésime des prélèvements sociaux, à part de celui du barème de l'impôt : une année peut
# avoir les premiers (loi de financement de la sécurité sociale) sans le second (loi de finances).
ANNEE_PRELEVEMENTS = "_annee_prelevements_sociaux"
# L'année du plafond épargne retraite, à part aussi : il suit le plafond de la sécurité sociale,
# connu bien avant le barème de l'impôt.
ANNEE_PLAFOND_PER = "_annee_plafond_per"
_PS_AU_MILLESIME_DEMANDE = frozenset({"flat_tax_vs_bareme"})
# Revalorisation du barème proposée, par année de revenus : projet de loi de finances pour 2027,
# article 2. Elle ne sert que tant que le barème de cette année n'est pas chargé.
_INDEXATION_PROPOSEE_PCT = {2026: 2.1}


def _indexation_proposee(annee: int) -> str:
    """La revalorisation proposée et non votée, dite sans s'appliquer."""
    pct = _INDEXATION_PROPOSEE_PCT.get(annee)
    if pct is None:
        return ""
    return f" (le projet de loi de finances pour {annee + 1} propose +{pct:g} %)".replace(".", ",")


def _millesimes_publies(calcul: str, cle: str) -> tuple[int, ...]:
    """Les millésimes chargés d'un champ d'année (vide : le champ n'est pas un millésime)."""
    if calcul == "ifi" and cle == "annee":
        return tuple(millesimes_ifi())
    if calcul == "rente_retraite" and cle == "annee_versement":
        return tuple(sorted(set(millesimes_impot()) & set(millesimes_abattement_pension())))
    if cle == "annee_revenus":
        if calcul == "diagnostic_ir":
            return tuple(millesimes_diagnostic())
        if calcul in ("investissement_locatif", "revenus_fonciers", "lmnp"):
            return tuple(millesimes_prelevements())
        return tuple(millesimes_impot())
    if calcul == "societe_civile" and cle == "annee":
        return tuple(sorted(set(millesimes_impot_societes()) & set(millesimes_prelevements())))
    if calcul in ("remuneration_dirigeant", "comparaison_statuts_dirigeant") and cle == "annee":
        return tuple(millesimes_dirigeant())
    if calcul == "cession_titres" and cle == "annee_cession":
        return tuple(millesimes_cession())
    if cle in ("annee_cession", "annee_rachat", "annee_depart") or (
        calcul == "comparaison_enveloppes" and cle == "annee"
    ):
        return tuple(millesimes_prelevements())
    return ()


def au_dernier_millesime_publie(calcul: str, p: dict) -> tuple[dict, tuple[str, ...]]:
    """Les paramètres, chaque année non publiée ramenée au dernier barème, et les notes à dire."""
    retenus = dict(p)
    notes: list[str] = []
    for cle in p:
        if not str(cle).startswith("annee"):
            continue
        annee = lire_entier(p, cle)
        connus = _millesimes_publies(calcul, str(cle))
        if annee is None or not connus:
            continue
        dernier = max(connus)
        if dernier < annee <= dernier + _ECART_MAX_PUBLIE:
            retenus[cle] = dernier
            if cle == "annee_revenus" and calcul == "per_deduction":
                # Le plafond de l'année demandée, ou du dernier plafond publié.
                plafond = min(annee, max(PASS))
                retenus[ANNEE_PLAFOND_PER] = plafond
                notes.append(
                    f"Impôt au barème des revenus {dernier}, celui de {annee} n'est pas "
                    f"voté{_indexation_proposee(annee)} ; plafond de déduction de {plafond}."
                )
            elif (
                cle == "annee_revenus"
                and calcul in _PS_AU_MILLESIME_DEMANDE
                and (annee in millesimes_prelevements())
            ):
                # Seul le barème de l'impôt recule d'un an.
                retenus[ANNEE_PRELEVEMENTS] = annee
                notes.append(
                    f"Barème des revenus {dernier} appliqué, celui de {annee} n'est pas "
                    f"voté{_indexation_proposee(annee)} ; prélèvements sociaux des revenus {annee}."
                )
            elif cle == "annee_revenus":
                notes.append(
                    f"Barème des revenus {dernier} appliqué, celui de {annee} n'est pas "
                    f"voté{_indexation_proposee(annee)}."
                )
            else:
                notes.append(
                    f"Barème {dernier} appliqué, celui de {annee} n'est pas encore publié."
                )
    return retenus, tuple(notes)
