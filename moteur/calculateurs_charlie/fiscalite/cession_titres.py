"""Cession de parts sociales et de valeurs mobilières : PFU contre barème, en entier.

Deux points à ne pas oublier :

1. la CEHR et la CDHR : sur une plus-value de cette taille, le plancher de 20 % de l'article 224
est déclenché par l'option PFU à 12,8 % et c'est lui qui décide, pas l'arbitrage barème ;
2. les prélèvements sociaux : 17,2 % n'est plus le taux des plus-values mobilières depuis les
revenus 2025 (18,6 %, art. 12 de la LFSS 2026, vérifié au texte le 2026-09-19).

CE QUI EST APPLIQUÉ, ET SON TEXTE :
- PFU à 12,8 % (art. 200 A, 1, B, 1°) ou option barème, GLOBALE (art. 200 A, 2) ;
- abattement pour durée de détention de droit commun (150-0 D, 1 ter : 50 % de deux à huit ans, 65
  % au-delà) et abattement renforcé PME nouvelles (1 quater : 50 % d'un à quatre ans, 65 % de
  quatre à huit, 85 % au-delà). DOUBLE VERROU, tous deux au texte : titres acquis AVANT le
  01/01/2018 ET option barème. Sous PFU, aucun abattement de durée, jamais ;
- abattement fixe de 500 000 EUR du dirigeant de PME partant à la retraite (150-0 D ter), 600 000
  EUR en cession à un jeune agriculteur aidé, prorogé jusqu'au 31/12/2031 par la loi de finances
  pour 2025. Il n'est PAS conditionné à l'option barème, et il NE SE CUMULE PAS avec les
  abattements proportionnels (IV de l'article) : le moteur retient le plus favorable et le dit ;
- prélèvements sociaux à 18,6 % sur les revenus du patrimoine depuis les revenus 2025
  (`prelevements_sociaux`, assiette « patrimoine ») ;
- CSG déductible à hauteur de 6,8 points en cas d'option barème (art. 154 quinquies, II),
  imputable sur le revenu global de l'année du PAIEMENT, donc N+1 pour une plus-value recouvrée
  par voie de rôle ;
- droits d'enregistrement de l'article 726, qui pèsent sur l'ACQUÉREUR mais que le cédant doit
  connaître pour négocier.

- L'ASSIETTE DES PRÉLÈVEMENTS SOCIAUX IGNORE TOUS LES ABATTEMENTS. Art. L. 136-6 du code de la
  sécurité sociale, I, 2e alinéa : « il n'est pas fait application des abattements mentionnés
  [...] aux 1 ter et 1 quater de l'article 150-0 D, à l'article 150-0 D ter ». Confirmé par
  BOI-RPPM-PVBMI-20-40 § 10 (« cet abattement est applicable pour la seule détermination de
  l'impôt sur le revenu ») et par l'exemple chiffré de BOI-RPPM-PVBMI-20-40-20 § 80 : sur un gain
  de 650 000 EUR abattu de 500 000, les prélèvements sociaux portent sur 650 000. Un abattement
  fixe qui annule l'impôt laisse donc les prélèvements sociaux entiers.
- LES MOINS-VALUES S'IMPUTENT AVANT L'ABATTEMENT, MONTANT BRUT SUR MONTANT BRUT. Art. 150-0 D, 11
  : « les plus-values de même nature, retenues pour leur montant brut avant application, le cas
  échéant, des abattements ». Le contribuable choisit SUR QUELLES plus-values il impute, pas
  l'année ni l'ordre légal (CE, 12 novembre 2015, n° 390265 ; BOI-RPPM-PVBMI-20-10-40 § 490). Le
  montant imputé est donc une entrée, jamais un calcul.

UNICITÉ DE L'ABATTEMENT FIXE : il s'applique une seule fois à l'ensemble des gains afférents aux
titres d'UNE MÊME SOCIÉTÉ, cessions échelonnées et compléments de prix compris (art. 150-0 D ter,
I-1, 2e alinéa ; BOI-RPPM-PVBMI-20-40-20 § 50). Ce n'est PAS un plafond par contribuable toutes
sociétés confondues. Le reliquat déjà consommé sur la même société est donc une entrée du
formulaire.

CE QUI N'EST PAS CALCULÉ ET SE DIT : report 150-0 B ter (apport-cession, durci par la loi de
finances pour 2026 : 70 % à réinvestir en trois ans, conservation cinq ans, pour les cessions de
titres apportés à compter du 21/02/2026 ; pour les apports faits à compter du 01/01/2027, une
donation des titres met fin au report à hauteur du prix non réinvesti, quand la société a vendu les
titres apportés plus de trois ans et moins de huit ans après l'apport, l'impôt pouvant se payer sur
dix ans : loi n° 2026-1330 du 30/12/2026, art. 10), sursis 150-0 B (échange de titres), régime des
plus-values professionnelles d'un associé exerçant dans une société à l'IR (151 nonies, 151
septies, 238 quindecies), lissage de la CEHR, plus-values de parts de sociétés à prépondérance
immobilière à l'IR, qui relèvent du régime immobilier et de son taux de 17,2 %.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.hauts_revenus import calculer_cdhr, calculer_cehr, millesimes_cehr
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu, millesimes_impot
from calculateurs_charlie.fiscalite.prelevements_sociaux import (
    millesimes_prelevements,
    taux_prelevements_sociaux,
)
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

_TAUX_PFU_IR_PCT = 12.8
_CSG_DEDUCTIBLE_POINTS = 6.8

# 150-0 D ter : abattement fixe, et sa majoration en cession à un bénéficiaire
# d'aides à l'installation de jeunes agriculteurs.
ABATTEMENT_FIXE_DIRIGEANT = 500_000.0
ABATTEMENT_FIXE_DIRIGEANT_MAJORE = 600_000.0

# 150-0 D, 1 ter : (durée minimale en années révolues, taux d'abattement en %).
_ABATTEMENT_DROIT_COMMUN = ((8, 65.0), (2, 50.0))
# 150-0 D, 1 quater : abattement renforcé, PME de moins de dix ans à la
# souscription.
_ABATTEMENT_RENFORCE = ((8, 85.0), (4, 65.0), (1, 50.0))

# Art. 726 CGI, version en vigueur depuis le 01/01/2024 : taux par nature de
# titre. L'abattement de 23 000 EUR ne vaut QUE pour les parts sociales, au
# prorata des parts cédées.
NATURES_TITRES = ("parts_sociales", "actions", "preponderance_immobiliere")
_TAUX_726 = {
    "parts_sociales": 3.0,
    "actions": 0.1,
    "preponderance_immobiliere": 5.0,
}
ABATTEMENT_726 = 23_000.0
MINIMUM_PERCEPTION_726 = 25.0  # art. 674 CGI


@dataclass(frozen=True)
class OptionCession:
    """Le chiffrage complet d'une des deux options, tous prélèvements compris."""

    nom: str  # "pfu" | "bareme"
    base_imposable: float
    abattement_duree: float
    taux_abattement_pct: float
    abattement_fixe: float
    impot_revenu: float
    cehr: float
    cdhr: float
    prelevements_sociaux: float
    csg_deductible: float
    # L'économie que la CSG déductible produira, au taux marginal du foyer.
    # Elle tombe en N+1, sur le revenu global : elle s'affiche à part, elle
    # n'entre pas dans le total prélevé de l'année de la cession.
    economie_csg_deductible: float
    total_preleve: float
    # DEUX « nets » à ne pas confondre : `plus_value_nette` est le GAIN après impôt (gain net
    # moins prélèvements), `produit_net_de_cession` est ce que le cédant ENCAISSE (prix de
    # cession, frais déduits, moins les prélèvements). Les deux coïncident seulement quand le prix
    # d'acquisition est nul.
    plus_value_nette: float
    produit_net_de_cession: float
    taux_global_pct: float


@dataclass(frozen=True)
class ResultatCessionTitres:
    prix_cession: float
    prix_acquisition: float
    frais_cession: float
    plus_value_brute: float
    moins_values_imputees: float
    gain_net: float
    assiette_ps: float
    taux_ps_pct: float
    annee_cession: int
    tmi_pct: float
    pfu: OptionCession
    bareme: OptionCession
    option_conseillee: str  # "pfu" | "bareme" | "indifferent"
    ecart: float
    abattement_fixe_retenu: bool
    droits_enregistrement: float
    taux_droits_pct: float
    abattement_droits: float
    # La nature de titres retenue, qui commande les droits d'enregistrement.
    nature_titres: str
    avertissements: tuple[str, ...]


def millesimes_cession() -> tuple[int, ...]:
    """Les millésimes où TOUT est chargé : barème, prélèvements sociaux, CEHR.

    L'intersection, pas l'union : un calcul qui aurait le barème mais pas la
    CEHR rendrait un total faux d'un poste entier. Le refus nomme la liste.
    """
    return tuple(
        sorted(
            set(millesimes_impot())
            & set(millesimes_prelevements())
            & set(millesimes_cehr())
        )
    )


def _taux_abattement(
    *, duree_detention_ans: int | None, renforce: bool
) -> float:
    """Le taux d'abattement de durée, ou zéro : un barème par paliers, pas un prorata."""
    if duree_detention_ans is None or duree_detention_ans < 0:
        return 0.0
    paliers = _ABATTEMENT_RENFORCE if renforce else _ABATTEMENT_DROIT_COMMUN
    for seuil, taux in paliers:
        if duree_detention_ans >= seuil:
            return taux
    return 0.0


def _droits_enregistrement(
    *,
    prix_cession: float,
    nature_titres: str,
    parts_cedees: int | None,
    parts_totales: int | None,
) -> tuple[float, float, float]:
    """Les droits de l'article 726 : (droits, taux retenu, abattement appliqué).

    L'abattement n'est PAS de 23 000 EUR : c'est 23 000 EUR divisés par le nombre
    total de parts de la société, multipliés par le nombre de parts cédées (BOFIP
    BOI-ENR-DMTOM-40-10-20). Une cession partielle n'emporte qu'une fraction de
    l'abattement, et confondre les deux est l'erreur classique.
    """
    taux = _TAUX_726[nature_titres]
    abattement = 0.0
    if nature_titres == "parts_sociales" and parts_cedees and parts_totales:
        if parts_totales > 0 and 0 < parts_cedees <= parts_totales:
            abattement = ABATTEMENT_726 * parts_cedees / parts_totales
    base = max(0.0, prix_cession - abattement)
    droits = base * taux / 100.0
    if droits > 0:
        droits = max(droits, MINIMUM_PERCEPTION_726)
    return droits, taux, abattement


def _chiffrer_option(
    *,
    nom: str,
    base_imposable: float,
    abattement_duree: float,
    taux_abattement_pct: float,
    abattement_fixe: float,
    impot_du_a_la_plus_value: float,
    impot_hors_plus_value: float,
    prelevements_sociaux: float,
    csg_deductible: float,
    tmi_pct: float,
    revenu_imposable: float,
    situation: str,
    personnes_a_charge: int,
    annee_cession: int,
    plus_value_exceptionnelle: bool,
    gain_net: float,
    produit_brut: float,
) -> OptionCession | None:
    """La CEHR et la CDHR par-dessus une option, puis son net vendeur.

    Le revenu de référence est ESTIMÉ : revenu imposable déclaré du foyer plus la
    plus-value AVANT ses abattements, que le revenu fiscal de référence réintègre, celui de
    durée comme le fixe du dirigeant (art. 1417, IV ; brochure pratique IR 2026, p. 335). Il ne
    reconstitue pas les autres postes de ce texte ; il est affiché comme tel.

    La base de la CDHR en diffère par le seul abattement fixe, qui en reste exclu
    (BOI-IR-CDHR-10, § 150 et 160).
    """
    rfr = revenu_imposable + gain_net
    cehr_res = calculer_cehr(
        revenu_de_reference=rfr, situation=situation, annee_revenus=annee_cession
    )
    if cehr_res is None:
        return None

    # CDHR : les revenus exceptionnels sont retenus pour le QUART de leur montant (art. 224, II),
    # et l'impôt qui les frappe pour un quart aussi (BOI-IR-CDHR-20). La qualification
    # d'exceptionnel relève du droit : elle est déclarée, jamais décidée ici.
    quote = 0.25 if plus_value_exceptionnelle else 1.0
    revenu_cdhr = revenu_imposable + (base_imposable + abattement_duree) * quote
    cehr_cdhr = calculer_cehr(
        revenu_de_reference=revenu_imposable + gain_net * quote,
        situation=situation,
        annee_revenus=annee_cession,
    )
    impot_impute = impot_hors_plus_value + impot_du_a_la_plus_value * quote
    cdhr_res = calculer_cdhr(
        revenu_de_reference=revenu_cdhr,
        situation=situation,
        impot_revenu=impot_impute,
        cehr=cehr_cdhr.montant if cehr_cdhr else 0.0,
        personnes_a_charge=personnes_a_charge,
        annee_revenus=annee_cession,
    )
    cdhr = cdhr_res.montant if cdhr_res is not None else 0.0

    total = (
        impot_du_a_la_plus_value
        + cehr_res.montant
        + cdhr
        + prelevements_sociaux
    )
    return OptionCession(
        nom=nom,
        base_imposable=float(arrondi_half_up(base_imposable, 0)),
        abattement_duree=float(arrondi_half_up(abattement_duree, 0)),
        taux_abattement_pct=taux_abattement_pct,
        abattement_fixe=float(arrondi_half_up(abattement_fixe, 0)),
        impot_revenu=float(arrondi_half_up(impot_du_a_la_plus_value, 0)),
        cehr=float(arrondi_half_up(cehr_res.montant, 0)),
        cdhr=float(arrondi_half_up(cdhr, 0)),
        prelevements_sociaux=float(arrondi_half_up(prelevements_sociaux, 0)),
        csg_deductible=float(arrondi_half_up(csg_deductible, 0)),
        economie_csg_deductible=float(
            arrondi_half_up(csg_deductible * tmi_pct / 100.0, 0)
        ),
        total_preleve=float(arrondi_half_up(total, 0)),
        plus_value_nette=float(arrondi_half_up(gain_net - total, 0)),
        produit_net_de_cession=float(arrondi_half_up(produit_brut - total, 0)),
        taux_global_pct=(
            float(arrondi_half_up(total / gain_net * 100.0, 1)) if gain_net > 0 else 0.0
        ),
    )


def calculer_cession_titres(
    *,
    prix_cession: float | None,
    prix_acquisition: float | None,
    frais_cession: float = 0.0,
    moins_values_imputables: float = 0.0,
    titres_acquis_avant_2018: bool = False,
    duree_detention_ans: int | None = None,
    abattement_renforce: bool = False,
    dirigeant_retraite: bool = False,
    abattement_fixe_majore: bool = False,
    abattement_fixe_deja_consomme: float = 0.0,
    revenu_imposable: float | None = None,
    nombre_parts: float | None = None,
    situation: str | None = None,
    enfants: int = 0,
    annee_cession: int | None = None,
    plus_value_exceptionnelle: bool = False,
    nature_titres: str = "parts_sociales",
    parts_cedees: int | None = None,
    parts_totales: int | None = None,
    domicile: str | None = None,
) -> ResultatCessionTitres | None:
    """La cession chiffrée dans les deux options, ou None sans prix, sans foyer ou sans millésime
    chargé.
    """
    if prix_cession is None or prix_acquisition is None or annee_cession is None:
        return None
    if situation not in ("celibataire", "couple") or nombre_parts is None:
        return None
    if revenu_imposable is None or revenu_imposable < 0:
        return None
    if nature_titres not in NATURES_TITRES:
        return None
    if prix_cession < 0 or prix_acquisition < 0 or frais_cession < 0:
        return None
    if moins_values_imputables < 0 or enfants < 0:
        return None
    if abattement_fixe_deja_consomme < 0:
        return None

    taux_ps = taux_prelevements_sociaux(annee_cession, "patrimoine")
    if taux_ps is None:
        return None

    sans = calculer_impot_revenu(
        revenu_imposable=revenu_imposable,
        nombre_parts=nombre_parts,
        annee_revenus=annee_cession,
        situation=situation,
        domicile=domicile,
    )
    if sans is None:
        return None

    plus_value_brute = prix_cession - frais_cession - prix_acquisition
    if plus_value_brute <= 0:
        # Une moins-value ne s'impose pas : elle se reporte dix ans sur des plus-values de même
        # nature (150-0 D, 11). Un impôt de zéro masquerait ce report : pas de résultat.
        return None

    moins_values = min(moins_values_imputables, plus_value_brute)
    gain_net = plus_value_brute - moins_values

    # Abattements : le fixe du dirigeant NE SE CUMULE PAS avec les proportionnels (150-0 D ter,
    # IV). L'exclusivité se tranche DANS CHAQUE OPTION, pas une fois pour les deux : sous
    # prélèvement forfaitaire, l'abattement de durée n'existe pas, donc il n'y a rien à lui
    # opposer et le fixe s'applique toujours. L'arbitrage « le plus favorable » ne vaut qu'à
    # l'option barème, seule à ouvrir les deux.
    taux_abattement = 0.0
    if titres_acquis_avant_2018:
        taux_abattement = _taux_abattement(
            duree_detention_ans=duree_detention_ans, renforce=abattement_renforce
        )
    abattement_proportionnel = gain_net * taux_abattement / 100.0
    abattement_fixe_possible = 0.0
    if dirigeant_retraite:
        plafond = (
            ABATTEMENT_FIXE_DIRIGEANT_MAJORE
            if abattement_fixe_majore
            else ABATTEMENT_FIXE_DIRIGEANT
        )
        # Le reliquat, pas le plafond : une cession échelonnée sur la même
        # société a déjà pu en consommer une part (150-0 D ter, I-1).
        abattement_fixe_possible = min(
            gain_net, max(0.0, plafond - abattement_fixe_deja_consomme)
        )
    # `fixe_retenu` reste l'arbitrage DU BARÈME - le seul endroit où les deux
    # abattements se disputent la même base, et le seul que la lecture commente.
    fixe_retenu = abattement_fixe_possible > abattement_proportionnel
    abattement_fixe_pfu = abattement_fixe_possible
    if fixe_retenu:
        abattement_fixe_bareme = abattement_fixe_possible
        abattement_proportionnel = 0.0
        taux_abattement = 0.0
    else:
        abattement_fixe_bareme = 0.0

    # Assiette des prélèvements sociaux : gain net APRÈS moins-values, AVANT
    # abattements (convention retenue, affichée dans les hypothèses).
    assiette_ps = gain_net
    prelevements = assiette_ps * taux_ps / 100.0
    csg_deductible = assiette_ps * _CSG_DEDUCTIBLE_POINTS / 100.0

    # PFU : l'abattement fixe s'applique (il n'est pas conditionné à l'option),
    # les abattements de durée non.
    base_pfu = max(0.0, gain_net - abattement_fixe_pfu)
    ir_pfu = base_pfu * _TAUX_PFU_IR_PCT / 100.0

    # Barème : abattements de durée ET abattement fixe, dans l'exclusivité
    # ci-dessus. L'impôt se mesure en refaisant celui du foyer, pas en
    # multipliant par la TMI - la plus-value peut faire changer de tranche.
    base_bareme = max(0.0, gain_net - abattement_fixe_bareme - abattement_proportionnel)
    avec = calculer_impot_revenu(
        revenu_imposable=revenu_imposable + base_bareme,
        nombre_parts=nombre_parts,
        annee_revenus=annee_cession,
        situation=situation,
        domicile=domicile,
    )
    if avec is None:
        return None
    ir_bareme = avec.impot_du - sans.impot_du

    commun = dict(
        impot_hors_plus_value=sans.impot_du,
        prelevements_sociaux=prelevements,
        revenu_imposable=revenu_imposable,
        situation=situation,
        personnes_a_charge=enfants,
        annee_cession=annee_cession,
        plus_value_exceptionnelle=plus_value_exceptionnelle,
        gain_net=gain_net,
        produit_brut=prix_cession - frais_cession,
        tmi_pct=avec.tmi_pct,
    )
    option_pfu = _chiffrer_option(
        nom="pfu",
        base_imposable=base_pfu,
        abattement_duree=0.0,
        taux_abattement_pct=0.0,
        abattement_fixe=abattement_fixe_pfu,
        impot_du_a_la_plus_value=ir_pfu,
        csg_deductible=0.0,  # aucune CSG déductible hors option barème
        **commun,
    )
    option_bareme = _chiffrer_option(
        nom="bareme",
        base_imposable=base_bareme,
        abattement_duree=abattement_proportionnel,
        taux_abattement_pct=taux_abattement,
        abattement_fixe=abattement_fixe_bareme,
        impot_du_a_la_plus_value=ir_bareme,
        csg_deductible=csg_deductible,
        **commun,
    )
    if option_pfu is None or option_bareme is None:
        return None

    ecart = option_pfu.total_preleve - option_bareme.total_preleve
    if abs(ecart) < 1.0:
        conseillee = "indifferent"
    else:
        conseillee = "bareme" if ecart > 0 else "pfu"

    droits, taux_droits, abattement_droits = _droits_enregistrement(
        prix_cession=prix_cession,
        nature_titres=nature_titres,
        parts_cedees=parts_cedees,
        parts_totales=parts_totales,
    )

    avertissements: list[str] = []
    if titres_acquis_avant_2018 and taux_abattement == 0.0 and not fixe_retenu:
        avertissements.append(
            "Aucun abattement de durée ne s'applique : la durée de détention "
            "saisie n'atteint pas le premier palier."
        )
    if not titres_acquis_avant_2018 and (duree_detention_ans or 0) >= 2:
        avertissements.append(
            "Les titres ont été acquis à compter du 01/01/2018 : l'abattement "
            "pour durée de détention est structurellement impossible, quelle que "
            "soit la durée."
        )
    if dirigeant_retraite and not fixe_retenu and abattement_fixe_possible > 0:
        avertissements.append(
            "L'abattement fixe de dirigeant est écarté à l'option barème : "
            "l'abattement pour durée de détention y est plus favorable, et les "
            "deux ne se cumulent pas. Il reste appliqué sous prélèvement "
            "forfaitaire, où aucun abattement de durée n'existe."
        )
    if option_pfu.cdhr > 0 or option_bareme.cdhr > 0:
        avertissements.append(
            "La contribution différentielle sur les hauts revenus est "
            "déclenchée : le plancher de 20 % de l'article 224 rattrape l'écart "
            "que le prélèvement forfaitaire laisse. Elle ignore les "
            "prélèvements sociaux déjà payés."
        )
    if plus_value_exceptionnelle:
        avertissements.append(
            "La plus-value est déclarée exceptionnelle : elle n'entre que pour "
            "un quart dans l'assiette de la contribution différentielle, comme "
            "l'impôt qui la frappe. La qualification relève du droit, elle est "
            "de votre responsabilité."
        )

    return ResultatCessionTitres(
        prix_cession=round(prix_cession, 2),
        prix_acquisition=round(prix_acquisition, 2),
        frais_cession=round(frais_cession, 2),
        plus_value_brute=float(arrondi_half_up(plus_value_brute, 0)),
        moins_values_imputees=float(arrondi_half_up(moins_values, 0)),
        gain_net=float(arrondi_half_up(gain_net, 0)),
        assiette_ps=float(arrondi_half_up(assiette_ps, 0)),
        taux_ps_pct=taux_ps,
        annee_cession=annee_cession,
        tmi_pct=avec.tmi_pct,
        pfu=option_pfu,
        bareme=option_bareme,
        option_conseillee=conseillee,
        ecart=float(arrondi_half_up(abs(ecart), 0)),
        abattement_fixe_retenu=fixe_retenu,
        droits_enregistrement=float(arrondi_half_up(droits, 0)),
        taux_droits_pct=taux_droits,
        abattement_droits=float(arrondi_half_up(abattement_droits, 0)),
        nature_titres=nature_titres,
        avertissements=tuple(avertissements),
    )
