"""Des paramètres du formulaire au résultat présenté : les calculateurs d'épargne.

Un champ vide qui a un choix logique le prend, et l'avertissement le dit (primes supposées
postérieures au 27/09/2017, année de législation la plus récente chargée). Le calcul n'est refusé
que si une donnée indispensable manque ; le motif la nomme.
"""

from __future__ import annotations

import math
from dataclasses import replace
from datetime import date

from calculateurs_charlie.boite_a_outils.assurance_vie import projeter_assurance_vie
from calculateurs_charlie.boite_a_outils.enveloppes import comparer_enveloppes
from calculateurs_charlie.boite_a_outils.epargne import (
    CAPITAL_FINAL,
    CAPITAL_INITIAL,
    DUREE,
    DUREE_MAX_MOIS,
    INCONNUES,
    TAUX,
    TAUX_MAX_PCT,
    TAUX_MIN_PCT,
    VERSEMENT,
    duree_pour_objectif,
    projeter_epargne,
)
from calculateurs_charlie.boite_a_outils.montants import pct_fr
from calculateurs_charlie.boite_a_outils.presentation import (
    Presentation,
    avec_notes_internes,
    presenter_epargne,
)
from calculateurs_charlie.boite_a_outils.presentation_epargne import (
    presenter_assurance_vie,
    presenter_enveloppes,
    presenter_per_sortie,
    presenter_rachat_complet,
)
from calculateurs_charlie.fiscalite.assurance_vie_rachat import (
    ABATTEMENT_COUPLE,
    ABATTEMENT_SEUL,
    DUREES,
    imposer_rachat_av,
    rachat_sous_abattement,
)
from calculateurs_charlie.fiscalite.impot_revenu import millesimes_impot, nombre_de_parts
from calculateurs_charlie.fiscalite.per_sortie import projeter_per, simuler_sortie_per
from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements


class RefusCalcul(Exception):
    """Un calcul impossible : le motif, en français, affichable tel quel."""

    def __init__(self, motif: str) -> None:
        super().__init__(motif)
        self.motif = motif


# La date des primes non précisée, dite dans le résultat.
HYPOTHESE_PRIMES_RECENTES = "Primes versées depuis le 27/09/2017."


def _nombre(p: dict, cle: str) -> float | None:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


def _entier(p: dict, cle: str) -> int | None:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v


def _booleen(p: dict, cle: str) -> bool | None:
    v = p.get(cle)
    return v if isinstance(v, bool) else None


def _texte(p: dict, cle: str) -> str | None:
    v = p.get(cle)
    return v if isinstance(v, str) and v else None


def _manque(manquants: list[str]) -> RefusCalcul:
    if len(manquants) == 1:
        return RefusCalcul(f"Il manque {manquants[0]}.")
    return RefusCalcul(f"Il manque {', '.join(manquants[:-1])} et {manquants[-1]}.")


def _parts(p: dict) -> tuple[float | None, str | None]:
    situation = _texte(p, "situation")
    parts = _nombre(p, "nombre_parts")
    if parts is None:
        parts = nombre_de_parts(situation=situation, enfants=_entier(p, "enfants"))
    return parts, situation


def _annee(p: dict, cle: str, connus: tuple[int, ...], annee_du_jour: int, libelle: str) -> tuple[int, str | None]:
    """L'année saisie si elle est chargée ; vide, la plus récente chargée qui ne dépasse
    pas l'année du jour, et l'avertissement qui le dit. Une année saisie non chargée se
    refuse : elle ne s'extrapole pas."""
    annee = _entier(p, cle)
    if annee is not None:
        if annee not in connus:
            raise RefusCalcul(
                f"{libelle} {annee} : barèmes non chargés, un millésime ne s'extrapole pas "
                f"({connus[0]} à {connus[-1]})."
            )
        return annee, None
    avant = [a for a in connus if a <= annee_du_jour]
    choisie = max(avant) if avant else max(connus)
    return choisie, f"{libelle} non saisie : la législation de {choisie} est retenue."


def _foyer(p: dict, notes: list[str] | None = None) -> dict | None:
    """Le foyer qui ouvre le barème (revenu, parts, situation, année), ou None s'il n'est
    pas déclaré : le calcul reste alors en voie forfaitaire, et le dit.

    L'ANNÉE EN COURS : un rachat de l'année se déclare avec les revenus de l'année, dont le
    barème n'est publié qu'à la loi de finances suivante. Une année postérieure au dernier
    barème chargé ne refuse plus tout le calcul : le dernier barème est retenu (législation
    constante, comme une saisie vide) et `notes` le dit. Une année antérieure au premier barème
    refuse toujours."""
    revenu = _nombre(p, "revenu_imposable")
    parts, situation = _parts(p)
    if revenu is None or situation is None or parts is None:
        return None
    annee = _entier(p, "annee_revenus")
    connus = millesimes_impot()
    if annee is None:
        annee = connus[-1]
    elif annee > connus[-1] and notes is not None:
        notes.append(
            f"Barème des revenus {connus[-1]} appliqué, celui des revenus {annee} "
            "n'est pas encore publié."
        )
        annee = connus[-1]
    elif annee not in connus:
        raise RefusCalcul(
            f"Barème des revenus {annee} non chargé, un millésime ne s'extrapole pas "
            f"({connus[0]} à {connus[-1]})."
        )
    return dict(
        revenu_imposable=revenu, nombre_parts=parts, situation=situation,
        domicile=_texte(p, "domicile"), annee_revenus=annee,
    )


# --- Épargne ---------------------------------------------------------------------


# Ce que chaque inconnue exige, et comment le dire quand il manque.
_ENTREES_EPARGNE = {
    "objectif_capital": "le capital à atteindre au terme",
    "taux_annuel_pct": "le taux annuel d'hypothèse",
    "duree_ans": "la durée",
}
_EXIGE = {
    CAPITAL_FINAL: ("taux_annuel_pct", "duree_ans"),
    VERSEMENT: ("objectif_capital", "taux_annuel_pct", "duree_ans"),
    CAPITAL_INITIAL: ("objectif_capital", "taux_annuel_pct", "duree_ans"),
    TAUX: ("objectif_capital", "duree_ans"),
    DUREE: ("objectif_capital", "taux_annuel_pct"),
}


def _sans_solution(inconnue: str, objectif: float, capital: float, versement: float, p: dict) -> str:
    """Pourquoi l'inconnue ne se résout pas."""
    fe, fg = _nombre(p, "frais_entree_pct") or 0.0, _nombre(p, "frais_gestion_pct") or 0.0
    if not (0.0 <= fe < 100.0) or not (0.0 <= fg < 100.0):
        return "Les frais vont de 0 à moins de 100 %."
    if inconnue == DUREE:
        if duree_pour_objectif(
            objectif_capital=objectif, capital_initial=capital, versement_mensuel=versement,
            taux_annuel_pct=_nombre(p, "taux_annuel_pct"), frais_entree_pct=fe, frais_gestion_pct=fg,
        ) == 0:
            return "Le capital de départ atteint déjà l'objectif : aucune durée à calculer."
        return (
            f"L'objectif n'est pas atteint en {DUREE_MAX_MOIS // 12} ans avec ce capital, ces "
            "versements et ce taux."
        )
    if inconnue == TAUX:
        if capital <= 0 and versement <= 0:
            return "Il manque un capital de départ ou un versement mensuel."
        return (
            f"Le rendement nécessaire sortirait de l'intervalle de {pct_fr(TAUX_MIN_PCT)} à "
            f"{pct_fr(TAUX_MAX_PCT)} par an : l'objectif ne se lit pas comme un placement."
        )
    return "Une valeur est hors de ses bornes : durée positive, frais de 0 à moins de 100 %."


def calcul_epargne(p: dict) -> Presentation:
    inconnue = _texte(p, "inconnue") or CAPITAL_FINAL
    if inconnue not in INCONNUES:
        raise RefusCalcul(
            "Le calcul cherche le capital au terme, le versement, le capital de départ, le "
            "rendement ou la durée."
        )
    objectif = _nombre(p, "objectif_capital")
    versement = _nombre(p, "versement_mensuel")
    lus = {"objectif_capital": objectif, "taux_annuel_pct": _nombre(p, "taux_annuel_pct"),
           "duree_ans": _entier(p, "duree_ans")}
    manquants = [_ENTREES_EPARGNE[c] for c in _EXIGE[inconnue] if lus[c] is None]
    if manquants:
        raise _manque(manquants)
    if inconnue != CAPITAL_FINAL:
        capital = _nombre(p, "capital_initial") or 0.0
        v = versement or 0.0
        r = projeter_epargne(
            capital_initial=None if inconnue == CAPITAL_INITIAL else capital,
            versement_mensuel=None if inconnue == VERSEMENT else v,
            taux_annuel_pct=None if inconnue == TAUX else lus["taux_annuel_pct"],
            duree_ans=None if inconnue == DUREE else lus["duree_ans"],
            frais_entree_pct=_nombre(p, "frais_entree_pct"),
            frais_gestion_pct=_nombre(p, "frais_gestion_pct"),
            inflation_pct=_nombre(p, "inflation_pct"),
            objectif_capital=objectif,
            inconnue=inconnue,
        )
        if r is None:
            raise RefusCalcul(_sans_solution(inconnue, objectif, capital, v, p))
        return presenter_epargne(r)
    r = projeter_epargne(
        capital_initial=_nombre(p, "capital_initial") or 0.0,
        # Sans objectif, un versement vide vaut zéro (« 50 000 placés à 4 % ») ; avec un
        # objectif, il se calcule.
        versement_mensuel=versement if versement is not None else (None if objectif is not None else 0.0),
        taux_annuel_pct=_nombre(p, "taux_annuel_pct"),
        duree_ans=_entier(p, "duree_ans"),
        frais_entree_pct=_nombre(p, "frais_entree_pct"),
        frais_gestion_pct=_nombre(p, "frais_gestion_pct"),
        inflation_pct=_nombre(p, "inflation_pct"),
        objectif_capital=objectif,
    )
    if r is None:
        raise RefusCalcul(
            "Il manque un capital ou un versement (ou un objectif), ou une valeur est hors "
            "de ses bornes : durée positive, frais de 0 à moins de 100 %."
        )
    return presenter_epargne(r)


# --- Rachat d'assurance-vie ------------------------------------------------------------


def calcul_rachat_av(p: dict, *, annee_du_jour: int) -> Presentation:
    avertissements: list[str] = []
    annee, note = _annee(p, "annee_rachat", millesimes_prelevements(), annee_du_jour, "Année du rachat")
    if note:
        avertissements.append(note)
    valeur = _nombre(p, "valeur_contrat")
    primes = _nombre(p, "primes_versees")
    duree = _texte(p, "duree_contrat")
    mode = _texte(p, "mode") or "montant"
    manquants = []
    if valeur is None:
        manquants.append("la valeur de rachat du contrat")
    if primes is None:
        manquants.append("le total des primes versées")
    if duree not in DUREES:
        manquants.append("l'ancienneté du contrat")
    if mode == "montant" and _nombre(p, "montant_rachat") is None:
        manquants.append("le montant du rachat")
    if manquants:
        raise _manque(manquants)
    if mode not in ("montant", "total", "optimise_abattement"):
        raise RefusCalcul("Le rachat se choisit : un montant, le rachat total, ou sous l'abattement.")

    # Les primes d'avant le 27/09/2017 : le montant saisi l'emporte ; sinon la case
    # « primes versées après le 27/09/2017 » ; sinon le cas courant (contrat récent), dit.
    avant = _nombre(p, "primes_avant_2017")
    primes_supposees_recentes = False
    if avant is None:
        apres = _booleen(p, "primes_apres_septembre_2017")
        if apres is None:
            # Le formulaire répond « oui », « non », ou rien.
            apres = {"oui": True, "non": False}.get(_texte(p, "primes_apres_septembre_2017") or "")
        if apres is None:
            avant = 0.0
            primes_supposees_recentes = True
            avertissements.append(
                "Date des primes non précisée : elles sont supposées versées depuis le "
                "27/09/2017 (prélèvement forfaitaire de 12,8 % ou 7,5 %)."
            )
        else:
            avant = 0.0 if apres else primes
    # Imposition commune : la case, ou le foyer déclaré « couple » ; le rachat sous l'abattement
    # se calcule alors sur 9 200 EUR.
    couple = _booleen(p, "couple") is True or _texte(p, "situation") == "couple"
    deja = _nombre(p, "abattement_deja_utilise") or 0.0
    if mode == "total":
        montant = valeur
    elif mode == "optimise_abattement":
        if duree != "plus_de_8_ans":
            raise RefusCalcul(
                "Le rachat sous l'abattement suppose un contrat de plus de huit ans : avant, "
                "aucun abattement ne s'applique."
            )
        reste = max(0.0, (ABATTEMENT_COUPLE if couple else ABATTEMENT_SEUL) - deja)
        montant = rachat_sous_abattement(valeur, primes, reste)
        if not montant:
            raise RefusCalcul("L'abattement de l'année est déjà entièrement utilisé.")
    else:
        montant = _nombre(p, "montant_rachat")
    foyer = _foyer(p, avertissements)
    f = imposer_rachat_av(
        valeur_contrat=valeur,
        primes_versees=primes,
        montant_rachat=montant,
        annee_rachat=annee,
        duree_contrat=duree,
        couple=couple,
        primes_avant_2017=avant,
        produits_avant_2017_contrat=_nombre(p, "produits_avant_2017_contrat"),
        primes_tous_contrats=_nombre(p, "primes_tous_contrats"),
        primes_avant_2017_tous_contrats=_nombre(p, "primes_avant_2017_tous_contrats"),
        produits_deja_soumis_ps=_nombre(p, "produits_deja_soumis_ps"),
        abattement_deja_utilise=deja,
        **(foyer or {}),
    )
    if f is None:
        raise RefusCalcul(
            "Les montants se contredisent : le rachat dépasse la valeur du contrat, les "
            "primes d'avant 2017 dépassent les primes, ou les primes de tous les contrats "
            "sont inférieures à celles de ce contrat."
        )
    if foyer is None:
        avertissements.append(
            "Sans le revenu et la situation du foyer, seule la voie forfaitaire est chiffrée."
        )
    # Les notes de saisie sont des avertissements ; la date supposée des primes est une hypothèse.
    pres = presenter_rachat_complet(f, mode=mode)
    if primes_supposees_recentes:
        pres = replace(pres, hypotheses=pres.hypotheses + (HYPOTHESE_PRIMES_RECENTES,))
    return avec_notes_internes(pres, avertissements)


# --- Assurance-vie projetée --------------------------------------------------------------


def calcul_assurance_vie(p: dict, *, annee_du_jour: int) -> Presentation:
    avertissements: list[str] = []
    annee, note = _annee(p, "annee_depart", millesimes_prelevements(), annee_du_jour, "Année de départ")
    if note:
        avertissements.append(note)
    valeur = _nombre(p, "valeur_initiale")
    versement = _nombre(p, "versement_mensuel")
    duree = _entier(p, "duree_ans")
    manquants = []
    if valeur is None and versement is None:
        manquants.append("un versement initial (ou la valeur du contrat) ou un versement mensuel")
    if duree is None:
        manquants.append("la durée de la projection")
    if manquants:
        raise _manque(manquants)
    if _nombre(p, "rendement_fonds_euros_pct") is None and _nombre(p, "rendement_unites_compte_pct") is None:
        avertissements.append("Aucun rendement saisi : le contrat est projeté à rendement nul.")
    mode = _texte(p, "mode_rachat")
    if mode == "montant_fixe" and not _nombre(p, "rachat_annuel"):
        raise RefusCalcul("Il manque le rachat brut annuel.")
    foyer = _foyer(p, avertissements) or {}
    r = projeter_assurance_vie(
        valeur_initiale=valeur or 0.0,
        duree_ans=duree,
        annee_depart=annee,
        rendement_fonds_euros_pct=_nombre(p, "rendement_fonds_euros_pct"),
        rendement_unites_compte_pct=_nombre(p, "rendement_unites_compte_pct"),
        part_unites_compte_pct=_nombre(p, "part_unites_compte_pct"),
        primes_initiales=_nombre(p, "primes_initiales"),
        anciennete_initiale_ans=_entier(p, "anciennete_initiale_ans"),
        produits_deja_soumis_ps=_nombre(p, "produits_deja_soumis_ps"),
        versement_mensuel=versement,
        frais_entree_pct=_nombre(p, "frais_entree_pct"),
        frais_gestion_fonds_euros_pct=_nombre(p, "frais_gestion_fonds_euros_pct"),
        frais_gestion_unites_compte_pct=_nombre(p, "frais_gestion_unites_compte_pct"),
        frais_arbitrage_pct=_nombre(p, "frais_arbitrage_pct"),
        reequilibrage_annuel=_booleen(p, "reequilibrage_annuel") or False,
        mode_rachat=mode,
        rachat_annuel=_nombre(p, "rachat_annuel"),
        rachats_a_partir_de_annee=_entier(p, "rachats_a_partir_de_annee"),
        couple=_booleen(p, "couple") is True or _texte(p, "situation") == "couple",
        primes_avant_2017=_nombre(p, "primes_avant_2017"),
        taux_conversion_pct=_nombre(p, "taux_conversion_pct"),
        age_au_terme=_entier(p, "age_au_terme"),
        **foyer,
    )
    if r is None:
        raise RefusCalcul(
            "Une valeur est hors de ses bornes : part en unités de compte et frais de 0 à "
            "100 %, primes d'avant 2017 au plus égales aux primes, intérêts déjà soumis au "
            "plus égaux aux produits du contrat, taux de conversion positif."
        )
    if r.taux_conversion_pct is not None and r.rente is None:
        avertissements.append(
            "Rente nette non chiffrée : il manque l'âge au premier versement ou le revenu et "
            "la situation du foyer."
        )
    return avec_notes_internes(presenter_assurance_vie(r), avertissements)


# --- Sortie du PER -----------------------------------------------------------------------


def calcul_per_sortie(p: dict) -> Presentation:
    avertissements: list[str] = []
    valeur = _nombre(p, "valeur_per")
    deduits = _nombre(p, "versements_deduits")
    non_deduits = _nombre(p, "versements_non_deduits") or 0.0
    manquants = []
    if valeur is None:
        manquants.append("la valeur du PER")
    if deduits is None:
        manquants.append("les versements déduits (zéro s'il n'y en a aucun)")
    foyer = _foyer(p)
    if foyer is None:
        manquants.append("le revenu imposable et la situation du foyer à la sortie")
    if manquants:
        raise _manque(manquants)
    projection: tuple = ()
    duree = _entier(p, "duree_ans")
    annuel = _nombre(p, "versement_annuel") or 0.0
    if duree:
        rendement = _nombre(p, "rendement_pct")
        if rendement is None:
            avertissements.append("Aucun rendement saisi : l'épargne est projetée à rendement nul.")
        frais = _nombre(p, "frais_gestion_pct") or 0.0
        if not 0 <= frais < 100:
            raise RefusCalcul("Les frais de gestion vont de 0 à moins de 100 %.")
        valeur, _, projection = projeter_per(
            valeur_actuelle=valeur, versements_cumules=deduits + non_deduits,
            versement_annuel=annuel, duree_ans=duree, rendement_pct=rendement or 0.0,
            frais_gestion_pct=frais,
        )
        if _booleen(p, "versements_futurs_non_deduits"):
            non_deduits += annuel * duree
        else:
            deduits += annuel * duree
    r = simuler_sortie_per(
        capital=valeur,
        versements_deduits=deduits,
        versements_non_deduits=non_deduits,
        cas=_texte(p, "cas"),
        fractionnement_ans=_entier(p, "fractionnement_ans"),
        taux_conversion_pct=_nombre(p, "taux_conversion_pct"),
        age_liquidation=_entier(p, "age_liquidation"),
        part_capital_mixte_pct=_nombre(p, "part_capital_mixte_pct"),
        enveloppe=_texte(p, "enveloppe"),
        age_au_deces=_entier(p, "age_au_deces"),
        projection=projection,
        **foyer,
    )
    if r is None:
        raise RefusCalcul(
            "Une valeur est hors de ses bornes : capital positif, fractionnement de 1 à 30 "
            "ans, part en capital de 0 à 100 %, taux de conversion positif."
        )
    if _nombre(p, "taux_conversion_pct") is not None and r.rente is None:
        avertissements.append(
            "Rente non chiffrée : il manque l'âge à la liquidation (ou la sortie n'est pas "
            "celle de la retraite)."
        )
    return avec_notes_internes(presenter_per_sortie(r), avertissements)


# --- Les enveloppes comparées ----------------------------------------------------------


_TRANCHES = ("0", "11", "30", "41", "45")


def _tranche(p: dict, cle: str) -> float | None:
    brut = p.get(cle)
    if isinstance(brut, (int, float)) and not isinstance(brut, bool):
        brut = f"{brut:g}"
    if brut in (None, ""):
        return None
    if brut not in _TRANCHES:
        raise RefusCalcul("La tranche marginale se choisit : 0, 11, 30, 41 ou 45 %.")
    return float(brut)


def _statut_per(p: dict) -> str | None:
    v = p.get("statut")
    if v in (None, ""):
        return None
    if v not in ("salarie", "tns"):
        raise RefusCalcul("Le statut du souscripteur du PER se choisit : salarié ou non salarié.")
    return v


def calcul_enveloppes(p: dict, *, jour: date) -> Presentation:
    annee, note = _annee(p, "annee", millesimes_prelevements(), jour.year, "Année de départ")
    manquants = []
    if _nombre(p, "capital_initial") is None and _nombre(p, "versement_mensuel") is None:
        manquants.append("un capital de départ ou un versement mensuel")
    if _entier(p, "duree_ans") is None:
        manquants.append("la durée")
    if _nombre(p, "rendement_pct") is None:
        manquants.append("le rendement annuel des marchés (hypothèse)")
    if manquants:
        raise _manque(manquants)
    r = comparer_enveloppes(
        capital_initial=_nombre(p, "capital_initial"),
        versement_mensuel=_nombre(p, "versement_mensuel"),
        duree_ans=_entier(p, "duree_ans"),
        rendement_pct=_nombre(p, "rendement_pct"),
        annee=annee,
        jour_livrets=jour,
        rendement_fonds_euros_pct=_nombre(p, "rendement_fonds_euros_pct"),
        frais_gestion_pct=_nombre(p, "frais_gestion_pct"),
        tmi_pct=_tranche(p, "tmi_pct"),
        tmi_retraite_pct=_tranche(p, "tmi_retraite_pct"),
        couple=_booleen(p, "couple") or False,
        inflation_pct=_nombre(p, "inflation_pct"),
        plafond_per=_nombre(p, "plafond_per"),
        revenu_imposable_sortie=_nombre(p, "revenu_imposable_sortie"),
        nombre_parts_sortie=_nombre(p, "nombre_parts_sortie"),
        solde_livret_a=_nombre(p, "solde_livret_a"),
        verse_pea=_nombre(p, "verse_pea"),
        # Le plafond du PER comme le calculateur PER : même fonction
        # (`per_deduction.plafond_deduction`).
        statut_per=_statut_per(p),
        revenus_professionnels=_nombre(p, "revenus_professionnels"),
    )
    if r is None:
        raise RefusCalcul(
            "Une valeur est hors de ses bornes : durée positive, frais de 0 à moins de "
            "100 %, un capital ou un versement, des montants déjà placés positifs."
        )
    pres = presenter_enveloppes(r)
    if note:
        pres = replace(pres, avertissements=(note, *pres.avertissements), internes=(*pres.internes, note))
    return pres
