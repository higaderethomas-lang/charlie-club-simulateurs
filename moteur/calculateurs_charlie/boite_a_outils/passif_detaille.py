"""Le capital restant dû d'un prêt de la fiche, déroulé depuis ce que la fiche en connaît.

DEPUIS LE CONNU (`capital_depuis_le_connu`) : capital emprunté, taux, première échéance, durée,
déroulés mois par mois par `boite_a_outils.amortissement` (échéance arrondie au centime, différé,
in fine).

CE QU'IL NE FAIT JAMAIS : inventer un taux, une durée ou un palier. Un prêt renouvelable ou à
paliers n'a pas d'échéancier calculable depuis la fiche : il garde son capital lu.

CONVENTIONS :
- un taux saisi ACTUARIEL se ramène au taux proportionnel de même coût mensuel : (1 + t)^(1/12) -
  1, fois douze ;
- l'assurance se calcule sur l'assiette dite (capital emprunté par défaut, la pratique des
  contrats groupe) ; à défaut de taux, le coût mensuel lu la donne : taux = coût mensuel x 12 /
  capital emprunté ;
- les échéances tombent au jour anniversaire de la première échéance.
"""

from __future__ import annotations

import calendar
from datetime import date

#: Ce que le moteur sait dérouler. Les autres gardent leur capital lu.
_DEROULABLES = {"echeances_constantes", "taux_revisable", "constantes_hors_assurance", "in_fine", "non_amortissable"}


def type_pret_retenu(credit) -> str:
    """La mécanique du prêt : celle saisie, sinon « in fine » pour un crédit de ce type,
    sinon des échéances constantes (le cas de presque tout prêt de particulier)."""
    pose = getattr(credit, "type_pret", None)
    if pose:
        return pose
    return "in_fine" if getattr(credit, "type", None) == "in_fine" else "echeances_constantes"


def taux_proportionnel(credit) -> float | None:
    """Le taux annuel proportionnel du prêt, en %, ou None sans taux."""
    taux = getattr(credit, "taux_nominal", None)
    if taux is None or taux < 0:
        return None
    if getattr(credit, "convention_taux", None) == "actuariel":
        return round(((1.0 + taux / 100.0) ** (1.0 / 12.0) - 1.0) * 12.0 * 100.0, 6)
    return float(taux)


def _date(valeur) -> date | None:
    if isinstance(valeur, date):
        return valeur
    texte = str(valeur or "").strip()
    if len(texte) >= 10:
        try:
            return date.fromisoformat(texte[:10])
        except ValueError:
            pass
    if len(texte) == 10 and texte[2] == "/" and texte[5] == "/":
        try:
            return date(int(texte[6:]), int(texte[3:5]), int(texte[:2]))
        except ValueError:
            return None
    return None


def _ajouter_mois(jour: date, mois: int) -> date:
    total = jour.month - 1 + mois
    annee, m = jour.year + total // 12, total % 12 + 1
    return date(annee, m, min(jour.day, calendar.monthrange(annee, m)[1]))


def taux_assurance(credit) -> float | None:
    """Le taux annuel de l'assurance emprunteur, en % de son assiette, ou None."""
    pose = getattr(credit, "taux_assurance_pct", None)
    if pose is not None:
        return float(pose)
    cout = getattr(credit, "cout_assurance_mensuel", None)
    capital = getattr(credit, "capital_initial", None)
    if cout is None or not capital:
        return None
    return cout * 12.0 / capital * 100.0


def _terme(credit) -> date | None:
    """La dernière échéance : la date de fin lue, sinon la première échéance plus la durée
    (différé compris)."""
    fin = _date(getattr(credit, "date_fin", None))
    if fin is not None:
        return fin
    debut, duree = _date(getattr(credit, "date_debut", None)), getattr(credit, "duree_mois", None)
    if debut is None or not duree:
        return None
    return _ajouter_mois(debut, int(duree) + int(getattr(credit, "differe_mois", None) or 0) - 1)


def _deroule_depuis_le_connu(credit):
    """Le déroulé mensuel depuis le capital restant dû lu à sa date, ou None.

    Il faut le capital et sa date, le taux et le terme. Les échéances tombent au jour
    anniversaire de la première échéance (sinon du terme), après la date du capital lu ;
    l'échéance hors assurance est celle de la fiche (mensualité moins l'assurance quand elle
    est connue), sinon l'annuité qui solde le capital lu au terme. Rend `(mois, (date,
    capital))`."""
    lu = getattr(credit, "capital_restant_du", None)
    quand = _date(getattr(credit, "date_capital_restant_du", None))
    taux = taux_proportionnel(credit)
    terme = _terme(credit)
    mecanique = type_pret_retenu(credit)
    if lu is None or quand is None or taux is None or terme is None or mecanique not in _DEROULABLES:
        return None
    par_an = {"mensuelle": 12, "trimestrielle": 4, "semestrielle": 2, "annuelle": 1}.get(
        getattr(credit, "periodicite_echeance", None) or "mensuelle", 12
    )
    pas = 12 // par_an
    reference = _date(getattr(credit, "date_debut", None)) or terme
    echeance_date = date(quand.year, quand.month, min(reference.day, calendar.monthrange(quand.year, quand.month)[1]))
    if echeance_date <= quand:
        echeance_date = _ajouter_mois(echeance_date, 1)
    dates = []
    while echeance_date <= terme:
        dates.append(echeance_date)
        echeance_date = _ajouter_mois(echeance_date, pas)
    restant = float(lu)
    if not dates or restant <= 0:
        return None
    t = taux / 100.0 / par_an
    n = len(dates)
    au_terme = restant * t / (1.0 - (1.0 + t) ** -n) if t > 0 else restant / n
    # L'ÉCHÉANCE HORS ASSURANCE : celle que la pièce écrit, ou la mensualité moins une assurance
    # connue. Une mensualité dont l'assurance n'est pas connue n'est pas une échéance hors
    # assurance ; une échéance qui solderait le prêt avant son terme écrit non plus. Dans ces cas,
    # l'annuité qui solde le capital lu à la dernière échéance.
    hors = getattr(credit, "mensualite_hors_assurance", None)
    assurance_lue = getattr(credit, "cout_assurance_mensuel", None)
    if hors is None and getattr(credit, "mensualite", None) is not None and assurance_lue is not None:
        hors = credit.mensualite - assurance_lue * pas
    if mecanique in ("in_fine", "non_amortissable"):
        hors = restant * t
    elif not hors or hors <= restant * t or hors > au_terme * 1.01:
        hors = au_terme
    assurance_pct = taux_assurance(credit) or 0.0
    assiette = getattr(credit, "assiette_assurance", None) or "capital_initial"
    capital_initial = getattr(credit, "capital_initial", None)
    mois = []
    for k, jour_ech in enumerate(dates):
        interet = restant * t
        base = capital_initial if assiette == "capital_initial" and capital_initial else restant
        assurance = base * assurance_pct / 100.0 / par_an
        dernier = k == len(dates) - 1
        if mecanique == "non_amortissable":
            amorti = 0.0
        elif mecanique == "in_fine":
            amorti = restant if dernier else 0.0
        else:
            amorti = restant if dernier else min(round(hors, 2) - interet, restant)
        restant = max(0.0, restant - amorti)
        mois.append((jour_ech, interet, amorti, assurance, restant))
        if restant <= 0.005:
            break
    return mois, (quand, float(lu))


def capital_depuis_le_connu(credit, jour: date) -> tuple[float, int] | None:
    """Le capital restant dû à `jour` par le déroulé ancré sur le capital lu à sa date
    (`_deroule_depuis_le_connu`), et le nombre d'échéances tombées depuis ; None quand la fiche ne
    le permet pas (pas de capital lu, de taux ou de terme) ou que `jour` précède la date du
    capital lu.
    """
    connu = _deroule_depuis_le_connu(credit)
    if connu is None:
        return None
    mois, (quand, lu) = connu
    if jour < quand:
        return None
    passees = [m for m in mois if m[0] <= jour]
    return (round(passees[-1][4], 2) if passees else round(lu, 2)), len(passees)
