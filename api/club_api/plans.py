"""Trois plans pour un client : prudent, équilibré, ambitieux.

Les économies ne s'ajoutent pas : deux déductions se partagent la même tranche, deux donations les
mêmes abattements. Un plan recalcule donc l'impôt et les droits une seule fois, avec tout ce qu'il
retient, et ne mobilise jamais plus que l'épargne disponible.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from calculateurs_charlie.boite_a_outils.montants import eur

from .elements import EPARGNE_SALARIALE, PER
from .fiche_v1 import FicheV1
from .pistes import examiner
from .regles.socle import MOIS_DE_PRECAUTION, Effets, Manque, Non, Piste, Recherche, Solution
from .regles.transmission import droits_estimes

NOMS = {1: "Prudent", 2: "Équilibré", 3: "Ambitieux"}
_ESPRIT = {
    1: "Ce qui se fait vite, sans bloquer l'argent.",
    2: "Un effort mesuré, avec une réserve gardée.",
    3: "Tout ce que la situation permet, à étudier avec soin.",
}
# Deux pistes sur le même bien, la même opération ou le même abattement : une seule compte.
_INCOMPATIBLES = tuple(map(frozenset, (
    ("regime_foncier", "meuble"), ("regime_foncier", "deficit_foncier"), ("meuble", "deficit_foncier"),
    ("vente_societe", "donner_avant_vente"), ("donation", "donner_avant_vente"),
    ("renegocier", "rembourser_ou_placer"),
)))


class Retenue(BaseModel):
    """Une piste du plan, avec la solution choisie."""

    cle: str
    titre: str
    solution: Solution


class MiseDeCote(BaseModel):
    titre: str
    raison: str


class Plan(BaseModel):
    niveau: Literal[1, 2, 3]
    nom: str
    esprit: str
    retenues: list[Retenue]
    de_cote: list[MiseDeCote]
    impot_avant: float | None = Field(description="L'impôt sur le revenu du foyer. Vide : l'avis manque.")
    impot_apres: float | None = Field(description="Le même, après les déductions du plan. Les autres gains sont dans `gain_an`.")
    gain_an: float = Field(description="Impôt en moins et revenus en plus, la première année, recalculés ensemble.")
    gain_unique: float
    droits_avant: float | None = Field(description="Les droits de succession estimés. Vide : non calculables.")
    droits_apres: float | None
    mobilise: float = Field(description="L'épargne utilisée.")
    en_immobilier: float = Field(description="La part des donations à faire avec un bien, faute d'épargne.")
    disponible: float = Field(description="L'épargne au-delà de la réserve et des placements bloqués.")
    effets: Effets


class EcheanceProche(BaseModel):
    cle: str
    titre: str
    le: date
    chiffre: str
    legende: str


class Attente(BaseModel):
    """Ce que coûte une année sans rien décider."""

    gain_perdu: float = Field(description="Les gains annuels du plan équilibré.")
    echeances: list[EcheanceProche] = Field(description="Les dates des douze prochains mois.")


class Plans(BaseModel):
    plans: list[Plan]
    attente: Attente
    suppose: list[str]


def _utile(s: Solution) -> bool:
    return any(v for c, v in s.effets.model_dump().items() if c != "pendant" and v)


def _possibles(p: Piste, niveau: int) -> list[Solution]:
    """Les solutions chiffrées que ce plan accepte, la plus intéressante d'abord."""
    return sorted((s for s in p.solutions if s.niveau <= niveau and _utile(s)), key=lambda s: -s.gain)


def _rivales(a: Piste, b: Piste) -> bool:
    return frozenset((a.famille, b.famille)) in _INCOMPATIBLES


def _disponible(r: Recherche) -> float:
    revenu = r.reprises("credit").get("revenus_mensuels") or 0
    bloque = sum(c.total for c in r.contrats(PER, EPARGNE_SALARIALE))
    return max(0.0, r.foyer.montant("patrimoine_financier") - bloque - MOIS_DE_PRECAUTION * revenu)


def _plan(r: Recherche, pistes: list[Piste], niveau: int) -> Plan:
    disponible, immobilier = _disponible(r), r.foyer.montant("patrimoine_immobilier") * 0.5
    reste, en_immobilier = disponible, 0.0
    retenues, de_cote = [], []
    total = Effets()
    vues = [(p, s) for p in pistes if (s := _possibles(p, niveau))]
    abordables = [(p, s[0].gain) for p, s in vues if s[-1].mobilise <= disponible]
    prises: list[Piste] = []
    for p, possibles in vues:
        # Entre deux pistes rivales, celle qui rapporte le plus l'emporte, quelle que soit sa note.
        if any(_rivales(p, q) for q in prises) or any(_rivales(p, q) and gain > possibles[0].gain for q, gain in abordables):
            de_cote.append(MiseDeCote(titre=p.titre, raison="Une autre piste du plan porte déjà sur la même opération."))
            continue
        # Faute d'épargne, le plan se rabat sur une solution plus modeste. Seule une donation peut se
        # faire avec un bien plutôt qu'avec de l'argent.
        libre = reste + (immobilier - en_immobilier if p.famille == "donation" else 0)
        s = next((x for x in possibles if x.mobilise <= libre), None)
        if s is None:
            besoin = min(x.mobilise for x in possibles)
            de_cote.append(MiseDeCote(
                titre=p.titre, raison=f"Il faudrait au moins {eur(besoin)}, et il reste {eur(reste)} d'épargne disponible."))
            continue
        en_immobilier += max(0.0, s.mobilise - reste)
        reste -= min(reste, s.mobilise)
        prises.append(p)
        retenues.append(Retenue(cle=p.cle, titre=p.titre, solution=s))
        for champ in ("deduction", "charge", "impot_an", "revenu_an", "gain_unique", "donne", "titres_donnes", "hors_succession"):
            setattr(total, champ, getattr(total, champ) + getattr(s.effets, champ))
    impot_avant = impot_apres = droits_avant = droits_apres = None
    economie = 0.0
    try:
        impot_avant = r.impot()
        economie = r.economie(retire) if (retire := total.deduction + total.charge) else 0.0
        # Les autres économies comptent souvent des prélèvements sociaux, absents de cette ligne de l'avis.
        impot_apres = max(0.0, impot_avant - economie)
    except (Manque, Non):
        pass
    try:
        droits_avant = droits_estimes(r)[0]
        droits_apres = droits_estimes(r, donne=total.donne + total.titres_donnes, en_assurance_vie=total.hors_succession)[0]
    except (Manque, Non):
        droits_avant = droits_apres = None
    return Plan(
        niveau=niveau, nom=NOMS[niveau], esprit=_ESPRIT[niveau], retenues=retenues, de_cote=de_cote,
        impot_avant=impot_avant, impot_apres=impot_apres,
        gain_an=round(economie + total.impot_an + total.revenu_an, 2), gain_unique=round(total.gain_unique, 2),
        droits_avant=droits_avant, droits_apres=droits_apres,
        mobilise=round(disponible - reste, 2), en_immobilier=round(en_immobilier, 2), disponible=round(disponible, 2),
        effets=total)


def plans(fiche: FicheV1, *, jour: date, retenues_seules: bool = False) -> Plans:
    r = Recherche(fiche, jour)
    vues = examiner(fiche, jour=jour).pistes
    ouvertes = [p for p in vues if p.etat == "retenue" or (p.etat == "a_etudier" and not retenues_seules)]
    trois = [_plan(r, ouvertes, n) for n in NOMS]
    proches = [p for p in ouvertes if p.echeance and 0 <= (p.echeance - jour).days <= 366]
    return Plans(
        plans=trois,
        attente=Attente(gain_perdu=trois[1].gain_an, echeances=[
            EcheanceProche(cle=p.cle, titre=p.titre, le=p.echeance, chiffre=p.chiffre, legende=p.legende)
            for p in sorted(proches, key=lambda p: p.echeance)]),
        suppose=[
            f"Le plan garde {MOIS_DE_PRECAUTION} mois de revenus de côté.",
            "Les rendements supplémentaires sont des hypothèses, jamais garantis.",
            "L'épargne disponible comprend l'assurance-vie, souvent déjà exonérée au décès : à regarder avant de donner.",
            "Les droits de succession supposent un partage égal entre les parents, puis entre les enfants, "
            "et un donateur qui vit encore quinze ans.",
        ])
