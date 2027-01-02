"""Fiscalité d'une rente : trois régimes, et deux assiettes pour un même flux.

Trois pièges :

1. LA RENTE D'UN PER ALIMENTÉ PAR DES VERSEMENTS DÉDUITS EST HYBRIDE. Elle est imposée comme une
PENSION (barème sur 100 % de la rente, après l'abattement de 10 % de l'art. 158, 5-a), mais ses
prélèvements sociaux portent sur la seule FRACTION de l'article 158, 6 déterminée par l'âge (art.
L. 136-7, I, 4° du code de la sécurité sociale). Deux assiettes différentes pour un même
versement. N'en retenir qu'une fausse le calcul.

2. LES PRÉLÈVEMENTS SOCIAUX D'UNE RENTE À TITRE ONÉREUX SONT PASSÉS À 18,6 %. Les rentes viagères
constituées à titre onéreux figurent au b du I de l'article L. 136-6 du code de la sécurité
sociale ; le IV dérogatoire créé par l'article 12 de la LFSS 2026, qui maintient 9,2 % de CSG, NE
LES CITE PAS (il vise les revenus fonciers, les plus-values immobilières, l'assurance-vie, les
PEL/CEL et les PEP). Elles relèvent donc du taux plein. Certaines sources écrivent encore 17,2 % :
le taux vit en table millésimée (`prelevements_sociaux`), il ne se fige pas en constante.

3. LA FRACTION IMPOSABLE EST FIGÉE À L'ENTRÉE EN JOUISSANCE, pas recalculée chaque année. Le
crédirentier vieillit, sa fraction ne bouge plus (BOI-RSA-PENS-30-20, § 20). C'est l'âge à la MISE
EN SERVICE qui commande.

CE QUI N'EST PAS CALCULÉ ET SE DIT : l'abattement de 10 % est plafonné par FOYER et porte sur
TOUTES les pensions du foyer ; appliqué ici à la seule rente, il est surestimé dès que le
crédirentier perçoit par ailleurs une retraite. Le taux de CSG des PENSIONS (8,3 / 6,6 / 3,8 / 0 %
selon le revenu fiscal de référence) ne concerne pas ces rentes et n'est pas chargé ici. La rente
RÉVERSIBLE est traitée en bas de module (`simuler_rente_viagere`, paramètres de réversion) : l'âge
qui fixe la fraction n'y est pas toujours celui du crédirentier (BOI-RSA-PENS-30-20, § 70).
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu, impot_marginal
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.texte.formats_fr import arrondi_half_up

# Origines possibles du capital qui sert la rente. Liste FERMÉE : une origine
# inconnue ne se rapproche pas de sa voisine, elle se refuse - les trois régimes
# n'ont ni la même assiette d'impôt ni la même assiette sociale.
ORIGINES_RENTE = (
    "capital_prive",              # rente viagère à titre onéreux (art. 158, 6)
    "per_versements_non_deduits",  # même régime que ci-dessus
    "per_versements_deduits",     # pension : abattement 10 %, PS sur la fraction
)

# Art. 158, 6 du CGI : fraction imposable d'une rente à titre onéreux, d'après l'âge du
# crédirentier À L'ENTRÉE EN JOUISSANCE. Vérifié au texte. Bornes exactes du texte : « moins de 50
# ans », « de 50 à 59 ans inclus », « de 60 à 69 ans inclus », « plus de 69 ans ».  Doctrine :
# BOI-RSA-PENS-30-20 (fraction figée à l'entrée en jouissance, § 20).
#
# PAS DE MILLÉSIME ICI : les quatre fractions ne dépendent pas de l'année des revenus, elles
# s'appliquent à toute rente servie tant que le texte ne change pas. Une loi qui les modifierait
# ferait de cette table un dictionnaire par millésime, comme le barème de l'impôt. Les millésimes
# du calcul sont ceux de l'impôt (`impot_revenu`) et des prélèvements sociaux
# (`prelevements_sociaux`).
SOURCE_FRACTIONS_RVTO = "art. 158, 6 du CGI, version en vigueur au 01/07/2026"
_FRACTIONS_RVTO = ((70, 30.0), (60, 40.0), (50, 50.0), (0, 70.0))
# Les mêmes paliers, dits comme le texte les dit : ce que la note imprime.
PALIERS_RVTO: tuple[tuple[str, float], ...] = (
    ("Moins de 50 ans", 70.0),
    ("De 50 à 59 ans", 50.0),
    ("De 60 à 69 ans", 40.0),
    ("70 ans et plus", 30.0),
)

# Art. 158, 5-a : abattement de 10 % sur les pensions. Le PLAFOND est par FOYER, le PLANCHER par
# pensionné. Millésime de REVENUS -> (plafond, plancher). Revenus 2025 : montants de la version en
# vigueur au 01/07/2026, après l'indexation de +0,9 % de l'art. 4 de la loi de finances pour 2026.
# REVENUS 2026 : l'abattement des PENSIONS DE RETRAITE ne dépasse plus 1 000 EUR par foyer, à
# l'intérieur du plafond de toutes les pensions, 4 537 EUR (loi de finances pour 2027, n° 2026-1330
# du 30/12/2026, art. 7 ; service-public F415, vérifiée le 01/01/2027 ; lus le 2027-01-02). Une
# rente de PER issue de versements déduits suit ici le plafond des retraites : c'est le choix le
# plus prudent, et l'écran le dit.
# Les autres millésimes ne sont pas chargés.
_ABATTEMENT_PENSION: dict[int, tuple[float, float]] = {
    2025: (4_439.0, 454.0),
    2026: (1_000.0, 464.0),
}
# Le plafond de TOUTES les pensions du foyer (retraite, invalidité, pensions alimentaires), quand
# il diffère de celui des retraites. Il reste aussi celui des retraites du foyer qui en touchait
# une en 2025 et dont l'impôt sur les revenus 2025 est inférieur à 61 EUR (même art. 7).
_PLAFOND_TOUTES_PENSIONS: dict[int, float] = {2026: 4_537.0}
_TAUX_ABATTEMENT_PENSION_PCT = 10.0


@dataclass(frozen=True)
class ResultatFiscaliteRente:
    rente_annuelle_brute: float
    origine: str
    age_entree_en_jouissance: int
    regime: str  # "titre_onereux" | "pension"
    fraction_imposable_pct: float
    base_impot: float
    abattement_pension: float
    impot_revenu: float
    base_prelevements_sociaux: float
    taux_ps_pct: float
    prelevements_sociaux: float
    rente_annuelle_nette: float
    rente_mensuelle_nette: float
    taux_de_prelevement_pct: float
    # Le taux de réfaction outre-mer appliqué à l'impôt (0 : aucune déclarée), et le
    # millésime où la réfaction déclarée n'est pas écrite (calcul à la tranche pleine).
    refaction_outre_mer_pct: float = 0.0
    refaction_ecartee: int | None = None


def fraction_imposable_rvto(age_entree: int | None) -> float | None:
    """La fraction imposable d'une rente à titre onéreux, ou None.

    Figée à l'entrée en jouissance : c'est un paramètre du contrat, pas une
    valeur qui suit l'âge du crédirentier d'année en année.
    """
    if age_entree is None or age_entree < 0:
        return None
    for seuil, fraction in _FRACTIONS_RVTO:
        if age_entree >= seuil:
            return fraction
    return None


def abattement_pension(annee_revenus: int | None) -> tuple[float, float] | None:
    """(plafond par foyer, plancher par pensionné) de l'abattement de 10 % des pensions
    DE RETRAITE au millésime des revenus, ou None : un millésime absent ne s'extrapole pas."""
    if annee_revenus is None:
        return None
    return _ABATTEMENT_PENSION.get(annee_revenus)


def plafond_toutes_pensions(annee_revenus: int | None) -> float | None:
    """Le plafond par foyer de l'abattement de 10 %, toutes pensions comprises, ou None."""
    bornes = abattement_pension(annee_revenus)
    if bornes is None:
        return None
    return _PLAFOND_TOUTES_PENSIONS.get(annee_revenus, bornes[0])


def millesimes_abattement_pension() -> tuple[int, ...]:
    """Les millésimes où l'abattement de 10 % est chargé, plafond et plancher."""
    return tuple(sorted(_ABATTEMENT_PENSION))


def imposer_rente(
    *,
    rente_annuelle: float | None,
    origine: str | None,
    age_entree_en_jouissance: int | None,
    tmi_pct: float | None,
    annee_versement: int | None,
    refaction_outre_mer: str | None = None,
    annee_ps: int | None = None,
) -> ResultatFiscaliteRente | None:
    """L'impôt et les prélèvements sociaux d'une rente, ou None si une pièce manque.

    `annee_ps` : le millésime des taux de prélèvements sociaux, quand il diffère de l'année du
    barème. Par défaut, `annee_versement`.

    `tmi_pct` est la tranche marginale DÉCLARÉE du foyer : la rente s'ajoute à des revenus que ce
    calculateur ne connaît pas, et refaire l'impôt du foyer demanderait tout le foyer. Le
    calculateur d'impôt sur le revenu donne cette tranche. `refaction_outre_mer` : le groupe de
    départements dont la réfaction joue encore sur l'euro marginal du foyer, au millésime des
    versements.
    """
    if rente_annuelle is None or rente_annuelle < 0:
        return None
    if origine not in ORIGINES_RENTE or tmi_pct is None or tmi_pct < 0:
        return None
    fraction = fraction_imposable_rvto(age_entree_en_jouissance)
    if fraction is None:
        return None
    im = impot_marginal(
        tmi_pct, refaction_outre_mer=refaction_outre_mer, annee_revenus=annee_versement
    )
    if im is None:
        return None

    if origine == "per_versements_deduits":
        # Régime HYBRIDE : impôt sur toute la rente après abattement de 10 %,
        # prélèvements sociaux sur la seule fraction de l'article 158, 6.
        parametres = _ABATTEMENT_PENSION.get(annee_versement)
        if parametres is None:
            return None
        plafond, plancher = parametres
        abattement = rente_annuelle * _TAUX_ABATTEMENT_PENSION_PCT / 100.0
        abattement = min(abattement, plafond)
        abattement = min(max(abattement, plancher), rente_annuelle)
        base_impot = rente_annuelle - abattement
        regime = "pension"
        # Prélevés à la source sur un produit de placement (L. 136-7, I, 4°).
        assiette_sociale = "placement"
    else:
        abattement = 0.0
        base_impot = rente_annuelle * fraction / 100.0
        regime = "titre_onereux"
        # Revenus du patrimoine, recouvrés par voie de rôle (L. 136-6, I, b) : 18,6 % depuis les
        # revenus 2025.
        assiette_sociale = "patrimoine"

    taux_ps = taux_prelevements_sociaux(
        annee_versement if annee_ps is None else annee_ps, assiette_sociale
    )
    if taux_ps is None:
        return None

    base_ps = rente_annuelle * fraction / 100.0
    impot = base_impot * im.taux_pct / 100.0
    prelevements = base_ps * taux_ps / 100.0
    nette = rente_annuelle - impot - prelevements

    return ResultatFiscaliteRente(
        rente_annuelle_brute=float(arrondi_half_up(rente_annuelle, 0)),
        origine=origine,
        age_entree_en_jouissance=age_entree_en_jouissance or 0,
        regime=regime,
        fraction_imposable_pct=fraction,
        base_impot=float(arrondi_half_up(base_impot, 0)),
        abattement_pension=float(arrondi_half_up(abattement, 0)),
        impot_revenu=float(arrondi_half_up(impot, 0)),
        base_prelevements_sociaux=float(arrondi_half_up(base_ps, 0)),
        taux_ps_pct=taux_ps,
        prelevements_sociaux=float(arrondi_half_up(prelevements, 0)),
        rente_annuelle_nette=float(arrondi_half_up(nette, 0)),
        rente_mensuelle_nette=float(arrondi_half_up(nette / 12.0, 0)),
        taux_de_prelevement_pct=(
            float(arrondi_half_up((impot + prelevements) / rente_annuelle * 100.0, 1))
            if rente_annuelle > 0
            else 0.0
        ),
        refaction_outre_mer_pct=im.refaction_pct,
        refaction_ecartee=im.refaction_ecartee,
    )


# --- La rente viagère à titre onéreux, sur le foyer entier ---
#
# CE QUE `imposer_rente` NE FAIT PAS, et que ce calcul fait : refaire l'impôt du FOYER avec et
# sans la part imposable de la rente, par le moteur `impot_revenu` (barème, quotient, décote,
# réfaction outre-mer). « Tranche marginale x part imposable » devient faux dès que la rente fait
# changer de tranche, entre dans la décote, ou touche le plafond de la réfaction outre-mer.
#
# LA RENTE EST UNE DONNÉE, JAMAIS UN PRIX. Elle est saisie telle que le contrat ou la proposition
# de l'assureur la donne, ou obtenue d'un capital et du TAUX DE CONVERSION que l'assureur propose.
# Aucune table de mortalité, aucun taux technique, aucun frais sur arrérages n'est supposé ici
# (cf. `boite_a_outils.rente` : la viagère actuarielle reste hors du code).


# --- La rente RÉVERSIBLE ---
#
# CE QUE DIT LE TEXTE, relu :
#
# - L'ÂGE QUI FIXE LA FRACTION (BOI-RSA-PENS-30-20-20260521, § 70). Une rente constituée
#   sur plusieurs têtes avec réversibilité au profit du survivant se taxe, en principe,
#   à l'âge du PLUS JEUNE des crédirentiers (CE, 15 mai 1974, n° 88924). Deux
#   tempéraments, que ce module applique :
#   1. rente d'un MÉNAGE réversible sur la tête du survivant : l'âge de l'AÎNÉ des deux
#      époux à l'entrée en jouissance, « aussi bien pendant la vie des deux époux
#      qu'après le décès de l'un d'eux » ;
#   2. rente perçue SUCCESSIVEMENT par plusieurs personnes (autres que le mari et la
#      femme) : l'âge du nouveau bénéficiaire au premier arrérage qu'il perçoit. Et « il
#      est fait application de cette seconde solution aux rentes réversibles entre époux
#      lorsqu'elle est plus favorable » : pour le conjoint survivant, la plus basse des
#      deux fractions.
#   Le paragraphe ne nomme que les époux : un partenaire de PACS suit la seconde
#   solution, comme tout bénéficiaire autre que le conjoint, jusqu'à ce qu'un texte dise
#   autre chose.
# - LES DROITS AU DÉCÈS. Conjoint survivant et partenaire de PACS : exonérés de droits de
#   mutation par décès (art. 796-0 bis du CGI, loi TEPA du 21 août 2007 ; BOI-ENR-DMTG-
#   10-20-10, § 10). Parent en ligne directe : la réversion est exonérée par l'art. 793,
#   1, 5° du CGI, quelle que soit la nature du contrat qui la stipule (même BOI, § 160).
#   Tout autre bénéficiaire : droits de mutation à titre gratuit sur la VALEUR de la
#   réversion, une capitalisation actuarielle que ce module ne fait pas (aucune table de
#   mortalité) : le droit se dit, le chiffre vient du notaire ou de l'assureur.
# - LE CIVIL (art. 1973, al. 3 du code civil, en vigueur depuis le 1er janvier 2007).
#   Entre époux, la clause de réversibilité est présumée consentie à titre gratuit, sauf
#   volonté contraire ; à titre onéreux, le survivant doit à la communauté ou à la
#   succession une récompense égale à la valeur de la réversion. Libéralité, elle reste
#   soumise à la réduction (al. 2, renvoi à l'art. 1970).
#
# LE MONTANT EST UNE DONNÉE DE L'ASSUREUR, JAMAIS UN PRIX. Une rente réversible est plus
# basse qu'une rente sur une seule tête : de combien, c'est le tarif de l'assureur (table
# de mortalité, âge du réversataire, taux de réversion). La rente réversible se saisit
# (ou se déduit du taux de conversion AVEC réversion, saisi) ; la rente de la même
# proposition SANS réversion se saisit aussi, et leur écart est le coût de la réversion.

LIENS_REVERSATAIRE = ("conjoint", "partenaire_pacs", "ligne_directe", "autre")
LIBELLES_LIEN_REVERSATAIRE = {
    "conjoint": "conjoint marié",
    "partenaire_pacs": "partenaire de Pacs",
    "ligne_directe": "parent en ligne directe",
    "autre": "autre bénéficiaire",
}
SOURCE_AGE_REVERSION = "BOI-RSA-PENS-30-20-20260521, § 70"
# Le régime des droits au décès, par lien : (clé, texte qui le fonde).
_DROITS_REVERSION = {
    "conjoint": ("exoneree", "art. 796-0 bis du CGI"),
    "partenaire_pacs": ("exoneree", "art. 796-0 bis du CGI"),
    "ligne_directe": ("exoneree", "art. 793, 1, 5° du CGI"),
    "autre": ("taxable", "droits de mutation à titre gratuit, sur la valeur de la réversion"),
}


@dataclass(frozen=True)
class ReversionRente:
    taux_reversion_pct: float
    lien: str
    rente_reversion_brute: float
    # La rente de la même proposition SANS réversion, saisie : son écart est le coût.
    rente_sans_reversion: float | None
    cout_annuel_reversion: float | None
    cout_reversion_pct: float | None
    # L'âge qui fixe la fraction du réversataire, et la règle qui l'a choisi :
    # « aine » (tempérament 1), « nouveau_beneficiaire » (tempérament 2).
    age_reversataire_a_la_reversion: int | None
    fraction_reversion_pct: float
    regle_fraction_reversion: str
    part_imposable_reversion: float
    prelevements_sociaux_reversion: float
    # L'impôt du réversataire imposé seul (une part), si son revenu est saisi.
    revenu_imposable_reversataire: float | None
    impot_reversataire_sans: float | None
    impot_reversataire_avec: float | None
    impot_sur_reversion: float | None
    reversion_nette_annuelle: float | None
    droits_au_deces: str  # "exoneree" | "taxable"
    fondement_droits: str


@dataclass(frozen=True)
class ResultatRenteViagere:
    rente_annuelle_brute: float
    # La rente vient d'un capital et d'un taux de conversion saisis (sinon : saisie).
    par_conversion: bool
    capital_converti: float | None
    taux_conversion_pct: float | None
    age_entree_en_jouissance: int
    fraction_imposable_pct: float
    part_imposable: float
    annee_revenus: int
    domicile: str
    revenu_imposable_hors_rente: float
    impot_sans_rente: float
    impot_avec_rente: float
    impot_sur_rente: float
    tmi_sans_rente_pct: float
    tmi_avec_rente_pct: float
    refaction_sans_rente: float
    refaction_avec_rente: float
    taux_ps_pct: float
    prelevements_sociaux: float
    rente_annuelle_nette: float
    rente_mensuelle_nette: float
    taux_de_prelevement_pct: float
    # L'âge qui a fixé la fraction : celui du crédirentier, ou de l'aîné du ménage pour une
    # rente réversible au conjoint.
    age_retenu: int = 0
    age_conjoint_entree_en_jouissance: int | None = None
    reversion: ReversionRente | None = None
    capital_necessaire: bool = False


def rente_par_conversion(capital: float | None, taux_conversion_pct: float | None) -> float | None:
    """La rente annuelle qu'un capital sert au taux de conversion de l'assureur, ou None.

    Le taux est celui que l'assureur propose (rente annuelle pour 100 EUR de capital) :
    il se lit sur sa proposition, il ne s'estime pas."""
    if capital is None or taux_conversion_pct is None:
        return None
    if capital <= 0 or taux_conversion_pct <= 0:
        return None
    return capital * taux_conversion_pct / 100.0


def capital_par_conversion(rente_visee: float | None, taux_conversion_pct: float | None) -> float | None:
    """Le capital qu'il faut convertir pour une rente annuelle visée, ou None : l'inverse
    exact de `rente_par_conversion`, au même taux de conversion de l'assureur (rente
    annuelle pour 100 EUR de capital, lu sur sa proposition, avec réversion si elle est
    prévue). Aucune table de mortalité : le taux de l'assureur la porte déjà."""
    if rente_visee is None or taux_conversion_pct is None:
        return None
    if rente_visee <= 0 or taux_conversion_pct <= 0:
        return None
    return rente_visee * 100.0 / taux_conversion_pct


def simuler_rente_viagere(
    *,
    rente_annuelle: float | None,
    capital: float | None = None,
    taux_conversion_pct: float | None = None,
    age_entree_en_jouissance: int | None,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    situation: str | None,
    annee_revenus: int | None,
    domicile: str | None = None,
    taux_reversion_pct: float | None = None,
    lien_reversataire: str | None = None,
    age_conjoint_entree_en_jouissance: int | None = None,
    age_reversataire_a_la_reversion: int | None = None,
    rente_sans_reversion: float | None = None,
    revenu_imposable_reversataire: float | None = None,
    rente_visee: float | None = None,
) -> ResultatRenteViagere | None:
    """L'impôt et les prélèvements sociaux d'une rente viagère à titre onéreux, ou None.

    `rente_annuelle` saisie l'emporte ; sans elle, la rente se déduit du capital et du
    taux de conversion. `revenu_imposable` est le revenu net imposable du foyer HORS de
    cette rente. Les prélèvements sociaux portent sur la même fraction (art. L. 136-6, I,
    b du code de la sécurité sociale), au taux des revenus du patrimoine du millésime.

    RÉVERSION (`taux_reversion_pct` > 0) : la rente saisie est la rente RÉVERSIBLE de
    l'assureur. Au conjoint, `age_conjoint_entree_en_jouissance` est exigé (l'aîné fixe la
    fraction) ; à tout autre bénéficiaire, `age_reversataire_a_la_reversion` l'est (son âge
    au premier arrérage de la réversion). Au conjoint, cet âge-là est facultatif : il
    ouvre la seconde solution du § 70, retenue si elle est plus favorable.
    `revenu_imposable_reversataire` : son revenu hors rente, imposé seul (une part).

    SENS INVERSE (`rente_visee`, sans rente ni capital saisis) : le capital nécessaire est
    la rente visée divisée par le taux de conversion (`capital_par_conversion`), puis tout
    se refait comme pour ce capital, au même taux : la rente servie est la rente visée.
    """
    inverse = rente_visee is not None and rente_annuelle is None and capital is None
    if inverse:
        capital = capital_par_conversion(rente_visee, taux_conversion_pct)
        if capital is None:
            return None
    par_conversion = rente_annuelle is None
    rente = rente_par_conversion(capital, taux_conversion_pct) if par_conversion else rente_annuelle
    if rente is None or rente <= 0:
        return None
    if age_entree_en_jouissance is None or age_entree_en_jouissance < 0:
        return None
    reversible = taux_reversion_pct is not None and taux_reversion_pct > 0
    age_retenu = int(age_entree_en_jouissance)
    if reversible:
        if taux_reversion_pct > 100 or lien_reversataire not in LIENS_REVERSATAIRE:
            return None
        if lien_reversataire == "conjoint":
            # Tempérament 1 du § 70 : l'âge de l'AÎNÉ des époux, pour toute la vie de la
            # rente. L'aîné a l'âge le plus élevé, donc la fraction la plus basse : il
            # n'est jamais moins favorable que l'âge du seul crédirentier.
            if age_conjoint_entree_en_jouissance is None or age_conjoint_entree_en_jouissance < 0:
                return None
            age_retenu = max(age_retenu, int(age_conjoint_entree_en_jouissance))
        elif age_reversataire_a_la_reversion is None:
            return None
        if age_reversataire_a_la_reversion is not None and age_reversataire_a_la_reversion < 0:
            return None
        if rente_sans_reversion is not None and rente_sans_reversion < rente:
            # Une rente sur une tête plus basse que la rente réversible de la même
            # proposition : l'une des deux saisies est fausse, rien ne se corrige.
            return None
    fraction = fraction_imposable_rvto(age_retenu)
    if fraction is None or revenu_imposable is None or revenu_imposable < 0:
        return None
    sans = calculer_impot_revenu(
        revenu_imposable=revenu_imposable,
        nombre_parts=nombre_parts,
        annee_revenus=annee_revenus,
        situation=situation,
        domicile=domicile,
    )
    if sans is None:
        return None
    part = rente * fraction / 100.0
    avec = calculer_impot_revenu(
        revenu_imposable=revenu_imposable + part,
        nombre_parts=nombre_parts,
        annee_revenus=annee_revenus,
        situation=situation,
        domicile=domicile,
    )
    # Revenus du patrimoine (L. 136-6, I, b) : 18,6 % depuis les revenus 2025 (cf. en tête).
    taux_ps = taux_prelevements_sociaux(annee_revenus, "patrimoine")
    if avec is None or taux_ps is None:
        return None

    impot = avec.impot_du - sans.impot_du
    prelevements = float(arrondi_half_up(part * taux_ps / 100.0, 0))
    brute = float(arrondi_half_up(rente, 0))
    nette = brute - impot - prelevements
    reversion = None
    if reversible:
        reversion = _reversion(
            rente=rente,
            taux_reversion_pct=float(taux_reversion_pct),
            lien=str(lien_reversataire),
            fraction_du_menage=fraction,
            age_reversataire=age_reversataire_a_la_reversion,
            rente_sans_reversion=rente_sans_reversion,
            revenu_reversataire=revenu_imposable_reversataire,
            annee_revenus=annee_revenus,
            domicile=domicile,
            taux_ps=taux_ps,
        )
        if reversion is None:
            return None
    return ResultatRenteViagere(
        rente_annuelle_brute=brute,
        par_conversion=par_conversion,
        capital_converti=capital if par_conversion else None,
        taux_conversion_pct=taux_conversion_pct if par_conversion else None,
        age_entree_en_jouissance=int(age_entree_en_jouissance or 0),
        fraction_imposable_pct=fraction,
        part_imposable=float(arrondi_half_up(part, 0)),
        annee_revenus=int(annee_revenus or 0),
        domicile=avec.domicile,
        revenu_imposable_hors_rente=float(revenu_imposable),
        impot_sans_rente=sans.impot_du,
        impot_avec_rente=avec.impot_du,
        impot_sur_rente=float(impot),
        tmi_sans_rente_pct=sans.tmi_pct,
        tmi_avec_rente_pct=avec.tmi_pct,
        refaction_sans_rente=sans.refaction_outre_mer,
        refaction_avec_rente=avec.refaction_outre_mer,
        taux_ps_pct=taux_ps,
        prelevements_sociaux=prelevements,
        rente_annuelle_nette=float(nette),
        rente_mensuelle_nette=float(arrondi_half_up(nette / 12.0, 0)),
        taux_de_prelevement_pct=float(
            arrondi_half_up((impot + prelevements) / brute * 100.0, 1)
        ) if brute > 0 else 0.0,
        age_retenu=age_retenu,
        age_conjoint_entree_en_jouissance=(
            int(age_conjoint_entree_en_jouissance)
            if reversible and lien_reversataire == "conjoint"
            else None
        ),
        reversion=reversion,
        capital_necessaire=inverse,
    )


def _reversion(
    *,
    rente: float,
    taux_reversion_pct: float,
    lien: str,
    fraction_du_menage: float,
    age_reversataire: int | None,
    rente_sans_reversion: float | None,
    revenu_reversataire: float | None,
    annee_revenus: int | None,
    domicile: str | None,
    taux_ps: float,
) -> ReversionRente | None:
    """Ce que touche le réversataire, sa fiscalité et le régime des droits au décès."""
    servie = rente * taux_reversion_pct / 100.0
    if lien == "conjoint":
        fraction, regle = fraction_du_menage, "aine"
        # Seconde solution du § 70, « lorsqu'elle est plus favorable » : l'âge du conjoint
        # survivant au premier arrérage de la réversion, s'il est saisi.
        propre = fraction_imposable_rvto(age_reversataire)
        if propre is not None and propre < fraction:
            fraction, regle = propre, "nouveau_beneficiaire"
    else:
        propre = fraction_imposable_rvto(age_reversataire)
        if propre is None:
            return None
        fraction, regle = propre, "nouveau_beneficiaire"
    part = servie * fraction / 100.0
    prelevements = float(arrondi_half_up(part * taux_ps / 100.0, 0))

    impot_sans = impot_avec = impot_reversion = nette = None
    if revenu_reversataire is not None:
        if revenu_reversataire < 0:
            return None
        # Le réversataire déclare seul : une part, sans enfant à charge (art. 194 du CGI
        # pour un veuf sans enfant à charge). Un autre foyer se refait au calculateur
        # d'impôt sur le revenu, et l'hypothèse le dit.
        seul = calculer_impot_revenu(
            revenu_imposable=revenu_reversataire, nombre_parts=1.0,
            annee_revenus=annee_revenus, situation="celibataire", domicile=domicile,
        )
        avec = calculer_impot_revenu(
            revenu_imposable=revenu_reversataire + part, nombre_parts=1.0,
            annee_revenus=annee_revenus, situation="celibataire", domicile=domicile,
        )
        if seul is None or avec is None:
            return None
        impot_sans, impot_avec = seul.impot_du, avec.impot_du
        impot_reversion = float(avec.impot_du - seul.impot_du)
        nette = float(arrondi_half_up(servie, 0)) - impot_reversion - prelevements

    cout = cout_pct = None
    if rente_sans_reversion is not None and rente_sans_reversion > 0:
        cout = float(arrondi_half_up(rente_sans_reversion - rente, 0))
        cout_pct = float(arrondi_half_up((rente_sans_reversion - rente) / rente_sans_reversion * 100.0, 1))
    droits, fondement = _DROITS_REVERSION[lien]
    return ReversionRente(
        taux_reversion_pct=taux_reversion_pct,
        lien=lien,
        rente_reversion_brute=float(arrondi_half_up(servie, 0)),
        rente_sans_reversion=(
            float(arrondi_half_up(rente_sans_reversion, 0)) if rente_sans_reversion else None
        ),
        cout_annuel_reversion=cout,
        cout_reversion_pct=cout_pct,
        age_reversataire_a_la_reversion=(
            int(age_reversataire) if age_reversataire is not None else None
        ),
        fraction_reversion_pct=fraction,
        regle_fraction_reversion=regle,
        part_imposable_reversion=float(arrondi_half_up(part, 0)),
        prelevements_sociaux_reversion=prelevements,
        revenu_imposable_reversataire=(
            float(revenu_reversataire) if revenu_reversataire is not None else None
        ),
        impot_reversataire_sans=impot_sans,
        impot_reversataire_avec=impot_avec,
        impot_sur_reversion=impot_reversion,
        reversion_nette_annuelle=nette,
        droits_au_deces=droits,
        fondement_droits=fondement,
    )
