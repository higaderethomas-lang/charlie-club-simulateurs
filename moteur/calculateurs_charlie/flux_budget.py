"""LE MONTANT D'UNE ANNÉE D'UN REVENU OU D'UNE CHARGE DATÉS.

LA RÈGLE (`montant_de_l_annee`) :
- le montant d'une échéance (`montant_periodique`) fois le nombre d'échéances de l'année (12, 4,
  2, 1 ; une fois pour un flux ponctuel, l'année de sa `date_debut`) ; à défaut, `montant_annuel`,
  sinon `montant_mensuel` fois douze ;
- au prorata des mois de l'année compris entre le début et la fin du flux (la fin : la `date_fin`,
  ou le départ en retraite de la personne quand `jusqu_au_depart_en_retraite`) ; les échéances
  tombent le mois du début, puis tous les 12 / N mois ;
- indexé au taux annuel saisi pour chaque année pleine écoulée depuis l'année du début (l'année du
  début vaut le montant saisi). Rien n'est inventé : sans montant, None.
"""

from __future__ import annotations

from datetime import date
_PAR_AN = {"mensuelle": 12, "trimestrielle": 4, "semestrielle": 2, "annuelle": 1}


def _date(valeur) -> date | None:
    texte = str(valeur or "").strip()
    if len(texte) >= 10 and texte[4] == "-":
        try:
            return date.fromisoformat(texte[:10])
        except ValueError:
            return None
    if len(texte) == 10 and texte[2] == "/":
        try:
            return date(int(texte[6:]), int(texte[3:5]), int(texte[:2]))
        except ValueError:
            return None
    return None


def fin_du_flux(flux, depart_en_retraite=None) -> date | None:
    fins = [d for d in (
        _date(getattr(flux, "date_fin", None)),
        _date(depart_en_retraite) if getattr(flux, "jusqu_au_depart_en_retraite", None) else None,
    ) if d is not None]
    return min(fins) if fins else None


def _echeances_dans_l_annee(par_an: int, debut: date | None, fin: date | None, annee: int) -> int:
    pas = 12 // par_an
    premier_mois = (debut.year * 12 + debut.month - 1) if debut else annee * 12
    compte = 0
    for m in range(annee * 12, annee * 12 + 12):
        if m < premier_mois or (m - premier_mois) % pas:
            continue
        if fin is not None and m > fin.year * 12 + fin.month - 1:
            continue
        compte += 1
    return compte


def _montant(flux, annee: int, base_annuelle: float | None, periodique: float | None, depart_en_retraite) -> float | None:
    debut = _date(getattr(flux, "date_debut", None))
    fin = fin_du_flux(flux, depart_en_retraite)
    periodicite = getattr(flux, "periodicite", None)
    if (debut and annee < debut.year) or (fin and annee > fin.year):
        return 0.0
    if periodicite == "ponctuelle":
        valeur = periodique if periodique is not None else base_annuelle
        if valeur is None:
            return None
        return float(valeur) if (debut is None or debut.year == annee) else 0.0
    if periodique is not None and periodicite in _PAR_AN:
        montant = periodique * _echeances_dans_l_annee(_PAR_AN[periodicite], debut, fin, annee)
    elif base_annuelle is not None:
        # Un montant annuel, au prorata des mois de l'année où le flux court.
        mois = _echeances_dans_l_annee(12, debut, fin, annee)
        montant = base_annuelle * mois / 12.0
    else:
        return None
    taux = getattr(flux, "indexation_annuelle_pct", None)
    if taux and debut is not None and annee > debut.year:
        montant *= (1.0 + taux / 100.0) ** (annee - debut.year)
    return round(montant, 2)


def montant_de_l_annee(flux, annee: int, depart_en_retraite=None) -> float | None:
    """Le montant disponible du flux pour l'année civile `annee` (cf. l'en-tête)."""
    base = getattr(flux, "montant_annuel", None)
    if base is None and getattr(flux, "montant_mensuel", None) is not None:
        base = flux.montant_mensuel * 12.0
    return _montant(flux, annee, base, getattr(flux, "montant_periodique", None), depart_en_retraite)
