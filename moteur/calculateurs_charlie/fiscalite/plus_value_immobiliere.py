"""Plus-value immobilière des particuliers : abattements de durée, impôt, surtaxe.

Assiette DÉCLARÉE : prix d'acquisition, prix de cession, durée de détention en années révolues.
Deux forfaits du texte peuvent la corriger, sur option : 7,5 % de frais d'acquisition, 15 % de
travaux au-delà de cinq ans de détention (art. 150 VB). Ce que ce module ne décide JAMAIS : une
exonération. La résidence principale, les cessions de moins de 15 000 EUR, les retraités à faibles
ressources relèvent d'une qualification, pas d'un calcul.

Barèmes vérifiés au texte le 2026-09-11 : IR 19 % ; abattements de durée (6 %/an de la 6e à la 21e
année, 4 % la 22e, exonération d'IR au-delà ; pour les prélèvements sociaux 1,65 %/an, 1,60 % la
22e, 9 %/an au-delà, exonération après 30 ans) ; surtaxe de l'art. 1609 nonies G sur la PV
imposable au-delà de 50 000 EUR, avec ses formules de lissage - le seuil et le barème s'apprécient
PAR CÉDANT (BOI-RFPI-TPVIE-20 : un couple à 50/50 compare chacun SA quote-part aux 50 000) ;
prélèvements sociaux par millésime via `prelevements_sociaux` (la PV immobilière RESTE à 17,2 % en
2026, dérogation de la LFSS 2026).

- FRAIS ET TRAVAUX RÉELS (art. 150 VB, II, 4°) : le prix se majore des frais réels ou du forfait
  de 7,5 %, et des travaux réels non déjà pris en compte pour l'impôt sur le revenu ou du forfait
  de 15 % après cinq ans. Le moteur retient, pour chacun, le plus élevé des deux quand le forfait
  est ouvert ;
- AMORTISSEMENTS DU MEUBLÉ (art. 150 VB, III, créé par la loi n° 2025-127, art. 84, pour les
  cessions à compter du 15/02/2025 ; version du 21/02/2026) : « le prix d'acquisition est minoré
  du montant des amortissements admis en déduction » (art. 39 C, et depuis la loi de finances 2026
  les amortissements des i et j du 1° du I de l'art. 31), sauf les résidences pour étudiants,
  seniors, les établissements médico-sociaux et de soins de longue durée (même III, second alinéa
  : ne pas saisir alors d'amortissements). Les abattements pour durée jouent ensuite sur la
  plus-value majorée. Les forfaits se calculent sur le prix d'acquisition de l'acte, avant
  minoration : aucun texte lu ne tranche ce point, et la note le dit ;
- EXONÉRATION DÉCLARÉE (résidence principale, première cession d'un logement avec remploi, cession
  d'au plus 15 000 EUR...) ; le moteur ne la devine pas, il applique zéro et nomme le motif.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

_TAUX_IR_PCT = 19.0
_FORFAIT_FRAIS_ACQUISITION_PCT = 7.5
_FORFAIT_TRAVAUX_PCT = 15.0
_ANNEES_MIN_FORFAIT_TRAVAUX = 5

# Surtaxe art. 1609 nonies G : (borne basse exclue, borne haute incluse,
# taux %, retranchement (plafond, facteur)) ; PV = plus-value imposable à l'IR.
_SURTAXE: tuple[tuple[float, float | None, float, tuple[float, float] | None], ...] = (
    (50_000.0, 60_000.0, 2.0, (60_000.0, 1.0 / 20.0)),
    (60_000.0, 100_000.0, 2.0, None),
    (100_000.0, 110_000.0, 3.0, (110_000.0, 1.0 / 10.0)),
    (110_000.0, 150_000.0, 3.0, None),
    (150_000.0, 160_000.0, 4.0, (160_000.0, 15.0 / 100.0)),
    (160_000.0, 200_000.0, 4.0, None),
    (200_000.0, 210_000.0, 5.0, (210_000.0, 20.0 / 100.0)),
    (210_000.0, 250_000.0, 5.0, None),
    (250_000.0, 260_000.0, 6.0, (260_000.0, 25.0 / 100.0)),
    (260_000.0, None, 6.0, None),
)


@dataclass(frozen=True)
class ResultatPlusValueImmo:
    prix_achat: float
    prix_vente: float
    duree_detention_ans: int
    prix_acquisition_corrige: float
    plus_value_brute: float
    abattement_ir_pct: float
    abattement_ps_pct: float
    pv_imposable_ir: float
    pv_imposable_ps: float
    impot_ir: float
    surtaxe: float
    prelevements_sociaux: float
    taux_ps_pct: float
    imposition_totale: float
    net_vendeur: float
    frais_retenus: float = 0.0
    frais_au_forfait: bool = True
    travaux_retenus: float = 0.0
    travaux_au_forfait: bool = False
    amortissements_reintegres: float = 0.0
    exoneration: str | None = None
    annee_cession: int | None = None


# Les exonérations qui se déclarent (art. 150 U, II), et leur libellé.
EXONERATIONS = {
    "residence_principale": "résidence principale au jour de la cession (150 U, II, 1°)",
    "premiere_cession_remploi": (
        "première cession d'un logement autre que la résidence principale, prix remployé "
        "dans les 24 mois (150 U, II, 1° bis)"
    ),
    "moins_de_15000": "cession d'au plus 15 000 € (150 U, II, 6°)",
    "retraite_invalide": "retraité ou invalide aux revenus modestes (150 U, III)",
    "expropriation": "expropriation avec remploi (150 U, II, 4°)",
}


def _abattement_ir_pct(annees: int) -> float:
    if annees <= 5:
        return 0.0
    if annees <= 21:
        return (annees - 5) * 6.0
    return 100.0


def _abattement_ps_pct(annees: int) -> float:
    if annees <= 5:
        return 0.0
    if annees <= 21:
        return (annees - 5) * 1.65
    if annees == 22:
        return 16 * 1.65 + 1.60
    if annees < 30:
        return min(100.0, 16 * 1.65 + 1.60 + (annees - 22) * 9.0)
    return 100.0


def _surtaxe(pv_ir: float) -> float:
    if pv_ir <= 50_000.0:
        return 0.0
    for bas, haut, taux, retranchement in _SURTAXE:
        if pv_ir > bas and (haut is None or pv_ir <= haut):
            montant = pv_ir * taux / 100.0
            if retranchement is not None:
                plafond, facteur = retranchement
                montant -= (plafond - pv_ir) * facteur
            return max(0.0, montant)
    return 0.0


def calculer_plus_value_immobiliere(
    *,
    prix_achat: float | None,
    prix_vente: float | None,
    duree_detention_ans: int | None,
    annee_cession: int | None,
    forfait_frais_acquisition: bool = True,
    forfait_travaux: bool = False,
    nombre_cedants: int = 1,
    frais_acquisition_reels: float | None = None,
    travaux_reels: float | None = None,
    amortissements_deduits: float | None = None,
    exoneration: str | None = None,
) -> ResultatPlusValueImmo | None:
    """L'imposition d'une cession déclarée, ou None si l'essentiel manque.

    Le millésime de cession commande le taux de prélèvements sociaux : un
    millésime hors table refuse le calcul plutôt que d'appliquer le taux d'à
    côté. Le forfait travaux au-dessous de six ans de détention est simplement
    inapplicable (le texte l'exige au-delà de cinq ans) : il est ignoré, et le
    prix corrigé le montre.
    """
    if (
        prix_achat is None
        or prix_vente is None
        or duree_detention_ans is None
        or annee_cession is None
    ):
        return None
    if prix_achat <= 0 or prix_vente <= 0 or duree_detention_ans < 0:
        return None
    if nombre_cedants < 1:
        return None
    if exoneration is not None and exoneration not in EXONERATIONS:
        return None
    reels = [x for x in (frais_acquisition_reels, travaux_reels, amortissements_deduits) if x is not None]
    if any(x < 0 for x in reels):
        return None
    taux_ps = taux_prelevements_sociaux(annee_cession, "pv_immobiliere")
    if taux_ps is None:
        return None

    forfait_frais = prix_achat * _FORFAIT_FRAIS_ACQUISITION_PCT / 100.0 if forfait_frais_acquisition else 0.0
    frais_reels = float(frais_acquisition_reels or 0.0)
    frais = max(forfait_frais, frais_reels)
    forfait_trav = (
        prix_achat * _FORFAIT_TRAVAUX_PCT / 100.0
        if forfait_travaux and duree_detention_ans > _ANNEES_MIN_FORFAIT_TRAVAUX
        else 0.0
    )
    travaux = max(forfait_trav, float(travaux_reels or 0.0))
    amortissements = float(amortissements_deduits or 0.0)
    corrige = prix_achat - amortissements + frais + travaux

    pv_brute = prix_vente - corrige
    if pv_brute <= 0:
        # Une moins-value ne s'impose pas ; le résultat le dit avec des zéros.
        pv_brute = max(0.0, pv_brute)

    ab_ir = _abattement_ir_pct(duree_detention_ans)
    ab_ps = _abattement_ps_pct(duree_detention_ans)
    pv_ir = pv_brute * (1.0 - ab_ir / 100.0)
    pv_ps = pv_brute * (1.0 - ab_ps / 100.0)

    if exoneration is not None:
        # Exonération déclarée : la plus-value existe, rien ne s'impose.
        pv_ir = pv_ps = 0.0
    impot_ir = pv_ir * _TAUX_IR_PCT / 100.0
    # Le seuil de 50 000 et le barème de la surtaxe se jouent par CÉDANT, sur sa
    # quote-part (supposée égale entre cédants ; une répartition inégale se
    # traite en autant de calculs).
    surtaxe = nombre_cedants * _surtaxe(pv_ir / nombre_cedants)
    ps = pv_ps * taux_ps / 100.0
    total = impot_ir + surtaxe + ps

    return ResultatPlusValueImmo(
        annee_cession=annee_cession,
        prix_achat=prix_achat,
        prix_vente=prix_vente,
        duree_detention_ans=duree_detention_ans,
        prix_acquisition_corrige=float(arrondi_half_up(corrige, 0)),
        plus_value_brute=float(arrondi_half_up(pv_brute, 0)),
        abattement_ir_pct=float(arrondi_half_up(ab_ir, 2)),
        abattement_ps_pct=float(arrondi_half_up(ab_ps, 2)),
        pv_imposable_ir=float(arrondi_half_up(pv_ir, 0)),
        pv_imposable_ps=float(arrondi_half_up(pv_ps, 0)),
        impot_ir=float(arrondi_half_up(impot_ir, 0)),
        surtaxe=float(arrondi_half_up(surtaxe, 0)),
        prelevements_sociaux=float(arrondi_half_up(ps, 0)),
        taux_ps_pct=taux_ps,
        imposition_totale=float(arrondi_half_up(total, 0)),
        net_vendeur=float(arrondi_half_up(prix_vente - total, 0)),
        frais_retenus=float(arrondi_half_up(frais, 0)),
        frais_au_forfait=forfait_frais >= frais_reels and forfait_frais > 0,
        travaux_retenus=float(arrondi_half_up(travaux, 0)),
        travaux_au_forfait=forfait_trav > 0 and forfait_trav >= float(travaux_reels or 0.0),
        amortissements_reintegres=float(arrondi_half_up(amortissements, 0)),
        exoneration=exoneration,
    )
