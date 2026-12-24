"""LA RETRAITE ANTICIPÉE POUR CARRIÈRE LONGUE.

LA RÈGLE (art. L351-1-1 et D351-1-1 CSS) :
- un DÉBUT DE CARRIÈRE : cinq trimestres à la fin de l'année civile des 16, 18, 20 ou
  21 ans (quatre pour un assuré né au dernier trimestre civil) ;
- une DURÉE COTISÉE égale à la durée du taux plein de la génération, en trimestres
  cotisés et réputés cotisés (chômage, maladie, service national : 4 chacun ; invalidité :
  2 ; maternité : tous ; quatre au plus par année civile) ;
- l'âge de départ de la génération pour ce début (`parametres.CARRIERES_LONGUES`).
La pension prend effet au taux plein, sans décote ni minoration complémentaire.

CE QUE LE MOTEUR LIT, ET CE QU'IL NE DEVINE PAS. Les trimestres de chaque année et leur
nature se lisent au tableau du relevé de carrière (`releve.durees_carriere_longue`).
Le début de carrière ne compte que des trimestres COTISÉS (une activité) : une lecture
prudente. Une période dont la nature ne se lit pas ne compte pas, les majorations pour
enfants (deux trimestres au plus, rattachés à aucune année) non plus : la durée est une
borne basse, et un départ « non ouvert » se dit « au vu du relevé ». Sans trimestres par
année, rien ne se calcule, et le diagnostic le dit.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.dates import (
    age_a,
    ajouter_mois,
    age_en_mots,
    premier_depart,
    premier_du_mois_suivant,
    trimestres_civils_entre,
)
from calculateurs_charlie.retraite.releve import DureesCarriereLongue


@dataclass(frozen=True)
class ResultatCarriereLongue:
    ouverte: bool
    age_debut: int | None  # 16, 18, 20 ou 21 : le début de carrière reconnu
    age_depart: tuple[int, int] | None
    date_depart: date | None
    trimestres_cotises_releve: int  # cotisés et réputés cotisés retenus au relevé
    trimestres_requis: int
    phrase: str


def _table(naissance: date) -> P.CarriereLongue | None:
    for g in P.CARRIERES_LONGUES:
        if g.nes_du <= naissance <= g.nes_au:
            return g
    return None


def duree_cotisee_du_releve(d: DureesCarriereLongue) -> int:
    """Les trimestres cotisés et réputés cotisés du relevé : chaque catégorie réputée
    dans son plafond de carrière, quatre au plus par année civile, les cotisés d'abord
    (l'affectation la plus favorable ne retire jamais un trimestre cotisé)."""
    consommes: dict[str, int] = {}
    total = 0
    for annee in sorted(set(d.cotises) | set(d.reputes)):
        place = 4 - min(4, d.cotises.get(annee, 0))
        total += min(4, d.cotises.get(annee, 0))
        for categorie, n in sorted((d.reputes.get(annee) or {}).items()):
            plafond = P.REPUTES_COTISES.get(categorie)
            reste = n if plafond is None else max(0, plafond - consommes.get(categorie, 0))
            pris = min(place, n, reste)
            if pris <= 0:
                continue
            consommes[categorie] = consommes.get(categorie, 0) + pris
            place -= pris
            total += pris
    return total


def carriere_longue(
    *,
    naissance: date,
    jour: date,
    durees: DureesCarriereLongue | None,
    trimestres_requis: int,
    date_age_legal: date,
    debut_projection: date | None,
    activite: bool,
) -> ResultatCarriereLongue | None:
    """Le départ anticipé pour carrière longue le plus tôt, ou None."""
    if durees is None:
        return None
    table = _table(naissance)
    if table is None:
        return None
    seuil = (
        P.CARRIERE_LONGUE_TRIMESTRES_DEBUT_NE_AU_T4
        if naissance.month >= 10 else P.CARRIERE_LONGUE_TRIMESTRES_DEBUT
    )
    cotisee = duree_cotisee_du_releve(durees)
    debuts = [
        a for a in sorted(table.ages)
        if sum(n for an, n in durees.cotises.items() if an <= naissance.year + a) >= seuil
    ]
    if not debuts:
        return ResultatCarriereLongue(
            ouverte=False, age_debut=None, age_depart=None, date_depart=None,
            trimestres_cotises_releve=cotisee, trimestres_requis=trimestres_requis,
            phrase=(
                f"Carrière longue : au vu du relevé, moins de {seuil} trimestres cotisés à la "
                f"fin de l'année des {max(table.ages)} ans ; le départ anticipé n'est pas ouvert."
            ),
        )
    manquants = max(0, trimestres_requis - cotisee)
    if manquants == 0:
        duree_atteinte = jour
    elif activite and debut_projection is not None:
        duree_atteinte = ajouter_mois(debut_projection, 3 * manquants)
    else:
        duree_atteinte = None
    meilleur: tuple[date, int] | None = None
    for a in debuts:
        depart = premier_depart(naissance, *table.ages[a])
        if duree_atteinte is None:
            continue
        depart = max(depart, premier_du_mois_suivant(duree_atteinte), premier_du_mois_suivant(jour))
        if meilleur is None or depart < meilleur[0]:
            meilleur = (depart, a)
    if meilleur is None:
        return ResultatCarriereLongue(
            ouverte=False, age_debut=debuts[0], age_depart=None, date_depart=None,
            trimestres_cotises_releve=cotisee, trimestres_requis=trimestres_requis,
            phrase=(
                f"Carrière longue : début de carrière avant {debuts[0]} ans reconnu, mais "
                f"{cotisee} trimestres cotisés au relevé pour {trimestres_requis} requis, "
                "sans activité projetée pour les compléter."
            ),
        )
    depart, a = meilleur
    if depart >= date_age_legal:
        return ResultatCarriereLongue(
            ouverte=False, age_debut=a, age_depart=None, date_depart=None,
            trimestres_cotises_releve=cotisee, trimestres_requis=trimestres_requis,
            phrase=(
                f"Carrière longue : début de carrière avant {a} ans reconnu, mais la durée "
                f"cotisée de {trimestres_requis} trimestres n'est atteinte qu'à l'âge légal : "
                "le départ n'est pas avancé."
            ),
        )
    age = age_a(naissance, depart)
    futurs = (
        trimestres_civils_entre(debut_projection, depart)
        if activite and debut_projection is not None else 0
    )
    return ResultatCarriereLongue(
        ouverte=True, age_debut=a, age_depart=age, date_depart=depart,
        trimestres_cotises_releve=cotisee, trimestres_requis=trimestres_requis,
        phrase=(
            f"Carrière longue : début de carrière avant {a} ans ({seuil} trimestres cotisés "
            f"à la fin de l'année des {a} ans), {cotisee} trimestres cotisés ou réputés "
            f"cotisés au relevé"
            + (f" et {futurs} d'ici au départ" if futurs else "")
            + f" pour {trimestres_requis} requis : départ possible à "
            f"{age_en_mots(*age)}, au taux plein."
        ),
    )
