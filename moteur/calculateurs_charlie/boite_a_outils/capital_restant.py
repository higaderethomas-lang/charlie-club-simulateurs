"""Le capital restant dû d'un prêt À UNE DATE, depuis ce que la fiche en sait.

CE QU'IL FAIT. Deux chemins, dans cet ordre, et il dit lequel il a pris :

- DEPUIS LE RESTANT CONNU : le capital lu à sa date avance d'échéance en échéance, au taux du prêt
  et à l'échéance hors assurance. C'est le chemin sûr : il part d'un chiffre de la banque et n'a
  que quelques mois à parcourir ;
- DEPUIS L'ORIGINE : quand la pièce ne porte pas de restant, le prêt se déroule du capital
  initial, à annuité constante, depuis la première échéance.

Un prêt IN FINE ne s'amortit pas : son capital est dû en entier jusqu'au terme.

CE QU'IL NE FAIT JAMAIS : inventer un taux ou une échéance. Sans taux, un capital ne vieillit pas
(l'intérêt de chaque échéance en dépend) : le module rend None et l'appelant garde le chiffre lu,
avec sa date. Un différé, un palier ou un remboursement anticipé que la fiche ne porte pas ne se
devinent pas non plus : le chemin « depuis le restant connu » les absorbe s'ils ont eu lieu AVANT
la date lue, et c'est pourquoi il passe en premier.

CONVENTION : les échéances tombent au jour anniversaire de la date de départ (celle du restant
connu, ou celle de la première échéance). Le taux de période est le taux PROPORTIONNEL (annuel
divisé par le nombre d'échéances de l'année), comme dans `amortissement`.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.boite_a_outils.amortissement import mensualite_annuite

# Nombre d'échéances par an, par périodicité. Absente ou inconnue : mensuelle, qui est
# le cas de presque tout crédit de particulier (même règle que la fiche).
ECHEANCES_PAR_AN = {
    "mensuelle": 12,
    "trimestrielle": 4,
    "semestrielle": 2,
    "annuelle": 1,
}


@dataclass(frozen=True)
class CapitalRestant:
    """Le capital dû à `jour`, et comment il a été obtenu."""

    capital_restant: float
    jour: date
    methode: str  # "restant_connu", "origine" ou "in_fine"
    echeances_ecoulees: int
    # Le point de départ du calcul : le restant lu et sa date, ou le capital initial et
    # la date qui précède d'une période la première échéance.
    capital_depart: float
    date_depart: date
    solde: bool


def _mois_entre(debut: date, fin: date) -> int:
    """Mois ENTIERS écoulés de `debut` à `fin` (négatif si `fin` précède `debut`)."""
    mois = (fin.year - debut.year) * 12 + (fin.month - debut.month)
    dernier_jour = calendar.monthrange(fin.year, fin.month)[1]
    if fin.day < debut.day and fin.day != dernier_jour:
        mois -= 1
    return mois


def _echeances_entre(debut: date, fin: date, par_an: int) -> int:
    """Échéances tombées APRÈS `debut` et jusqu'à `fin` inclus, au jour anniversaire."""
    if fin <= debut:
        return 0
    return _mois_entre(debut, fin) // (12 // par_an)


def _derouler(
    capital: float, taux_annuel_pct: float, echeance: float, nombre: int, par_an: int
) -> tuple[float, int]:
    """Le capital après `nombre` échéances, et combien ont réellement été servies."""
    taux = taux_annuel_pct / 100.0 / par_an
    servies = 0
    for _ in range(nombre):
        if capital <= 0.005:
            break
        interets = capital * taux
        amorti = echeance - interets
        if amorti <= 0:
            # L'échéance ne couvre pas l'intérêt : le capital ne baisse pas. On ne le
            # fait pas MONTER non plus, la fiche ne dit rien d'un amortissement négatif.
            servies += 1
            continue
        capital = max(0.0, capital - amorti)
        servies += 1
    return capital, servies


def capital_restant_a_date(
    *,
    jour: date | None,
    type_credit: str | None = None,
    capital_restant_connu: float | None = None,
    date_restant_connu: date | None = None,
    capital_initial: float | None = None,
    date_premiere_echeance: date | None = None,
    date_fin: date | None = None,
    taux_annuel_pct: float | None = None,
    echeance_hors_assurance: float | None = None,
    periodicite: str | None = None,
) -> CapitalRestant | None:
    """Le capital restant dû à `jour`, ou None quand la fiche ne permet pas de conclure.

    None n'est pas zéro : c'est le refus de faire vieillir une dette sans son taux ou
    sans son échéance. L'appelant garde alors le chiffre lu, avec sa date.

    Une date de fin dépassée solde le prêt, quel que soit le chemin : la banque ne
    prélève plus rien après son terme.
    """
    if jour is None:
        return None
    par_an = ECHEANCES_PAR_AN.get(periodicite or "mensuelle")
    if par_an is None:
        return None

    connu = (
        capital_restant_connu is not None
        and capital_restant_connu >= 0
        and date_restant_connu is not None
    )
    origine = (
        capital_initial is not None
        and capital_initial > 0
        and date_premiere_echeance is not None
    )

    if type_credit == "in_fine":
        if connu:
            depart, quand = float(capital_restant_connu), date_restant_connu
        elif capital_initial is not None and capital_initial > 0:
            depart = float(capital_initial)
            quand = date_premiere_echeance or jour
        else:
            return None
        if date_fin is None:
            # Sans terme, on ne sait pas si le capital est encore dû.
            return None
        solde = jour >= date_fin
        return CapitalRestant(
            capital_restant=0.0 if solde else round(depart, 2),
            jour=jour,
            methode="in_fine",
            echeances_ecoulees=0,
            capital_depart=round(depart, 2),
            date_depart=quand,
            solde=solde,
        )

    if taux_annuel_pct is None or taux_annuel_pct < 0:
        return None

    # Le chemin « restant connu » ne remonte pas le temps (la fiche connaît le prêt à une date
    # postérieure à celle demandée) et ne vieillit rien sans échéance. LE CAPITAL LU À SA DATE
    # PASSE AVANT L'ORIGINE, MÊME SANS ÉCHÉANCE LUE. Avec le terme, l'échéance est l'annuité qui
    # solde le capital lu à la dernière échéance.
    if (
        connu
        and jour >= date_restant_connu
        and (echeance_hors_assurance is None or echeance_hors_assurance <= 0)
        and date_fin is not None
        and date_fin > date_restant_connu
    ):
        restantes = _echeances_entre(date_restant_connu, date_fin, par_an)
        if restantes > 0 and capital_restant_connu > 0:
            echeance_hors_assurance = mensualite_annuite(
                float(capital_restant_connu), taux_annuel_pct * 12.0 / par_an, restantes
            )
    connu_utilisable = (
        connu
        and jour >= date_restant_connu
        and echeance_hors_assurance is not None
        and echeance_hors_assurance > 0
    )
    if connu and not connu_utilisable and not origine:
        return None

    if connu_utilisable:
        nombre = _echeances_entre(date_restant_connu, jour, par_an)
        capital, servies = _derouler(
            float(capital_restant_connu),
            taux_annuel_pct,
            echeance_hors_assurance,
            nombre,
            par_an,
        )
        depart, quand, methode = float(capital_restant_connu), date_restant_connu, "restant_connu"
    elif origine:
        if date_fin is None or date_fin <= date_premiere_echeance:
            return None
        # La durée se lit du calendrier : de la première échéance à la dernière,
        # bornes comprises.
        periodes = _mois_entre(date_premiere_echeance, date_fin) // (12 // par_an) + 1
        if periodes <= 0:
            return None
        echeance = echeance_hors_assurance
        if echeance is None or echeance <= 0:
            # Annuité constante au taux proportionnel. `mensualite_annuite` raisonne en
            # périodes : on lui donne le taux ramené à douze périodes par an.
            echeance = mensualite_annuite(
                float(capital_initial), taux_annuel_pct * 12.0 / par_an, periodes
            )
        if jour < date_premiere_echeance:
            nombre = 0
        else:
            nombre = _echeances_entre(date_premiere_echeance, jour, par_an) + 1
        nombre = min(nombre, periodes)
        capital, servies = _derouler(
            float(capital_initial), taux_annuel_pct, echeance, nombre, par_an
        )
        depart, quand, methode = float(capital_initial), date_premiere_echeance, "origine"
    else:
        return None

    if date_fin is not None and jour >= date_fin:
        capital = 0.0
    capital = round(capital, 2)
    return CapitalRestant(
        capital_restant=capital,
        jour=jour,
        methode=methode,
        echeances_ecoulees=servies,
        capital_depart=round(depart, 2),
        date_depart=quand,
        solde=capital <= 0.005,
    )


RECALCULE = "recalcule"
LU = "lu"
INCONNU = "inconnu"


@dataclass(frozen=True)
class CapitalDuJour:
    """Le capital retenu pour un crédit, et d'où il sort.

    `recalcule` : déroulé jusqu'au jour depuis ce que la fiche sait du prêt ; `lu` : le chiffre de
    la pièce, à sa date (la fiche n'en sait pas assez pour le faire vieillir, ou le jour est celui
    de la lecture) ; `inconnu` : rien à la fiche.
    """

    valeur: float | None
    origine: str
    date_lue: date | None = None
    # Le moteur a-t-il pu conclure ? Faux : la fiche n'a ni taux ni échéance, le chiffre lu ne
    # peut pas vieillir.
    calculable: bool = False
    # L'échéance retenue est la mensualité ENTIÈRE, faute de connaître l'assurance : le capital
    # recalculé est alors un peu trop bas (de l'assurance des mois écoulés).
    assurance_inconnue: bool = False

    @property
    def recalcule(self) -> bool:
        return self.origine == RECALCULE


def _date_iso(valeur) -> date | None:
    if isinstance(valeur, date):
        return valeur
    if not isinstance(valeur, str) or len(valeur.strip()) < 10:
        return None
    try:
        return date.fromisoformat(valeur.strip()[:10])
    except ValueError:
        return None


def capital_du_credit(credit, jour: date) -> CapitalDuJour:
    """Le capital restant dû d'un crédit DE LA FICHE, au jour dit.

    `credit` est un `Credit` de la fiche (ou tout objet qui en porte les attributs).
    """
    lu = getattr(credit, "capital_restant_du", None)
    date_lue = _date_iso(getattr(credit, "date_capital_restant_du", None))
    # Sans terme, la règle « assurance non connue » s'applique, plus bas.
    from calculateurs_charlie.boite_a_outils.passif_detaille import capital_depuis_le_connu

    ancre = capital_depuis_le_connu(credit, jour)
    if ancre is not None:
        valeur, tombees = ancre
        if tombees == 0:
            return CapitalDuJour(float(lu), LU, date_lue, calculable=True)
        return CapitalDuJour(valeur, RECALCULE, date_lue, calculable=True)
    echeance = getattr(credit, "mensualite_hors_assurance", None)
    mensualite = getattr(credit, "mensualite", None)
    assurance_inconnue = False
    if echeance is None and mensualite is not None:
        assurance = getattr(credit, "cout_assurance_mensuel", None)
        assurance_inconnue = assurance is None
        # Le coût d'assurance est MENSUEL : une échéance trimestrielle en porte trois.
        par_an = ECHEANCES_PAR_AN.get(
            getattr(credit, "periodicite_echeance", None) or "mensuelle"
        ) or 12
        echeance = mensualite - (assurance or 0.0) * (12 // par_an)
    # La dernière échéance tombe `duree - 1` périodes après la première, différé compris
    # (`Credit.differe_mois`).
    debut = _date_iso(getattr(credit, "date_debut", None))
    fin = _date_iso(getattr(credit, "date_fin", None))
    duree = getattr(credit, "duree_mois", None)
    if fin is None and debut is not None and isinstance(duree, int) and duree > 0:
        total = duree + int(getattr(credit, "differe_mois", None) or 0) - 1
        mois = debut.month - 1 + total
        annee, mois = debut.year + mois // 12, mois % 12 + 1
        fin = date(annee, mois, min(debut.day, calendar.monthrange(annee, mois)[1]))
    # UN TAUX SAISI ACTUARIEL se ramène au taux proportionnel de même coût mensuel
    # (`passif_detaille.taux_proportionnel`, même règle).
    taux = getattr(credit, "taux_nominal", None)
    if taux is not None and getattr(credit, "convention_taux", None) == "actuariel":
        taux = ((1.0 + taux / 100.0) ** (1.0 / 12.0) - 1.0) * 12.0 * 100.0
    r = capital_restant_a_date(
        jour=jour,
        type_credit=getattr(credit, "type", None),
        capital_restant_connu=lu,
        date_restant_connu=date_lue,
        capital_initial=getattr(credit, "capital_initial", None),
        date_premiere_echeance=debut,
        date_fin=fin,
        taux_annuel_pct=taux,
        echeance_hors_assurance=echeance,
        periodicite=getattr(credit, "periodicite_echeance", None),
    )
    if r is not None:
        if r.methode == "restant_connu" and r.echeances_ecoulees == 0 and not r.solde:
            return CapitalDuJour(r.capital_restant, LU, r.date_depart, calculable=True)
        if r.methode == "in_fine" and not r.solde:
            # Un in fine non échu doit son capital entier : rien n'a été recalculé.
            return CapitalDuJour(r.capital_restant, LU, date_lue, calculable=True)
        return CapitalDuJour(
            r.capital_restant, RECALCULE, date_lue, calculable=True,
            assurance_inconnue=assurance_inconnue and not r.solde,
        )
    if lu is not None and lu >= 0:
        return CapitalDuJour(float(lu), LU, date_lue)
    return CapitalDuJour(None, INCONNU, None)
