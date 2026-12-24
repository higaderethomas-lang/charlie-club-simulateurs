"""L'exonération de cotisations d'un travailleur indépendant établi en outre-mer.

SERT AU GÉRANT MAJORITAIRE DE SARL (et à tout artisan, commerçant ou profession libérale
non réglementée affilié à la sécurité sociale des indépendants) qui exerce en Guadeloupe,
en Guyane, en Martinique ou à La Réunion. Le moteur public de l'URSSAF (`modele-ti`,
mon-entreprise, jusqu'à modele-social 11.1.0 de juillet 2026) applique les TAUX propres à
l'outre-mer mais pas cette exonération : sa règle « exonérations . DROM » n'est qu'un
avertissement (« Ce simulateur ne prend pas en compte les exonérations DROM »). Elle est
donc chiffrée ici, à partir des textes.

LES TEXTES, relus le 2026-10-08 dans le Code de la sécurité sociale consolidé (données
Légifrance) ; aucun n'a été modifié par la réforme de l'assiette (loi n° 2023-1250, art. 18) :
- CSS, art. L756-4 (ordonnance n° 2018-470) : lorsque le revenu d'activité est inférieur
  à 250 % du PASS, les cotisations et contributions de sécurité sociale, SAUF
  invalidité-décès (L632-1) et retraite complémentaire (L635-1), sont calculées, POUR LA
  PARTIE DU REVENU INFÉRIEURE AU PASS, après un abattement de 50 % (75 % la troisième
  année civile d'activité), dégressif de 150 % à 250 % du PASS. L'abattement ne se cumule
  avec aucun autre dispositif, sauf L756-5, II et L756-2 ;
- CSS, art. D756-4 (décret n° 2017-972) : l'exonération vaut 50 % (75 % la troisième
  année) des cotisations concernées, dans la limite des montants dus pour un revenu égal
  au PASS, sous 150 % du PASS ; de 150 % à 250 % du PASS, E / PASS x (2,5 PASS - R), où E
  est l'exonération à 150 % du PASS et R le revenu d'activité de l'article L131-6 ;
- CSS, art. L131-6, I (loi n° 2023-1250) : ce revenu d'activité est l'ASSIETTE de
  l'article L136-3, soit, pour un gérant de société à l'impôt sur les sociétés, sa
  rémunération et la part de ses dividendes au-delà de 10 % du capital, des primes et
  des comptes courants (II), abattues de 26 % (III, bornes de l'article D136-5) ;
- CSS, art. L756-5 et D756-6 (décret n° 2020-621) : sous 13 % du PASS, exonération
  totale de la cotisation maladie-maternité (I, non cumulable avec l'abattement : le
  dispositif le plus favorable est retenu) ; sous 390 EUR, exonération des cotisations de
  retraite de base (L633-1) et complémentaire (L635-1) (II, cumulable) ;
- CSS, art. D756-7 : le PASS est celui du 1er janvier de l'année des cotisations.

LES COTISATIONS CONCERNÉES pour un artisan, un commerçant ou une profession libérale non
réglementée : maladie-maternité, indemnités journalières, retraite de base, allocations
familiales, CSG-CRDS. Restent dues en entier : retraite complémentaire, invalidité-décès,
contribution à la formation professionnelle. Ainsi l'énumèrent l'article L756-4 et la
page de l'URSSAF « Exonérations et abattements en régime de croisière » (travailleurs
indépendants en outre-mer, version archivée du 2023-12-07 : « à l'exception des
cotisations retraite complémentaire, invalidité/décès et formation professionnelle »).
Les montants de chaque cotisation sont ceux du barème des indépendants
(`cotisations_ssi`, taux d'outre-mer : maladie à 8,5 % sans progressivité, allocations
familiales à 3,1 %).

CE QUI N'EST PAS CALCULÉ, ET DIT :
- les VINGT-QUATRE PREMIERS MOIS (L756-2) : les cotisations des deux premières années
  civiles s'y calculent à titre définitif sur un revenu forfaitaire fixé par décret
  (L756-3), décret qui ne figure pas au code consolidé : `None` ;
- la troisième année est supposée entière hors des vingt-quatre mois (création un
  1er janvier) ; sinon l'abattement de 75 % se proratise (L756-4, dernier alinéa) ;
- Mayotte, qui a son propre régime, et Saint-Pierre-et-Miquelon : hors champ ;
- les professions libérales réglementées (leur retraite relève de leur caisse).
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.cotisations_ssi import (
    CotisationsSsi,
    cotisations_ssi_sur_assiette,
    millesimes_ssi,
)
from calculateurs_charlie.fiscalite.per_deduction import PASS

QUATRIEME_ANNEE_ET_PLUS = "quatrieme_annee_et_plus"
TROISIEME_ANNEE = "troisieme_annee"
DEUX_PREMIERES_ANNEES = "deux_premieres_annees"
ANCIENNETES = (QUATRIEME_ANNEE_ET_PLUS, TROISIEME_ANNEE, DEUX_PREMIERES_ANNEES)

# D756-4, I, 2° et 3°.
_TAUX_PCT = {QUATRIEME_ANNEE_ET_PLUS: 50.0, TROISIEME_ANNEE: 75.0}
# L756-4 et D756-4 : pleine sous 150 % du PASS, dégressive jusqu'à 250 %.
_SEUIL_DEGRESSIVITE_PASS = 1.5
_SEUIL_NUL_PASS = 2.5
# D756-6 : maladie sous 13 % du PASS ; retraites de base et complémentaire sous 390 EUR.
_SEUIL_MALADIE_PASS = 0.13
_SEUIL_RETRAITE_EUR = 390.0

PLEINE = "pleine"
DEGRESSIVE = "degressive"
NULLE = "nulle"


@dataclass(frozen=True)
class ExonerationOutreMer:
    annee: int
    anciennete: str
    # Le revenu d'activité de l'article L131-6 : l'assiette après l'abattement de 26 %.
    revenu_activite: float
    taux_pct: float
    regime: str  # pleine, degressive, nulle
    # Le dispositif retenu : l'abattement (L756-4), ou l'exonération de la cotisation
    # maladie des très faibles revenus (L756-5, I) quand elle est plus favorable.
    maladie_faibles_revenus: bool
    retraites_faibles_revenus: bool  # L756-5, II
    maladie_maternite: float
    indemnites_journalieres: float
    retraite_base: float
    retraite_complementaire: float
    allocations_familiales: float
    csg_crds: float
    # La part de l'exonération de CSG-CRDS qui porte sur la CSG non déductible et la
    # CRDS : elle ne change pas le revenu imposable.
    csg_crds_non_deductible: float
    total: float


def _concernees(c: CotisationsSsi) -> dict[str, float]:
    return {
        "maladie_maternite": c.maladie_maternite,
        "indemnites_journalieres": c.indemnites_journalieres,
        "retraite_base": c.retraite_base,
        "allocations_familiales": c.allocations_familiales,
        "csg_crds": c.csg_crds,
        "csg_crds_non_deductible": c.csg_crds_non_deductible,
    }


def calculer_exoneration_outre_mer(
    revenu_activite: float,
    annee: int,
    anciennete: str = QUATRIEME_ANNEE_ET_PLUS,
) -> ExonerationOutreMer | None:
    """L'exonération annuelle, poste par poste, pour un revenu d'activité (l'assiette
    sociale abattue de 26 %). None : millésime non chargé, ancienneté inconnue ou deux
    premières années (assiette forfaitaire de l'article L756-3)."""
    if annee not in millesimes_ssi() or anciennete not in _TAUX_PCT:
        return None
    p = PASS[annee]
    r = max(0.0, float(revenu_activite))
    taux = _TAUX_PCT[anciennete] / 100.0
    reelles = cotisations_ssi_sur_assiette(r, annee, "outre_mer")
    au_pass = cotisations_ssi_sur_assiette(min(r, p), annee, "outre_mer")
    assert reelles is not None and au_pass is not None
    dues = _concernees(reelles)

    # 1. L'abattement (L756-4, D756-4) : un pourcentage des cotisations dues pour la part du
    # revenu sous le PASS ; dégressif au-delà de 150 % du PASS, nul à 250 %.
    if r < _SEUIL_DEGRESSIVITE_PASS * p:
        regime, coefficient = PLEINE, 1.0
    elif r < _SEUIL_NUL_PASS * p:
        regime, coefficient = DEGRESSIVE, (_SEUIL_NUL_PASS * p - r) / p
    else:
        regime, coefficient = NULLE, 0.0
    abattement = {k: taux * v * coefficient for k, v in _concernees(au_pass).items()}

    # 2. Les retraites des très faibles revenus (L756-5, II ; cumulable) : exonérées en entier ;
    # l'abattement ne porte plus sur une retraite de base déjà exonérée.
    retraites = r <= _SEUIL_RETRAITE_EUR
    retraite_base = dues["retraite_base"] if retraites else abattement["retraite_base"]
    retraite_complementaire = reelles.retraite_complementaire if retraites else 0.0
    if retraites:
        abattement["retraite_base"] = 0.0

    # 3. La maladie des faibles revenus (L756-5, I) : NON cumulable avec l'abattement ; le
    # dispositif le plus favorable au cotisant l'emporte.
    postes = dict(abattement)
    maladie_seule = False
    if r < _SEUIL_MALADIE_PASS * p:
        seule = {k: 0.0 for k in abattement}
        seule["maladie_maternite"] = dues["maladie_maternite"]
        if sum(seule.values()) > sum(v for k, v in abattement.items() if k != "csg_crds_non_deductible"):
            postes, maladie_seule = seule, True

    def a(v: float) -> float:
        return round(v, 2)

    maladie = postes["maladie_maternite"]
    ij = postes["indemnites_journalieres"]
    af = postes["allocations_familiales"]
    csg = postes["csg_crds"]
    rb = retraite_base if not maladie_seule or retraites else 0.0
    total = maladie + ij + rb + retraite_complementaire + af + csg
    return ExonerationOutreMer(
        annee=annee,
        anciennete=anciennete,
        revenu_activite=a(r),
        taux_pct=_TAUX_PCT[anciennete],
        regime=regime,
        maladie_faibles_revenus=maladie_seule,
        retraites_faibles_revenus=retraites,
        maladie_maternite=a(maladie),
        indemnites_journalieres=a(ij),
        retraite_base=a(rb),
        retraite_complementaire=a(retraite_complementaire),
        allocations_familiales=a(af),
        csg_crds=a(csg),
        csg_crds_non_deductible=a(postes["csg_crds_non_deductible"]),
        total=a(total),
    )
