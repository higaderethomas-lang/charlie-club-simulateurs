"""La projection du patrimoine, année par année : un calcul sous hypothèses AFFICHÉES.

CE N'EST PAS UNE PRÉVISION. Aucun taux n'est proposé par le moteur : le rendement d'un actif,
l'indexation d'un revenu, la hausse des dépenses sont des HYPOTHÈSES saisies, rendues avec le
résultat. Un taux absent vaut zéro, et zéro s'affiche comme une hypothèse.

L'IMPÔT SUR LE REVENU SE RECALCULE CHAQUE ANNÉE QUAND LE REVENU IMPOSABLE EST SAISI. Le moteur est
celui du calculateur d'impôt (`fiscalite.impot_revenu.calculer_impot_revenu` : barème, quotient
familial, décote, réfaction outre-mer), appelé une fois par année projetée sur le revenu imposable
de l'année. LE BARÈME EST CELUI DU MILLÉSIME quand sa loi de finances est connue ; au-delà, le
DERNIER CONNU, tel quel, sans revaloriser ses tranches - un barème ne s'extrapole pas (règle de
`fiscalite.bareme_ir`), il se reporte, et le report se dit : en hypothèse, et année par année dans
le tableau du budget. À revenus indexés, des tranches figées majorent l'impôt : l'erreur va dans
le sens prudent, et elle est écrite. Sans revenu imposable saisi, l'impôt reste une dépense
déclarée. Les autres impôts (IFI, taxes foncières) restent déclarés, et une cession verse son prix
entier, sans impôt sur la plus-value.

DES DÉPENSES NON RENSEIGNÉES NE SONT PAS DES DÉPENSES NULLES. Le train de vie n'est sur aucune
pièce. Sans dépenses saisies, la projection ne place pas l'excédent du budget : elle le suppose
dépensé, seule l'épargne programmée s'accumule, un déficit reste un déficit, et l'hypothèse se dit
en tête. Une dépense saisie, zéro compris, est une réponse : l'excédent se place alors en
trésorerie.

LES CONVENTIONS :

- LE POINT DE DÉPART est la situation du jour de l'étude, retenue comme situation de fin de
  l'année de départ. Chaque année projetée est une année civile entière.
- LA CAPITALISATION est mensuelle, au taux équivalent, versement en début de mois : ce sont les
  conventions de `epargne`, un actif seul projeté ici rend le même capital que ce calculateur.
- UN MONTANT DE FLUX est exprimé en euros de l'année de départ et indexé chaque année, y compris
  avant sa date de début : une pension de 2 000 EUR qui commence dans dix ans vaut 2 000 EUR
  d'aujourd'hui.
- UN ÉVÉNEMENT tombe au 1er janvier de son année.
- LA TRÉSORERIE reçoit le solde du budget (revenus moins dépenses, échéances de prêt et versements
  programmés), mois par mois. Elle peut devenir négative : c'est un signal, rendu en alerte, pas
  une erreur de calcul.
- LE PASSIF est le capital restant dû au 31 décembre, prêt par prêt, déroulé au taux proportionnel
  comme dans `amortissement`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date

from calculateurs_charlie.boite_a_outils.amortissement import mensualite_annuite
from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur
from calculateurs_charlie.fiscalite.impot_revenu import (
    DOMICILES,
    calculer_impot_revenu,
    millesimes_impot,
    nombre_de_parts,
)

HORIZON_MAX_ANS = 40
HORIZON_PAR_DEFAUT_ANS = 10
# Les années du formulaire qu'un horizon par défaut doit couvrir.
_ANNEES_DU_FORMULAIRE = (
    "annee_retraite", "apport_annee", "depense_annee", "cession_pro_annee", "acquisition_annee",
)
CLASSES = ("immobilier", "financier", "professionnel", "autres")
LIBELLE_CLASSE = {
    "immobilier": "Immobilier",
    "financier": "Financier",
    "professionnel": "Professionnel",
    "autres": "Autres actifs",
}
SENS = ("revenu", "depense")
NATURES_EVENEMENT = ("apport", "depense", "cession", "acquisition", "versement")
_ECHEANCES_PAR_AN = {"mensuelle": 12, "trimestrielle": 4, "semestrielle": 2, "annuelle": 1}


@dataclass(frozen=True)
class ActifProjete:
    cle: str
    libelle: str
    classe: str
    valeur: float
    taux_pct: float = 0.0
    # Versement programmé, par an, prélevé sur la trésorerie.
    versement_annuel: float = 0.0
    # Dernière année de versement, comprise. None : jusqu'au bout de l'horizon.
    fin_versements: int | None = None


@dataclass(frozen=True)
class FluxProjete:
    libelle: str
    sens: str  # "revenu" | "depense"
    montant_annuel: float
    indexation_pct: float = 0.0
    # Première et dernière années où le flux existe, comprises. None : sans borne.
    annee_debut: int | None = None
    annee_fin: int | None = None


@dataclass(frozen=True)
class PretProjete:
    libelle: str
    capital_restant: float
    taux_annuel_pct: float
    # Montant d'UNE échéance hors assurance. Absent : annuité constante jusqu'au terme.
    echeance: float | None = None
    assurance_par_echeance: float = 0.0
    date_fin: date | None = None
    periodicite: str = "mensuelle"
    in_fine: bool = False
    # UNE DETTE ENTRE ÉPOUX : le prêteur est l'autre membre du couple. Sa créance sur le
    # conjoint suit le capital restant dû chaque année, à l'actif financier ; ses échéances
    # passent d'un membre à l'autre, elles ne sortent pas de la trésorerie.
    entre_epoux: bool = False


@dataclass(frozen=True)
class Evenement:
    annee: int
    nature: str  # une valeur de NATURES_EVENEMENT
    libelle: str
    montant: float = 0.0
    # Pour une cession ou un versement : la clé de l'actif concerné.
    actif: str | None = None
    # Pour une acquisition : l'actif créé, et le prêt qui la finance s'il y en a un.
    classe: str = "autres"
    taux_pct: float = 0.0
    emprunt: float = 0.0
    emprunt_taux_pct: float = 0.0
    emprunt_duree_ans: int = 0


@dataclass(frozen=True)
class ImpotProjete:
    """Ce qu'il faut pour refaire l'impôt sur le revenu de chaque année projetée.

    Montants en euros de l'année de départ, indexés comme les revenus. Le foyer est
    constant sur l'horizon (situation, parts, domicile). À partir de `annee_retraite`, le
    revenu imposable de retraite remplace celui d'activité."""

    revenu_imposable: float
    situation: str
    nombre_parts: float
    domicile: str | None = None
    indexation_pct: float = 0.0
    annee_retraite: int | None = None
    revenu_imposable_retraite: float | None = None
    # Comment le revenu imposable de retraite a été obtenu, quand il n'est pas saisi : la
    # phrase de l'hypothèse (cf. `projeter_depuis_formulaire`).
    retraite_estimee: str | None = None


@dataclass(frozen=True)
class AnneeProjetee:
    annee: int
    actifs_par_classe: dict[str, float]
    tresorerie: float
    patrimoine_brut: float
    # Le capital restant dû des prêts, seul. `passif` y ajoute une trésorerie négative,
    # qui est une dette de fait : les deux se lisent séparément.
    capital_restant_du: float
    passif: float
    patrimoine_net: float
    revenus: float
    depenses: float
    echeances_prets: float
    versements: float
    solde_budget: float
    evenements: tuple[str, ...] = field(default=())
    # L'excédent du budget que la trésorerie n'a PAS reçu, faute de dépenses renseignées :
    # la projection le suppose dépensé (cf. l'en-tête du module).
    excedent_non_place: float = 0.0
    # L'impôt sur le revenu recalculé de l'année (zéro sans revenu imposable saisi), le
    # revenu sur lequel il porte, et le millésime du barème appliqué : celui de l'année,
    # ou le dernier connu quand sa loi de finances n'existe pas encore.
    impot_revenu: float = 0.0
    revenu_imposable: float | None = None
    bareme_impot: int | None = None

    @property
    def bareme_reporte(self) -> bool:
        return self.bareme_impot is not None and self.bareme_impot != self.annee


@dataclass(frozen=True)
class ResultatProjection:
    annee_depart: int
    horizon_ans: int
    depart: AnneeProjetee
    annees: tuple[AnneeProjetee, ...]
    hypotheses: tuple[str, ...]
    alertes: tuple[str, ...]
    # Faux : aucune dépense n'est saisie, l'excédent du budget n'est pas placé.
    depenses_renseignees: bool = True
    # Vrai : l'impôt sur le revenu est recalculé chaque année (`ImpotProjete`).
    impot_recalcule: bool = False

    @property
    def fin(self) -> AnneeProjetee:
        return self.annees[-1]


# --- État mutable du déroulé ------------------------------------------------------


@dataclass
class _Actif:
    cle: str
    libelle: str
    classe: str
    valeur: float
    taux_mensuel: float
    versement_annuel: float
    fin_versements: int | None


@dataclass
class _Pret:
    libelle: str
    capital: float
    taux_annuel_pct: float
    echeance: float
    assurance: float
    fin: date | None
    par_an: int
    in_fine: bool
    entre_epoux: bool = False


def _taux_mensuel(taux_annuel_pct: float) -> float:
    return (1.0 + taux_annuel_pct / 100.0) ** (1.0 / 12.0) - 1.0


def _pct(n: float) -> str:
    texte = f"{n:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return f"{texte} %"


def _valider_actif(a: ActifProjete) -> bool:
    return (
        bool(a.cle)
        and a.classe in CLASSES
        and a.valeur >= 0
        and a.versement_annuel >= 0
        and a.taux_pct > -100.0
    )


def _valider_flux(f: FluxProjete) -> bool:
    if f.sens not in SENS or f.montant_annuel < 0 or f.indexation_pct <= -100.0:
        return False
    if f.annee_debut is not None and f.annee_fin is not None and f.annee_fin < f.annee_debut:
        return False
    return True


def _nouveau_pret(p: PretProjete, depart: date) -> _Pret | None:
    par_an = _ECHEANCES_PAR_AN.get(p.periodicite)
    if par_an is None or p.capital_restant < 0 or p.taux_annuel_pct < 0:
        return None
    if p.assurance_par_echeance < 0:
        return None
    echeance = p.echeance
    if p.in_fine:
        if p.date_fin is None:
            return None
        if echeance is None:
            echeance = p.capital_restant * p.taux_annuel_pct / 100.0 / par_an
    elif echeance is None or echeance <= 0:
        if p.date_fin is None or p.date_fin <= depart:
            return None
        mois = (p.date_fin.year - depart.year) * 12 + (p.date_fin.month - depart.month)
        periodes = max(1, mois // (12 // par_an))
        echeance = mensualite_annuite(
            p.capital_restant, p.taux_annuel_pct * 12.0 / par_an, periodes
        )
    return _Pret(
        libelle=p.libelle,
        capital=float(p.capital_restant),
        taux_annuel_pct=p.taux_annuel_pct,
        echeance=float(echeance),
        assurance=float(p.assurance_par_echeance),
        fin=p.date_fin,
        par_an=par_an,
        in_fine=p.in_fine,
        entre_epoux=p.entre_epoux,
    )


def bareme_de_l_annee(annee: int) -> int | None:
    """Le millésime du barème appliqué aux revenus d'une année : le sien s'il est connu,
    sinon le dernier connu avant elle ; None avant le premier millésime chargé."""
    connus = [a for a in millesimes_impot() if a <= annee]
    return max(connus) if connus else None


def _impot_de_l_annee(i: ImpotProjete, annee: int, annee_depart: int):
    """(revenu imposable, impôt dû, millésime du barème) d'une année, ou None."""
    en_retraite = i.annee_retraite is not None and annee >= i.annee_retraite
    base = i.revenu_imposable_retraite if en_retraite else i.revenu_imposable
    if base is None:
        return None
    revenu = base * (1.0 + i.indexation_pct / 100.0) ** (annee - annee_depart)
    bareme = bareme_de_l_annee(annee)
    r = calculer_impot_revenu(
        revenu_imposable=round(revenu, 2),
        nombre_parts=i.nombre_parts,
        annee_revenus=bareme,
        situation=i.situation,
        domicile=i.domicile,
    )
    if r is None:
        return None
    return revenu, r.impot_du, bareme


def _flux_du_mois(flux: list[FluxProjete], annee: int, annee_depart: int, sens: str) -> float:
    total = 0.0
    for f in flux:
        if f.sens != sens:
            continue
        if f.annee_debut is not None and annee < f.annee_debut:
            continue
        if f.annee_fin is not None and annee > f.annee_fin:
            continue
        total += f.montant_annuel * (1.0 + f.indexation_pct / 100.0) ** (annee - annee_depart)
    return total / 12.0


def projeter_patrimoine(
    *,
    jour: date | None,
    horizon_ans: int | None,
    actifs: list[ActifProjete] | None = None,
    flux: list[FluxProjete] | None = None,
    prets: list[PretProjete] | None = None,
    evenements: list[Evenement] | None = None,
    tresorerie_initiale: float = 0.0,
    taux_tresorerie_pct: float = 0.0,
    depenses_renseignees: bool = True,
    horizon_par_defaut: str | None = None,
    impot: ImpotProjete | None = None,
) -> ResultatProjection | None:
    """Le patrimoine année par année, ou None quand une entrée ne se lit pas.

    None n'est pas un échec : un actif sans classe, un événement qui vise un actif inconnu ou une
    année hors de l'horizon ne se corrigent pas en silence, ils se refusent. Une projection sans
    aucun actif, flux ni prêt ne projette rien. `depenses_renseignees` : faux quand le train de
    vie n'est pas saisi ; l'excédent du budget n'est alors pas placé (cf. l'en-tête du module).
    `horizon_par_defaut` : ce qui a fixé l'horizon quand aucun n'est saisi, dit dans la phrase de
    l'horizon.
    """
    if jour is None or horizon_ans is None:
        return None
    if horizon_ans <= 0 or horizon_ans > HORIZON_MAX_ANS:
        return None
    actifs = list(actifs or [])
    flux = list(flux or [])
    prets = list(prets or [])
    evenements = list(evenements or [])
    if not actifs and not flux and not prets and tresorerie_initiale == 0:
        return None
    if taux_tresorerie_pct <= -100.0:
        return None
    if not all(_valider_actif(a) for a in actifs) or not all(_valider_flux(f) for f in flux):
        return None
    cles = [a.cle for a in actifs]
    if len(cles) != len(set(cles)):
        return None
    if impot is not None and (
        impot.revenu_imposable < 0
        or impot.situation not in ("celibataire", "couple")
        or impot.nombre_parts <= 0
        or (impot.domicile is not None and impot.domicile not in DOMICILES)
        or impot.indexation_pct <= -100.0
        or (impot.annee_retraite is not None and impot.revenu_imposable_retraite is None)
        or (impot.revenu_imposable_retraite is not None and impot.revenu_imposable_retraite < 0)
    ):
        return None

    annee_depart = jour.year
    derniere = annee_depart + horizon_ans
    # Le point de départ : la situation du jour, retenue comme fin de l'année de départ.
    origine = date(annee_depart, 12, 31)

    etat_actifs = [
        _Actif(
            a.cle, a.libelle, a.classe, float(a.valeur), _taux_mensuel(a.taux_pct),
            float(a.versement_annuel), a.fin_versements,
        )
        for a in actifs
    ]
    etat_prets: list[_Pret] = []
    for p in prets:
        pret = _nouveau_pret(p, origine)
        if pret is None:
            return None
        etat_prets.append(pret)

    par_annee: dict[int, list[Evenement]] = {}
    for e in evenements:
        if e.nature not in NATURES_EVENEMENT or e.montant < 0:
            return None
        if e.annee <= annee_depart or e.annee > derniere:
            return None
        if e.nature in ("cession", "versement") and e.actif is None:
            return None
        if e.nature == "acquisition" and (
            e.classe not in CLASSES
            or e.emprunt < 0
            or e.emprunt > e.montant
            or (e.emprunt > 0 and e.emprunt_duree_ans <= 0)
            or e.taux_pct <= -100.0
        ):
            return None
        par_annee.setdefault(e.annee, []).append(e)

    tresorerie = float(tresorerie_initiale)
    taux_treso = _taux_mensuel(taux_tresorerie_pct)
    alertes: list[str] = []
    tresorerie_negative_signalee = False
    sans_amortissement: set[str] = set()

    def photo(annee: int, **flux_annee) -> AnneeProjetee:
        par_classe = {c: 0.0 for c in CLASSES}
        for a in etat_actifs:
            par_classe[a.classe] += a.valeur
        # La créance sur le conjoint, du capital que la dette entre époux doit encore.
        par_classe["financier"] += sum(p.capital for p in etat_prets if p.entre_epoux)
        brut = sum(par_classe.values()) + max(tresorerie, 0.0)
        capital_du = sum(p.capital for p in etat_prets)
        passif = capital_du + max(-tresorerie, 0.0)
        return AnneeProjetee(
            annee=annee,
            actifs_par_classe={c: round(v, 2) for c, v in par_classe.items()},
            tresorerie=round(tresorerie, 2),
            patrimoine_brut=round(brut, 2),
            capital_restant_du=round(capital_du, 2),
            passif=round(passif, 2),
            patrimoine_net=round(brut - passif, 2),
            revenus=round(flux_annee.get("revenus", 0.0), 2),
            depenses=round(flux_annee.get("depenses", 0.0), 2),
            echeances_prets=round(flux_annee.get("echeances", 0.0), 2),
            versements=round(flux_annee.get("versements", 0.0), 2),
            solde_budget=round(flux_annee.get("solde", 0.0), 2),
            evenements=tuple(flux_annee.get("evenements", ())),
            excedent_non_place=round(flux_annee.get("non_place", 0.0), 2),
            impot_revenu=round(flux_annee.get("impot", 0.0), 2),
            revenu_imposable=(
                round(flux_annee["revenu_imposable"], 2)
                if flux_annee.get("revenu_imposable") is not None
                else None
            ),
            bareme_impot=flux_annee.get("bareme"),
        )

    depart = photo(annee_depart)
    annees: list[AnneeProjetee] = []
    compteur_acquisitions = 0

    for annee in range(annee_depart + 1, derniere + 1):
        survenus: list[str] = []
        for e in par_annee.get(annee, []):
            if e.nature == "apport":
                tresorerie += e.montant
            elif e.nature == "depense":
                tresorerie -= e.montant
            elif e.nature == "cession":
                cible = next((a for a in etat_actifs if a.cle == e.actif), None)
                if cible is None:
                    return None
                # Le prix déclaré s'il y en a un, sinon la valeur projetée de l'actif.
                tresorerie += e.montant if e.montant > 0 else cible.valeur
                etat_actifs.remove(cible)
            elif e.nature == "versement":
                cible = next((a for a in etat_actifs if a.cle == e.actif), None)
                if cible is None:
                    return None
                cible.valeur += e.montant
                tresorerie -= e.montant
            elif e.nature == "acquisition":
                compteur_acquisitions += 1
                etat_actifs.append(
                    _Actif(
                        f"acquisition_{compteur_acquisitions}", e.libelle, e.classe,
                        float(e.montant), _taux_mensuel(e.taux_pct), 0.0, None,
                    )
                )
                tresorerie -= e.montant - e.emprunt
                if e.emprunt > 0:
                    mois = e.emprunt_duree_ans * 12
                    etat_prets.append(
                        _Pret(
                            libelle=f"Prêt, {e.libelle}",
                            capital=float(e.emprunt),
                            taux_annuel_pct=e.emprunt_taux_pct,
                            echeance=mensualite_annuite(e.emprunt, e.emprunt_taux_pct, mois),
                            assurance=0.0,
                            fin=date(annee + e.emprunt_duree_ans - 1, 12, 31),
                            par_an=12,
                            in_fine=False,
                        )
                    )
            survenus.append(e.libelle)

        # L'impôt sur le revenu de l'année, refait par le moteur d'impôt, payé par
        # douzièmes comme le prélèvement à la source.
        impot_annee = 0.0
        revenu_imposable = bareme = None
        if impot is not None:
            calcule = _impot_de_l_annee(impot, annee, annee_depart)
            if calcule is None:
                return None
            revenu_imposable, impot_annee, bareme = calcule
        revenus = depenses = echeances = versements = non_place = 0.0
        for mois in range(1, 13):
            avant_le_mois = tresorerie
            r = _flux_du_mois(flux, annee, annee_depart, "revenu")
            d = _flux_du_mois(flux, annee, annee_depart, "depense")
            revenus += r
            depenses += d
            tresorerie += r - d - impot_annee / 12.0

            for p in etat_prets:
                if p.capital <= 0.005 and not p.in_fine:
                    continue
                if mois % (12 // p.par_an) != 0:
                    continue
                jour_echeance = date(annee, mois, 28)
                if p.fin is not None and jour_echeance.replace(day=1) > p.fin.replace(day=1):
                    continue
                if p.in_fine:
                    if p.capital <= 0.005:
                        continue
                    paye = p.capital * p.taux_annuel_pct / 100.0 / p.par_an + p.assurance
                    if p.fin is not None and (annee, mois) == (p.fin.year, p.fin.month):
                        paye += p.capital
                        alertes.append(
                            f"{p.libelle} : {eur(p.capital)} de capital in fine à "
                            f"rembourser en {annee}."
                        )
                        p.capital = 0.0
                else:
                    interets = p.capital * p.taux_annuel_pct / 100.0 / p.par_an
                    amorti = min(p.capital, max(0.0, p.echeance - interets))
                    dernier = p.fin is not None and (annee, mois) == (p.fin.year, p.fin.month)
                    if dernier:
                        # L'échéance saisie est trop faible pour éteindre le prêt à son
                        # terme : le solde part d'un coup, et ça se dit.
                        if p.capital - amorti > max(p.echeance, 1.0):
                            alertes.append(
                                f"{p.libelle} : la mensualité ne suffit pas à l'éteindre à "
                                f"son terme, {eur(p.capital)} restent à rembourser en "
                                f"{annee}."
                            )
                        amorti = p.capital
                    elif amorti <= 0 and p.libelle not in sans_amortissement:
                        sans_amortissement.add(p.libelle)
                        alertes.append(
                            f"{p.libelle} : la mensualité ne couvre pas les intérêts, le "
                            "capital restant dû ne baisse pas."
                        )
                    paye = interets + amorti + p.assurance
                    p.capital = max(0.0, p.capital - amorti)
                # Une échéance entre époux reste dans le foyer : ni charge ni sortie.
                if not p.entre_epoux:
                    echeances += paye
                    tresorerie -= paye

            for a in etat_actifs:
                verse = 0.0
                if a.versement_annuel > 0 and (
                    a.fin_versements is None or annee <= a.fin_versements
                ):
                    verse = a.versement_annuel / 12.0
                    versements += verse
                    tresorerie -= verse
                a.valeur = (a.valeur + verse) * (1.0 + a.taux_mensuel)

            # SANS DÉPENSES RENSEIGNÉES, L'EXCÉDENT DU MOIS N'EST PAS PLACÉ : le train de vie
            # inconnu le consomme peut-être en entier. Un déficit, lui, est un fait.
            excedent = tresorerie - avant_le_mois
            if not depenses_renseignees and excedent > 0:
                tresorerie -= excedent
                non_place += excedent

            if tresorerie > 0:
                tresorerie *= 1.0 + taux_treso

        if tresorerie < 0 and not tresorerie_negative_signalee:
            tresorerie_negative_signalee = True
            alertes.append(
                f"La trésorerie devient négative en {annee} ({eur(tresorerie)}) : les "
                "dépenses, mensualités et versements dépassent les revenus et les apports."
            )
        annees.append(
            photo(
                annee,
                revenus=revenus,
                depenses=depenses,
                echeances=echeances,
                versements=versements,
                solde=revenus - depenses - impot_annee - echeances - versements,
                evenements=survenus,
                non_place=non_place,
                impot=impot_annee,
                revenu_imposable=revenu_imposable,
                bareme=bareme,
            )
        )

    hypotheses = []
    # L'HYPOTHÈSE QUI PÈSE LE PLUS SE LIT EN PREMIER.
    sans_depenses = not depenses_renseignees and any(f.sens == "revenu" for f in flux)
    if sans_depenses:
        hypotheses.append(
            "Dépenses du foyer non connues : la projection suppose que les revenus qui "
            "restent, une fois payés les impôts, les mensualités de prêt et les versements, "
            "sont dépensés. Seule l'épargne programmée s'accumule."
        )
    # L'HORIZON SE DIT UNE FOIS.
    pourquoi = f" ({horizon_par_defaut})" if horizon_par_defaut else ""
    hypotheses.append(
        f"Projection sur {ans_fr(float(horizon_ans))}, de {annee_depart} à {derniere}"
        f"{pourquoi}. Le point de départ est la situation du jour de l'étude, retenue comme "
        f"situation de fin {annee_depart}."
    )
    for a in actifs:
        hypotheses.append(
            f"{a.libelle} : revalorisation de {_pct(a.taux_pct)} par an"
            + (
                f", versement de {eur(a.versement_annuel)} par an"
                + (f" jusqu'en {a.fin_versements}" if a.fin_versements else "")
                if a.versement_annuel > 0
                else ""
            )
            + "."
        )
    for f in flux:
        bornes = ""
        if f.annee_debut is not None and f.annee_fin is not None:
            bornes = f", de {f.annee_debut} à {f.annee_fin}"
        elif f.annee_debut is not None:
            bornes = f", à partir de {f.annee_debut}"
        elif f.annee_fin is not None:
            bornes = f", jusqu'en {f.annee_fin}"
        hypotheses.append(
            f"{f.libelle} : {eur(f.montant_annuel)} par an en euros de {annee_depart}, "
            f"indexation de {_pct(f.indexation_pct)} par an{bornes}."
        )
    if any(p.assurance_par_echeance > 0 for p in prets):
        hypotheses.append(
            "Mensualités de prêt assurance comprise, comme au budget et au bilan : "
            "l'assurance s'ajoute à la mensualité, elle n'amortit pas le capital."
        )
    hypotheses.append(
        f"Trésorerie rémunérée à {_pct(taux_tresorerie_pct)} par an ; elle reçoit le solde "
        + ("du budget." if not sans_depenses else "du budget quand il est déficitaire.")
    )
    if impot is None:
        hypotheses.append(
            "Aucune fiscalité calculée : l'impôt est une dépense déclarée, une cession verse "
            "son prix entier."
        )
    else:
        hypotheses.extend(_hypotheses_impot(impot, annee_depart, annees))
    hypotheses.append(
        "Capitalisation mensuelle au taux équivalent ; un événement tombe au 1er janvier "
        "de son année."
    )

    return ResultatProjection(
        annee_depart=annee_depart,
        horizon_ans=horizon_ans,
        depart=depart,
        annees=tuple(annees),
        hypotheses=tuple(hypotheses),
        alertes=tuple(alertes),
        depenses_renseignees=not sans_depenses,
        impot_recalcule=impot is not None,
    )


def _hypotheses_impot(
    i: ImpotProjete, annee_depart: int, annees: list[AnneeProjetee]
) -> list[str]:
    """Ce que le recalcul de l'impôt suppose, écrit pour être relu à côté du résultat."""
    parts = f"{i.nombre_parts:g}".replace(".", ",")
    foyer = "couple" if i.situation == "couple" else "personne seule"
    phrases = [
        f"Impôt sur le revenu recalculé chaque année par le moteur d'impôt (barème, "
        f"quotient familial, décote, réfaction outre-mer), avant réductions et crédits "
        f"d'impôt : revenu net imposable de {eur(i.revenu_imposable)} en {annee_depart}, "
        f"indexé de {_pct(i.indexation_pct)} par an comme les revenus"
        + (
            f", puis {eur(i.revenu_imposable_retraite or 0.0)} (euros de {annee_depart}) à "
            f"partir de {i.annee_retraite}"
            if i.annee_retraite is not None
            else ""
        )
        + f" ; foyer constant ({foyer}, {parts} parts). L'impôt de l'année porte sur les "
        "revenus de l'année et se paie par douzièmes, comme le prélèvement à la source.",
    ]
    if i.retraite_estimee:
        phrases.append(i.retraite_estimee)
    propres = sorted({a.annee for a in annees if a.bareme_impot == a.annee})
    reportees = [a for a in annees if a.bareme_reporte]
    if reportees:
        dernier = reportees[0].bareme_impot
        de, a = reportees[0].annee, reportees[-1].annee
        periode = f"en {de}" if de == a else f"de {de} à {a}"
        connus = (
            f"celui de l'année pour {', '.join(str(x) for x in propres)} ; "
            if propres
            else "aucune loi de finances n'est encore connue pour les années projetées ; "
        )
        phrases.append(
            f"Barème de l'impôt : {connus}{periode}, le dernier barème connu, celui des "
            f"revenus {dernier}, est appliqué tel quel. Ses tranches ne sont pas "
            "revalorisées : à revenus indexés, l'impôt est surestimé."
        )
    phrases.append(
        "Les autres impôts et taxes (IFI, taxes foncières) restent la dépense déclarée ; "
        "une cession verse son prix entier, sans impôt sur la plus-value."
    )
    return phrases


def lecture_projection(r: ResultatProjection) -> tuple[str, ...]:
    """La projection dite en phrases : chaque nombre est une valeur du résultat."""
    fin = r.fin
    ecart = fin.patrimoine_net - r.depart.patrimoine_net
    sens = "progresse" if ecart >= 0 else "recule"
    lecture = [
        (
            f"Sous ces hypothèses, le patrimoine net passe de {eur(r.depart.patrimoine_net)} "
            f"en {r.annee_depart} à {eur(fin.patrimoine_net)} en {fin.annee} : il {sens} "
            f"de {eur(abs(ecart))}."
        ),
    ]
    if r.depart.capital_restant_du > 0:
        eteint = next((a.annee for a in r.annees if a.capital_restant_du <= 0.005), None)
        if eteint is not None:
            lecture.append(f"Les prêts en cours s'éteignent en {eteint}.")
        else:
            lecture.append(
                f"Le capital restant dû passe de {eur(r.depart.capital_restant_du)} à "
                f"{eur(fin.capital_restant_du)} en {fin.annee}."
            )
    soldes = [a.solde_budget for a in r.annees]
    non_places = [a for a in r.annees if a.excedent_non_place > 0]
    if non_places:
        # L'excédent existe, il n'est pas placé.
        premiere = non_places[0]
        lecture.append(
            "Les dépenses du foyer ne sont pas connues : l'excédent des revenus sur les "
            f"impôts, les mensualités et les versements ({eur(premiere.excedent_non_place)} en "
            f"{premiere.annee}) n'est pas placé, la projection le suppose dépensé."
        )
    if any(s < 0 for s in soldes):
        premiere = next(a.annee for a in r.annees if a.solde_budget < 0)
        lecture.append(
            f"Le budget devient déficitaire en {premiere} : la trésorerie finance l'écart."
        )
    elif non_places:
        pass
    elif all(s > 0 for s in soldes):
        lecture.append(
            f"Le budget dégage un excédent chaque année, {eur(soldes[-1])} en {fin.annee}."
        )
    elif any(s > 0 for s in soldes):
        # Des années à l'équilibre, d'autres en excédent.
        lecture.append(
            f"Le budget n'est déficitaire aucune année, et dégage {eur(soldes[-1])} "
            f"en {fin.annee}."
        )
    if r.impot_recalcule and r.annees:
        premiere = r.annees[0]
        reporte = [a for a in r.annees if a.bareme_reporte]
        evolution = (
            f"reste stable à {eur(fin.impot_revenu)} de {premiere.annee} à {fin.annee}"
            if eur(premiere.impot_revenu) == eur(fin.impot_revenu)
            else f"passe de {eur(premiere.impot_revenu)} en {premiere.annee} à {eur(fin.impot_revenu)} en {fin.annee}"
        )
        lecture.append(
            f"L'impôt sur le revenu, recalculé chaque année, {evolution}"
            + (
                f" (barème des revenus {reporte[0].bareme_impot}, dernier connu, à partir "
                f"de {reporte[0].annee})."
                if reporte
                else "."
            )
        )
    lecture.append(
        "Ce sont des hypothèses de projection, pas une promesse : le même patrimoine se "
        "relit avec d'autres taux."
    )
    return tuple(lecture)


# La projection saisie en formulaire : un montant par classe d'actifs, trois prêts au plus, quatre
# événements types, convertis vers les listes du moteur.

NOMBRE_DE_PRETS = 3
# Un prêt court au plus sur cette durée : au-delà, l'année ou la durée saisie est une
# faute de frappe (« 20355 »), et `date(...)` lèverait au lieu de le dire.
DUREE_PRET_MAX_ANS = 60
_MONTANT_MAX = 1e12
_TAUX_MAX_PCT = 1000.0


def _n(p: dict, cle: str) -> float | None:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if math.isfinite(v) else None


def _hors_bornes(p: dict) -> str | None:
    """Le motif du refus si une valeur saisie n'est pas un nombre plausible."""
    for cle, v in p.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        borne = _TAUX_MAX_PCT if str(cle).endswith("_pct") else _MONTANT_MAX
        if not math.isfinite(v) or abs(v) > borne:
            return f"La valeur saisie pour « {cle} » est hors des bornes du calcul."
    return None


def _e(p: dict, cle: str) -> int | None:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, int):
        return None
    return v


def projeter_depuis_formulaire(
    p: dict, *, jour: date
) -> tuple[ResultatProjection | None, str | None]:
    """(résultat, motif du refus). Le motif est une phrase en français, affichable."""
    motif = _hors_bornes(p)
    if motif:
        return None, motif
    annee_depart = jour.year
    horizon = _e(p, "horizon_ans")
    defaut = None
    if horizon is None and p.get("horizon_ans") is None:
        # Horizon par défaut : dix ans, ou jusqu'à la dernière année saisie.
        annees = [a for a in (_e(p, cle) for cle in _ANNEES_DU_FORMULAIRE) if a is not None]
        horizon = max([HORIZON_PAR_DEFAUT_ANS, *(a - annee_depart for a in annees)])
        horizon = min(horizon, HORIZON_MAX_ANS)
        defaut = (
            "dix ans par défaut"
            if horizon == HORIZON_PAR_DEFAUT_ANS
            else "dix ans par défaut, prolongés jusqu'à la dernière année d'un événement"
        )
    if horizon is None or horizon <= 0 or horizon > HORIZON_MAX_ANS:
        return None, f"L'horizon de projection doit aller de 1 à {HORIZON_MAX_ANS} ans."
    derniere = annee_depart + horizon

    def annee(cle: str, libelle: str) -> tuple[int | None, str | None]:
        a = _e(p, cle)
        if a is None:
            return None, None
        if a <= annee_depart or a > derniere:
            return None, (
                f"{libelle} : l'année doit tomber dans la projection, de "
                f"{annee_depart + 1} à {derniere}."
            )
        return a, None

    actifs: list[ActifProjete] = []
    versements = _n(p, "versements_annuels") or 0.0
    for classe in CLASSES:
        valeur = _n(p, f"valeur_{classe}")
        a_des_versements = classe == "financier" and versements > 0
        if (valeur is None or valeur == 0) and not a_des_versements:
            continue
        actifs.append(
            ActifProjete(
                cle=classe,
                libelle=LIBELLE_CLASSE[classe],
                classe=classe,
                valeur=valeur or 0.0,
                # Les « autres actifs » (comptes courants d'associé, biens d'usage) ne se
                # revalorisent pas : aucun taux ne leur est demandé.
                taux_pct=(_n(p, f"taux_{classe}_pct") or 0.0) if classe != "autres" else 0.0,
                versement_annuel=versements if classe == "financier" else 0.0,
            )
        )

    retraite, motif = annee("annee_retraite", "Départ à la retraite")
    if motif:
        return None, motif
    pension = _n(p, "revenus_retraite_annuels")
    if retraite is not None and pension is None:
        return None, (
            "Avec une année de départ à la retraite, indiquez les revenus de retraite "
            "(zéro s'il n'y en a pas)."
        )
    flux: list[FluxProjete] = []
    revenus = _n(p, "revenus_annuels")
    indexation_revenus = _n(p, "indexation_revenus_pct") or 0.0
    if revenus is not None and revenus > 0:
        flux.append(
            FluxProjete(
                "Revenus encaissés", "revenu", revenus, indexation_revenus,
                annee_fin=retraite - 1 if retraite is not None else None,
            )
        )
    if retraite is not None and pension is not None and pension > 0:
        flux.append(
            FluxProjete(
                "Revenus de retraite", "revenu", pension, indexation_revenus,
                annee_debut=retraite,
            )
        )
    # Les impôts sont à part des dépenses : un impôt prérempli ne fait pas des dépenses
    # renseignées.
    indexation_depenses = _n(p, "indexation_depenses_pct") or 0.0
    impots = _n(p, "impots_annuels")
    if impots is not None and impots > 0:
        flux.append(FluxProjete("Impôts et taxes", "depense", impots, indexation_depenses))
    depenses = _n(p, "depenses_annuelles")
    if depenses is not None and depenses > 0:
        flux.append(FluxProjete("Dépenses", "depense", depenses, indexation_depenses))

    prets: list[PretProjete] = []
    for i in range(1, NOMBRE_DE_PRETS + 1):
        capital = _n(p, f"pret_{i}_capital")
        if capital is None or capital <= 0:
            continue
        taux = _n(p, f"pret_{i}_taux_pct")
        fin = _e(p, f"pret_{i}_annee_fin")
        mensualite = _n(p, f"pret_{i}_mensualite")
        assurance = _n(p, f"pret_{i}_assurance")
        in_fine = p.get(f"pret_{i}_in_fine") is True
        if taux is None or taux < 0:
            return None, f"Prêt {i} : le taux manque."
        if assurance is not None and assurance < 0:
            return None, f"Prêt {i} : l'assurance ne peut pas être négative."
        if fin is not None and fin > annee_depart + DUREE_PRET_MAX_ANS:
            return None, (
                f"Prêt {i} : l'année de fin est trop lointaine, "
                f"{annee_depart + DUREE_PRET_MAX_ANS} au plus."
            )
        if fin is None or fin <= annee_depart:
            if in_fine or mensualite is None or mensualite <= 0:
                return None, (
                    f"Prêt {i} : il faut son année de fin, postérieure à {annee_depart}, "
                    "ou sa mensualité."
                )
        prets.append(
            PretProjete(
                libelle=f"Prêt {i}",
                capital_restant=capital,
                taux_annuel_pct=taux,
                echeance=None if in_fine else (mensualite if mensualite and mensualite > 0 else None),
                date_fin=date(fin, 12, 31) if fin is not None and fin > annee_depart else None,
                in_fine=in_fine,
                # L'ASSURANCE S'AJOUTE À L'ÉCHÉANCE. Elle se paie chaque mois et n'amortit rien.
                assurance_par_echeance=assurance or 0.0,
            )
        )

    evenements: list[Evenement] = []
    for cle, nature, libelle in (
        ("apport", "apport", "Apport exceptionnel"),
        ("depense", "depense", "Dépense exceptionnelle"),
    ):
        quand, motif = annee(f"{cle}_annee", libelle)
        if motif:
            return None, motif
        montant = _n(p, f"{cle}_montant")
        if quand is None and montant:
            return None, f"{libelle} : l'année manque."
        if quand is not None:
            if montant is None or montant <= 0:
                return None, f"{libelle} : le montant manque."
            evenements.append(Evenement(quand, nature, libelle, montant=montant))

    quand, motif = annee("cession_pro_annee", "Cession du patrimoine professionnel")
    if motif:
        return None, motif
    if quand is not None:
        if not any(a.cle == "professionnel" for a in actifs):
            return None, (
                "Cession du patrimoine professionnel : aucune valeur professionnelle "
                "n'est déclarée au départ."
            )
        evenements.append(
            Evenement(
                quand, "cession", "Cession du patrimoine professionnel",
                montant=_n(p, "cession_pro_prix") or 0.0, actif="professionnel",
            )
        )

    quand, motif = annee("acquisition_annee", "Acquisition immobilière")
    if motif:
        return None, motif
    if quand is not None:
        prix = _n(p, "acquisition_prix")
        if prix is None or prix <= 0:
            return None, "Acquisition immobilière : le prix manque."
        emprunt = _n(p, "acquisition_emprunt") or 0.0
        duree = _e(p, "acquisition_duree_ans") or 0
        if emprunt > prix:
            return None, "Acquisition immobilière : l'emprunt dépasse le prix."
        if emprunt > 0 and duree <= 0:
            return None, "Acquisition immobilière : la durée de l'emprunt manque."
        if duree > DUREE_PRET_MAX_ANS:
            return None, (
                "Acquisition immobilière : la durée de l'emprunt est de "
                f"{DUREE_PRET_MAX_ANS} ans au plus."
            )
        evenements.append(
            Evenement(
                quand, "acquisition", "Acquisition immobilière", montant=prix,
                classe="immobilier", taux_pct=_n(p, "taux_immobilier_pct") or 0.0,
                emprunt=emprunt, emprunt_taux_pct=_n(p, "acquisition_taux_pct") or 0.0,
                emprunt_duree_ans=duree,
            )
        )

    # L'IMPÔT RECALCULÉ CHAQUE ANNÉE : il s'ouvre avec le revenu imposable.
    impot, motif = _impot_du_formulaire(p, retraite=retraite, pension=pension, revenus=revenus)
    if motif:
        return None, motif

    r = projeter_patrimoine(
        jour=jour,
        horizon_ans=horizon,
        actifs=actifs,
        flux=flux,
        prets=prets,
        evenements=evenements,
        tresorerie_initiale=_n(p, "tresorerie") or 0.0,
        taux_tresorerie_pct=_n(p, "taux_tresorerie_pct") or 0.0,
        # Une dépense saisie, zéro compris, est une réponse ; un champ vide ne l'est pas.
        depenses_renseignees=depenses is not None,
        horizon_par_defaut=defaut,
        impot=impot,
    )
    if r is None:
        return None, (
            "Il n'y a rien à projeter : déclarez au moins un actif, un revenu ou un "
            "prêt, en montants positifs."
        )
    return r, None


def _impot_du_formulaire(
    p: dict, *, retraite: int | None, pension: float | None, revenus: float | None
) -> tuple[ImpotProjete | None, str | None]:
    """(paramètres du recalcul de l'impôt, motif du refus). Rien sans revenu imposable.

    LE REVENU IMPOSABLE DE RETRAITE, quand il n'est pas saisi et qu'un départ l'est, se déduit
    d'une règle dite, jamais d'un barème supposé : le rapport du revenu imposable aux revenus
    encaissés d'aujourd'hui, appliqué aux revenus de retraite. C'est une estimation, signalée en
    hypothèse.
    """
    revenu = _n(p, "revenu_imposable")
    if revenu is None:
        return None, None
    if revenu < 0:
        return None, "Le revenu net imposable ne peut pas être négatif."
    situation = p.get("situation")
    if situation not in ("celibataire", "couple"):
        return None, (
            "Pour recalculer l'impôt sur le revenu, indiquez la situation du foyer "
            "(célibataire ou couple)."
        )
    parts = _n(p, "nombre_parts")
    if parts is None:
        parts = nombre_de_parts(situation=situation, enfants=_e(p, "enfants"))
    if parts is None or parts <= 0:
        return None, "Le nombre de parts du foyer doit être positif."
    domicile = p.get("domicile")
    if domicile is not None and domicile not in DOMICILES:
        return None, "Le domicile fiscal n'est pas reconnu."
    imposable_retraite = _n(p, "revenu_imposable_retraite")
    estimee = None
    if imposable_retraite is not None and imposable_retraite < 0:
        return None, "Le revenu net imposable à la retraite ne peut pas être négatif."
    if retraite is not None and imposable_retraite is None:
        if not revenus or revenus <= 0 or pension is None:
            return None, (
                "Avec une année de départ à la retraite, indiquez le revenu net imposable à "
                "la retraite (ou les revenus encaissés d'aujourd'hui, qui permettent de "
                "l'estimer)."
            )
        rapport = revenu / revenus
        imposable_retraite = pension * rapport
        estimee = (
            f"Revenu imposable de retraite estimé à "
            f"{eur(imposable_retraite)} (euros d'aujourd'hui), les revenus de retraite "
            f"multipliés par le rapport du revenu imposable aux revenus encaissés "
            f"d'aujourd'hui ({_pct(rapport * 100.0)})."
        )
    return (
        ImpotProjete(
            revenu_imposable=revenu,
            situation=situation,
            nombre_parts=parts,
            domicile=domicile,
            indexation_pct=_n(p, "indexation_revenus_pct") or 0.0,
            annee_retraite=retraite,
            revenu_imposable_retraite=imposable_retraite,
            retraite_estimee=estimee,
        ),
        None,
    )
