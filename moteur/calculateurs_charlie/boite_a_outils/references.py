"""La ligne « Références » d'un calcul : le millésime des barèmes et leur source.

Les calculateurs dont les hypothèses portent déjà l'année et l'article ne sont pas dans la table.
Le millésime est celui que le moteur applique. L'IFI suit sa propre règle : l'année saisie, sinon
le dernier barème chargé.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

from calculateurs_charlie.boite_a_outils.presentation import Presentation

# Les calculs financiers : ni barème fiscal ni barème social.
_SANS_BAREME = "aucun barème fiscal ou social, calcul sur les montants et les taux saisis"


@dataclass(frozen=True)
class _Reference:
    sources: str
    # Le champ d'année qui fixe le millésime, et sa nature : « revenus » (l'année des
    # revenus imposés) ou « vigueur » (l'année du barème appliqué).
    champ: str | None = None
    nature: str = "vigueur"
    financier: bool = False


_TABLE: dict[str, _Reference] = {
    "impot_revenu": _Reference(
        "barème, quotient familial et décote des articles 193 à 197 du CGI",
        "annee_revenus", "revenus",
    ),
    "budget": _Reference(_SANS_BAREME, financier=True),
    "projection_patrimoine": _Reference(_SANS_BAREME, financier=True),
    "credit": _Reference(_SANS_BAREME, financier=True),
    "lissage_prets": _Reference(_SANS_BAREME, financier=True),
    "epargne": _Reference(_SANS_BAREME, financier=True),
    "rente_retraite": _Reference(
        "aucun barème fiscal ou social, calcul sur les montants et les taux saisis ; "
        "survie lue sur la table du moment de l'Insee",
        financier=True,
    ),
    "societe_civile": _Reference(
        "impôt sur les sociétés (article 219 du CGI), prélèvement forfaitaire unique "
        "(article 200 A du CGI) et prélèvements sociaux",
        "annee",
    ),
    "succession": _Reference(
        "barème et abattements des droits de succession (articles 777 et 779 du CGI)",
    ),
    "diagnostic_succession": _Reference(
        "dévolution et réserve (Code civil), droits de succession (articles 777 à 779 du "
        "CGI), barème de l'usufruit (article 669 du CGI), assurance-vie (articles 990 I "
        "et 757 B du CGI)",
    ),
    "donation": _Reference(
        "barème et abattements des droits de donation (articles 777, 779, 784 et 790 G "
        "du CGI)",
    ),
    "demembrement": _Reference("barème de l'usufruit de l'article 669 du CGI"),
    "droit_partage": _Reference("droit de partage de l'article 746 du CGI"),
    "ifi": _Reference(
        "impôt sur la fortune immobilière (articles 964 à 983 du CGI : barème de "
        "l'article 977, plafonnement de l'article 979)",
        "annee",
    ),
    "revenus_fonciers": _Reference(
        "revenus fonciers (articles 28, 32 et 156 du CGI) et prélèvements sociaux",
        "annee_revenus", "revenus",
    ),
    "lmnp": _Reference(
        "location meublée (micro-BIC de l'article 50-0, régime réel des articles 39 et "
        "156 du CGI) et prélèvements sociaux",
        "annee_revenus", "revenus",
    ),
    "plus_value_immobiliere": _Reference(
        "plus-values immobilières des particuliers (articles 150 U à 150 VH et 1609 "
        "nonies G du CGI) et prélèvements sociaux",
        "annee_cession",
    ),
    "cession_titres": _Reference(
        "plus-values de cession de titres (articles 150-0 A à 150-0 D ter et 200 A du "
        "CGI), contribution sur les hauts revenus (article 223 sexies du CGI) et "
        "prélèvements sociaux",
        "annee_cession",
    ),
    "comparaison_enveloppes": _Reference(
        "fiscalité des enveloppes : prélèvement forfaitaire unique (article 200 A du "
        "CGI), assurance-vie (article 125-0 A du CGI), PEA (article 157 du CGI), PER "
        "(article 163 quatervicies du CGI) et prélèvements sociaux",
        "annee",
    ),
    "assurance_vie": _Reference(
        "fiscalité des rachats (article 125-0 A du CGI) et prélèvements sociaux (article "
        "L136-7 du code de la sécurité sociale)",
        "annee_depart",
    ),
}


def _annee(parametres: dict, champ: str | None) -> int | None:
    if not champ:
        return None
    v = parametres.get(champ)
    if isinstance(v, bool):
        return None
    try:
        return int(v) if v is not None and str(v).strip() != "" else None
    except (TypeError, ValueError):
        return None


def _millesime_ifi(annee: int | None) -> int:
    from calculateurs_charlie.fiscalite.ifi import millesimes_ifi

    return annee if annee is not None else max(millesimes_ifi())


def ligne_references(cle: str, parametres: dict, jour: date) -> str | None:
    """La ligne « Références » du calcul, ou None si ses hypothèses la portent déjà."""
    ref = _TABLE.get(cle)
    if ref is None:
        return None
    if cle == "rente_retraite" and _annee(parametres or {}, "annee_versement") is not None:
        # Le volet fiscal de la rente, quand l'année de versement est saisie.
        a = _annee(parametres, "annee_versement")
        return (
            "Références : survie lue sur la table du moment de l'Insee ; fiscalité de la "
            f"rente (article 158 du CGI) au barème des revenus {a} ; prélèvements sociaux "
            "aux derniers taux votés."
        )
    if ref.financier:
        return f"Références : {ref.sources}."
    annee = _annee(parametres or {}, ref.champ)
    if cle == "ifi":
        return f"Références : {ref.sources}, barème de l'IFI {_millesime_ifi(annee)}."
    if annee is None:
        return f"Références : {ref.sources}, barèmes en vigueur en {jour.year}."
    if ref.nature == "revenus":
        return f"Références : {ref.sources}, barèmes des revenus {annee}."
    return f"Références : {ref.sources}, barèmes en vigueur en {annee}."


def avec_references(presentation: Presentation, cle: str, parametres: dict, jour: date) -> Presentation:
    """La présentation, sa ligne de références ajoutée en dernière hypothèse."""
    ligne = ligne_references(cle, parametres, jour)
    if ligne is None or ligne in presentation.hypotheses:
        return presentation
    return replace(presentation, hypotheses=(*presentation.hypotheses, ligne))
