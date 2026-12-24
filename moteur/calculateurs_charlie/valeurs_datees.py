"""LA VALEUR D'UN ACTIF À UNE DATE PASSÉE.

LA RÈGLE (`valeur_a_la_date`) :
- les POINTS CONNUS de l'élément : son historique (`valeurs_datees`), sa valeur courante à sa date
  (`date_valorisation` d'un avoir, `date_estimation` d'un bien ou d'une société), son acquisition
  (date et prix d'un bien), la valeur d'ouverture lue sur les flux de l'année d'un contrat ;
- à une date, la valeur est celle du DERNIER point connu à cette date ou avant, revalorisée au
  taux annuel saisi (`revalorisation_annuelle_pct`) du point jusqu'à la date, en intérêts composés
  au prorata des jours ; sans taux, la valeur du point telle quelle ;
- une valeur courante SANS DATE ne se place pas dans le temps : elle ne sert que si l'élément n'a
  aucun point daté, et le résultat le dit (`datee` faux).

Deux points à la même date : celui de l'historique saisi l'emporte, puis la valeur courante, puis
le reste (`hierarchie_sources.PRIORITE_A_DATE_EGALE`, la seule table).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.schemas.hierarchie_sources import priorite_a_date_egale


@dataclass(frozen=True)
class Point:
    jour: date
    valeur: float
    source: str


@dataclass(frozen=True)
class ValeurALaDate:
    valeur: float
    jour_du_point: date | None
    source: str
    revalorisee: bool
    datee: bool


def _date(valeur) -> date | None:
    if isinstance(valeur, date):
        return valeur
    texte = str(valeur or "").strip()
    if len(texte) >= 10 and texte[4] == "-":
        try:
            return date.fromisoformat(texte[:10])
        except ValueError:
            return None
    if len(texte) == 10 and texte[2] == "/" and texte[5] == "/":
        try:
            return date(int(texte[6:]), int(texte[3:5]), int(texte[:2]))
        except ValueError:
            return None
    return None


def points_connus(element) -> list[Point]:
    """Les valeurs datées que l'élément porte, triées par date, une par date."""
    bruts: list[Point] = []
    for v in getattr(element, "valeurs_datees", None) or []:
        jour = _date(getattr(v, "date", None) if not isinstance(v, dict) else v.get("date"))
        montant = getattr(v, "valeur", None) if not isinstance(v, dict) else v.get("valeur")
        source = (getattr(v, "source", None) if not isinstance(v, dict) else v.get("source")) or "saisie"
        if jour is not None and montant is not None:
            bruts.append(Point(jour, float(montant), source))
    # La valeur courante, à sa date.
    for champ_valeur, champ_date in (("valeur", "date_valorisation"), ("valeur_estimee", "date_estimation")):
        montant, jour = getattr(element, champ_valeur, None), _date(getattr(element, champ_date, None))
        if montant is not None and jour is not None:
            bruts.append(Point(jour, float(montant), "valeur_courante"))
    # L'acquisition d'un bien : son prix, à sa date.
    prix, jour = getattr(element, "montant_acquisition", None), _date(getattr(element, "date_acquisition", None))
    if prix is not None and jour is not None:
        bruts.append(Point(jour, float(prix), "acquisition"))
    # La valeur d'ouverture lue sur les flux de l'année d'un contrat.
    for flux in getattr(element, "flux_annuels", None) or []:
        jour, montant = _date(getattr(flux, "date_debut", None)), getattr(flux, "valeur_debut_eur", None)
        if jour is not None and montant is not None:
            bruts.append(Point(jour, float(montant), "flux"))
    par_jour: dict[date, Point] = {}
    for p in sorted(bruts, key=lambda p: (p.jour, priorite_a_date_egale(p.source))):
        par_jour.setdefault(p.jour, p)
    return [par_jour[j] for j in sorted(par_jour)]


def _valeur_courante_non_datee(element) -> float | None:
    for champ_valeur, champ_date in (("valeur", "date_valorisation"), ("valeur_estimee", "date_estimation")):
        montant = getattr(element, champ_valeur, None)
        if montant is not None and _date(getattr(element, champ_date, None)) is None:
            return float(montant)
    return None


def revaloriser(valeur: float, taux_pct: float | None, depuis: date, jusqu_a: date) -> float:
    """La valeur revalorisée au taux annuel, en intérêts composés au prorata des jours
    (365,25 par an). Sans taux, ou vers le passé, la valeur telle quelle."""
    if not taux_pct or jusqu_a <= depuis:
        return valeur
    return valeur * (1.0 + taux_pct / 100.0) ** ((jusqu_a - depuis).days / 365.25)


def valeur_a_la_date(element, jour) -> ValeurALaDate | None:
    """La valeur d'un bien, d'un avoir ou d'une société à `jour` (cf. l'en-tête du module).

    None quand rien n'est connu à cette date : avant le premier point, ou sans aucune
    valeur. La valeur est celle de l'élément entier (la quote-part du foyer s'applique
    ensuite, comme pour la valeur courante)."""
    jour = _date(jour)
    if jour is None:
        return None
    points = points_connus(element)
    if not points:
        courante = _valeur_courante_non_datee(element)
        if courante is None:
            return None
        return ValeurALaDate(courante, None, "valeur_courante", revalorisee=False, datee=False)
    avant = [p for p in points if p.jour <= jour]
    if not avant:
        return None
    p = avant[-1]
    taux = getattr(element, "revalorisation_annuelle_pct", None)
    valeur = revaloriser(p.valeur, taux, p.jour, jour)
    return ValeurALaDate(round(valeur, 2), p.jour, p.source, revalorisee=bool(taux) and jour > p.jour, datee=True)
