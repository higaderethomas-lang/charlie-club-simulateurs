"""Ce que chaque statut du dirigeant ouvre comme droits : pension projetée, capital décès,
invalidité, et l'épargne retraite qui maintient la pension.

AUCUN BARÈME ICI. Chaque droit vient de son moteur :
- la PENSION PROJETÉE vient de la retraite sans relevé (`retraite.projection_carriere`) : la
  carrière passée est celle de la situation actuelle (début d'activité, revenu de début, revenu
  d'aujourd'hui), la carrière à venir celle du statut comparé, au revenu que ce statut cotise
  (salaire brut d'un assimilé salarié, assiette sociale d'un indépendant, lus au moteur public de
  l'URSSAF) ;
- le CAPITAL DÉCÈS et la PENSION D'INVALIDITÉ TOTALE viennent des régimes obligatoires de la
  prévoyance (`prevoyance.obligatoire.droits`), au même revenu ;

CE QUI NE SE PROJETTE PAS, ET SE DIT : la pension d'une profession dont la retraite complémentaire
n'est pas au moteur retraite (CAVP, CARCDSF, CNBF, et les caisses absentes du moteur public) ; une
pension sans année de naissance ni début d'activité ; un versement sans rendement saisi.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.boite_a_outils.dirigeant import PRESIDENT_SAS
from calculateurs_charlie.boite_a_outils.rente import AGE_CIBLE_DEFAUT, calculer_rente
from calculateurs_charlie.fiscalite.per_deduction import calculer_per_deduction
from calculateurs_charlie.retraite import parametres as PR
from calculateurs_charlie.retraite.projection_carriere import Periode, projeter

# La caisse d'une profession libérale, telle que la retraite la nomme (ses sections).
_SECTION_RETRAITE = {"carmf": "carmf", "carpimko": "carpimko", "cavec": "cavec", "cipav": "cipav"}


@dataclass(frozen=True)
class Pension:
    brute_annuelle: float
    nette_annuelle: float
    age: tuple[int, int]
    trimestres: int
    trimestres_requis: int

    @property
    def nette_mois(self) -> float:
        return round(self.nette_annuelle / 12, 2)


@dataclass(frozen=True)
class Prevoyance:
    capital_deces: float | None
    invalidite_totale_annuelle: float | None


@dataclass(frozen=True)
class EpargneRetraite:
    """Le versement annuel qui maintient la pension, du jour au départ."""

    versement_annuel: float
    rente_annuelle: float
    capital_au_depart: float
    annees_de_versement: int
    economie_impot: float
    cout_net: float
    plafond_deduction: float
    part_non_deductible: float
    # Le contrat proposé : un PER individuel (le contrat Madelin est fermé aux souscriptions
    # depuis le 1er octobre 2020, loi PACTE), au plafond des indépendants (CGI, art. 154
    # bis) ou au plafond épargne retraite (art. 163 quatervicies).
    support: str


def regime_retraite(statut: str, profession: str) -> tuple[str, str | None] | str:
    """(régime, section) de la retraite pour un statut comparé, ou le MOTIF qui empêche la
    projection."""
    if statut == PRESIDENT_SAS:
        return "salarie", None
    if profession in ("commerciale", "artisanale", "liberale"):
        return "independant", None
    section = _SECTION_RETRAITE.get(profession)
    if section is None or section not in PR.SECTIONS_LIBERALES:
        return (
            "la retraite complémentaire de cette caisse n'est pas au moteur de retraite : sa "
            "pension n'est pas projetée"
        )
    return "profession_liberale", section


def statut_prevoyance(statut: str, profession: str) -> tuple[str, str | None]:
    if statut == PRESIDENT_SAS:
        return "dirigeant_assimile", None
    if profession in ("commerciale", "artisanale", "liberale"):
        return "independant", None
    return "profession_liberale", profession


def projeter_pension(
    *,
    naissance: date,
    jour: date,
    debut_activite: date,
    revenu_debut: float | None,
    regime_passe: tuple[str, str | None],
    revenu_passe: float | None,
    regime_futur: tuple[str, str | None],
    revenu_futur: float,
    enfants: int | None,
    age_depart: int | None,
    nombre_parts: float | None,
    territoire: str | None,
    evolution_pct: float = 0.0,
) -> Pension | None:
    """La pension nette du départ retenu (l'âge envisagé, sinon le premier au taux plein),
    ou None si la carrière ne se reconstitue pas."""
    from calculateurs_charlie.retraite.diagnostic import annee_de_bareme
    from calculateurs_charlie.retraite.prelevements import taux_sur_pension

    if debut_activite >= jour:
        periodes = [Periode(regime_futur[0], debut_activite, None, revenu_debut, revenu_futur,
                            section=regime_futur[1])]
    else:
        periodes = [
            Periode(regime_passe[0], debut_activite, jour, revenu_debut, revenu_passe,
                    section=regime_passe[1]),
            Periode(regime_futur[0], jour, None, None, revenu_futur, section=regime_futur[1]),
        ]
    bareme = annee_de_bareme(jour)
    taux = taux_sur_pension(rfr=None, nombre_parts=nombre_parts, annee=jour.year, territoire=territoire)
    p = projeter(
        naissance=naissance, jour=jour, periodes=periodes, annee_bareme=bareme, taux=taux,
        enfants=enfants, age_envisage=None if age_depart is None else (int(age_depart), 0),
        revenu_brut_actuel=revenu_futur, evolution_pct=evolution_pct,
    )
    if p is None:
        return None
    d = p.depart_principal
    return Pension(
        brute_annuelle=round(d.brut_annuel, 2), nette_annuelle=round(d.net_annuel, 2),
        age=d.age, trimestres=d.trimestres, trimestres_requis=d.trimestres_requis,
    )


def prevoyance(
    *, statut: str, profession: str, jour: date, revenu_brut: float, revenu_net: float,
    enfants: int | None, annee_naissance: int | None,
) -> Prevoyance:
    from calculateurs_charlie.prevoyance.diagnostic import annee_de_bareme
    from calculateurs_charlie.prevoyance.obligatoire import droits

    st, caisse = statut_prevoyance(statut, profession)
    # Le barème de l'année, sinon le dernier publié ; la comparaison le dit
    # (`millesime_prevoyance`).
    d = droits(
        statut=st, caisse=caisse, annee=annee_de_bareme(jour), jour=jour, revenu_brut_annuel=max(0.0, revenu_brut),
        revenu_net_annuel=max(0.0, revenu_net), revenu_moyen_invalidite=None, anciennete_ans=None,
        enfants_a_charge=enfants or 0, annee_naissance=annee_naissance,
    )
    capitaux = d.deces.capitaux if d.deces is not None else ()
    return Prevoyance(
        capital_deces=round(sum(c.montant for c in capitaux), 2) if capitaux else None,
        invalidite_totale_annuelle=(
            d.invalidite.totale_annuelle if d.invalidite is not None else None
        ),
    )


def maintenir_la_pension(
    *,
    ecart_brut_annuel: float,
    age_aujourd_hui: int,
    age_depart: int,
    rendement_pct: float,
    statut: str,
    revenus_professionnels: float,
    revenu_imposable_foyer: float,
    nombre_parts: float,
    situation: str,
    annee: int,
    domicile: str | None,
) -> EpargneRetraite | None:
    """None : écart nul, horizon nul, ou barème absent.

    La rente est proportionnelle au capital, le capital au versement : un premier calcul à
    1 000 EUR par an donne la proportion, sans recherche numérique."""
    annees = age_depart - age_aujourd_hui
    if ecart_brut_annuel <= 0 or annees <= 0 or age_depart >= AGE_CIBLE_DEFAUT:
        return None
    r = rendement_pct / 100.0
    facteur = sum((1 + r) ** k for k in range(1, annees + 1))
    unite = 1_000.0
    rente_unite = calculer_rente(
        capital=unite * facteur, age_depart=age_depart, age_cible=AGE_CIBLE_DEFAUT,
        taux_rendement_pct=rendement_pct,
    )
    if rente_unite is None or rente_unite.rente_annuelle <= 0:
        return None
    versement = round(unite * ecart_brut_annuel / rente_unite.rente_annuelle, 2)
    capital = round(versement * facteur, 2)
    tns = statut != PRESIDENT_SAS
    deduction = calculer_per_deduction(
        versement=versement, statut="tns" if tns else "salarie",
        revenus_professionnels=revenus_professionnels, revenu_imposable=revenu_imposable_foyer,
        nombre_parts=nombre_parts, situation=situation, annee_revenus=annee, domicile=domicile,
        avant_frais_professionnels=not tns,
    )
    if deduction is None:
        return None
    return EpargneRetraite(
        versement_annuel=versement,
        rente_annuelle=round(ecart_brut_annuel, 2),
        capital_au_depart=capital,
        annees_de_versement=annees,
        economie_impot=deduction.economie_impot,
        cout_net=deduction.effort_net,
        plafond_deduction=deduction.plafond_annuel,
        part_non_deductible=deduction.versement_non_deductible,
        support="PER individuel, plafond des indépendants" if tns else "PER individuel",
    )
