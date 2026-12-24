"""Le préremplissage de la retraite par la fiche client.

`preremplissage` ré-importe chaque nom."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import SimpleNamespace
from datetime import date
from typing import Any
from calculateurs_charlie.fiscalite.revenus_fonciers import PLAFOND_MICRO_FONCIER
from calculateurs_charlie.fiscalite.impot_revenu import (
    SITUATION_FISCALE,
    millesimes_impot,
    millesimes_refaction,
    refaction_a_la_marge,
    taux_impot_marginal,
    tranche_marginale_du_foyer,
    tranches_marginales_possibles,
)
from calculateurs_charlie.patrimoine_professionnel import (
    identites_du_foyer,
    montant_retenu_du_bien,
    nomme_un_membre_du_foyer,
    quote_part_du_foyer,
    quote_part_exploitable,
    societe_de_la_situation,
)
from calculateurs_charlie.schemas.avis_imposition import est_un_avis
from calculateurs_charlie.schemas.commun import ChampExtrait
from calculateurs_charlie.schemas.fiche_client import FicheClient, Societe, ValeurDeclaree
from calculateurs_charlie.texte.formats_fr import annees_revolues, euro
from calculateurs_charlie.texte.formes_juridiques import libelle_forme_juridique
from calculateurs_charlie.texte.formes_juridiques import mots as mots_du_libelle
from calculateurs_charlie.texte.vocabulaires import famille, normaliser
from calculateurs_charlie.texte.formats_fr import date_courte as _date_fr
from calculateurs_charlie.texte.normalisation import sans_diacritiques


# Les tranches du barème telles que le catalogue les propose (champ `tmi_pct`).
_TRANCHES = ("0", "11", "30", "41", "45")


# La situation fiscale du foyer, par situation matrimoniale.
_SITUATION_FISCALE = SITUATION_FISCALE


# L'IMPOSITION COMMUNE, pour l'abattement d'un rachat (4 600 ou 9 200 EUR, art. 125-0 A).
# Ici le veuvage se tranche : un veuf déclare seul l'année du rachat.
_IMPOSITION_COMMUNE = {**{k: v == "couple" for k, v in _SITUATION_FISCALE.items()}, "veuvage": False}


# LE DOMICILE FISCAL, lu du code postal du domicile. Trois chiffres suffisent pour un département
# d'outre-mer, et la réfaction d'impôt (art. 197, I, 3) en dépend.
#
# DEUX CODES POSTAUX EN 971 NE SONT PAS LA GUADELOUPE : Saint-Barthélemy (97133) et Saint-Martin
# (97150) sont des collectivités d'outre-mer depuis 2007, avec leur propre fiscalité. Les ranger
# avec la Guadeloupe leur accorderait une réfaction qui ne les concerne pas. Il en va de même pour
# le reste de l'outre-mer hors départements (Saint-Pierre-et-Miquelon, Polynésie,
# Nouvelle-Calédonie, Wallis-et-Futuna) et pour Monaco : le domicile se choisit à la main.
_DOMICILE_PAR_DEPARTEMENT = {
    "971": "guadeloupe_martinique_reunion",
    "972": "guadeloupe_martinique_reunion",
    "974": "guadeloupe_martinique_reunion",
    "973": "guyane_mayotte",
    "976": "guyane_mayotte",
}


_CODES_POSTAUX_DE_COLLECTIVITE = ("97133", "97150")


# Les sources qui ne sont pas une pièce, dites en mots.
_SENTINELLES = {
    "o2s": "logiciel client",
    "conversation": "dit par le client",
    "derivation": "recoupement de pièces",
    "saisie_dossier": "saisi sur la fiche",
    "dossier_lie": "dossier lié",
    "agent_allocation": "proposition d'allocation",
    "agent_portefeuille": "proposition de portefeuille",
}


@dataclass(frozen=True)
class ValeurPreremplie:
    """Une valeur prête pour un champ du calculateur, et ce qui l'atteste.

    `valeur` a le genre du champ du catalogue. `detail` dit d'où elle sort (« avis d'imposition »,
    « calculé depuis la date de naissance »), ou None.
    """

    valeur: float | int | bool | str
    detail: str | None = None
    # Ce que la fiche dit contre cette valeur : le revenu de l'avis hors de la fourchette
    # déclarée, par exemple.
    alerte: str | None = None
    # Ce que la valeur veut dire : pourquoi la réfaction est posée ou retirée, par exemple.
    note: str | None = None


@dataclass(frozen=True)
class ObjetCalcul:
    """Un bien sur lequel porte un calcul : contrat racheté, bien cédé, prêt remboursé.

    `libelle` le désigne ; `valeurs` sont celles qu'il pose s'il est choisi ; `non_repris` dit ce
    qu'il ne sait pas poser, et pourquoi.
    """

    libelle: str
    valeurs: dict[str, ValeurPreremplie]
    non_repris: dict[str, str] = field(default_factory=dict)


@dataclass
class Preremplissage:
    """Ce qu'un calculateur reçoit : ses valeurs, et ce qui n'a pas pu être repris."""

    valeurs: dict[str, ValeurPreremplie] = field(default_factory=dict)
    # champ du calculateur -> motif, en français, affichable tel quel.
    non_repris: dict[str, str] = field(default_factory=dict)
    # Les biens entre lesquels choisir quand il y en a plusieurs. Vide quand il n'y en a aucun, ou
    # un seul : il est alors posé dans `valeurs`.
    objets: list[ObjetCalcul] = field(default_factory=list)
    objet_libelle: str | None = None

    def poser(
        self,
        champ: str,
        valeur: Any,
        detail: str | None = None,
        *,
        alerte: str | None = None,
        note: str | None = None,
    ) -> None:
        if valeur is None:
            return
        self.valeurs[champ] = ValeurPreremplie(
            valeur=valeur, detail=detail, alerte=alerte, note=note
        )

    def taire(self, champ: str, motif: str) -> None:
        self.non_repris[champ] = motif


class _EnConflit(Exception):
    """Le champ porte deux valeurs non départagées."""


def _lire(champ: ChampExtrait | None) -> Any:
    """La valeur retenue d'un champ, ou None. Lève `_EnConflit` sur un conflit ouvert.

    Un statut `defaut` est un pré-cochage que personne n'a confirmé : il ne nourrit aucun calcul.
    """
    if champ is None:
        return None
    if champ.statut == "conflit":
        raise _EnConflit
    if champ.statut in ("manquant", "defaut"):
        return None
    valeur = champ.valeur
    if isinstance(valeur, str) and not valeur.strip():
        return None
    return valeur


def _attestation(champ: ChampExtrait | None) -> str | None:
    """Ce qui atteste la valeur, en mots, ou None."""
    if champ is None:
        return None
    preuve = getattr(champ, "preuve", None)
    if preuve is not None and (preuve.origine or "").strip():
        return preuve.origine.strip()
    source = champ.source
    if source is not None:
        return _SENTINELLES.get((source.document_id or "").strip())
    return None


def _nombre(valeur: Any) -> float | None:
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)):
        return None
    return float(valeur)


def _entier(valeur: Any) -> int | None:
    n = _nombre(valeur)
    if n is None or n != int(n):
        return None
    return int(n)


def _date(valeur: Any) -> date | None:
    """Une date ISO de la fiche (AAAA-MM-JJ). Une date partielle ne donne pas d'âge."""
    if not isinstance(valeur, str) or len(valeur.strip()) < 10:
        return None
    try:
        return date.fromisoformat(valeur.strip()[:10])
    except ValueError:
        return None


def _annee(valeur: Any) -> int | None:
    if not isinstance(valeur, str):
        return None
    lu = re.match(r"^\s*(\d{4})(?:-\d{2}(?:-\d{2})?)?\s*$", valeur)
    return int(lu.group(1)) if lu else None


def _eur(n: float) -> str:
    return euro(n)


def _fourchette(decl: ValeurDeclaree) -> str | None:
    """La fourchette déclarée, en mots."""
    if decl.minimum is not None and decl.maximum is not None:
        return f"entre {_eur(decl.minimum)} et {_eur(decl.maximum)}"
    if decl.minimum is not None:
        return f"au-delà de {_eur(decl.minimum)}"
    if decl.maximum is not None:
        return f"moins de {_eur(decl.maximum)}"
    libelle = (decl.libelle or "").strip()
    return f"« {libelle} »" if libelle else None


@dataclass
class _Situation:
    """Ce que la fiche dit du foyer fiscal, lu une fois pour tous les calculateurs."""

    situation: tuple[str, str | None] | None = None  # (celibataire|couple, attestation)
    situation_motif: str | None = None
    commune: tuple[bool, str | None] | None = None
    enfants: tuple[int, str | None] | None = None
    enfants_motif: str | None = None
    parts: tuple[float, str | None] | None = None
    parts_motif: str | None = None
    revenu: tuple[float, str | None] | None = None
    revenu_motif: str | None = None
    # La fourchette de revenus déclarée, en mots, et l'écart quand le revenu de l'avis n'y tombe
    # pas. On ne pose jamais son milieu.
    revenu_fourchette: str | None = None
    revenu_alerte: str | None = None
    # Le revenu net imposable calculé des revenus de l'avis (`_revenu_du_diagnostic`) : (montant,
    # attestation, alerte).
    revenu_calcule: tuple[float, str, str | None] | None = None
    annee: tuple[int, str | None] | None = None
    annee_motif: str | None = None
    tmi: tuple[str, str | None] | None = None
    # La tranche lue sur la fiche que le barème contredit.
    tmi_alerte: str | None = None
    age: tuple[int, str | None] | None = None
    domicile: tuple[str, str | None] | None = None
    domicile_motif: str | None = None
    # La réfaction outre-mer des calculateurs à tranche déclarée : (valeur, source, ce qu'elle
    # veut dire), ou pourquoi elle est tue.
    refaction: tuple[str, str | None, str] | None = None
    refaction_motif: str | None = None


_MOTIF_CONFLIT = "valeurs en conflit sur la fiche, à départager d'abord"


def _lire_ou_motif(champ: ChampExtrait | None) -> tuple[Any, str | None]:
    """(valeur, motif de non-reprise) : le motif ne sort que d'un conflit ouvert."""
    try:
        return _lire(champ), None
    except _EnConflit:
        return None, _MOTIF_CONFLIT


def _lu(champ: ChampExtrait | None) -> Any:
    """La valeur retenue ; None sur un conflit ouvert."""
    return _lire_ou_motif(champ)[0]


# Sentinelle : l'appelant n'a rien lu, la fiche fait foi.
_DE_LA_FICHE = object()


def _revenus_declares(fiche: FicheClient, revenus_declares) -> ValeurDeclaree | None:
    """La fourchette de revenus annuels déclarée."""
    if revenus_declares is not _DE_LA_FICHE:
        return revenus_declares
    return fiche.recueil_declaratif.valeurs_declarees.get("revenus_annuels")


def _motif_fourchette(fourchette: str | None, *, mensuel: bool = False) -> str | None:
    """Ce qui se dit sous un champ de revenu quand seule une fourchette est déclarée."""
    if fourchette is None:
        return None
    if mensuel:
        return f"revenus annuels déclarés {fourchette} : le revenu mensuel exact se saisit"
    return f"revenus déclarés {fourchette}, montant exact à saisir"


def _situation(fiche: FicheClient, jour: date, revenus_declares=_DE_LA_FICHE) -> _Situation:
    s = _Situation()
    sf = fiche.situation_familiale
    rev = fiche.revenus

    matrimoniale, motif = _lire_ou_motif(sf.situation_matrimoniale)
    if motif:
        s.situation_motif = motif
    elif matrimoniale is not None:
        fam = famille("situation_matrimoniale", matrimoniale)
        attest = _attestation(sf.situation_matrimoniale)
        attest = f"{matrimoniale} ({attest})" if attest else str(matrimoniale)
        if fam in _SITUATION_FISCALE:
            s.situation = (_SITUATION_FISCALE[fam], attest)
        elif fam == "veuvage":
            s.situation_motif = (
                "veuvage : le quotient dépend des enfants à charge, "
                "la situation se choisit à la main"
            )
        if fam in _IMPOSITION_COMMUNE:
            s.commune = (_IMPOSITION_COMMUNE[fam], attest)

    charge, motif = _lire_ou_motif(sf.personnes_a_charge)
    nommes = sum(1 for e in (sf.enfants or []) if isinstance(e, dict) and e.get("a_charge"))
    if motif:
        s.enfants_motif = motif
    elif _entier(charge) is not None and _entier(charge) >= 0:
        if nommes > _entier(charge):
            s.enfants = (nommes, "enfants à charge nommés dans la fiche")
        else:
            s.enfants = (_entier(charge), _attestation(sf.personnes_a_charge))
    elif nommes:
        s.enfants = (nommes, "enfants à charge nommés dans la fiche")

    parts, motif = _lire_ou_motif(rev.nombre_parts)
    if motif:
        s.parts_motif = motif
    elif _nombre(parts) is not None and _nombre(parts) > 0:
        s.parts = (_nombre(parts), _attestation(rev.nombre_parts))

    # Le veuvage ne se tranche pas quand des enfants sont à charge ou quand l'avis porte plus
    # d'une part : une demi-part de veuf ayant élevé un enfant ne se devine pas.
    if (
        s.situation is None and s.situation_motif and s.situation_motif.startswith("veuvage")
        and s.enfants is not None and s.enfants[0] == 0
        and (s.parts is None or abs(s.parts[0] - 1.0) < 1e-9)
    ):
        s.situation = ("celibataire", f"{matrimoniale}, sans enfant à charge : imposé comme une personne seule")
        s.situation_motif = None

    revenu, motif = _lire_ou_motif(rev.revenu_imposable)
    if motif:
        s.revenu_motif = motif
    elif _nombre(revenu) is not None and _nombre(revenu) >= 0:
        s.revenu = (_nombre(revenu), _attestation(rev.revenu_imposable))

    # Le montant exact se pose ; la fourchette déclarée se dit, et un écart alerte.
    declare = _revenus_declares(fiche, revenus_declares)
    if declare is not None:
        s.revenu_fourchette = _fourchette(declare)
        if (
            s.revenu is not None
            and s.revenu_fourchette is not None
            and (declare.minimum is not None or declare.maximum is not None)
            and not declare.contient(s.revenu[0])
        ):
            s.revenu_alerte = (
                f"revenu de l'avis hors de la fourchette déclarée au questionnaire "
                f"({s.revenu_fourchette})"
            )

    annee, motif = _lire_ou_motif(rev.annee_reference)
    if motif:
        s.annee_motif = motif
    elif _entier(annee) is not None:
        s.annee = (_entier(annee), _attestation(rev.annee_reference))

    if s.revenu is None and not s.revenu_motif:
        calcule = _revenu_du_diagnostic(fiche, s)
        if calcule is not None:
            alerte = None
            if s.revenu_fourchette is not None and declare is not None and (
                declare.minimum is not None or declare.maximum is not None
            ) and not declare.contient(calcule):
                alerte = (
                    f"revenu calculé depuis l'avis hors de la fourchette déclarée au "
                    f"questionnaire ({s.revenu_fourchette})"
                )
            s.revenu_calcule = (calcule, "calculé depuis les revenus de l'avis, comme le diagnostic de l'impôt", alerte)

    s.tmi, s.tmi_alerte = _tmi(fiche, s)
    s.age = _age(fiche, jour)
    s.domicile, s.domicile_motif = _domicile(fiche)
    s.refaction, s.refaction_motif = _refaction(s)
    return s


#: Les lignes de revenus du diagnostic : sans aucune, rien ne se calcule.
_REVENUS_DU_DIAGNOSTIC = (
    "salaires_1", "salaires_2", "benefices", "pensions_1", "pensions_2", "revenus_fonciers",
    "loyers_micro_foncier", "autres_revenus_mobiliers",
)


#: Une ligne dont la déduction ne dépend d'aucune borne de l'année (le taux seul).
_DEDUCTIONS_SANS_BORNE = ("déduction forfaitaire de 10 %", "abattement de 10 %")


def _revenu_du_diagnostic(fiche: FicheClient, s: _Situation) -> float | None:
    """Le revenu net imposable que le moteur du diagnostic tire des revenus de l'avis
    (`_diagnostic_ir`), ou None.

    Un millésime ne s'extrapole pas : des revenus d'une année non chargée ne se calculent sur le
    dernier millésime que si rien ne dépend de l'année (déductions au taux seul, sans minimum ni
    plafond, ni charge, ni abattement d'âge).
    """
    from calculateurs_charlie.boite_a_outils.diagnostic_ir import lire_parametres
    from calculateurs_charlie.fiscalite.diagnostic_ir import (
        calculer_diagnostic,
        millesimes_diagnostic,
    )

    essai = Preremplissage()
    try:
        _diagnostic_ir(fiche, essai, s)
    except Exception:  # noqa: BLE001- une fiche que le diagnostic ne lit pas ne casse rien
        return None
    valeurs = {cle: v.valeur for cle, v in essai.valeurs.items()}
    if not any(
        isinstance(valeurs.get(c), (int, float)) and valeurs[c] > 0 for c in _REVENUS_DU_DIAGNOSTIC
    ):
        return None
    millesimes = millesimes_diagnostic()
    hors_millesime = valeurs.get("annee_revenus") not in millesimes
    if hors_millesime:
        if valeurs.get("annee_revenus") is None or not millesimes:
            return None
        valeurs["annee_revenus"] = max(millesimes)
    lu = lire_parametres(valeurs)
    if lu.declaration is None:
        return None
    r = calculer_diagnostic(lu.declaration)
    if r is None:
        return None
    if hors_millesime and (
        r.abattement_ages
        or r.charges_deductibles
        or any(l.deduction and l.detail not in _DEDUCTIONS_SANS_BORNE for l in r.revenus)
    ):
        return None
    return float(r.revenu_net_imposable)


def _domicile(fiche: FicheClient) -> tuple[tuple[str, str | None] | None, str | None]:
    """Le domicile fiscal que dit le code postal du domicile : (valeur, motif de silence).

    C'est l'adresse d'aujourd'hui, alors que la règle regarde le domicile au 31 décembre de
    l'année des revenus. Un code postal absent ou mal formé ne pose rien.
    """
    lu, motif = _lire_ou_motif(fiche.personne_1.code_postal)
    if motif:
        return None, motif
    if not isinstance(lu, str):
        return None, None
    code = lu.strip().replace(" ", "")
    if len(code) != 5 or not code.isdigit():
        return None, None
    detail = f"code postal du domicile ({code})"
    if code in _CODES_POSTAUX_DE_COLLECTIVITE or code.startswith("98") or code[:3] in (
        "975",
        "977",
        "978",
    ):
        return None, (
            "domicile hors des départements français (collectivité d'outre-mer ou "
            "étranger) : fiscalité propre, le domicile se choisit à la main"
        )
    if code.startswith("97"):
        groupe = _DOMICILE_PAR_DEPARTEMENT.get(code[:3])
        if groupe is None:
            return None, None
        return (groupe, detail), None
    return ("metropole", detail), None


def _tmi(fiche: FicheClient, s: _Situation) -> tuple[tuple[str, str | None] | None, str | None]:
    """(la tranche marginale, l'écart à dire) : celle de l'avis, sinon celle que `impot_revenu`
    calcule sur le revenu, les parts, l'année et la situation.

    Une tranche lue que le barème contredit ne se pose pas, sauf si un régime du quotient que la
    fiche n'exclut pas la retrouve (`tranches_marginales_possibles`). Une tranche corrigée à la
    main est gardée.
    """
    try:
        lue = _lire(fiche.revenus.tmi)
    except _EnConflit:
        return None, None
    n = _nombre(lue)
    ecart = None
    if n is not None:
        cle = str(int(n)) if n == int(n) else None
        possibles = (
            tranches_marginales_possibles(
                revenu_imposable=s.revenu[0],
                nombre_parts=s.parts[0],
                annee_revenus=s.annee[0],
                situation=s.situation[0] if s.situation is not None else None,
            )
            if s.revenu is not None and s.parts is not None and s.annee is not None
            else frozenset()
        )
        conseiller = fiche.revenus.tmi.statut == "corrige"
        if cle in _TRANCHES and (conseiller or not possibles or n in possibles):
            return (cle, _attestation(fiche.revenus.tmi)), None
        if cle in _TRANCHES:
            ecart = (
                f"la tranche de la fiche ({cle} %) ne correspond pas au revenu imposable et "
                "aux parts"
            )
    # Sans tranche établie, l'écart se dit et le champ reste vide.
    tue = (None, ecart) if ecart else (None, None)
    if s.revenu is None or s.parts is None or s.annee is None or s.situation is None:
        return tue
    if s.annee[0] not in millesimes_impot():
        return tue
    # La tranche du foyer : sous plafonnement, celle des parts de base, mais seulement
    # quand la situation et les enfants de la fiche expliquent les parts de l'avis.
    tmi = tranche_marginale_du_foyer(
        revenu_imposable=s.revenu[0],
        nombre_parts=s.parts[0],
        annee_revenus=s.annee[0],
        situation=s.situation[0],
        enfants=s.enfants[0] if s.enfants is not None else None,
    )
    if tmi is None:
        return tue
    cle = str(int(tmi)) if tmi == int(tmi) else None
    if cle not in _TRANCHES:
        return tue
    return (
        (cle, f"calculée au barème {s.annee[0]} depuis le revenu imposable et les parts"),
        f"{ecart} : celle du barème est posée" if ecart else None,
    )


def _refaction(s: _Situation) -> tuple[tuple[str, str | None, str] | None, str | None]:
    """La réfaction outre-mer d'un calculateur à tranche déclarée : ((valeur, source, ce qu'elle veut
    dire), motif de silence). Rien pour un domicile inconnu.

    Elle ne se pose que si l'euro suivant paie bien la tranche diminuée de la réfaction
    (`refaction_a_la_marge`) : un foyer dont la réfaction est plafonnée paie la tranche pleine. Le
    taux dit est mesuré : l'impôt du foyer au revenu de l'avis et 1 000 EUR plus haut.
    """
    if s.domicile is None:
        # Un code postal en conflit ne dit pas si le foyer est outre-mer.
        return None, _MOTIF_CONFLIT if s.domicile_motif == _MOTIF_CONFLIT else None
    groupe, lieu = s.domicile
    if groupe == "metropole":
        return ("aucune", lieu, "domicile en métropole : aucune réfaction"), None
    if s.revenu is None or s.parts is None or s.annee is None:
        return None, (
            "domicile d'outre-mer : la réfaction ne joue sur l'euro suivant que sous son "
            "plafond, invérifiable sans le revenu imposable, les parts et l'année de l'avis ; "
            "à choisir à la main"
        )
    if s.annee[0] not in millesimes_impot() or s.annee[0] not in millesimes_refaction():
        return None, (
            f"domicile d'outre-mer : barème des revenus {s.annee[0]} non chargé, plafond de "
            "la réfaction invérifiable ; à choisir à la main"
        )
    r = refaction_a_la_marge(
        revenu_imposable=s.revenu[0],
        nombre_parts=s.parts[0],
        annee_revenus=s.annee[0],
        situation=s.situation[0] if s.situation is not None else None,
        enfants=s.enfants[0] if s.enfants is not None else None,
        domicile=groupe,
    )
    if r is None:
        return None, (
            "domicile d'outre-mer : plafond de la réfaction invérifiable, les parts de "
            "l'avis ne s'expliquent pas par la situation et les enfants de la fiche ; à "
            "choisir à la main"
        )
    if r.plafonnee:
        return (
            "plafond_atteint",
            lieu,
            f"réfaction outre-mer déjà à son plafond de {_eur(r.plafond)} au revenu de "
            "l'avis : l'euro suivant se taxe à la tranche pleine",
        ), None
    if r.decote is None:
        return None, (
            "domicile d'outre-mer : la décote peut jouer au revenu de l'avis, et les parts "
            "de l'avis ne s'expliquent pas par la situation et les enfants de la fiche : "
            "impôt de l'euro suivant invérifiable ; à choisir à la main"
        )
    detail = (
        f"réfaction de {_pourcent(r.taux_pct)} % sous son plafond de {_eur(r.plafond)} "
        f"au revenu de l'avis (barème {s.annee[0]})"
    )
    tmi = float(s.tmi[0]) if s.tmi is not None else None
    if r.tranche_diminuee_confirmee(tmi):
        if tmi:
            apres = taux_impot_marginal(tmi, refaction_outre_mer=groupe, annee_revenus=s.annee[0])
            detail += f" : l'euro suivant paie {_pourcent(apres)} % au lieu de {_pourcent(tmi)} %"
        return (groupe, lieu, detail), None
    # La mesure ne confirme pas la tranche diminuée : elle se dit telle quelle.
    m = r.mesure
    tranche = m.tranche_pct if tmi is None else tmi
    if m.decote:
        detail += ", mais la décote joue"
    elif m.plafond_en_chemin:
        detail += f", plafond atteint dans les {_eur(m.pas)} suivants"
    elif m.tranche_en_chemin:
        detail += f", mais la tranche change dans les {_eur(m.pas)} suivants"
    if m.impot_au_pas == m.impot_au_revenu:
        mesure = f"{_eur(m.pas)} de plus laissent l'impôt du foyer à {_eur(m.impot_au_revenu)}"
    else:
        mesure = (
            f"{_eur(m.pas)} de plus portent l'impôt du foyer de {_eur(m.impot_au_revenu)} "
            f"à {_eur(m.impot_au_pas)}, soit {_pourcent(m.taux_pct)} %"
        )
    avec = taux_impot_marginal(tranche, refaction_outre_mer=groupe, annee_revenus=s.annee[0])
    return None, (
        f"{detail} : {mesure} ; sans réfaction le calcul prend {_pourcent(tranche)} %, avec "
        f"{_pourcent(avec)} % : à choisir à la main"
    )


def _age(fiche: FicheClient, jour: date) -> tuple[int, str | None] | None:
    try:
        naissance = _date(_lire(fiche.personne_1.date_naissance))
    except _EnConflit:
        return None
    if naissance is None or naissance > jour:
        return None
    return (
        annees_revolues(naissance, jour),
        f"calculé depuis la date de naissance ({_date_fr(naissance)})",
    )


def _foyer(p: Preremplissage, s: _Situation, *, avec_revenu: bool, avec_annee: bool) -> None:
    """Situation, enfants à charge et parts ; le revenu imposable et l'année s'il le faut."""
    for champ, lu, motif in (
        ("situation", s.situation, s.situation_motif),
        ("enfants", s.enfants, s.enfants_motif),
        ("nombre_parts", s.parts, s.parts_motif),
        ("domicile", s.domicile, s.domicile_motif),
    ):
        if lu is not None:
            p.poser(champ, lu[0], lu[1])
        elif motif:
            p.taire(champ, motif)
    if avec_revenu:
        if s.revenu is not None:
            p.poser("revenu_imposable", s.revenu[0], s.revenu[1], alerte=s.revenu_alerte)
        elif s.revenu_motif:
            p.taire("revenu_imposable", s.revenu_motif)
        elif s.revenu_fourchette:
            p.taire("revenu_imposable", _motif_fourchette(s.revenu_fourchette))
    if avec_annee:
        if s.annee is not None:
            p.poser("annee_revenus", s.annee[0], s.annee[1])
        elif s.annee_motif:
            p.taire("annee_revenus", s.annee_motif)


def _situation_pro(fiche: FicheClient, rang: int):
    return fiche.situation_professionnelle_1 if rang == 1 else fiche.situation_professionnelle_2


def _statut_canonique(sp) -> str | None:
    """Le statut professionnel d'une personne dans sa forme canonique, ou None (absent,
    en conflit, ou hors du vocabulaire)."""
    if sp is None:
        return None
    try:
        lu = _lire(sp.statut)
    except _EnConflit:
        return None
    return normaliser("statut", lu) if isinstance(lu, str) else None


_SANS_ACTIVITE = ("Retraité(e)", "Sans activité professionnelle", "Étudiant(e)")


# Le revenu d'activité de ces statuts se range aux revenus professionnels du budget, pas aux
# salaires.
_STATUTS_PROFESSIONNELS = (
    "Travailleur non salarié (TNS)",
    "Profession libérale",
    "Chef d'entreprise",
)


# Une entreprise individuelle n'a pas de rémunération distincte de son bénéfice.
_FORMES_INDIVIDUELLES = frozenset({"ei", "eirl", "micro", "individuelle"})


_DU_BULLETIN = "salaire du bulletin sur douze mois"


@dataclass(frozen=True)
class _Activite:
    """Le revenu d'activité d'une personne du foyer, lu à une seule source, avant impôt.

    `poste` : le poste du budget où il se range ; None sans revenu d'activité à compter ici.
    `inconnu` : `motif` dit pourquoi. `apres_impot` : le net payé d'un bulletin qui ne dit pas
    l'impôt prélevé à la source.
    """

    poste: str | None = None
    annuel: float = 0.0
    mensuel: float = 0.0
    detail: str | None = None
    # Comment la source se nomme dans une somme sur l'année (« salaires (avis d'imposition) »).
    source: str = ""
    inconnu: bool = False
    motif: str | None = None
    retraite: bool = False
    # Un bénéfice que l'avis porte déjà au foyer : la personne a une activité, comptée là.
    couvert: bool = False
    apres_impot: bool = False

    @property
    def a_une_activite(self) -> bool:
        return self.inconnu or self.poste is not None or self.couvert


def _revenu_du_dirigeant(sp) -> tuple[float, str, bool] | None:
    """Le revenu professionnel lu au bilan de l'entreprise : (montant annuel, détail, c'est un
    bénéfice imposé au nom de la personne).

    `revenu_tns_annuel` porte la rémunération du dirigeant quand le bilan la donne, sinon le
    résultat de l'entreprise. Pour une société à l'IS, ce résultat n'est pas celui de la personne
    : le montant n'est retenu que s'il diffère des deux résultats du même bilan.
    """
    if sp is None or sp.revenu_tns_annuel is None or sp.revenu_tns_annuel <= 0:
        return None
    montant = float(sp.revenu_tns_annuel)
    exercice = f" {sp.exercice_reference}" if sp.exercice_reference else ""
    regime = (sp.regime_fiscal or "").strip().lower()
    individuelle = set(mots_du_libelle(sp.forme_entreprise)) & _FORMES_INDIVIDUELLES
    if regime in ("bic", "bnc", "ba") or individuelle:
        return montant, f"bénéfice de l'exercice{exercice} (bilan)", True
    for resultat in (sp.benefice_imposable_annuel, sp.resultat_net_annuel):
        if resultat is not None and round(float(resultat), 2) == round(montant, 2):
            return None
    return montant, f"rémunération du dirigeant, exercice{exercice} (bilan)", False


def _salaire_du_bulletin(sp) -> _Activite:
    """Le salaire du bulletin avant impôt, comme les autres revenus du foyer.

    Le bulletin donne le net payé, après prélèvement à la source. Le net avant impôt se
    reconstitue du net imposable et du taux de prélèvement ; sans l'un des deux, le net payé est
    rendu tel quel, et signalé.
    """
    net = round(float(sp.salaire_net_mensuel), 2)
    imposable, taux = sp.net_imposable_mensuel, sp.taux_prelevement_source
    if imposable is not None and imposable > 0 and taux is not None and 0 <= taux < 60:
        preleve = round(float(imposable) * float(taux) / 100.0, 2)
        avant = round(net + preleve, 2)
        detail = (
            f"net payé du bulletin, plus l'impôt prélevé à la source ({_pourcent(taux)} % "
            f"du net imposable de {euro(imposable)})"
            if preleve > 0
            else "net payé du bulletin, sans impôt prélevé à la source"
        )
        return _Activite("salaires", round(avant * 12.0, 2), avant, detail, _DU_BULLETIN)
    return _Activite(
        "salaires", round(net * 12.0, 2), net,
        "net payé du bulletin, après l'impôt prélevé à la source", _DU_BULLETIN,
        apres_impot=True,
    )


def _avis_du_couple(fiche: FicheClient) -> bool:
    """L'avis est celui des deux (déclaration commune, deux parts au moins) et il a été lu."""
    parts = _nombre(_lu(fiche.revenus.nombre_parts))
    lu = _lu(fiche.revenus.salaires_personne_1)
    return _imposition_commune(fiche) and parts is not None and parts >= 2 and lu is not None


def _activite(fiche: FicheClient, rang: int, *, benefices_a_l_avis: bool) -> _Activite:
    """`benefices_a_l_avis` : les BIC-BNC de l'avis couvrent cette personne ; pour la seconde,
    seulement en imposition commune.
    """
    sp = _situation_pro(fiche, rang)
    statut = _statut_canonique(sp)
    poste = "revenus_professionnels" if statut in _STATUTS_PROFESSIONNELS else "salaires"
    qui = "du titulaire" if rang == 1 else "du conjoint"

    # 1. Le bulletin : le net du mois, la pièce la plus récente.
    if sp is not None and sp.salaire_net_mensuel is not None and sp.salaire_net_mensuel > 0:
        return _salaire_du_bulletin(sp)
    # 2. Les salaires de l'avis : la référence de l'année. Ceux d'un gérant majoritaire
    # y sont aussi (art. 62) : ils se rangent alors en revenus professionnels.
    champ = fiche.revenus.salaires_personne_1 if rang == 1 else fiche.revenus.salaires_personne_2
    mensuel, detail, motif = _annuel_au_mois(champ)
    if motif:
        return _Activite(poste, inconnu=True, motif=f"salaires {qui} : {motif}")
    if mensuel is not None and mensuel > 0:
        # Les salaires déclarés, nets imposables, avant l'abattement de 10 %.
        attest = _attestation(champ)
        mot = (
            "salaires nets imposables" if poste == "salaires"
            else "rémunération de dirigeant déclarée à l'avis, nette imposable"
        )
        return _Activite(
            poste, float(_lire(champ)), mensuel, f"{mot}, {detail}",
            f"{mot} ({attest})" if attest else mot,
        )
    # 3. Le bilan de son entreprise. Un bénéfice que l'avis porte déjà n'est pas compté une
    # seconde fois.
    pro = _revenu_du_dirigeant(sp)
    if pro is not None:
        montant, detail_pro, benefice = pro
        if benefice and benefices_a_l_avis:
            return _Activite(couvert=True)
        return _Activite(
            "revenus_professionnels", round(montant, 2), round(montant / 12.0, 2),
            f"{detail_pro}, divisé par douze", detail_pro,
        )
    # 4. Le statut explique un revenu absent : un bénéfice à l'impôt sur le revenu est couvert par
    # les BIC-BNC de l'avis.
    if statut in _STATUTS_PROFESSIONNELS and benefices_a_l_avis:
        return _Activite(couvert=True)
    if statut in _SANS_ACTIVITE:
        return _Activite(retraite=statut == "Retraité(e)")
    # Un avis commun sans salaire du conjoint : il n'en a pas déclaré.
    if rang == 2 and statut is None and _avis_du_couple(fiche) and _lire(champ) is None:
        return _Activite()
    if poste == "salaires":
        motif = f"le salaire {qui} n'est pas connu : un seul salaire sous-estimerait le foyer"
    else:
        motif = f"le revenu professionnel {qui} n'est pas connu : il manquerait au foyer"
    return _Activite(poste, inconnu=True, motif=motif)


# Des parts de société civile ne portent pas les loyers de la société : c'est elle qui les
# encaisse.
_NATURES_SANS_LOYERS_A_SOI = ("parts_sci",)


def _biens_loues(fiche: FicheClient, natures: tuple[str, ...] | None = None) -> list:
    """Les biens de la fiche dont les loyers sont ceux du foyer : chiffrés, confirmés, hors parts de
    société civile. `natures` restreint aux natures voulues.
    """
    return [
        b
        for b in fiche.patrimoine_immobilier
        if b.statut != "a_confirmer"
        and b.nature not in _NATURES_SANS_LOYERS_A_SOI
        and (natures is None or b.nature in natures)
        and b.revenus_locatifs_annuels is not None
        and b.revenus_locatifs_annuels > 0
    ]


def _imposition_commune(fiche: FicheClient) -> bool:
    """Les deux personnes déclarent-elles ensemble ? Mariées ou pacsées, oui ; en union libre ou dans
    une situation inconnue, non.
    """
    from calculateurs_charlie.fiscalite.impot_revenu import imposition_commune_du_foyer

    return imposition_commune_du_foyer(fiche) is True


def _identites_du_foyer_fiscal(fiche: FicheClient) -> list[str]:
    """Les membres du FOYER FISCAL, nommés : les deux personnes quand elles déclarent ensemble, la
    personne 1 seule sinon. Les parts d'un concubin ne comptent ni dans la majorité d'un gérant
    (l'art. 62 ne retient que le conjoint ou le partenaire de PACS) ni dans une cession imposée au
    foyer de l'autre.
    """
    seconde = fiche.personne_2 if _imposition_commune(fiche) else None
    return identites_du_foyer(SimpleNamespace(personne_1=fiche.personne_1, personne_2=seconde))


def _court(texte: str, limite: int = 48) -> str:
    texte = " ".join(texte.split())
    return texte if len(texte) <= limite else texte[: limite - 1].rstrip() + "…"


def _retraite_envisagee(fiche: FicheClient, rang: int = 1) -> tuple[int | None, date | None]:
    """(l'année du départ envisagé, la date complète quand la fiche la porte). Lève `_EnConflit` sur
    un conflit ouvert. `rang` : la personne du foyer.
    """
    sp = _situation_pro(fiche, rang)
    if sp is None:
        return None, None
    brut = _lire(sp.date_retraite_envisagee)
    return _annee(brut), _date(brut)


# Le statut se traduit vers un régime de retraite ; ce qui ne se traduit pas sans ambiguïté se
# tait avec son motif.
_REGIME_DU_STATUT = {
    "Salarié(e)": "salarie",
    "Travailleur non salarié (TNS)": "independant",
}


def _diagnostic_retraite(
    fiche: FicheClient, p: Preremplissage, s: _Situation, jour: date, rang: int = 1
) -> None:
    """Le préremplissage du diagnostic retraite, puis le salaire annuel moyen que les
    salaires du relevé établissent (`_sam_du_releve`)."""
    _diagnostic_retraite_du_dossier(fiche, p, s, jour, rang)
    _sam_du_releve(fiche, p, jour, rang)


def _sam_du_releve(fiche: FicheClient, p: Preremplissage, jour: date, rang: int) -> None:
    """Le salaire annuel moyen des salaires du relevé : les 25 meilleures années, plafonnées et
    revalorisées, au départ retenu. Un tableau qui ne couvre pas la carrière ne donne rien.
    """
    from calculateurs_charlie.retraite.dates import age_en_mots
    from calculateurs_charlie.retraite.diagnostic import diagnostiquer
    from calculateurs_charlie.retraite.releve import carriere_du_releve

    sp = _situation_pro(fiche, rang)
    if sp is None or not sp.carriere_annuelle:
        return
    c = carriere_du_releve(sp.carriere_annuelle)
    if c is None or not c.salaires:
        return
    if not c.couvre(sp.trimestres_acquis):
        p.taire(
            "sam",
            f"le tableau de carrière lu compte {c.trimestres_du_tableau} trimestres pour "
            f"{sp.trimestres_acquis} au relevé : il paraît incomplet, le salaire moyen se saisit",
        )
        return
    personne = fiche.personne_1 if rang == 1 else fiche.personne_2
    try:
        naissance = _date(_lire(personne.date_naissance)) if personne is not None else None
    except _EnConflit:
        naissance = None
    if naissance is None:
        return

    def v(cle):
        lue = p.valeurs.get(cle)
        return None if lue is None else lue.valeur

    statut = v("statut") or "salarie"
    if statut == "profession_liberale":
        return
    r = diagnostiquer(
        naissance=naissance, jour=jour, statut=statut,
        salaires=c.salaires, trimestres_par_annee=c.trimestres or None,
        trimestres_acquis=v("trimestres_acquis"), annee_trimestres=v("annee_trimestres"),
        revenu_brut_annuel=v("revenu_brut_annuel"),
        age_depart_envisage=v("age_depart_envisage"),
        mois_depart_envisage=v("mois_depart_envisage") or 0,
    )
    if r is None or r.detail_sam is None:
        return
    principal = r.scenario_principal
    sam = principal.sam if principal.sam is not None else r.sam
    retenues = r.detail_sam.annees_retenues
    detail = (
        f"relevé de carrière : {len(retenues)} meilleures années de salaires "
        f"({min(a.annee for a in retenues)} à {max(a.annee for a in retenues)}), plafonnées et "
        "revalorisées"
    )
    if sam != r.sam and r.origine_projection is not None:
        base = (
            "au salaire brut du bulletin" if r.origine_projection == "revenu"
            else f"au dernier salaire du relevé ({r.annee_projection})"
        )
        detail += f", années à venir jusqu'au départ à {age_en_mots(*principal.age)} {base}"
    # Sans bulletin, le dernier salaire plein du relevé projette les points à venir ; porté au
    # plafond, il ne dit pas le brut.
    if "revenu_brut_annuel" not in p.valeurs and r.origine_projection == "releve":
        p.non_repris.pop("revenu_brut_annuel", None)
        p.poser(
            "revenu_brut_annuel", r.revenu_projection,
            f"dernier salaire plein du relevé de carrière ({r.annee_projection}), revalorisé",
            note="les points à venir se projettent sur lui ; le bulletin de salaire le précise",
        )
    p.poser("sam", sam, detail)


# Les sections que le diagnostic retraite chiffre (champ `section_liberale`).
_SECTIONS_DU_DIAGNOSTIC = ("cipav", "carmf", "carpimko", "cavec")


def _diagnostic_retraite_du_dossier(
    fiche: FicheClient, p: Preremplissage, s: _Situation, jour: date, rang: int = 1
) -> None:
    """`rang` : la personne du foyer dont on prépare la retraite. Le foyer fiscal n'est le sien que
    si elle déclare avec la première (`_imposition_commune`).
    """
    personne = fiche.personne_1 if rang == 1 else fiche.personne_2
    sp = _situation_pro(fiche, rang)
    if personne is None or sp is None:
        return
    try:
        naissance = _date(_lire(personne.date_naissance))
    except _EnConflit:
        naissance = None
        p.taire("annee_naissance", _MOTIF_CONFLIT)
    if naissance is not None:
        attest = f"date de naissance ({_date_fr(naissance)})"
        p.poser("annee_naissance", naissance.year, attest)
        p.poser("mois_naissance", naissance.month, attest)

    statut = _statut_canonique(sp)
    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import (
        _liberal_reglemente,
        caisse_de_la_situation,
    )

    if statut == "Travailleur non salarié (TNS)" and _liberal_reglemente(sp, fiche, rang):
        statut = "Profession libérale"
    # Sans relevé, la caisse se lit à la profession, sinon à l'activité de l'entreprise
    # (`caisse_de_la_situation`).
    caisse, origine_caisse = caisse_de_la_situation(fiche, sp, rang) if statut == "Profession libérale" else (None, None)
    if statut in _REGIME_DU_STATUT:
        p.poser("statut", _REGIME_DU_STATUT[statut], _attestation(sp.statut) or statut)
    elif statut == "Chef d'entreprise":
        tranche = _statut_par_la_societe(fiche, sp)
        code = tranche[0] if tranche is not None else None
        if code in ("salarie", "tns"):
            p.poser(
                "statut", "salarie" if code == "salarie" else "independant", tranche[1]
            )
        else:
            p.taire(
                "statut",
                "chef d'entreprise : assimilé salarié ou indépendant selon la forme sociale",
            )
    elif statut == "Profession libérale" and caisse and not (sp.section_liberale or sp.points_cnavpl is not None):
        p.poser("statut", "profession_liberale", f"profession libérale réglementée, {origine_caisse}")
        if caisse in _SECTIONS_DU_DIAGNOSTIC:
            p.poser("section_liberale", caisse, origine_caisse)
    elif statut == "Profession libérale" and (sp.section_liberale or sp.points_cnavpl is not None):
        # Des points à la base des libéraux ou à une section : une profession RÉGLEMENTÉE, lue
        # au relevé.
        p.poser(
            "statut", "profession_liberale",
            "relevé de carrière : points "
            + (sp.section_liberale.upper() if sp.section_liberale else "CNAVPL"),
        )
    elif statut == "Profession libérale":
        p.taire(
            "statut",
            "profession libérale : CNAVPL si elle est réglementée, sinon Sécurité sociale "
            "des indépendants",
        )
    elif statut == "Fonctionnaire":
        # La fonction publique se chiffre sur la carrière déclarée (traitement indiciaire, début
        # de services).
        p.poser("statut", "fonctionnaire", _attestation(sp.statut) or statut)
    elif statut == "Retraité(e)":
        p.taire("statut", "déjà retraité(e) : le diagnostic porte sur une retraite à venir")

    try:
        nombre = _entier(_lire(fiche.situation_familiale.nombre_enfants))
    except _EnConflit:
        nombre = None
    enfants = max(nombre or 0, len(fiche.situation_familiale.enfants or []))
    if enfants:
        p.poser(
            "enfants_eleves", enfants,
            "enfants du foyer à la fiche (à corriger s'ils ne sont pas tous du client)",
        )

    releve = "relevé de carrière"
    if sp.trimestres_acquis is not None:
        p.poser("trimestres_acquis", int(sp.trimestres_acquis), releve)
    fin = _date(sp.date_releve_retraite)
    if fin is not None and sp.trimestres_acquis is not None:
        p.poser(
            "annee_trimestres", fin.year - 1,
            f"relevé du {_date_fr(fin)} : carrière arrêtée à l'année précédente",
        )
    for champ, valeur in (
        ("points_agirc_arrco", sp.points_agirc_arrco),
        ("points_rci", sp.points_rci),
        ("points_cnavpl", sp.points_cnavpl),
        ("points_section", sp.points_section),
        ("points_section_asv", sp.points_section_asv),
        ("pension_estimee_releve", sp.pension_estimee_annuelle),
    ):
        if valeur is not None:
            p.poser(champ, float(valeur), releve)
    if sp.section_liberale:
        p.poser("section_liberale", sp.section_liberale, releve)

    _carriere_declaree(fiche, p, sp, rang)
    _hypotheses_de_liquidation(p, sp)
    if sp.salaire_brut_mensuel is not None and sp.salaire_brut_mensuel > 0:
        p.poser(
            "revenu_brut_annuel", round(float(sp.salaire_brut_mensuel) * 12, 2),
            "salaire brut du bulletin sur douze mois",
        )
    elif sp.dernier_revenu_annuel_reporte is not None:
        p.taire(
            "revenu_brut_annuel",
            f"le relevé porte {_eur(sp.dernier_revenu_annuel_reporte)} au compte, un "
            "revenu plafonné : le brut se lit au bulletin",
        )
    activite = _activite(fiche, rang, benefices_a_l_avis=False)
    if activite.poste is not None and not activite.inconnu and activite.annuel > 0:
        if activite.apres_impot:
            p.taire(
                "revenu_net_annuel",
                f"le bulletin donne {_eur(activite.annuel)} par an après l'impôt prélevé à "
                "la source, sans dire combien : le net avant impôt se saisit",
            )
        else:
            # La source de l'ANNUEL, pas celle du mois.
            p.poser("revenu_net_annuel", round(activite.annuel, 2), activite.source or activite.detail)
    elif activite.motif and statut is not None:
        p.taire("revenu_net_annuel", activite.motif)
    # Le brut ne se déduit pas du net : les cotisations salariales dépendent du statut, du contrat
    # et de la prévoyance.
    if (
        "revenu_brut_annuel" not in p.valeurs and "revenu_brut_annuel" not in p.non_repris
        and "revenu_net_annuel" in p.valeurs
    ):
        p.taire(
            "revenu_brut_annuel",
            "le brut ne se déduit pas du net (cotisations propres au contrat) : il se lit au "
            "bulletin de salaire",
        )

    if rang != 1 and not _imposition_commune(fiche):
        # L'avis est celui de la première personne seule : celui d'un concubin ne fixe pas le taux
        # de CSG de l'autre.
        p.taire("revenu_fiscal_reference", "l'avis du dossier n'est pas celui de cette personne")
        rfr = None
    else:
        try:
            rfr = _nombre(_lire(fiche.revenus.revenu_fiscal_reference))
        except _EnConflit:
            rfr = None
            p.taire("revenu_fiscal_reference", _MOTIF_CONFLIT)
    if rfr is not None and rfr >= 0:
        p.poser(
            "revenu_fiscal_reference", rfr, _attestation(fiche.revenus.revenu_fiscal_reference),
            note=(
                "revenu d'aujourd'hui : à la retraite, il baisse souvent, et le taux de CSG "
                "avec lui"
            ),
        )
    for champ, lu, motif in (
        ("nombre_parts", s.parts if rfr is not None or rang == 1 else None, s.parts_motif),
        ("domicile", s.domicile, s.domicile_motif),
    ):
        if lu is not None:
            p.poser(champ, lu[0], lu[1])
        elif motif:
            p.taire(champ, motif)

    # Le départ envisagé : à la date complète si la fiche la porte, sinon l'âge atteint
    # dans l'année dite ; jamais un départ passé.
    try:
        annee, depart = _retraite_envisagee(fiche, rang)
    except _EnConflit:
        return
    if naissance is None or annee is None:
        return
    if depart is not None and depart >= jour:
        mois = (depart.year - naissance.year) * 12 + depart.month - naissance.month
        if depart.day < naissance.day:
            mois -= 1
        ans, reste = divmod(mois, 12)
        p.poser("age_depart_envisage", ans, f"retraite envisagée ({_date_fr(depart)})")
        if reste:
            p.poser("mois_depart_envisage", reste, f"retraite envisagée ({_date_fr(depart)})")
    elif depart is None and annee > jour.year:
        p.poser(
            "age_depart_envisage", annee - naissance.year,
            f"âge atteint dans l'année de la retraite envisagée ({annee})",
        )


def _hypotheses_de_liquidation(p: Preremplissage, sp) -> None:
    """Incapacité permanente, points C2P, inaptitude reconnue : repris de la fiche ; vides, rien
    n'est supposé.
    """
    source = "saisi sur la fiche"
    taux = _nombre(getattr(sp, "taux_incapacite_permanente_pct", None))
    if taux is not None and 0 < taux <= 100:
        p.poser("taux_incapacite_pct", round(taux, 2), source)
    points = _nombre(getattr(sp, "points_c2p", None))
    if points is not None and points > 0:
        p.poser("points_c2p", int(points), source)
    inapte = getattr(sp, "inaptitude_reconnue", None)
    if inapte is not None:
        p.poser("inaptitude_reconnue", bool(inapte), source)


def _carriere_declaree(fiche: FicheClient, p: Preremplissage, sp, rang: int) -> None:
    """La carrière déclarée, sans relevé : début d'activité, revenus, évolution, traitement
    indiciaire, activité antérieure. Un relevé déposé prime.
    """
    from calculateurs_charlie.boite_a_outils.retraite_au_bilan import (
        _date_ou_none,
        _mere,
        _regime_de_libelle,
        releve_present,
        revenu_brut_d_activite,
    )

    if releve_present(sp):
        return
    source = "carrière déclarée sur la fiche"
    debut = _date_ou_none(sp.date_debut_activite)
    if debut is not None:
        p.poser("annee_debut_activite", debut.year, source)
        p.poser("mois_debut_activite", debut.month, source)
    for champ, valeur in (
        ("revenu_debut_activite", sp.revenu_debut_activite),
        ("evolution_revenu_pct", sp.evolution_revenu_pct),
        ("traitement_indiciaire_annuel", sp.traitement_indiciaire_annuel),
    ):
        if valeur is not None:
            p.poser(champ, float(valeur), source)
    if sp.categorie_fonction_publique:
        active = sp.categorie_fonction_publique.strip().lower().startswith("activ")
        p.poser("categorie_fonction_publique", "active" if active else "sedentaire", source)
    if _mere(fiche, rang):
        p.poser("mere", True, "civilité de la fiche")
    anterieures = [x for x in sp.carriere_anterieure or [] if _regime_de_libelle(x.statut) and _date_ou_none(x.debut)]
    if anterieures:
        # Le formulaire porte une activité antérieure : la plus récente.
        x = max(anterieures, key=lambda y: _date_ou_none(y.debut))
        fin = _date_ou_none(x.fin)
        note = (
            f"{len(anterieures)} activités antérieures sur la fiche : la plus récente est reprise"
            if len(anterieures) > 1 else None
        )
        p.poser("statut_anterieur", _regime_de_libelle(x.statut), source, note=note)
        p.poser("annee_debut_anterieure", _date_ou_none(x.debut).year, source)
        if fin is not None:
            p.poser("annee_fin_anterieure", (fin.year - 1) if (fin.month, fin.day) == (1, 1) else fin.year, source)
        if x.revenu_debut is not None:
            p.poser("revenu_debut_anterieur", float(x.revenu_debut), source)
        if x.revenu_fin is not None:
            p.poser("revenu_fin_anterieur", float(x.revenu_fin), source)
        if x.section:
            p.poser("section_anterieure", x.section.strip().lower(), source)
    # Le revenu brut d'aujourd'hui, quel que soit le statut, quand le bulletin ne le pose pas.
    if not (sp.salaire_brut_mensuel and sp.salaire_brut_mensuel > 0):
        lu = revenu_brut_d_activite(fiche, rang)
        if lu is not None and debut is not None:
            p.poser("revenu_brut_annuel", round(lu[0], 2), lu[1])


def _annuel_au_mois(champ: ChampExtrait | None) -> tuple[float | None, str | None, str | None]:
    """Un montant ANNUEL de la fiche ramené au mois : (valeur, attestation, motif)."""
    lu, motif = _lire_ou_motif(champ)
    if motif:
        return None, None, motif
    n = _nombre(lu)
    if n is None or n < 0:
        return None, None, None
    attest = _attestation(champ)
    detail = "montant annuel divisé par douze" + (f" ({attest})" if attest else "")
    return round(n / 12.0, 2), detail, None


def _loyers_fonciers(fiche: FicheClient, p: Preremplissage) -> None:
    """Les loyers des biens loués nus et des parts de SCPI, sur l'année : le seuil du micro-foncier
    s'apprécie sur tous les revenus fonciers du foyer fiscal.

    Un meublé relève du LMNP ; une résidence secondaire louée n'entre pas. Sans mariage ni PACS,
    un bien n'entre que si la personne 1 en est seule propriétaire.
    """
    biens = _biens_loues(fiche, ("locatif", "scpi"))
    if not biens:
        return
    if fiche.personne_2 is not None and not _imposition_commune(fiche):
        la_premiere = _identites_du_foyer_fiscal(fiche)
        la_seconde = identites_du_foyer(
            SimpleNamespace(personne_1=fiche.personne_2, personne_2=None)
        )
        a_elle, douteux = [], False
        for b in biens:
            sienne = nomme_un_membre_du_foyer(b.proprietaire, la_premiere)
            autre = nomme_un_membre_du_foyer(b.proprietaire, la_seconde)
            if sienne and not autre:
                a_elle.append(b)
            elif not autre or sienne:
                douteux = True
        if douteux:
            p.taire(
                "loyers_annuels",
                "sans mariage ni Pacs, chacun déclare ses loyers : la fiche ne dit pas à "
                "qui est chaque bien loué",
            )
            return
        biens = a_elle
        if not biens:
            return
    p.poser(
        "loyers_annuels",
        # À la part du foyer : le seuil du micro-foncier s'apprécie sur les loyers que le foyer
        # encaisse (CGI art. 32).
        round(sum(montant_retenu_du_bien(fiche, b, b.revenus_locatifs_annuels) for b in biens), 2),
        f"loyers de {len(biens)} bien(s) loué(s) ou SCPI du dossier "
        "(un meublé relève du LMNP)",
    )
    # Les charges au réel des biens loués en direct, à la part du foyer (CGI art. 31). Une SCPI
    # distribue des revenus déjà nets de ses charges. Ni la taxe foncière ni les intérêts
    # d'emprunt ne s'ajoutent : le montant est une borne basse.
    from calculateurs_charlie.schemas.fiche_client import charges_du_bien

    charges = [
        montant_retenu_du_bien(fiche, b, charges_du_bien(b))
        for b in biens if b.nature == "locatif" and charges_du_bien(b)
    ]
    if charges:
        p.poser(
            "charges_reelles", round(sum(float(c or 0.0) for c in charges), 2),
            f"charges saisies sur {len(charges)} bien(s) loué(s) du dossier",
            note="hors taxe foncière et intérêts d'emprunt, à ajouter s'il y a lieu",
        )


_SAS = frozenset({"sas", "sasu", "selas", "selasu"})


_SARL = frozenset({"sarl", "eurl", "selarl", "selurl"})


_PAR_ACTIONS = _SAS | {"sa", "sca", "selafa", "selca"}


_A_PARTS = _SARL | {"snc", "scs", "scp", "scm", "sc", "earl", "gaec", "scea"}


_D_EXERCICE_LIBERAL = frozenset({"sel", "selarl", "selurl", "selas", "selasu", "selafa", "selca"})


def _forme_de(societe: Societe | None, situation=None) -> tuple[set[str], str | None]:
    """Les mots de la forme sociale, et la forme telle qu'elle s'écrit : celle du Kbis ou de la
    liasse, sinon le sigle de la dénomination (« SCI du Lac »).
    """
    forme = (getattr(situation, "forme_entreprise", None) or "").strip() or (
        (societe.forme or "").strip() if societe is not None else ""
    )
    if forme:
        return set(mots_du_libelle(forme)), libelle_forme_juridique(forme)
    nom = (societe.denomination if societe is not None else None) or getattr(
        situation, "denomination_entreprise", None
    )
    mots = set(mots_du_libelle(nom))
    sigles = mots & (_PAR_ACTIONS | _A_PARTS | {"sci"})
    if {"civile", "immobiliere"} <= mots:
        sigles.add("sci")
    return sigles, None


def _est_sas(mots: set[str]) -> bool:
    return bool(mots & _SAS) or {"actions", "simplifiee"} <= mots


def _est_sarl(mots: set[str]) -> bool:
    return bool(mots & _SARL) or {"responsabilite", "limitee"} <= mots


def _pourcent(x: float) -> str:
    return f"{round(x, 2):g}".replace(".", ",")


def _statut_dirigeant(
    mots: set[str], qualite: str | None, statut_situation: str | None, quote_part: float | None
) -> tuple[str | None, str | None, str | None]:
    """(statut du calculateur, détail, motif de silence)."""
    q = sans_diacritiques(qualite or "").lower()
    if _est_sas(mots):
        if "president" in q or "directeur general" in q:
            return (
                "president_sas", f"{qualite} d'une société par actions simplifiée (Kbis)", None
            )
        if statut_situation == "Chef d'entreprise":
            return (
                "president_sas",
                "dirigeant d'une société par actions simplifiée (situation professionnelle)",
                None,
            )
        return None, None, None
    if _est_sarl(mots) and "gerant" in q:
        if not quote_part_exploitable(quote_part):
            return None, None, (
                "les statuts ne sont pas au dossier : la part du foyer décide si le gérant "
                "est majoritaire"
            )
        if quote_part > 50:
            return (
                "gerant_majoritaire",
                f"gérant, le foyer détient {_pourcent(quote_part)} % des parts (statuts)",
                None,
            )
        return None, None, (
            "gérant minoritaire ou égalitaire : il relève du régime des assimilés salariés"
        )
    return None, None, None


def _base_dividendes(
    societe: Societe | None, quote_part: float | None, situation
) -> tuple[float, str] | None:
    """La part du capital social que détient le foyer, et son compte courant quand il détient tout.
    Les primes d'émission restent à saisir.
    """
    if societe is None or societe.capital_social is None or societe.capital_social <= 0:
        return None
    if not quote_part_exploitable(quote_part):
        return None
    base = float(societe.capital_social) * quote_part / 100.0
    detail = (
        f"capital social de {euro(societe.capital_social)} détenu à "
        f"{_pourcent(quote_part)} % par le foyer (statuts)"
    )
    compte = getattr(situation, "compte_courant_associe", None)
    if compte is not None and compte > 0:
        if quote_part >= 100:
            base += float(compte)
            detail += ", et compte courant d'associé du bilan"
        else:
            detail += ", hors comptes courants (leur répartition entre associés n'est pas connue)"
    return round(base, 2), detail


_RANG_CIVIL = {1: "première", 2: "deuxième", 3: "troisième"}


def _anciennete_activite(societe: Societe | None) -> tuple[str, str] | None:
    """L'ancienneté qui fixe l'exonération d'outre-mer du gérant majoritaire (CSS, art. L756-4 et
    D756-4 : 75 % la troisième année civile d'activité, 50 % ensuite), comptée depuis la création
    de la société, année de création comprise.
    """
    brut = (societe.date_creation or societe.date_immatriculation) if societe is not None else None
    trouve = re.match(r"\s*(\d{4})", brut or "")
    if trouve is None:
        return None
    from calculateurs_charlie.boite_a_outils.dirigeant import millesimes_dirigeant

    annees = millesimes_dirigeant()
    if not annees:
        return None
    creation, annee = int(trouve.group(1)), max(annees)
    rang = annee - creation + 1
    if rang <= 0:
        return None
    if rang >= 4:
        code, texte = "quatrieme_annee_et_plus", "quatrième année civile d'activité ou suivante"
    elif rang == 3:
        code, texte = "troisieme_annee", "troisième année civile d'activité"
    else:
        code, texte = "deux_premieres_annees", f"{_RANG_CIVIL[rang]} année civile d'activité"
    return code, f"société créée en {creation} : {texte} en {annee}"


def _objet_dirigeant(
    societe: Societe | None, situation, identites: list[str]
) -> ObjetCalcul | None:
    """Ce qu'une société pose dans le calcul du dirigeant : son statut, la base de ses dividendes,
    son activité. None hors SAS et SARL à l'impôt sur les sociétés.
    """
    mots, forme = _forme_de(societe, situation)
    if not (_est_sas(mots) or _est_sarl(mots)):
        return None
    regime = sans_diacritiques(
        (societe.regime_fiscal if societe is not None else None)
        or getattr(situation, "regime_fiscal", None)
        or ""
    ).lower().strip()
    if regime in ("ir", "bic", "bnc", "ba"):
        return None
    qualite = None
    if societe is not None:
        for d in societe.dirigeants:
            if nomme_un_membre_du_foyer(d.nom, identites):
                qualite = (d.qualite or "").strip() or None
                break
    if qualite is None and situation is None:
        # Une société dont aucun membre du foyer n'est dirigeant ne se propose pas.
        return None
    quote_part = quote_part_du_foyer(societe, identites)
    code, detail, motif = _statut_dirigeant(mots, qualite, _statut_canonique(situation), quote_part)
    o = Preremplissage()
    if code is not None:
        o.poser("statut", code, detail)
    elif motif:
        o.taire("statut", motif)
    if code == "gerant_majoritaire":
        base = _base_dividendes(societe, quote_part, situation)
        if base is not None:
            o.poser("base_dividendes", *base)
        else:
            o.taire(
                "base_dividendes",
                "le capital social n'est pas au dossier : la base des dividendes ne se "
                "calcule pas",
            )
        anciennete = _anciennete_activite(societe)
        if anciennete is not None:
            o.poser("anciennete_activite", *anciennete)
    if _est_sarl(mots) and (mots & _D_EXERCICE_LIBERAL or {"exercice", "liberal"} <= mots):
        o.poser("activite", "liberale", f"société d'exercice libéral ({forme or 'SEL'})")
    if not o.valeurs and not o.non_repris:
        return None
    nom = (societe.denomination if societe is not None else None) or getattr(
        situation, "denomination_entreprise", None
    )
    morceaux = [_court(nom) if nom else "Société"] + ([_court(forme, 40)] if forme else [])
    return ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)


def _statut_par_la_societe(
    fiche: FicheClient, sp
) -> tuple[str | None, str | None, str | None] | None:
    """Le statut du PER que l'entreprise d'une personne lui donne : (code, détail, motif de silence),
    ou None quand sa forme ne tranche pas.

    Les dirigeants et salariés d'une SAS sont assimilés salariés. Dans une SAS d'exercice libéral,
    les associés sans mandat sont non salariés. Le gérant d'une SARL est non salarié s'il est
    majoritaire.
    """
    societe = societe_de_la_situation(fiche, sp)
    mots, forme = _forme_de(societe, sp)
    liberale = bool(mots & _D_EXERCICE_LIBERAL) or {"exercice", "liberal"} <= mots
    if not (_est_sas(mots) or _est_sarl(mots)):
        return None
    o = _objet_dirigeant(societe, sp, _identites_du_foyer_fiscal(fiche))
    if o is not None and "statut" in o.valeurs:
        if o.valeurs["statut"].valeur == "president_sas":
            return "salarie", "dirigeant de SAS : assimilé salarié", None
        return "tns", "gérant majoritaire de SARL : non salarié", None
    if _est_sas(mots) and not liberale:
        lue = f" ({forme})" if forme else ""
        return (
            "salarie",
            f"société par actions simplifiée{lue} : ses dirigeants et salariés sont "
            "assimilés salariés",
            None,
        )
    motif = o.non_repris.get("statut") if o is not None else None
    return None, None, motif


def _de_l_avis(champ: ChampExtrait | None) -> bool:
    """La valeur sort-elle d'un avis d'imposition (sa source, ou la preuve qui la dit) ?"""
    if champ is None:
        return False
    if champ.source is not None and est_un_avis(champ.source.type_piece):
        return True
    origine = getattr(getattr(champ, "preuve", None), "origine", None) or ""
    return "avis" in sans_diacritiques(origine).lower().lower()


def _fonciers_du_diagnostic(fiche: FicheClient, p: Preremplissage) -> None:
    """Les revenus fonciers du diagnostic : le net s'il est lu sur l'avis ; sinon les loyers bruts,
    au micro-foncier jusqu'à 15 000 EUR de recettes (art. 32 du CGI). Au-delà, le net réel se
    saisit.
    """
    rev = fiche.revenus
    fonciers, motif = _lire_ou_motif(rev.revenus_fonciers)
    n = None if motif else _nombre(fonciers)
    if n is not None and n < 0:
        if "deficit_foncier" not in p.valeurs:
            p.poser("deficit_foncier", -n, _attestation(rev.revenus_fonciers),
                    note="revenu foncier négatif de l'avis : déficit imputable à vérifier")
        return
    if n is not None and n > 0 and _de_l_avis(rev.revenus_fonciers):
        p.poser("revenus_fonciers", n, _attestation(rev.revenus_fonciers))
        return
    loyers = Preremplissage()
    _loyers_fonciers(fiche, loyers)
    lus = loyers.valeurs.get("loyers_annuels")
    if lus is not None and lus.valeur <= PLAFOND_MICRO_FONCIER:
        p.poser("loyers_micro_foncier", lus.valeur, lus.detail)
    elif lus is not None:
        p.taire(
            "revenus_fonciers",
            f"{_eur(lus.valeur)} de loyers bruts au dossier, au-delà du micro-foncier : le "
            "revenu net du régime réel se saisit",
        )
    elif "loyers_annuels" in loyers.non_repris:
        p.taire("loyers_micro_foncier", loyers.non_repris["loyers_annuels"])
    elif motif:
        p.taire("revenus_fonciers", motif)
    elif n is not None and n > 0:
        p.taire(
            "revenus_fonciers",
            f"le dossier dit {_eur(n)} de revenus fonciers hors de l'avis, sans dire s'ils "
            "sont nets de charges",
        )


# Le diagnostic de l'impôt sur le revenu : les revenus de l'avis, ligne par ligne.
def _pensions_de_chacun(rev, total, s: _Situation, p: Preremplissage) -> bool:
    """Les pensions de chaque déclarant, posées quand leur somme fait le total de l'avis à l'euro
    près. Rend True si posé.
    """
    p1, m1 = _lire_ou_motif(rev.pensions_personne_1)
    p2, m2 = _lire_ou_motif(rev.pensions_personne_2)
    n1, n2 = _nombre(p1), _nombre(p2)
    if m1 or m2 or not ((n1 or 0) > 0 or (n2 or 0) > 0):
        return False
    if (n1 or 0) < 0 or (n2 or 0) < 0:
        return False
    couple = s.situation is not None and s.situation[0] == "couple"
    if (n2 or 0) > 0 and not couple:
        return False
    somme = (n1 or 0) + (n2 or 0)
    if _nombre(total) is not None and abs(somme - _nombre(total)) > 1:
        return False
    if (n1 or 0) > 0:
        p.poser("pensions_1", n1, _attestation(rev.pensions_personne_1))
    if (n2 or 0) > 0:
        p.poser("pensions_2", n2, _attestation(rev.pensions_personne_2))
    return True


def _pensions_versees_declarees(fiche: FicheClient, p: Preremplissage) -> None:
    """Les pensions versées déclarées au budget, en charges déductibles, au montant de l'année des
    revenus (`flux_budget`). L'avis fait foi.
    """
    from calculateurs_charlie.flux_budget import montant_de_l_annee
    from calculateurs_charlie.texte.natures_charges import DEDUCTION_IR, cle_de_charge

    if "autres_pensions_alimentaires" in p.valeurs or "autres_pensions_alimentaires" in p.non_repris:
        return
    annee = getattr(p.valeurs.get("annee_revenus"), "valeur", None)
    if not isinstance(annee, int):
        return
    sommes: dict[str, float] = {}
    for f in fiche.flux_recurrents:
        case = DEDUCTION_IR.get(cle_de_charge(f.nature) or "")
        montant = montant_de_l_annee(f, annee) if case else None
        if case and montant and montant > 0:
            sommes[case] = sommes.get(case, 0.0) + float(montant)
    for case, total in sommes.items():
        p.poser(case, round(total, 2), f"pensions versées déclarées au budget, {annee}")


def _diagnostic_ir(fiche: FicheClient, p: Preremplissage, s: _Situation) -> None:
    _foyer(p, s, avec_revenu=False, avec_annee=True)
    p.valeurs.pop("nombre_parts", None)
    p.non_repris.pop("nombre_parts", None)
    # Le veuvage se dit ici : le moteur du diagnostic connaît le veuf (quotient d'un
    # couple avec un enfant à charge, réduction complémentaire de l'art. 197, I, 2).
    if s.situation is None and s.situation_motif and s.situation_motif.startswith("veuvage"):
        lu, _ = _lire_ou_motif(fiche.situation_familiale.situation_matrimoniale)
        p.poser("situation", "veuf", f"{lu} ({_attestation(fiche.situation_familiale.situation_matrimoniale) or 'fiche'})")
        p.non_repris.pop("situation", None)
    rev = fiche.revenus
    for champ, source, libelle in (
        ("salaires_1", rev.salaires_personne_1, None),
        ("salaires_2", rev.salaires_personne_2, None),
        ("benefices", rev.bic_bnc_ba, None),
        ("autres_pensions_alimentaires", rev.pensions_alimentaires_versees, None),
        ("deficit_foncier", rev.deficit_foncier, None),
        ("revenu_fiscal_reference", rev.revenu_fiscal_reference, None),
    ):
        valeur, motif = _lire_ou_motif(source)
        if motif:
            p.taire(champ, motif)
        elif _nombre(valeur) is not None:
            p.poser(champ, abs(_nombre(valeur)) if champ == "deficit_foncier" else _nombre(valeur),
                    _attestation(source))
    _fonciers_du_diagnostic(fiche, p)
    _pensions_versees_declarees(fiche, p)
    pensions, motif = _lire_ou_motif(rev.pensions_retraites)
    if motif:
        p.taire("pensions_1", motif)
    elif _pensions_de_chacun(rev, pensions, s, p):
        pass
    elif _nombre(pensions) is not None and _nombre(pensions) > 0:
        p.poser("pensions_1", _nombre(pensions), _attestation(rev.pensions_retraites),
                note="total des pensions du foyer : à répartir entre les déclarants s'il y en a deux")
    rcm, motif = _lire_ou_motif(rev.revenus_capitaux_mobiliers)
    if motif:
        p.taire("autres_revenus_mobiliers", motif)
    elif _nombre(rcm) is not None and _nombre(rcm) > 0:
        p.poser("autres_revenus_mobiliers", _nombre(rcm), _attestation(rev.revenus_capitaux_mobiliers),
                note="revenus de capitaux mobiliers de l'avis : des dividendes au barème se reportent sur leur ligne")
    verses = []
    for source in (rev.versements_per_personne_1, rev.versements_per_personne_2):
        valeur, _ = _lire_ou_motif(source)
        if _nombre(valeur) is not None and _nombre(valeur) > 0:
            verses.append((_nombre(valeur), _attestation(source)))
    if verses:
        p.poser("versements_per", sum(v for v, _ in verses), verses[0][1],
                note="versements des deux déclarants additionnés" if len(verses) == 2 else None)
    plafonds = []
    for source in (rev.plafond_epargne_retraite, rev.plafond_epargne_retraite_personne_2):
        valeur, _ = _lire_ou_motif(source)
        if _nombre(valeur) is not None and _nombre(valeur) >= 0:
            plafonds.append((_nombre(valeur), _attestation(source)))
    if plafonds and verses:
        # Le plafond de l'avis vaut pour les versements à venir : le moteur lit un plafond de
        # l'année qui couvre aussi ceux déjà déduits.
        deja = sum(v for v, _ in verses)
        p.poser("plafond_per", sum(v for v, _ in plafonds) + deja, plafonds[0][1],
                note=f"plafond de l'avis pour les versements à venir, plus les {_eur(deja)} "
                "déjà versés et déduits de l'année")
    elif plafonds:
        p.poser("plafond_per", sum(v for v, _ in plafonds), plafonds[0][1],
                note="plafonds des deux déclarants additionnés" if len(plafonds) == 2 else None)
    reductions, _ = _lire_ou_motif(rev.reductions_credits_impot)
    if _nombre(reductions) is not None and _nombre(reductions) > 0:
        p.taire(
            "autres_reductions_plafonnees",
            f"l'avis porte {_eur(_nombre(reductions))} de réductions et crédits : à ventiler "
            "par dispositif, chacun a son taux et son plafond",
        )
    # Les années de naissance : l'abattement des plus de 65 ans et l'emploi à domicile.
    for champ, personne in (("naissance_1", fiche.personne_1), ("naissance_2", fiche.personne_2)):
        if personne is None:
            continue
        lu, motif = _lire_ou_motif(personne.date_naissance)
        if motif:
            p.taire(champ, motif)
        elif _annee(lu) is not None:
            p.poser(champ, _annee(lu), _attestation(personne.date_naissance))
    # Des parts que la composition n'explique pas : une case de l'avis (parent isolé, invalidité,
    # personne seule ayant élevé un enfant) que la fiche ne dit pas.
    if s.parts is not None and s.situation is not None:
        from calculateurs_charlie.fiscalite.impot_revenu import nombre_de_parts

        attendues = nombre_de_parts(
            situation=s.situation[0], enfants=s.enfants[0] if s.enfants else 0
        )
        if attendues is not None and s.parts[0] > attendues:
            p.taire(
                "invalide_1" if s.situation[0] == "couple" else "parent_isole",
                f"l'avis porte {str(s.parts[0]).replace('.', ',').removesuffix(',0')} parts, "
                f"la situation et les enfants en donnent {str(attendues).replace('.', ',').removesuffix(',0')} : "
                "une case (invalidité, ancien combattant, parent isolé, case L) est sans "
                "doute à cocher",
            )

    _versements_per_du_contrat(fiche, p)


def _versements_per_du_contrat(fiche: FicheClient, p: Preremplissage) -> None:
    """L'écart entre le revenu net imposable des lignes posées et celui de l'avis. S'il égale à
    l'euro le versement annuel du PER, ce versement se pose ; sinon l'écart se dit.
    """
    avis = _nombre(_lire_ou_motif(fiche.revenus.revenu_imposable)[0])
    if avis is None or avis <= 0 or "annee_revenus" not in p.valeurs:
        return
    if fiche.revenus.annee_reference.valeur != p.valeurs["annee_revenus"].valeur:
        return
    from calculateurs_charlie.boite_a_outils.diagnostic_ir import lire_parametres
    from calculateurs_charlie.fiscalite.diagnostic_ir import calculer_diagnostic

    try:
        lu = lire_parametres({cle: v.valeur for cle, v in p.valeurs.items()})
        r = calculer_diagnostic(lu.declaration) if lu.declaration is not None else None
    except Exception:  # noqa: BLE001- une saisie que le moteur ne lit pas ne pose rien
        return
    if r is None:
        return
    ecart = r.revenu_net_imposable - avis
    if abs(ecart) < 1.0:
        return
    annuel = sum(
        float(a.versement_annuel)
        for a in fiche.patrimoine_financier
        if a.type == "per" and a.statut != "a_confirmer" and a.versement_annuel and a.versement_annuel > 0
        and a.titulaire in ("personne_1", "personne_2")
    )
    if "versements_per" not in p.valeurs and annuel > 0 and abs(ecart - annuel) < 1.0:
        p.poser("versements_per", round(annuel, 2),
                "versement annuel du PER du dossier, que le revenu net imposable de l'avis retrouve")
        if "plafond_per" in p.valeurs:
            # Même règle que les versements lus à l'avis.
            plafond = p.valeurs["plafond_per"]
            p.poser("plafond_per", plafond.valeur + annuel, plafond.detail,
                    note=f"plafond de l'avis pour les versements à venir, plus les {_eur(annuel)} "
                    "déjà versés et déduits de l'année")
        return
    sens = "au-dessus de" if ecart > 0 else "en dessous de"
    motif = (
        f"les revenus de la fiche donnent {_eur(r.revenu_net_imposable)} de revenu net imposable, "
        f"{_eur(abs(ecart))} {sens} l'avis ({_eur(avis)}) : une charge déductible ou un revenu "
        "de l'avis n'est pas repris"
    )
    if "versements_per" in p.valeurs:
        v = p.valeurs["versements_per"]
        p.poser("versements_per", v.valeur, v.detail, note=motif)
    else:
        p.taire("versements_per", motif)
