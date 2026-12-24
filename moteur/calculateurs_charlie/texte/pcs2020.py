"""Le référentiel des professions : la nomenclature PCS 2020 de l'INSEE.

Source : la matrice de codification PCS 2020, collecte 2026 (nomenclature-pcs.fr) ; les libellés
des 29 catégories et 6 groupes viennent de https://www.insee.fr/fr/information/6205305.
"""

from __future__ import annotations

import csv
import gzip
import itertools
import re
from dataclasses import dataclass, field
from pathlib import Path

from calculateurs_charlie.texte.normalisation import sans_accents

_FICHIER = Path(__file__).resolve().parent / "donnees" / "pcs2020_2026.csv.gz"

STATUTS = ("cad", "int", "emp", "ouv", "nr", "ind")
STATUTS_SALARIES = ("cad", "int", "emp", "ouv", "nr")

# Les 6 groupes et 29 catégories socioprofessionnelles de la PCS 2020 (INSEE).
GROUPES = {
    "1": "Agriculteurs exploitants",
    "2": "Artisans, commerçants et chefs d'entreprise",
    "3": "Cadres et professions intellectuelles supérieures",
    "4": "Professions intermédiaires",
    "5": "Employés",
    "6": "Ouvriers",
}
CATEGORIES = {
    "10": "Agriculteurs exploitants",
    "21": "Artisans",
    "22": "Commerçants et assimilés",
    "23": "Chefs d'entreprise de 10 salariés ou plus",
    "31": "Professions libérales",
    "33": "Cadres de la fonction publique",
    "34": "Professeurs et professions scientifiques",
    "35": "Professions de l'information, des arts et des spectacles",
    "37": "Cadres administratifs et commerciaux d'entreprise",
    "38": "Ingénieurs et cadres techniques d'entreprise",
    "42": "Professeurs des écoles, instituteurs et professions assimilées",
    "43": "Professions intermédiaires de la santé et du travail social",
    "44": "Clergé, religieux",
    "45": "Professions intermédiaires administratives de la fonction publique",
    "46": "Professions intermédiaires administratives et commerciales des entreprises",
    "47": "Techniciens",
    "48": "Contremaîtres, agents de maîtrise",
    "52": "Employés civils et agents de service de la fonction publique",
    "53": "Agents de surveillance",
    "54": "Employés administratifs d'entreprise",
    "55": "Employés de commerce",
    "56": "Personnels des services directs aux particuliers",
    "62": "Ouvriers qualifiés de type industriel",
    "63": "Ouvriers qualifiés de type artisanal",
    "64": "Chauffeurs",
    "65": "Ouvriers qualifiés de la manutention, du magasinage et du transport",
    "67": "Ouvriers non qualifiés de type industriel",
    "68": "Ouvriers non qualifiés de type artisanal",
    "69": "Ouvriers agricoles",
}

_MOTS_VIDES = frozenset({
    "de", "du", "des", "la", "le", "les", "l", "d", "et", "en", "a", "au", "aux", "pour",
    "par", "sur", "un", "une", "dans", "chez", "avec", "ou",
})


def _forme(texte) -> str:
    t = sans_accents(str(texte or ""))
    t = re.sub(r"\((?:e|s|es|ne|le)\)", "", t)
    return " ".join(re.sub(r"[\W_]+", " ", t).split())


def racine(mot: str) -> str:
    """La racine commune du masculin, du féminin et du pluriel : « infirmières » et « infirmier », «
    directrice » et « directeur », « libérale » et « libéral ».
    """
    m = mot
    if len(m) > 3 and m[-1] in "sx":
        m = m[:-1]
    for fin, remplace in (("euse", "eur"), ("rice", "eur"), ("ienne", "ien"), ("ere", "er"),
                          ("ive", "if"), ("elle", "el"), ("ale", "al"), ("ee", "e")):
        if len(m) > len(fin) + 2 and m.endswith(fin):
            m = m[: -len(fin)] + remplace
            break
    if len(m) > 3 and m.endswith("e"):
        m = m[:-1]
    return m


_ABREVIATIONS = {
    "kine": "kinesitherapeute", "kinesi": "kinesitherapeute", "osteo": "osteopathe",
    "veto": "veterinaire", "instit": "instituteur",
}


def mots(texte) -> frozenset[str]:
    """Les mots porteurs de sens, ramenés à leur racine ; une abréviation d'usage (`_ABREVIATIONS`)
    se lit comme le métier entier.
    """
    return frozenset(racine(_ABREVIATIONS.get(m, m)) for m in _forme(texte).split() if m not in _MOTS_VIDES)


@dataclass(frozen=True)
class Profession:
    """Ce que la nomenclature dit d'un intitulé."""

    libelle: str
    nature: str
    codes: dict = field(default_factory=dict)

    def codes_de(self, *statuts: str) -> set[str]:
        return {c for s in (statuts or STATUTS) for c in self.codes.get(s, ())}

    @property
    def salarie_seulement(self) -> bool:
        return self.nature.startswith(("Upriv", "Upub", "US"))

    @property
    def independant_seulement(self) -> bool:
        return self.nature == "UI"


_INDEX: dict[frozenset, list[Profession]] | None = None
VERSION: str | None = None


def _charger() -> dict[frozenset, list[Profession]]:
    global _INDEX, VERSION
    if _INDEX is not None:
        return _INDEX
    index: dict[frozenset, list[Profession]] = {}
    try:
        with gzip.open(_FICHIER, "rt", encoding="utf-8", newline="") as flux:
            for ligne in csv.reader(flux, delimiter=";"):
                if ligne[0] == "M":
                    VERSION = ligne[2]
                    continue
                _, masculin, feminin, nature, *codes = ligne
                pro = Profession(masculin, nature, {s: tuple(c.split()) for s, c in zip(STATUTS, codes)})
                for cle in {mots(masculin), mots(feminin)}:
                    if cle:
                        index.setdefault(cle, []).append(pro)
    except FileNotFoundError:
        index = {}
    _INDEX = index
    return index


def profession(texte) -> list[Profession]:
    """Les intitulés de la nomenclature que le texte nomme, les plus complets d'abord."""
    index = _charger()
    cles = sorted(mots(texte))[:10]
    for taille in range(len(cles), 0, -1):
        trouves = [p for combinaison in itertools.combinations(cles, taille)
                   for p in index.get(frozenset(combinaison), ())]
        if trouves:
            return trouves
    return []


def professions_qui_contiennent(texte) -> list[Profession]:
    """Les intitulés qui contiennent tous les mots du texte (« ingénieur » -> « Ingénieur logiciel »,
    « Ingénieur travaux »...) : ce qu'un intitulé trop court peut désigner.
    """
    cles = mots(texte)
    if not cles:
        return []
    return [p for cle, pros in _charger().items() if cles <= cle for p in pros]


SALARIE, INDEPENDANT, PUBLIC = "salarie", "independant", "public"


@dataclass(frozen=True)
class Categorie:
    """Ce qu'une catégorie exige d'un métier : un mode d'exercice, et/ou des préfixes de code (groupe
    « 3 », catégorie « 21 ») lus dans des familles de statut.
    """

    mode: str | None = None
    prefixes: tuple[str, ...] = ()
    statuts: tuple[str, ...] = STATUTS


_CATEGORIES_PAR_MOTS: tuple[tuple[str, Categorie], ...] = (
    ("travailleur non salarie", Categorie(INDEPENDANT, (), ("ind",))),
    ("non salarie", Categorie(INDEPENDANT, (), ("ind",))),
    ("profession liberale", Categorie(INDEPENDANT, (), ("ind",))),
    ("liberal", Categorie(INDEPENDANT, (), ("ind",))),
    ("independant", Categorie(INDEPENDANT, (), ("ind",))),
    ("tns", Categorie(INDEPENDANT, (), ("ind",))),
    ("a son compte", Categorie(INDEPENDANT, (), ("ind",))),
    ("auto entrepreneur", Categorie(INDEPENDANT, (), ("ind",))),
    ("micro entrepreneur", Categorie(INDEPENDANT, (), ("ind",))),
    ("artisans commercants et chefs d entreprise", Categorie(None, ("2",), STATUTS)),
    ("artisan", Categorie(INDEPENDANT, ("2",), ("ind",))),
    ("commercant", Categorie(INDEPENDANT, ("2",), ("ind",))),
    ("chef d entreprise", Categorie(None, (), STATUTS)),
    ("dirigeant", Categorie(None, (), STATUTS)),
    ("gerant", Categorie(None, (), STATUTS)),
    ("agriculteur exploitant", Categorie(INDEPENDANT, ("1",), ("ind",))),
    ("exploitant agricole", Categorie(INDEPENDANT, ("1",), ("ind",))),
    ("cadres et professions intellectuelles superieures", Categorie(None, ("3",), STATUTS)),
    ("profession intellectuelle superieure", Categorie(None, ("3",), STATUTS)),
    ("cadre", Categorie(SALARIE, ("3",), ("cad",))),
    ("professions intermediaires", Categorie(None, ("4",), STATUTS)),
    ("profession intermediaire", Categorie(None, ("4",), STATUTS)),
    ("agent de maitrise", Categorie(SALARIE, ("4",), ("int",))),
    ("technicien", Categorie(SALARIE, ("4",), ("int",))),
    ("fonctionnaire", Categorie(PUBLIC, (), STATUTS_SALARIES)),
    ("agent public", Categorie(PUBLIC, (), STATUTS_SALARIES)),
    ("contractuel", Categorie(SALARIE, (), STATUTS_SALARIES)),
    ("salarie", Categorie(SALARIE, (), STATUTS_SALARIES)),
    ("employe", Categorie(SALARIE, (), STATUTS_SALARIES)),
    ("ouvrier", Categorie(SALARIE, ("6",), ("ouv", "nr"))),
)

_MOTS_DE_CATEGORIE = frozenset({
    "profession", "statut", "secteur", "prive", "public", "activite", "salarie", "emploi",
    "superieur", "intellectuel", "entreprise", "societe", "travailleur", "cdi", "cdd",
    "titulaire", "plein", "temps", "partiel", "actif", "exercice", "mode",
})


def categorie(texte) -> Categorie | None:
    """La catégorie que le texte DIT, s'il ne dit qu'une catégorie ; None s'il nomme un métier («
    cadre de banque » nomme un secteur : c'est un métier, pas une catégorie).
    """
    forme = _forme(texte)
    if not forme:
        return None
    for code, libelle in {**GROUPES, **CATEGORIES}.items():
        if forme == _forme(libelle):
            return Categorie(None, (code,), STATUTS)
    for marqueur, cat in _CATEGORIES_PAR_MOTS:
        if re.search(rf"(?:^| ){re.escape(marqueur)}", forme):
            reste = mots(re.sub(rf"(?:^| ){re.escape(marqueur)}\w*", " ", forme)) - {
                racine(m) for m in _MOTS_DE_CATEGORIE
            }
            reste = {m for m in reste if not any(
                racine(m2) == m for marq, _ in _CATEGORIES_PAR_MOTS for m2 in marq.split()
            )}
            return cat if not reste else None
    return None


def mode_dit(texte) -> str | None:
    """Le mode d'exercice qu'un intitulé de métier dit lui-même (« infirmière libérale », « infirmier
    hospitalier », « développeur salarié »).
    """
    forme = _forme(texte)
    if re.search(r"(?:^| )(?:liberal|independant|a son compte|non salarie|auto entrepreneur|micro entrepreneur|tns)", forme):
        return INDEPENDANT
    if re.search(r"(?:^| )(?:salarie|hospitalier|fonctionnaire|contractuel|titulaire de la fonction)", forme):
        return SALARIE
    return None


def modes_compatibles(a: str | None, b: str | None) -> bool:
    if a is None or b is None or a == b:
        return True
    return {a, b} == {SALARIE, PUBLIC}


def categorie_admet(cat: Categorie, metier) -> bool:
    """Le métier peut-il s'exercer dans cette catégorie ?"""
    if not modes_compatibles(cat.mode, mode_dit(metier)):
        return False
    connues = profession(metier) or professions_qui_contiennent(metier)
    if not connues:
        return True
    for pro in connues:
        if cat.mode == INDEPENDANT and pro.salarie_seulement:
            continue
        if cat.mode in (SALARIE, PUBLIC) and pro.independant_seulement:
            continue
        codes = pro.codes_de(*cat.statuts)
        if not cat.prefixes or any(c.startswith(cat.prefixes) for c in codes):
            return True
    return False
