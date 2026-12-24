"""Les garanties des contrats de prévoyance, collectifs et individuels, en montants.

Un contrat collectif exprime ses garanties en POURCENTAGE du salaire brut annuel, pris par
tranches du plafond de la sécurité sociale (capital décès de 300 % des tranches A et B, indemnités
de 80 %, rentes d'invalidité de 40, 70 et 80 % selon la catégorie) ; un contrat individuel les
exprime en euros, et ventile l'invalidité par TAUX (plus de 33 %, plus de 66 %, 100 %, perte
totale et irréversible d'autonomie). Ce module ramène les deux à des montants que le diagnostic
compare au besoin. Il ne suppose rien : un salaire inconnu ne chiffre aucun pourcentage.

LES CATÉGORIES DE LA SÉCURITÉ SOCIALE ET LES TAUX (art. L341-4 du code de la sécurité sociale) :
la 1re catégorie (activité réduite possible, capacité réduite des deux tiers au moins) correspond
à une invalidité de plus de 66 % ; la 2e (aucune activité possible) à une invalidité de 100 % ; la
3e (assistance d'une tierce personne) à la perte totale et irréversible d'autonomie.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from calculateurs_charlie.prevoyance import parametres as P
from calculateurs_charlie.texte.normalisation import sans_diacritiques

#: Les niveaux d'invalidité montrés, du plus léger au plus lourd.
SEUILS_INVALIDITE = ("33", "66", "100", "ptia")
LIBELLES_SEUIL = {
    "33": "En cas d'invalidité supérieure à 33 %",
    "66": "En cas d'invalidité supérieure à 66 %",
    "100": "En cas d'invalidité égale à 100 %",
    "ptia": "En cas de perte totale et irréversible d'autonomie",
}
#: La catégorie de la sécurité sociale qui ouvre chaque niveau (art. L341-4 CSS).
CATEGORIE_DU_SEUIL = {"66": 1, "100": 2, "ptia": 3}
ASSIETTES = ("TA", "TA+TB", "TA+TB+TC")
LIBELLES_ASSIETTE = {
    "TA": "tranche A",
    "TA+TB": "tranches A et B",
    "TA+TB+TC": "tranches A, B et C",
}


def normaliser_assiette(texte) -> str | None:
    """« TA+TB », « tranches A et B », « T1 + T2 », « salaire brut » -> le code de
    l'assiette ; None si le texte ne dit pas de tranche. T1 (Agirc-Arrco) est la tranche
    A ; T2 couvre les tranches B et C (jusqu'à huit plafonds)."""
    if not isinstance(texte, str) or not texte.strip():
        return None
    t = " " + re.sub(r"[+/,;]", " ", sans_diacritiques(texte).lower()) + " "
    if "brut" in t or "total" in t or re.search(r"\bt\s*2\b", t):
        return "TA+TB+TC"
    lettres = set(re.findall(r"\bt([abc])\b", t))
    m = re.search(r"tranches?\s+([abc](?:\s*(?:et\s+)?[abc])*)\b", t)
    if m:
        lettres |= set(re.findall(r"[abc]", m.group(1)))
    if re.search(r"\bt\s*1\b", t):
        lettres.add("a")
    if "c" in lettres:
        return "TA+TB+TC"
    if "b" in lettres:
        return "TA+TB"
    if "a" in lettres:
        return "TA"
    return None


def assiette(brut_annuel: float | None, code: str | None, annee: int) -> float | None:
    """Le salaire brut annuel pris dans les tranches de l'assiette, ou None (salaire ou
    plafond inconnu)."""
    plafond = P.pass_annuel(annee)
    if brut_annuel is None or brut_annuel <= 0 or plafond is None:
        return None
    tranches = (code or P.ASSIETTE_COLLECTIVE_PAR_DEFAUT).split("+")
    total = 0.0
    for t in tranches:
        bas, haut = P.TRANCHES_SALAIRE_PASS[t]
        total += max(min(brut_annuel, haut * plafond) - bas * plafond, 0.0)
    return round(total, 2)


def seuil_du_libelle(libelle, seuil_saisi=None) -> str | None:
    """Le niveau d'invalidité d'une garantie : celui saisi, sinon celui que son libellé dit (« 1re
    catégorie », « > 66 % », « PTIA », « partielle », « totale »). Une rente d'invalidité sans
    précision est une invalidité totale (100 %).
    """
    if isinstance(seuil_saisi, (int, float)) and not isinstance(seuil_saisi, bool):
        seuil_saisi = str(int(seuil_saisi))
    if isinstance(seuil_saisi, str):
        s = sans_diacritiques(seuil_saisi).lower().strip().replace("%", "").replace(">", "").strip()
        if s in SEUILS_INVALIDITE:
            return s
        if "ptia" in s or "autonomie" in s:
            return "ptia"
    t = sans_diacritiques(str(libelle or "")).lower()
    if "ptia" in t or "perte totale" in t or "autonomie" in t or re.search(r"\b3\s*(e|eme)\b.*categorie|categorie\s*3", t):
        return "ptia"
    if re.search(r"\b2\s*(e|eme)\b.*categorie|categorie\s*2", t):
        return "100"
    if re.search(r"\b1\s*(re|ere|er)\b.*categorie|categorie\s*1", t):
        return "66"
    if re.search(r"66", t):
        return "66"
    if re.search(r"33", t) or "partielle" in t:
        return "33"
    if "invalidit" in t or "ipt" in t or "totale" in t or "100" in t:
        return "100"
    return None


def par_seuil(rentes: dict[str, float]) -> dict[str, float]:
    """Ce qu'un contrat verse à CHAQUE niveau d'invalidité : la garantie du niveau le
    plus élevé qu'il atteint (une rente « plus de 33 % » est servie à 66 %, une rente
    « 100 % » l'est en perte totale d'autonomie quand le contrat n'en prévoit pas
    d'autre). Rien sous le premier niveau garanti."""
    sortie: dict[str, float] = {}
    retenue = None
    for s in SEUILS_INVALIDITE:
        if rentes.get(s) is not None:
            retenue = float(rentes[s])
        if retenue is not None:
            sortie[s] = retenue
    return sortie


@dataclass(frozen=True)
class GarantiesCollectives:
    """Un contrat collectif, en pourcentages du salaire brut (et en euros pour ce que
    l'attestation chiffre déjà)."""

    assiette: str | None = None
    capital_deces_pct: float | None = None
    capital_deces: float | None = None
    ij_pct: float | None = None
    ij_jour: float | None = None
    ij_franchise_jours: int | None = None
    ij_fin_jour: int | None = None
    invalidite_pct: dict | None = None  # {1: %, 2: %, 3: %} par catégorie
    rente_invalidite: float | None = None  # en euros, au niveau 100 %
    # Les rentes des survivants : la rente éducation PAR ENFANT et la rente de conjoint, en % du
    # salaire brut sur les tranches de l'assiette.
    rente_education_pct: float | None = None
    rente_conjoint_pct: float | None = None

    @property
    def vide(self) -> bool:
        return not any((
            self.capital_deces_pct, self.capital_deces, self.ij_pct, self.ij_jour,
            any((self.invalidite_pct or {}).values()), self.rente_invalidite,
            self.rente_education_pct, self.rente_conjoint_pct,
        ))


def capital_deces_collectif(g: GarantiesCollectives, brut: float | None, annee: int) -> tuple[float, bool]:
    """(capital, chiffré) : le pourcentage de l'assiette, plus ce que l'attestation chiffre en
    euros."""
    total = float(g.capital_deces or 0.0)
    chiffre = True
    if g.capital_deces_pct:
        base = assiette(brut, g.assiette, annee)
        if base is None:
            chiffre = False
        else:
            total += base * g.capital_deces_pct / 100
    return round(total, 2), chiffre


def rentes_survivants_collectives(g: GarantiesCollectives, brut: float | None, annee: int) -> tuple[dict[str, float], bool]:
    """({« education » : rente annuelle par enfant, « conjoint » : rente annuelle}, chiffré) : les
    pourcentages de l'assiette."""
    sortie: dict[str, float] = {}
    if not (g.rente_education_pct or g.rente_conjoint_pct):
        return sortie, True
    base = assiette(brut, g.assiette, annee)
    if base is None:
        return sortie, False
    if g.rente_education_pct:
        sortie["education"] = round(base * g.rente_education_pct / 100, 2)
    if g.rente_conjoint_pct:
        sortie["conjoint"] = round(base * g.rente_conjoint_pct / 100, 2)
    return sortie, True


def niveau_ij_collectif_jour(g: GarantiesCollectives, brut: float | None, annee: int) -> float | None:
    """Le niveau BRUT par jour que garantit un contrat collectif d'incapacité, sécurité
    sociale comprise (la règle des contrats : « x % du salaire brut, sous déduction des
    indemnités de la sécurité sociale »), ou None (pas de pourcentage, ou salaire
    inconnu). 365 jours par an."""
    if not g.ij_pct:
        return None
    base = assiette(brut, g.assiette, annee)
    if base is None:
        return None
    return round(base * g.ij_pct / 100 / 365, 2)


def rentes_invalidite_collectives(
    g: GarantiesCollectives, brut: float | None, annee: int, regime_brut: dict[str, float]
) -> tuple[dict[str, float], bool]:
    """({niveau : rente annuelle brute du contrat}, chiffré). Le pourcentage de chaque
    catégorie est un niveau GARANTI, pension de la sécurité sociale comprise : le contrat
    verse la différence (jamais moins que rien). La rente en euros de l'attestation
    s'ajoute au niveau 100 % et au-delà."""
    pct = {CATEGORIE_DU_SEUIL[s]: None for s in CATEGORIE_DU_SEUIL}
    pct.update({int(k): v for k, v in (g.invalidite_pct or {}).items() if v})
    sortie: dict[str, float] = {}
    chiffre = True
    base = assiette(brut, g.assiette, annee) if any(pct.values()) else None
    if any(pct.values()) and base is None:
        chiffre = False
    niveaux = {}
    for s, cat in CATEGORIE_DU_SEUIL.items():
        if pct.get(cat) and base is not None:
            niveaux[s] = base * float(pct[cat]) / 100
    for s, niveau in par_seuil(niveaux).items():
        sortie[s] = round(max(niveau - float(regime_brut.get(s) or 0.0), 0.0), 2)
    if g.rente_invalidite:
        for s in ("100", "ptia"):
            sortie[s] = round(sortie.get(s, 0.0) + float(g.rente_invalidite), 2)
    return sortie, chiffre


def est_une_garantie_dependance(g: dict) -> bool:
    """UNE GARANTIE DÉPENDANCE : son libellé dit la dépendance ou la perte d'autonomie, hors la perte
    totale et irréversible d'autonomie (PTIA), qui est une garantie décès. Elle ne verse ni
    capital décès ni rente d'invalidité : les calculs de prévoyance l'écartent.
    """
    from calculateurs_charlie.texte.normalisation import sans_diacritiques

    libelle = " ".join(sans_diacritiques(str(g.get("libelle") or "")).lower().replace("'", " ").split())
    if "ptia" in libelle or "irreversible" in libelle:
        return False
    return "dependance" in libelle or "perte d autonomie" in libelle
