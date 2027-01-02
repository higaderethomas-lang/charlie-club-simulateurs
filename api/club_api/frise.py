"""La frise de vie d'un foyer : ses grandes dates, et son patrimoine année par année.

Tout s'écrit en euros d'aujourd'hui : les revenus et les dépenses ne montent pas, et les rendements
s'entendent une fois l'inflation retirée. Le moteur de projection fait le calcul ; ce module lui
donne le budget de chaque année. Chaque hypothèse est rendue avec le résultat, et se change.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from calculateurs_charlie.boite_a_outils.amortissement import mensualite_annuite
from calculateurs_charlie.boite_a_outils.montants import eur
from calculateurs_charlie.boite_a_outils.projection import (
    HORIZON_MAX_ANS,
    ActifProjete,
    FluxProjete,
    PretProjete,
    projeter_patrimoine,
)
from calculateurs_charlie.fiscalite.bareme_usufruit import part_nue_propriete_pct
from calculateurs_charlie.fiscalite.droits_succession import ABATTEMENT_990I
from calculateurs_charlie.fiscalite.frais_professionnels import (
    deduire_frais_professionnels,
    millesimes_frais_professionnels,
)
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu, nombre_de_parts
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux
from calculateurs_charlie.fiscalite.rente_viagere import abattement_pension

from .fiche_v1 import FicheV1
from .plans import Plan, plans
from .regles.socle import Effets
from .foyer import Foyer, Personne, age, anniversaire, lire_foyer

AGE_FINAL = 90
AGE_TAUX_PLEIN = 67  # l'âge du taux plein automatique, quels que soient les trimestres
AGE_DEPART_MIN, AGE_DEPART_MAX = 60, 72
MAJORITE = 18
# Un étudiant de moins de 25 ans au 1er janvier peut rester rattaché au foyer (art. 6, 3 du CGI).
AGE_FIN_RATTACHEMENT = 25
# Ordre de grandeur : la décote comme la surcote valent 1,25 % par trimestre au régime général.
ECART_PAR_ANNEE = 0.05
_TAUX_DETTES, _DUREE_DETTES = 2.0, 15
# Sortir le PER en dix fois : un étalement courant, pour ne pas tout imposer la même année.
ANS_DE_SORTIE_DU_PER = 10


class Hypotheses(BaseModel):
    """Ce que le conseiller règle. Une hypothèse absente prend sa valeur proposée."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [
        {"depart_client": 64, "rendement_pct": 2}]})

    depart_client: int | None = Field(default=None, ge=AGE_DEPART_MIN, le=AGE_DEPART_MAX)
    depart_conjoint: int | None = Field(default=None, ge=AGE_DEPART_MIN, le=AGE_DEPART_MAX)
    pension_client: float | None = Field(default=None, ge=0, le=100_000, description="Par mois.")
    pension_conjoint: float | None = Field(default=None, ge=0, le=100_000, description="Par mois.")
    depenses: float | None = Field(default=None, ge=0, le=1_000_000, description="Par mois, hors impôt et crédits.")
    depenses_retraite_pct: float | None = Field(default=None, ge=0, le=200)
    rendement_pct: float | None = Field(default=None, ge=-5, le=10, description="Inflation retirée.")
    immobilier_pct: float | None = Field(default=None, ge=-5, le=10, description="Inflation retirée.")
    fin_etudes: int | None = Field(default=None, ge=18, le=30)
    cout_etudes: float | None = Field(default=None, ge=0, le=100_000, description="Par an et par enfant.")
    fin_dettes: int | None = Field(default=None, ge=2000, le=2100)
    plan: Literal[1, 2, 3] | None = Field(
        default=None, description="Trace aussi la courbe avec ce plan : 1 prudent, 2 équilibré, 3 ambitieux.")
    retenues_seules: bool = Field(default=False, description="Le plan ne prend que les pistes retenues.")


class Levier(BaseModel):
    """Un curseur à montrer."""

    cle: str
    libelle: str
    valeur: float
    minimum: float
    maximum: float
    pas: float
    unite: Literal["€", "%", "ans", "année"]
    propose: bool = Field(description="Vrai si la fiche ne donne pas la valeur : elle est à vérifier.")
    aide: str = ""


class EvenementDeVie(BaseModel):
    date: date
    titre: str
    detail: str
    genre: Literal["famille", "retraite", "credit", "transmission"]
    age: int | None = Field(description="L'âge du client à cette date.")


class AvecLePlan(BaseModel):
    """La même frise, une fois le plan appliqué."""

    net: list[float] = Field(description="Le patrimoine net du foyer.")
    donne: float = Field(description="Le capital donné aux enfants la première année.")
    famille: list[float] = Field(description="Le patrimoine net et le capital donné, avec ses gains.")
    epargne: list[float]
    lecture: list[str]
    hypotheses: list[str]


class Frise(BaseModel):
    leviers: list[Levier]
    evenements: list[EvenementDeVie]
    annees: list[int]
    ages: list[int | None] = Field(description="L'âge du client, au 31 décembre.")
    net: list[float]
    immobilier: list[float]
    epargne: list[float]
    dettes: list[float]
    revenus: list[float]
    depenses: list[float] = Field(description="Dépenses, impôts, études et crédits de l'année.")
    lecture: list[str]
    hypotheses: list[str]
    alertes: list[str]
    plan: AvecLePlan | None = Field(default=None, description="Présent si la demande nomme un plan.")


class RefusDeFrise(BaseModel):
    """La fiche ne suffit pas à tracer la frise."""

    refus: str


class FriseImpossible(Exception):
    """La fiche ne suffit pas. `args[0]` dit pourquoi, en français."""


def frise(fiche: FicheV1, voulues: Hypotheses, *, jour: date) -> Frise:
    f = lire_foyer(fiche)
    if f.client.naissance is None:
        raise FriseImpossible("Il manque la date de naissance du client.")
    if not any(p.activite or p.pension for p in f.personnes):
        raise FriseImpossible("Il manque les revenus du foyer.")
    if f.patrimoine_net == 0 and not f.connait("patrimoine_financier"):
        raise FriseImpossible("Il manque le patrimoine du foyer.")
    sortie = _Frise(fiche, f, voulues, jour)
    rendue = sortie.rendre()
    if voulues.plan:
        dresses = plans(fiche, jour=jour, retenues_seules=voulues.retenues_seules)
        rendue.plan = sortie.avec(dresses.plans[voulues.plan - 1], rendue)
    return rendue


class _Frise:
    def __init__(self, fiche: FicheV1, f: Foyer, voulues: Hypotheses, jour: date):
        self.fiche, self.f, self.v, self.jour = fiche, f, voulues, jour
        self.effets: list[Effets] = []  # le plan appliqué ; vide : la situation d'aujourd'hui
        self.debut = jour.year
        self.horizon = max(5, min(HORIZON_MAX_ANS, AGE_FINAL - (self.debut - f.client.naissance.year)))
        self.leviers: list[Levier] = []
        self.bareme = max(millesimes_frais_professionnels())
        self.departs = {i: self._depart(i, p) for i, p in enumerate(f.personnes)}
        self.pensions = {i: self._pension(i, p) for i, p in enumerate(f.personnes)}
        self._dettes()
        self.fin_etudes = int(self._levier(
            "fin_etudes", "Fin des études des enfants", 23, 18, 28, 1, "ans", montrer=bool(f.naissances_enfants)))
        self.cout_etudes = self._levier(
            "cout_etudes", "Coût des études, par an et par enfant", 6000, 0, 20_000, 500, "€",
            montrer=any(age(n, jour) < self.fin_etudes for n in f.naissances_enfants),
            aide="Logement, inscription et vie courante, à partir de 18 ans.")
        self._depenses()
        self.rendement = self._levier(
            "rendement_pct", "Rendement de l'épargne, inflation retirée", 1, -2, 6, 0.25, "%")
        self.immobilier = self._levier(
            "immobilier_pct", "Hausse de l'immobilier, inflation retirée", 0, -3, 4, 0.25, "%",
            montrer=f.montant("patrimoine_immobilier") > 0)

    # --- Les hypothèses

    def _levier(self, cle: str, libelle: str, defaut: float, minimum: float, maximum: float, pas: float,
                unite: str, *, montrer: bool = True, aide: str = "", propose: bool = True) -> float:
        voulue = getattr(self.v, cle)
        valeur = defaut if voulue is None else voulue
        if montrer:
            self.leviers.append(Levier(
                cle=cle, libelle=libelle, valeur=valeur, minimum=min(minimum, valeur),
                maximum=max(maximum, valeur), pas=pas, unite=unite, aide=aide,
                propose=propose and voulue is None))
        return valeur

    def _nom(self, rang: int) -> str:
        return self.f.client.nom if rang == 0 else "le conjoint"

    def _depart(self, rang: int, p: Personne) -> int | None:
        """L'année du départ, ou None : déjà retraité, sans activité ou âge inconnu."""
        if p.naissance is None or not p.active or p.activite <= 0:
            return None
        actuel = p.age(self.jour)
        ans = self._levier(
            f"depart_{'conjoint' if rang else 'client'}", f"Départ à la retraite : {self._nom(rang)}",
            max(AGE_TAUX_PLEIN, min(actuel + 1, AGE_DEPART_MAX)), max(AGE_DEPART_MIN, min(actuel + 1, AGE_DEPART_MAX)),
            AGE_DEPART_MAX, 1, "ans", aide="67 ans : le taux plein sans condition de trimestres.")
        return max(self.debut + 1, p.naissance.year + int(ans))

    def _pension(self, rang: int, p: Personne) -> float:
        """La pension annuelle, une fois parti."""
        annee = self.departs[rang]
        if annee is None:
            return p.pension
        connue = self.f.montant("pension_estimee_conjoint" if rang else "pension_estimee")
        proposee = connue or round(p.activite * 0.5 / 12 / 50) * 50
        mois = self._levier(
            f"pension_{'conjoint' if rang else 'client'}", f"Pension par mois à 67 ans : {self._nom(rang)}",
            proposee, 0, max(1000, proposee * 2), 50, "€", propose=not connue,
            aide="" if connue else "La moitié du revenu actuel, faute de relevé de carrière. Le diagnostic retraite la précise.")
        ecart = annee - p.naissance.year - AGE_TAUX_PLEIN
        return p.pension + mois * 12 * max(0.0, 1 + ECART_PAR_ANNEE * ecart)

    def _dettes(self) -> None:
        self.taux_suppose = False
        self.dettes, self.fin_dettes, self.mensualite = self.f.montant("dettes"), self.debut, 0.0
        self.prets: list[PretProjete] = []
        if self.dettes <= 0:
            return
        decrits = [e for e in self.fiche.elements if e.genre == "credit" and e.total > 0]
        complets = decrits and all(e.jour("fin") and e.jour("fin").year > self.debut and e.lire("taux") is not None for e in decrits)
        if complets and abs(sum(e.total for e in decrits) - self.dettes) < 1:
            for e in decrits:
                mois = (e.jour("fin").year - self.debut) * 12 + 12
                self.prets.append(PretProjete(e.nom, e.total, e.montant("taux"), date_fin=date(e.jour("fin").year, 12, 31)))
                self.mensualite += mensualite_annuite(e.total, e.montant("taux"), mois - 12)
            self.fin_dettes = max(e.jour("fin").year for e in decrits)
            return
        fin = int(self._levier(
            "fin_dettes", "Fin des crédits", self.debut + _DUREE_DETTES, self.debut + 1, self.debut + 25, 1, "année",
            aide="Quinze ans et un taux de 2 % proposés : à remplacer par les tableaux de remboursement."))
        self.fin_dettes = max(self.debut + 1, fin)
        self.mensualite = mensualite_annuite(self.dettes, _TAUX_DETTES, (self.fin_dettes - self.debut) * 12)
        self.prets = [PretProjete("Crédits", self.dettes, _TAUX_DETTES, date_fin=date(self.fin_dettes, 12, 31))]
        self.taux_suppose = True

    def _depenses(self) -> None:
        reste = (self._revenus(self.debut) - self._impot(self.debut)) / 12 - self.mensualite
        epargne = self.f.montant("epargne_mensuelle")
        proposees = max(0, round((reste - epargne if epargne else reste * 0.85) / 50) * 50)
        self.depenses = self._levier(
            "depenses", "Dépenses du foyer par mois", proposees, 0, max(2000, round(reste * 1.5 / 500) * 500), 50, "€",
            aide="Ce qui reste une fois l'impôt, les crédits et l'épargne du mois payés." if epargne else
            "85 % de ce qui reste une fois l'impôt et les crédits payés, faute de budget détaillé.")
        self.depenses_retraite = self._levier(
            "depenses_retraite_pct", "Dépenses à la retraite, en part d'aujourd'hui", 90, 50, 130, 5, "%",
            montrer=any(self.departs.values()))

    # --- Le budget d'une année

    def _parti(self, rang: int, annee: int) -> bool:
        depart = self.departs[rang]
        return depart is not None and annee >= depart

    def _revenus(self, annee: int) -> float:
        return self._activites(annee) + self._pensions(annee) + self._autres()

    def _activites(self, annee: int) -> float:
        return sum(p.activite for i, p in enumerate(self.f.personnes) if not self._parti(i, annee))

    def _pensions(self, annee: int) -> float:
        return sum(self.pensions[i] if self._parti(i, annee) else p.pension
                   for i, p in enumerate(self.f.personnes))

    def _autres(self) -> float:
        return max(0.0, self.f.montant("revenu_foncier_net"))

    def _enfants_a_charge(self, annee: int) -> int:
        if len(self.f.naissances_enfants) < self.f.a_charge:
            return self.f.a_charge  # sans toutes les dates, on ne sait pas quand ils partent
        return sum(annee - n.year <= min(self.fin_etudes, AGE_FIN_RATTACHEMENT) for n in self.f.naissances_enfants)

    def _impot(self, annee: int) -> float:
        """L'impôt sur le revenu et les prélèvements sur les loyers, au dernier barème connu."""
        base = self._autres()
        for i, p in enumerate(self.f.personnes):
            if self._parti(i, annee) or p.activite <= 0:
                continue
            salaire = p.activite - (self.f.montant("revenu_independant") if i == 0 else 0.0)
            net = deduire_frais_professionnels(revenu=max(0.0, salaire), annee_revenus=self.bareme)
            base += (net.revenu_net if salaire > 0 else 0.0) + (p.activite - max(0.0, salaire))
        pensions = self._pensions(annee)
        base += pensions - min(pensions * 0.10, (abattement_pension(self.bareme) or (0.0, 0.0))[0])
        base = max(0.0, base - self._deduction(annee) + self._sortie_du_per(annee))
        situation = "couple" if self.f.commun else "celibataire"
        r = calculer_impot_revenu(
            revenu_imposable=round(base, 2), annee_revenus=self.bareme, situation=situation,
            nombre_parts=nombre_de_parts(situation=situation, enfants=self._enfants_a_charge(annee)))
        sociaux = self._autres() * (taux_prelevements_sociaux(self.bareme, "revenus_fonciers") or 0.0) / 100
        return (r.impot_du if r else 0.0) + sociaux

    # --- Le plan

    def _fin_des_versements(self) -> int:
        """La dernière année où un versement sur un PER se déduit : avant le départ, et avant 70 ans."""
        fins = [self.departs[i] - 1 if self.departs[i] else self.debut + 1 for i in self.departs]
        return min(max(fins), self.f.client.naissance.year + 69)

    def _deduction(self, annee: int) -> float:
        verse = self.debut < annee <= self._fin_des_versements()
        rang = annee - self.debut
        charges = sum(e.charge for e in self.effets if rang > 0 and (e.pendant is None or rang <= e.pendant))
        return charges + (sum(e.deduction for e in self.effets) if verse else 0.0)

    def _sortie_du_per(self, annee: int) -> float:
        """Les sommes déduites, imposées par dixièmes à partir de l'année qui suit le dernier versement."""
        fin = self._fin_des_versements()
        total = sum(e.deduction for e in self.effets) * max(0, fin - self.debut)
        return total / ANS_DE_SORTIE_DU_PER if fin < annee <= fin + ANS_DE_SORTIE_DU_PER else 0.0

    def _gains(self, annee: int) -> float:
        rang = annee - self.debut
        durables = sum(e.impot_an + e.revenu_an for e in self.effets if e.pendant is None or rang <= e.pendant)
        return durables + (sum(e.gain_unique for e in self.effets) if rang == 1 else 0.0)

    def avec(self, plan: Plan, sans: Frise) -> AvecLePlan:
        self.effets = effets = [x.solution.effets for x in plan.retenues]
        titres = min(sum(e.titres_donnes for e in effets), self.f.montant("patrimoine_professionnel"))
        en_biens = sum(e.donne for e in effets)
        libre = max(0.0, self.f.montant("patrimoine_financier") - self.depenses * 6)
        en_argent = min(en_biens, libre)
        immobilier = en_biens - en_argent
        donne = en_biens + titres
        r = self._projeter(en_argent, immobilier=immobilier, professionnel=titres)
        toutes = (r.depart, *r.annees)
        net = [a.patrimoine_net for a in toutes]
        # Le départ de la courbe est la situation d'aujourd'hui, avant toute donation.
        def des_enfants(ans: int) -> float:
            return (en_argent * (1 + self.rendement / 100) ** ans
                    + immobilier * (1 + self.immobilier / 100) ** ans + titres)
        famille = [sans.net[0], *(round(n + des_enfants(i), 2) for i, n in enumerate(net[1:], 1))]
        ecart = famille[-1] - sans.net[-1]
        verse = sum(e.deduction for e in effets)
        fin = self._fin_des_versements()
        return AvecLePlan(
            net=[sans.net[0], *net[1:]], donne=donne, famille=famille,
            epargne=[sans.epargne[0], *(a.tresorerie for a in toutes[1:])],
            lecture=[
                f"En {sans.annees[-1]}, le patrimoine de la famille serait de {eur(famille[-1])} avec le plan, et de "
                f"{eur(sans.net[-1])} sans rien faire : {eur(abs(ecart))} {'de plus' if ecart >= 0 else 'de moins'}.",
                *([f"Les enfants auraient déjà reçu {eur(donne)}."] if donne else []),
                *([f"À la succession, les droits estimés aujourd'hui passeraient de {eur(plan.droits_avant)} à "
                   f"{eur(plan.droits_apres)}. Cette courbe ne les compte pas."]
                  if plan.droits_avant and plan.droits_apres is not None and plan.droits_apres < plan.droits_avant else [])],
            hypotheses=[
                *([f"{eur(verse)} sont versés chaque année sur un PER jusqu'en {fin}, puis imposés par dixièmes à la sortie."]
                  if verse else []),
                *([f"{eur(donne)} sont donnés dès la première année"
                   + (f", dont {eur(immobilier)} en immobilier" if immobilier > 0 else "")
                   + (f", dont {eur(titres)} en titres de société." if titres else ".")] if donne else []),
                *(["Le capital donné continue de rapporter comme celui du foyer."] if donne else []),
                "Les gains d'une piste s'arrêtent avec elle : fin du crédit, départ à la retraite, fin des études.",
            ])

    def _etudes(self, annee: int) -> float:
        return self.cout_etudes * sum(
            MAJORITE <= annee - n.year < self.fin_etudes for n in self.f.naissances_enfants)

    def _train_de_vie(self, annee: int) -> float:
        actifs = [i for i, d in self.departs.items() if d is not None]
        retraites = bool(actifs) and all(self._parti(i, annee) for i in actifs)
        return self.depenses * 12 * (self.depenses_retraite / 100 if retraites else 1)

    # --- Le résultat

    def _projeter(self, retire: float = 0.0, **retires: float):
        """La projection, moins ce qui est donné : l'épargne, et des biens par leur clé."""
        f, flux = self.f, []
        for annee in range(self.debut + 1, self.debut + self.horizon + 1):
            bornes = {"annee_debut": annee, "annee_fin": annee}
            flux.append(FluxProjete("Revenus", "revenu", self._revenus(annee), **bornes))
            if (gains := self._gains(annee)):
                flux.append(FluxProjete("Gains du plan", "revenu", gains, **bornes))
            flux.append(FluxProjete(
                "Dépenses", "depense", self._train_de_vie(annee) + self._impot(annee) + self._etudes(annee), **bornes))
        actifs = [
            ActifProjete(cle, libelle, classe, max(0.0, f.montant(champ) - retires.get(cle, 0)), taux)
            for cle, libelle, classe, champ, taux in (
                ("immobilier", "Immobilier", "immobilier", "patrimoine_immobilier", self.immobilier),
                ("professionnel", "Entreprise", "professionnel", "patrimoine_professionnel", 0.0))
            if f.montant(champ) > 0]
        # L'épargne est un seul pot : ce que le budget laisse y entre, ce qui manque en sort.
        r = projeter_patrimoine(
            jour=self.jour, horizon_ans=self.horizon, actifs=actifs, flux=flux,
            prets=self.prets, tresorerie_initiale=f.montant("patrimoine_financier") - retire, taux_tresorerie_pct=self.rendement)
        if r is None:
            raise FriseImpossible("La projection n'aboutit pas avec ces valeurs.")
        return r

    def rendre(self) -> Frise:
        f, r = self.f, self._projeter()
        toutes = (r.depart, *r.annees)
        epuisee = next((a.annee for a in toutes if a.tresorerie < 0), None)
        return Frise(
            leviers=self.leviers, evenements=self._evenements(), annees=[a.annee for a in toutes],
            ages=[a.annee - f.client.naissance.year for a in toutes],
            net=[a.patrimoine_net for a in toutes],
            immobilier=[a.actifs_par_classe["immobilier"] + a.actifs_par_classe["professionnel"] for a in toutes],
            epargne=[a.tresorerie for a in toutes], dettes=[a.capital_restant_du for a in toutes],
            revenus=[round(self._revenus(self.debut), 2), *(a.revenus for a in r.annees)],
            depenses=[round(self._train_de_vie(self.debut) + self._impot(self.debut) + self._etudes(self.debut)
                            + self.mensualite * 12, 2),
                      *(round(a.depenses + a.echeances_prets, 2) for a in r.annees)],
            lecture=self._lecture(toutes, epuisee), hypotheses=self._hypotheses(),
            alertes=[] if epuisee is None else [
                f"L'épargne est épuisée en {epuisee}, quand {f.client.nom} a "
                f"{epuisee - f.client.naissance.year} ans : il faudrait dépenser moins, partir plus tard ou "
                "vendre un bien."])

    def _lecture(self, annees, epuisee: int | None) -> list[str]:
        derniere = annees[-1]
        phrases = []
        depart = self.departs[0]
        a_la_retraite = next((a for a in annees if a.annee == depart), None)
        if a_la_retraite is not None:
            phrases.append(
                f"En {depart}, au départ de {self.f.client.nom}, le patrimoine net serait de "
                f"{eur(a_la_retraite.patrimoine_net)}, dont {eur(max(0, a_la_retraite.tresorerie))} d'épargne.")
        if epuisee is None:
            phrases.append(
                f"En {derniere.annee}, à {derniere.annee - self.f.client.naissance.year} ans, il resterait "
                f"{eur(derniere.patrimoine_net)}, dont {eur(derniere.tresorerie)} d'épargne.")
        return phrases

    def _hypotheses(self) -> list[str]:
        f = self.f
        return [
            "Tout est en euros d'aujourd'hui : revenus et dépenses constants, rendements inflation retirée.",
            f"Les revenus de la fiche sont ceux perçus. L'impôt suit le barème des revenus {self.bareme}, chaque année.",
            "La pension change de 5 % par année d'écart avec 67 ans, un ordre de grandeur de la décote et de la surcote.",
            *(["L'année d'un départ est comptée entière à la retraite."] if any(self.departs.values()) else []),
            "Les gains de l'épargne ne supportent ni impôt ni prélèvements sociaux : le rendement s'entend net.",
            *([f"Les dettes sont remboursées au taux de 2 %, soit {eur(self.mensualite)} par mois jusqu'en {self.fin_dettes}."]
              if self.taux_suppose else [f"Les crédits suivent leur taux et leur date de fin, soit {eur(self.mensualite)} par mois "
                                         f"aujourd'hui, jusqu'en {self.fin_dettes}."] if self.dettes > 0 else []),
            *(["Une entreprise garde sa valeur, sans cession."] if f.montant("patrimoine_professionnel") > 0 else []),
            *(["Il manque des dates de naissance d'enfants : ils restent à charge sur toute la durée."]
              if len(f.naissances_enfants) < f.a_charge else []),
            *(["Les revenus du conjoint ne sont pas comptés : le couple ne déclare pas ses revenus ensemble."]
              if f.couple and not f.commun else []),
            "Les deux membres du couple vivent jusqu'au bout de la frise." if f.couple else
            "Le client vit jusqu'au bout de la frise.",
        ]

    def _evenements(self) -> list[EvenementDeVie]:
        lus: list[tuple[date, str, str, str]] = []
        for i, p in enumerate(self.f.personnes):
            nom = self._nom(i)
            grand = nom[:1].upper() + nom[1:]
            if self.departs[i] is not None:
                jour = max(anniversaire(p.naissance, self.departs[i] - p.naissance.year), self.jour)
                lus.append((jour, f"Retraite : {nom}", f"À {self.departs[i] - p.naissance.year} ans, "
                            f"{eur(self.pensions[i] / 12)} de pension par mois.", "retraite"))
            if p.naissance is not None:
                lus.append((anniversaire(p.naissance, 70), f"{grand} a 70 ans",
                            f"Après cette date, un versement sur l'assurance-vie perd l'abattement de "
                            f"{eur(ABATTEMENT_990I)} par bénéficiaire, et un versement sur un PER ne se déduit plus.", "transmission"))
                if self.f.enfants:
                    for palier in (61, 71, 81):
                        avant, apres = part_nue_propriete_pct(palier - 1), part_nue_propriete_pct(palier)
                        lus.append((anniversaire(p.naissance, palier), f"{grand} a {palier} ans",
                                    f"Une nue-propriété donnée compte désormais pour {apres:.0f} % du bien, au "
                                    f"lieu de {avant:.0f} %.", "transmission"))
        for rang, n in enumerate(self.f.naissances_enfants, start=1):
            qui = f"Enfant {rang}" if len(self.f.naissances_enfants) > 1 else "L'enfant"
            lus.append((anniversaire(n, MAJORITE), f"{qui} a 18 ans", "Études, et choix du rattachement fiscal.",
                        "famille"))
            lus.append((anniversaire(n, self.fin_etudes), f"{qui} finit ses études",
                        "Il ne compte plus dans le quotient familial ni dans les dépenses.", "famille"))
        for pret in self.prets:
            seul = len(self.prets) == 1
            lus.append((pret.date_fin, "Fin des crédits" if seul else f"Fin du crédit : {pret.libelle}",
                        f"{eur(self.mensualite)} de moins à payer chaque mois." if seul else
                        f"{eur(pret.capital_restant)} restent à rembourser aujourd'hui.", "credit"))
        fin = date(self.debut + self.horizon, 12, 31)
        return [
            EvenementDeVie(date=j, titre=t, detail=d, genre=g, age=age(self.f.client.naissance, j))
            for j, t, d, g in sorted(lus) if self.jour <= j <= fin]
