"""Le prêt à taux zéro : éligibilité, montant, durée et différé, sur la réglementation datée.

Textes lus sur Légifrance le 2026-10-08 (code de la construction et de l'habitation) :
- art. L31-10-1 et suivants ; L31-10-10 pour les coefficients familiaux et le plafond de
  ressources de la zone la plus chère ;
- art. D31-10-2 (opérations éligibles, rédaction du décret n° 2025-299 du 29 mars 2025, offres
  émises à compter du 1er avril 2025) ;
- art. D31-10-3-1 (plafonds de ressources), D31-10-3-2 (ressources retenues : le plus haut du
  revenu fiscal de référence de l'année N-2 et du coût de l'opération divisé par neuf), D31-10-10
  (plafond du coût de l'opération), D31-10-11 (durées et différés), dans leur rédaction du décret
  n° 2024-304 du 2 avril 2024, inchangée par la loi de finances 2026 ;
- art. D31-10-9 (tranches et quotités, décret n° 2025-299), en vigueur pour les offres émises
  jusqu'au 31 décembre 2027. Recoupé avec la fiche F10871 de service-public.gouv.fr (vérifiée le
  15/09/2026).

LA ZONE EST CELLE DU LOGEMENT (art. D304-1 du même code, arrêté du 1er août 2014 modifié, dernière
révision au 23 juin 2026) : une donnée de l'OPÉRATION, jamais déduite du domicile de l'emprunteur.
Dans les départements d'outre-mer, toutes les communes sont en zone B1 sauf dix en zone A (en
Martinique : Les Anses-d'Arlet, Le Diamant, Le Marin, Les Trois-Îlets) : aucune n'est en B2 ou C,
donc l'ancien avec travaux n'y ouvrait pas de prêt à taux zéro avant 2027.

LA LOI DE FINANCES POUR 2027 (n° 2026-1330 du 30/12/2026) ouvre trois portes sans toucher aux
montants : un enfant à naître ou de moins de trois ans dispense de la première propriété (art. 17) ;
l'ancien avec travaux est ouvert partout outre-mer pour les offres émises depuis le 1er janvier
2027 (art. 19), et partout en métropole quand tous les emprunteurs ont moins de 35 ans pour les
offres émises depuis le 1er avril 2027 (art. 20).

HORS DE CE MODULE : la condition de primo-accession (ne pas avoir été propriétaire de sa résidence
principale dans les deux ans) et l'occupation à titre de résidence principale se déclarent par une
case. Une offre émise hors de la période de validité des barèmes ne se calcule pas.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.boite_a_outils.amortissement import derouler_pret

ZONES = ("a_abis", "b1", "b2", "c")
OPERATIONS = ("neuf_collectif", "neuf_individuel", "ancien_travaux")
# Validité des barèmes chargés : offres émises du 1er avril 2025 au 31 décembre 2027.
ANNEES_OFFRE = (2025, 2026, 2027)
ANCIEN_MOINS_DE_35_ANS = date(2027, 4, 1)

# D31-10-3-1 : plafond de ressources par nombre de personnes (1 à 8 et plus).
_PLAFONDS_RESSOURCES = {
    "a_abis": (49_000, 73_500, 88_200, 102_900, 117_600, 132_300, 147_000, 161_700),
    "b1": (34_500, 51_750, 62_100, 72_450, 82_800, 93_150, 103_500, 113_850),
    "b2": (31_500, 47_250, 56_700, 66_150, 75_600, 85_050, 94_500, 103_950),
    "c": (28_500, 42_750, 51_300, 59_850, 68_400, 76_950, 85_500, 94_050),
}
# L31-10-10 : coefficient familial (1 à 5 et plus).
_COEFFICIENTS = (1.0, 1.5, 1.8, 2.1, 2.4)
# D31-10-9, I : bornes hautes des tranches 1 à 4 du revenu divisé par le coefficient.
_TRANCHES = {
    "a_abis": (25_000, 31_000, 37_000, 49_000),
    "b1": (21_500, 26_000, 30_000, 34_500),
    "b2": (18_000, 22_500, 27_000, 31_500),
    "c": (15_000, 19_500, 24_000, 28_500),
}
# D31-10-9, II et II bis : quotité par tranche (1 à 4).
_QUOTITES = {
    "neuf_collectif": (50.0, 40.0, 40.0, 20.0),
    "ancien_travaux": (50.0, 40.0, 40.0, 20.0),
    "neuf_individuel": (30.0, 20.0, 20.0, 10.0),
}
# D31-10-10 : plafond du coût de l'opération retenu (1 à 5 personnes et plus).
_PLAFONDS_COUT = {
    "a_abis": (150_000, 225_000, 270_000, 315_000, 360_000),
    "b1": (135_000, 202_500, 243_000, 283_500, 324_000),
    "b2": (110_000, 165_000, 198_000, 231_000, 264_000),
    "c": (100_000, 150_000, 180_000, 210_000, 240_000),
}
# D31-10-11 : (part différée %, période 1 en années, période 2 en années) par tranche.
_DUREES = (
    (100.0, 10, 15),
    (100.0, 8, 12),
    (100.0, 2, 13),
    (0.0, 0, 10),
)

LIBELLE_ZONE = {"a_abis": "A bis ou A", "b1": "B1", "b2": "B2", "c": "C"}


@dataclass(frozen=True)
class ResultatPtz:
    eligible: bool
    motif: str
    zone: str
    operation: str
    personnes: int
    ressources_retenues: float
    plafond_ressources: float
    tranche: int | None
    quotite_pct: float
    cout_retenu: float
    montant: float
    differe_ans: int
    remboursement_ans: int
    mensualite_differe: float  # pendant le différé (0 en différé total)
    mensualite_apres: float  # une fois le différé passé


def _rang(personnes: int, n: int) -> int:
    return min(max(personnes, 1), n) - 1


def calculer_ptz(
    *,
    zone: str | None,
    operation: str | None,
    personnes: int | None,
    revenu_fiscal_reference: float | None,
    cout_operation: float | None,
    annee_offre: int | None,
    primo_accedant: bool = True,
    enfant_moins_3_ans: bool = False,
    outre_mer: bool = False,
    moins_de_35_ans: bool = False,
    date_offre: date | None = None,
) -> ResultatPtz | None:
    """Le prêt à taux zéro d'une opération, ou None si une donnée manque. Une opération
    inéligible rend un résultat (montant nul) avec son motif : c'est une réponse."""
    if zone not in ZONES or operation not in OPERATIONS or personnes is None or personnes < 1:
        return None
    if revenu_fiscal_reference is None or revenu_fiscal_reference < 0:
        return None
    if cout_operation is None or cout_operation <= 0 or annee_offre is None:
        return None

    def refus(motif: str, ressources: float = 0.0, plafond: float = 0.0) -> ResultatPtz:
        return ResultatPtz(
            eligible=False,
            motif=motif,
            zone=zone,
            operation=operation,
            personnes=personnes,
            ressources_retenues=round(ressources, 2),
            plafond_ressources=plafond,
            tranche=None,
            quotite_pct=0.0,
            cout_retenu=0.0,
            montant=0.0,
            differe_ans=0,
            remboursement_ans=0,
            mensualite_differe=0.0,
            mensualite_apres=0.0,
        )

    if annee_offre not in ANNEES_OFFRE:
        return refus(
            "le barème chargé vaut pour les offres émises du 1er avril 2025 au 31 décembre "
            "2027"
        )
    parentalite = enfant_moins_3_ans and annee_offre >= 2027
    if not primo_accedant and not parentalite:
        return refus(
            "réservé aux personnes qui n'ont pas été propriétaires de leur résidence "
            "principale dans les deux dernières années, ou, depuis 2027, à celles qui attendent un "
            "enfant ou en ont un de moins de trois ans"
        )
    if operation == "ancien_travaux" and zone not in ("b2", "c"):
        jeunes = moins_de_35_ans and date_offre is not None and date_offre >= ANCIEN_MOINS_DE_35_ANS
        if not jeunes and not (outre_mer and annee_offre >= 2027):
            return refus(
                "l'ancien avec travaux n'ouvre le prêt à taux zéro qu'en zones B2 et C, outre-mer, ou, "
                "pour une offre émise à partir du 1er avril 2027, si tous les emprunteurs ont moins de 35 ans"
            )

    ressources = max(float(revenu_fiscal_reference), cout_operation / 9.0)
    plafond = float(_PLAFONDS_RESSOURCES[zone][_rang(personnes, 8)])
    if ressources > plafond:
        return refus(
            "ressources au-dessus du plafond de la zone pour ce foyer", ressources, plafond
        )
    coefficient = _COEFFICIENTS[_rang(personnes, 5)]
    par_coefficient = ressources / coefficient
    tranche = next(
        (i + 1 for i, borne in enumerate(_TRANCHES[zone]) if par_coefficient <= borne), None
    )
    if tranche is None:
        return refus("ressources au-dessus de la dernière tranche", ressources, plafond)
    quotite = _QUOTITES[operation][tranche - 1]
    cout_retenu = min(cout_operation, float(_PLAFONDS_COUT[zone][_rang(personnes, 5)]))
    montant = float(round(cout_retenu * quotite / 100.0))
    part_differee, p1, p2 = _DUREES[tranche - 1]
    # Différé total à 100 % : rien n'est payé en première période, puis le capital
    # s'amortit en échéances constantes (taux nul) sur la seconde.
    if part_differee >= 100.0:
        mensualite_differe = 0.0
        mensualite_apres = montant / (p2 * 12)
    else:
        mensualite_differe = montant / (p2 * 12)
        mensualite_apres = mensualite_differe
    return ResultatPtz(
        eligible=True,
        motif="",
        zone=zone,
        operation=operation,
        personnes=personnes,
        ressources_retenues=round(ressources, 2),
        plafond_ressources=plafond,
        tranche=tranche,
        quotite_pct=quotite,
        cout_retenu=cout_retenu,
        montant=montant,
        differe_ans=p1,
        remboursement_ans=p2,
        mensualite_differe=round(mensualite_differe, 2),
        mensualite_apres=round(mensualite_apres, 2),
    )


def echeances_ptz(r: ResultatPtz) -> list[float]:
    """Les échéances mensuelles du prêt à taux zéro, différé compris (pour le lissage)."""
    if not r.eligible or r.montant <= 0:
        return []
    lignes = derouler_pret(
        capital=r.montant,
        taux_annuel_pct=0.0,
        duree_mois=r.remboursement_ans * 12,
        differe_mois=r.differe_ans * 12,
        type_differe="total",
    )
    return [l[0] + l[1] for l in lignes]
