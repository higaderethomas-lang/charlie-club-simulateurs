"""Vérifie qu'une valeur proposée par l'IA est bien écrite dans la page du document.

Une IA peut inventer un chiffre plausible. Le code relit donc la page : une valeur qui n'y figure
pas n'arrive jamais devant le conseiller comme une proposition.

Le doute écarte la valeur, il ne la devine pas :
- un montant en milliers ou en millions (« 120 k€ », « 1,2 M€ », page « en k€ ») ;
- un montant dont le signe se lit de deux façons (« - 5 000 », « (5 000) », « déficit 5 000 ») ;
- un nombre qui a la forme d'autre chose : code postal, année, téléphone, SIREN, surface ;
- un choix que l'extrait ne nomme pas, ou qu'il nie (« non marié », case non cochée).
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from functools import cached_property, lru_cache
from typing import Any

from ..champs_v1 import ChampV1
from ..fiche_v1 import EXTRAIT_MAX
from .vocabulaire import CHOIX, ENTIERS, MOTS_AMBIGUS, SUJETS

EN_MILLIERS = "montant écrit en milliers ou en millions : à saisir à la main"
SIGNE_AMBIGU = "signe du montant ambigu dans le document : à saisir à la main"
PAS_UN_MONTANT = "ce nombre ne se lit pas comme un montant en euros dans le document"
SANS_EXTRAIT = "aucun extrait du document cité à l'appui"
EXTRAIT_ABSENT = "extrait cité absent du document"
EXTRAIT_AUTRE = "l'extrait cité ne dit pas cette valeur"

# En dessous, un nombre se retrouve partout dans un document : il faut dire où il est écrit.
PETIT_NOMBRE = 1000
# Ce qu'on relit avant et après une valeur. Une longueur fixe garde un temps de calcul borné.
_AVANT, _APRES = 60, 30
# Un libellé répété plus souvent ne situe plus rien.
_PLACES_MAX = 200

_REMPLACEMENTS = {
    **{chr(c): "-" for c in (*range(0x2010, 0x2016), 0x2212)},  # tirets et signe moins
    "\u2019": "'", "\u2018": "'", "\u00ad": "", "\u200b": "", "\r": "\n",
    "\u0153": "oe", "\u0152": "oe",
    "\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl",
    "\u202f": "\u00a0", "\u2007": "\u00a0",
}

# Les groupes (?>...) prennent le nombre le plus long, sans revenir en arrière : 12 000 ne se
# trouve pas dans 12 000 000. Deux espaces ou une tabulation séparent deux nombres.
_NOMBRE = re.compile(r"""
    (?P<nombre>(?>
        [0-9]{1,3}(?:[ \u00a0'][0-9]{3}(?![0-9]))+(?:[.,][0-9]{1,2}(?![0-9]))?
      | [0-9]{1,3}(?:\.[0-9]{3}(?![0-9]))+(?:,[0-9]{1,2}(?![0-9]))?
      | [0-9]+(?:[.,][0-9]{1,2}(?![0-9]))?
    ))
    (?P<reste>[0-9.,]*[0-9])?     # un reste collé : ce n'est pas un nombre écrit à la française
""", re.VERBOSE)
_EURO = r"(?:€|euros?|eur)(?![a-z])"
_SUIVI_D_EURO = re.compile(rf" ?{_EURO}")
_UNITE = re.compile(
    rf" ?(?:(?P<k>ke|keur|k ?{_EURO}|k|mille|milliers?)|(?P<m>m ?{_EURO}|meur|millions?)"
    rf"|(?P<md>mds? ?{_EURO}|milliards?))(?![a-z0-9²])")
# Une unité qui ne suit pas un nombre vaut pour toute la page : « Unité : k€ », « en milliers ».
_PAGE_EN_MILLIERS = re.compile(
    r"(?<![0-9])(?<![0-9] )(?<![a-z])(?:k ?(?:€|euros?\b|eur\b)|ke\b|m ?€|meur\b|m euros?\b|mds? ?€"
    # Dans une phrase (« des milliers d'euros », « deux millions »), le mot n'est pas une unité.
    r"|(?<!des )(?<!plusieurs )(?<!quelques )(?<!un )(?<!deux )(?<!trois )(?<!quatre )(?<!cinq )(?<!dix )"
    r"(?:milliers?|millions?|milliards?)\b(?! de ))"
    r"|\b(?:unites?|montants?)\b[^\n0-9]{0,30}\b(?:[km]\b(?!\.)|milliers?\b|millions?\b|milliards?\b)"
    r"|\bx ?1[ .\u00a0]?000\b")
_FERME = re.compile(rf" ?(?:{_EURO})? ?\)")
# « 4 200 € - Pension » : ce tiret-là sépare deux postes.
_MOINS_APRES = re.compile(rf"(?: ?{_EURO})?(?:-(?![a-z0-9])|[ \t]+-(?! ?[a-z])| ?\(-\))")

_PERTE = re.compile(r"\b(?:deficits?|deficitaire|pertes?|moins-values?|negati(?:f|fs|ve|ves))\b")
_SANS_LIBELLE = rf"\([^)]*\)|{_EURO}|\b(?:montants?|totale?|totaux|sommes?|valeurs?|soit|annee|case|ligne)\b"
_DEDUCTION = re.compile(r"\b(?:deductions?|reductions?|abattements?|deduire|credits? d'impot)\b")

# Un numéro reste un numéro sur toute sa ligne ; les autres mots ne valent que juste avant.
_NUMERO = re.compile(
    r"\b(?:siren|siret|iban|rib|tel|telephone|portable|fax|numero fiscal|spi|rcs)\b"
    r"|\b(?:contrat|police) $"
    r"|(?:\bn°|\bnumero|\bref\.|\bdossier|\bmatricule|(?<!de )\breference|\bcode postal|\bcp)[^0-9\n]{0,25}$")
_DEVISE = r"(?:(?<![a-z])(?:usd|chf|gbp|cad|jpy|dollars?|francs?|livres sterling)(?![a-z])|[$£¥])"
_DEVISE_AVANT = re.compile(_DEVISE)
_PAGE_EN_DEVISE = re.compile(rf"\b(?:en|devises?|unites?|montants?)\b[^\n0-9]{{0,20}}{_DEVISE}")
_ADRESSE = re.compile(r"\b(?:domicile|adresse|code postal|cp|commune)\b")
_AUTRE_UNITE = re.compile(
    r" ?(?:m2|m²|ha|hectares?|km|kwh|usd|\$|£|chf|gbp|dollars?|livres|francs?|ans|mois|jours?"
    r"|trimestres?|parts?|actions?|titres?|points?|personnes?|enfants?)(?![a-z0-9])")
# Après cinq chiffres, un autre mot que ceux-ci est le nom d'une ville.
_SUITE_DE_MONTANT = (
    r"(?:nets?|nettes?|bruts?|brutes?|par|de|dont|et|a|au|en|soit|pour|hors|avant|apres|environ"
    r"|annuels?|imposables?|ttc|ht|puis|ou|declares?)\b")

_MOIS = (
    "janvier|janv", "fevrier|fevr", "mars", "avril|avr", "mai", "juin", "juillet|juil", "aout",
    "septembre|sept", "octobre|oct", "novembre|nov", "decembre|dec",
)
_UN_MOIS = re.compile(rf" (?:{'|'.join(_MOIS)})\b")
_EN_LETTRES = (
    "zero|aucun|aucune|sans", "un|une", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
    "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize", "dix-sept", "dix-huit",
    "dix-neuf", "vingt",
)

_NOMBRE_EN_LETTRES = re.compile("|".join(
    rf"(?P<n{i}>(?<![\w-])(?:{mots})(?![\w-]))" for i, mots in enumerate(_EN_LETTRES)))

# Une négation porte sur les quelques mots qui la suivent, jusqu'à la ponctuation.
_NEGATION = r"(?:non|pas|ni|jamais|sauf|ex|sans|hors|excepte|anciennement|instance de{}){}"
_LOIN = r"\b[^.,;:\n\t0-9]{0,20}$"
_NIE_AVANT = re.compile(r"\b" + _NEGATION.format("|plus", _LOIN))
# « Plus de 8 ans » ne nie pas le nombre, contrairement à « n'est plus marié ».
_NOMBRE_NIE = re.compile(r"\b" + _NEGATION.format("", _LOIN))
_NIE_APRES = re.compile(r"(?:\(e\)|\(ve\))? ?[:?]? ?(?:non|faux)\b")

_FIN_D_OPTION = r"^(?:\((?:e|ve|s|es)\)| ?%| ?ans?\b| ?annees?\b| ?enfants?\b)"
# Une marque inconnue (caractère de police Wingdings, « o », « x », « _ ») à côté d'une option :
# rien ne dit si elle coche. Les signes de ponctuation courants n'en sont pas.
_SIGNE = r"""[^\w\s:;,.\-/()'"*|=%&+<>\u2022\u00ab\u00bb\u20ac]"""
_MARQUE_AVANT = re.compile(rf"(?:{_SIGNE}|(?<![\w'])[b-ln-z_\u00fe]|(?<!\w)_+)[ \t]*$")
_MARQUE_APRES = re.compile(
    rf"(?:\((?:e|ve|s|es)\))?[ \t]*(?:{_SIGNE}|(?<![\w'])[b-ln-z_\u00fe](?=\s|$)|_+)")
_OUI_NON = re.compile(r"(?:\((?:e|ve|s|es)\))?[ :\t]*oui\W+non\b")
_CASE_VIDE = r"[\u2610\u25a1\u25a2\u2751\u2752\u25fb\u25cb]|\[ ?\]|\( ?\)"
_CASE_COCHEE = r"[\u2611\u2612\u2713\u2714\u25a0\u25fc\u25cf]|\[x\]|\(x\)"
_OUI_COCHE = re.compile(
    rf"(?:\((?:e|ve|s|es)\))?\s*:?\s*(?:{_CASE_COCHEE})\s*oui\s*[,/]?\s*(?:{_CASE_VIDE})\s*non[\s.]*")
_CLIENT = re.compile(r"(?:le |la )?(?:client|titulaire|declarant(?: 1)?)(?: est)?|vous etes")
_CONJOINT = re.compile(r"(?:le |la |votre )?(?:conjointe?|declarant 2)(?: est)?")
_TITRES_DE_COLONNES = re.compile(
    r"\b(?:client|titulaire|declarant 1|declar\. 1)\t *(?:conjointe?|declarant 2|declar\. 2)\b")

_CASE = re.compile(rf"(?P<vide>{_CASE_VIDE})|(?P<cochee>{_CASE_COCHEE})")

_TRANCHE = re.compile(r"\b(?:tranches?|tmi|margina(?:l|le|ux))\b")
_AUTRE_TAUX = re.compile(
    r"\b(?:abattements?|deductions?|reductions?|prelevements?|pfu|frais|moyen|rendement|csg)\b")


@lru_cache(maxsize=4096)
def _caractere(c: str) -> tuple[str, bool]:
    """Un caractère normalisé, et s'il portait un accent."""
    if c in _REMPLACEMENTS:
        return _REMPLACEMENTS[c], False
    if c.isspace() and c not in "\t\n\u00a0":
        return " ", False
    decompose = unicodedata.normalize("NFD", c.lower())
    nu = "".join(x for x in decompose if not unicodedata.combining(x))
    return nu, nu != decompose


def _normaliser(texte: str) -> tuple[str, set[int]]:
    """Le texte normalisé et la place des lettres qui avaient un accent."""
    morceaux: list[str] = []
    accents: set[int] = set()
    place = 0
    for c in texte.replace("\r\n", "\n"):
        nu, accent = _caractere(c)
        if accent:
            # Un accent peut aussi être un caractère à part, posé après sa lettre.
            accents.add(place if nu else place - 1)
        morceaux.append(nu)
        place += len(nu)
    # L'espace insécable ne compte qu'entre les chiffres d'un même nombre.
    propre = re.sub(r"(?<![0-9])\u00a0|\u00a0(?![0-9]{3}(?![0-9]))", " ", "".join(morceaux))
    return propre, accents


def normaliser(texte: str) -> str:
    """Minuscules, sans accents, espaces simples. Les colonnes et les lignes restent."""
    return _normaliser(texte)[0]


@dataclass(frozen=True)
class Nombre:
    """Un nombre écrit dans la page."""

    debut: int
    fin: int
    valeur: float
    ecrit: str


def _lire_nombre(ecrit: str) -> float:
    ecrit = re.sub(r"[ \u00a0']", "", ecrit)
    if re.fullmatch(r"[0-9]{1,3}(\.[0-9]{3})+(,[0-9]+)?", ecrit):
        ecrit = ecrit.replace(".", "")
    return float(ecrit.replace(",", "."))


def nombre_seul(ecrit: str) -> float | None:
    """Le nombre que contient un texte comme « 120 000 € », ou None s'il y a autre chose."""
    ecrit = re.sub(rf" ?{_EURO}$", "", normaliser(ecrit).strip())
    m = _NOMBRE.fullmatch(ecrit.removeprefix("-"))
    if m is None or m["reste"]:
        return None
    return _lire_nombre(m["nombre"]) * (-1 if ecrit.startswith("-") else 1)


@dataclass(frozen=True)
class Mention:
    """Une option du champ écrite dans la page : un choix, un taux ou un entier."""

    debut: int
    fin: int
    valeur: Any


class Page:
    """Une page et ce que le code y retrouve."""

    def __init__(self, texte: str):
        self.texte, self._accents = _normaliser(texte)
        self._mentions: dict[str, list[Mention]] = {}
        self._pertes: dict[int, bool] = {}

    @cached_property
    def en_milliers(self) -> bool:
        return _PAGE_EN_MILLIERS.search(self.texte) is not None

    @cached_property
    def en_devise(self) -> bool:
        return _PAGE_EN_DEVISE.search(self.texte) is not None

    @cached_property
    def nombres(self) -> list[Nombre]:
        return [
            Nombre(*m.span("nombre"), _lire_nombre(m["nombre"]), m["nombre"])
            for m in _NOMBRE.finditer(self.texte) if not m["reste"]
        ]

    @cached_property
    def _debuts_des_nombres(self) -> list[int]:
        return [n.debut for n in self.nombres]

    def nombres_entre(self, debut: int, fin: int) -> Iterator[Nombre]:
        for i in range(bisect_left(self._debuts_des_nombres, debut), len(self.nombres)):
            if self.nombres[i].fin > fin:
                return
            yield self.nombres[i]

    # --- Les lignes

    @cached_property
    def _lignes(self) -> list[int]:
        return [0, *(m.end() for m in re.finditer("\n", self.texte))]

    def numero_de_ligne(self, position: int) -> int:
        return bisect_right(self._lignes, position) - 1

    def bornes(self, ligne: int) -> tuple[int, int]:
        if not 0 <= ligne < len(self._lignes):
            return 0, 0
        fin = self._lignes[ligne + 1] - 1 if ligne + 1 < len(self._lignes) else len(self.texte)
        return self._lignes[ligne], fin

    def ligne(self, numero: int) -> str:
        debut, fin = self.bornes(numero)
        return self.texte[debut:fin]

    def avant(self, position: int) -> str:
        """Ce qui précède sur la même ligne, sans remonter trop loin."""
        debut = self.bornes(self.numero_de_ligne(position))[0]
        return self.texte[max(debut, position - _AVANT):position]

    def apres(self, position: int) -> str:
        return self.texte[position:position + _APRES]

    def parle_de_perte(self, position: int) -> bool:
        """La ligne annonce une perte, ou bien son libellé, posé sur les lignes du dessus."""
        numero = self.numero_de_ligne(position)
        if numero not in self._pertes:
            ligne = self.ligne(numero)
            perte = _PERTE.search(ligne) is not None
            for dessus in range(numero - 1, max(-1, numero - 6), -1):
                # On remonte tant que la ligne n'a pas de vrai libellé : « (case 4BB) » ou « montant : » n'en sont pas.
                if perte or re.search(r"[a-z]{4}", re.sub(_SANS_LIBELLE, "", ligne)):
                    break
                ligne = self.ligne(dessus)
                perte = _PERTE.search(ligne) is not None
            self._pertes[numero] = perte
        return self._pertes[numero]

    # --- Les extraits

    def places(self, extrait: str) -> list[tuple[int, int]]:
        """Où l'extrait est écrit, quels que soient les espaces et les retours à la ligne."""
        motif = _motif_de(extrait)
        return [m.span() for m in motif.finditer(self.texte)] if motif else []

    def places_en_cellules(self, extrait: str, coupure: int) -> list[tuple[int, int]]:
        """Où la valeur est écrite quand un tableau la sépare de son libellé.

        Dans « Salaires | 72500 | 48300 », l'extrait « Salaires 48300 » n'est pas écrit d'un seul
        tenant : on cherche le libellé, puis la valeur plus loin sur sa ligne, ou en dessous.
        """
        libelle, valeur = extrait[:coupure].rstrip(" :\t\n-("), _motif_de(extrait[coupure:])
        if valeur is None or not re.search(r"[a-z]{3}", libelle):
            return []
        trouvees = []
        for _, fin_libelle in self.places(libelle)[:_PLACES_MAX]:
            numero = self.numero_de_ligne(fin_libelle)
            debut, fin = fin_libelle, self.bornes(numero)[1]
            if not re.search(r"[a-z0-9]", self.texte[debut:fin]):
                debut, fin = self.bornes(numero + 1)
            trouvees += [m.span() for m in valeur.finditer(self.texte, debut, fin)]
        return trouvees

    # --- Les choix

    def mentions(self, cle: str) -> list[Mention]:
        """Les choix nommés dans la page, dans l'ordre. Le nom le plus long l'emporte."""
        if cle not in self._mentions:
            toutes = [
                Mention(*m.span(), valeur)
                for valeur, motif in _motifs_des_choix(cle) for m in motif.finditer(self.texte)
            ]
            toutes.sort(key=lambda m: (m.debut, -m.fin))
            gardees: list[Mention] = []
            for m in toutes:
                if (not gardees or m.debut >= gardees[-1].fin) and self._sans_ambiguite(cle, m):
                    gardees.append(m)
            self._mentions[cle] = gardees
        return self._mentions[cle]

    def mentions_entre(self, cle: str, debut: int, fin: int) -> list[Mention]:
        toutes = self.mentions(cle)
        premiere = bisect_left(toutes, debut, key=lambda m: m.fin - 1)
        derniere = bisect_left(toutes, fin, key=lambda m: m.debut)
        return toutes[premiere:derniere]

    def _sans_ambiguite(self, cle: str, m: Mention) -> bool:
        mot = self.texte[m.debut:m.fin]
        if mot not in MOTS_AMBIGUS or m.fin - 1 in self._accents:
            return True
        if mot == "marie" and re.match(r" (?!sous|depuis|avec|en |sans)[a-z]", self.apres(m.fin)):
            return False  # « Marie GRAHAM »
        numero = self.numero_de_ligne(m.debut)
        autour = self.texte[max(self.bornes(numero - 1)[0], m.debut - 2 * _AVANT):m.debut]
        return re.search(SUJETS[cle], autour) is not None


@lru_cache(maxsize=256)
def _motif_de(extrait: str) -> re.Pattern | None:
    mots = normaliser(extrait).split()
    if not mots:
        return None
    # Un extrait qui commence ou finit par un signe n'a pas de limite de mot à respecter.
    avant = r"(?<!\w)" if mots[0][0].isalnum() else ""
    apres = r"(?!\w)" if mots[-1][-1].isalnum() else ""
    return re.compile(avant + r"\s+".join(map(re.escape, mots)) + apres)


@lru_cache(maxsize=16)
def _motifs_des_choix(cle: str) -> list[tuple[str, re.Pattern]]:
    return [
        (valeur, re.compile(rf"(?<!\w)(?:{re.sub(r'(?<!\]) (?!\]|\))', r'\\s+', mots)})(?!\w)"))
        for valeur, mots in CHOIX.get(cle, {}).items()
    ]


# --- L'examen d'une valeur


def extrait_utilisable(extrait: Any) -> bool:
    """Un extrait court avec au moins un mot : un chiffre seul ne dit pas de quoi il parle."""
    return (
        isinstance(extrait, str) and len(extrait) <= EXTRAIT_MAX
        and re.search(r"[^\W\d_]{2}", extrait) is not None
    )


def _montre_une_case(champ: ChampV1, extrait: Any) -> bool:
    """« ☒ 41 % » n'a pas de mot, mais sa case dit que c'est une réponse."""
    return (
        champ.genre in ("choix", "entier") and isinstance(extrait, str)
        and len(extrait) <= EXTRAIT_MAX and _CASE.search(normaliser(extrait)) is not None
    )


def cite_un_extrait(champ: ChampV1) -> bool:
    """Une date et un code postal ont une forme assez précise pour s'en passer."""
    return champ.genre not in ("date", "texte")


def examiner(page: Page, champ: ChampV1, valeur: Any, extrait: Any) -> str | None:
    """None si la valeur est écrite dans la page, sinon la raison de l'écarter.

    La valeur a déjà le bon genre et respecte les bornes du champ.
    """
    if champ.genre == "date":
        return None if _date_ecrite(page, valeur) else "date absente du document"
    if champ.genre == "texte":
        return None if _texte_ecrit(page, valeur) else "texte absent du document"
    if not extrait_utilisable(extrait) and not _montre_une_case(champ, extrait):
        if champ.genre == "nombre" and abs(valeur) >= PETIT_NOMBRE:
            return _examiner_montant(page, champ, valeur, page.nombres)
        return SANS_EXTRAIT
    extrait = normaliser(extrait)
    places = page.places(extrait)
    if not places:
        coupure = _debut_de_la_valeur(champ, valeur, extrait)
        places = page.places_en_cellules(extrait, coupure) if coupure else []
    if not places:
        return EXTRAIT_ABSENT
    if champ.genre == "nombre":
        nombres = (n for place in places for n in page.nombres_entre(*place))
        motif = _examiner_montant(page, champ, valeur, nombres)
        return EXTRAIT_AUTRE if motif == "montant absent du document" else motif
    # Aucun champ oui/non aujourd'hui : sans règle, on ne propose rien.
    dit = champ.genre in ("entier", "choix") and any(
        _option_ecrite(page, champ, valeur, *place) for place in places)
    return None if dit else EXTRAIT_AUTRE


def _debut_de_la_valeur(champ: ChampV1, valeur: Any, extrait: str) -> int | None:
    seul = Page(extrait)
    if champ.cle in CHOIX:
        motif = dict(_motifs_des_choix(champ.cle)).get(valeur)
        m = motif.search(extrait) if motif else None
        return m.start() if m else None
    debuts = [n.debut for n in seul.nombres if _egal(n.valeur, float(valeur))]
    return debuts[-1] if debuts else None


def _egal(ecrit: float, valeur: float) -> bool:
    return abs(ecrit - abs(valeur)) < 0.005


# --- Les montants


def _examiner_montant(page: Page, champ: ChampV1, valeur: float, nombres) -> str | None:
    # Le nombre de parts a un maximum et n'est pas en euros : l'unité de la page ne le concerne pas.
    en_euros = champ.maximum is None
    motif = "montant absent du document"
    for n in nombres:
        apres = page.apres(n.fin)
        unite = _UNITE.match(apres)
        multiples = (1,)
        if unite:
            multiples = ({"k": 10**3, "m": 10**6, "md": 10**9}[unite.lastgroup],)
        elif en_euros and page.en_milliers:
            multiples = (10**3, 10**6)
        if multiples != (1,):
            if any(_egal(n.valeur * m, valeur) for m in (1, *multiples)):
                motif = EN_MILLIERS
            continue
        if not _egal(n.valeur, valeur):
            continue
        avant = page.avant(n.debut)
        if _colle(n, avant, apres):
            continue
        if en_euros and _autre_chose(page, n, avant, apres):
            motif = PAS_UN_MONTANT
            continue
        perte = valeur > 0 and en_euros and page.parle_de_perte(n.debut)
        signe = _signe(avant, apres, jamais_negatif=champ.minimum is not None)
        if signe == ("moins" if valeur < 0 else "plus") and not perte:
            return None
        motif = SIGNE_AMBIGU
    return motif


def _colle(n: Nombre, avant: str, apres: str) -> bool:
    """Un nombre pris dans une référence, une date ou un pourcentage."""
    return bool(
        (avant[-1:].isalpha() and not avant.endswith("eur"))
        or (apres[:1].isalpha() and not re.match(_EURO, apres))
        or re.match(r" ?%|/[0-9]|\n0[0-9]{2}(?![0-9])", apres)
        or re.search(r"[0-9]/$", avant)
    )


def _autre_chose(page: Page, n: Nombre, avant: str, apres: str) -> bool:
    """Le nombre a la forme d'un code postal, d'une année, d'un numéro ou d'une autre mesure."""
    if (_NUMERO.search(avant) or _AUTRE_UNITE.match(apres)
            or _DEVISE_AVANT.search(avant[-10:])):
        return True
    if n.ecrit.startswith("0") and n.valeur >= 1:
        return True
    if _SUIVI_D_EURO.match(apres) or "," in n.ecrit:
        return False
    if n.ecrit.count(" ") and len(re.findall(r"[ \u00a0]", n.ecrit)) > 1:
        return True  # « 45 120 000 » : quarante-cinq millions, ou deux colonnes ?
    if page.en_devise or _DEVISE_AVANT.search(avant):
        return True
    if n.valeur >= 10**8 or _UN_MOIS.match(apres):
        return True
    if re.fullmatch(r"(?:19|20)[0-9]{2}", n.ecrit):
        return True
    return len(n.ecrit) == 5 and n.ecrit.isdigit() and bool(
        re.match(rf" (?!{_SUITE_DE_MONTANT})[a-z]", apres) or _ADRESSE.search(avant))


def _signe(avant: str, apres: str, *, jamais_negatif: bool) -> str:
    if _MOINS_APRES.match(apres):
        return "ambigu"
    if avant.endswith("-"):
        return "ambigu" if avant[-2:-1].isalnum() else "moins"
    if avant.endswith("- "):
        # « Résidence principale - 620 000 € » : le tiret sépare le libellé du montant.
        separe = jamais_negatif and re.search(r"[a-z):] ?- $", avant)
        return "plus" if separe and not (_PERTE.search(avant) or _DEDUCTION.search(avant)) else "ambigu"
    if avant.endswith("(") and _FERME.match(apres):
        return "ambigu"
    return "plus"


# --- Les options : un choix, une tranche d'imposition ou un entier suivent les mêmes règles
#
# Règle générale : quand plusieurs options du même champ se côtoient, l'une n'est retenue que si la
# mise en page la désigne sans doute possible. Sinon la valeur est écartée.


def _option_ecrite(page: Page, champ: ChampV1, valeur: Any, debut: int, fin: int) -> bool:
    """L'extrait contient cette option, retenue, et aucune autre option retenue."""
    lues = [
        o for o in _options(page, champ, debut, fin)
        # Un entier peut en côtoyer d'autres sans rapport : seul celui qu'on cherche compte.
        if champ.genre != "entier" or o.valeur == valeur
    ]
    return {o.valeur for o in lues if _retenue(page, champ, o)} == {valeur}


def _options(
    page: Page, champ: ChampV1, debut: int, fin: int, *, annonce: bool = False
) -> list[Mention]:
    """Les options du champ écrites entre deux positions, dans l'ordre."""
    if champ.cle in CHOIX:
        return page.mentions_entre(champ.cle, debut, fin)
    options = []
    if champ.genre == "choix":  # la tranche d'imposition
        bareme = {float(c.valeur): c.valeur for c in champ.choix}
        annonce = annonce or _TRANCHE.search(page.texte, debut, fin) is not None
        for n in page.nombres_entre(debut, fin):
            suite = page.apres(n.fin)
            en_taux = re.match(r" ?%", suite)
            if n.valeur in bareme and (en_taux or (
                    annonce and not _SUIVI_D_EURO.match(suite) and not _colle(n, "", suite))):
                options.append(Mention(n.debut, n.fin, bareme[n.valeur]))
        return options
    for n in page.nombres_entre(debut, fin):
        avant = "" if n.valeur >= 1900 else page.avant(n.debut)
        if not _UNITE.match(page.apres(n.fin)) and not _colle(n, avant, page.apres(n.fin)):
            options.append(Mention(n.debut, n.fin, n.valeur))
    options += [
        Mention(*m.span(), int(m.lastgroup[1:]))
        for m in _NOMBRE_EN_LETTRES.finditer(page.texte, debut, fin)
    ]
    return sorted(options, key=lambda o: o.debut)


def _retenue(page: Page, champ: ChampV1, o: Mention) -> bool:
    negation = _NOMBRE_NIE if champ.genre == "entier" else _NIE_AVANT
    if _niee(page, negation, o):
        return False
    numero = page.numero_de_ligne(o.debut)
    # Au-delà de 300 caractères, on ne relit que les alentours.
    debut, fin = page.bornes(numero)
    debut, fin = max(debut, o.debut - 300), min(fin, o.fin + 300)
    voisines = _options(page, champ, debut, fin)
    cases = list(_CASE.finditer(page.texte, debut, fin))
    if cases and _coche_oui(page, champ, o, voisines, debut, fin):
        return _groupe_sans_conflit(page, champ, o, numero)
    if cases:
        return (
            _cochee(page, champ, o, voisines, cases, debut, fin)
            and _groupe_sans_conflit(page, champ, o, numero)
            and _parle_du_champ(page, champ, o, page.texte[debut:cases[0].start()], numero, coche=True)
        )
    if (_MARQUE_AVANT.search(page.avant(o.debut)) or _MARQUE_APRES.match(page.apres(o.fin))
            or _OUI_NON.match(page.apres(o.fin))):
        return False
    if champ.genre == "entier":
        if _en_liste(page, champ, o, voisines):
            return False
    elif not _bonne_colonne(page, champ, o, [v for v in voisines if not _niee(page, negation, v)]):
        return False
    # Une liste verticale, dont la première option peut suivre le titre : « Civilité : M. », puis « Mme »
    # seul en dessous. Rien ne dit quelle ligne est retenue.
    dessus, dessous = _ligne_voisine(page, numero, -1), _ligne_voisine(page, numero, 1)
    if _que_des_options(page, champ, dessous):
        return False
    if _que_des_options(page, champ, numero) and (
        _options(page, champ, *page.bornes(dessus)) or _que_des_marques(page.ligne(dessus))
        or _que_des_marques(page.ligne(dessous))
    ):
        return False
    return _parle_du_champ(page, champ, o, page.avant(o.debut), numero, coche=False)


def _niee(page: Page, negation: re.Pattern, o: Mention) -> bool:
    return bool(negation.search(page.avant(o.debut)) or _NIE_APRES.match(page.apres(o.fin)))


def _cochee(
    page: Page, champ: ChampV1, o: Mention, options: list[Mention], cases: list[re.Match],
    debut: int, fin: int,
) -> bool:
    """La case de cette option est la seule cochée, et chaque option de la ligne a la sienne.

    Les cases sont soit toutes avant leur option, soit toutes après. La première et la dernière le
    disent : « Civilité : ☐ M. ☒ Mme » ou « M. ☐ Mme ☒ ». Si les deux se contredisent, on écarte.
    """
    if sum(c["cochee"] is not None for c in cases) != 1:
        return False
    titre = page.texte[debut:cases[0].start()].strip()
    case_en_tete = not titre or titre.endswith(":") or _nomme_la_personne(champ, titre) or (
        not _options(page, champ, debut, cases[0].start())
        and re.search(SUJETS.get(champ.cle, r"(?!)"), titre) is not None)
    case_en_fin = not re.search(r"[a-z0-9]", page.texte[cases[-1].end():fin])
    if case_en_tete == case_en_fin:
        return False
    a_elle = {}
    for x in options:
        for c in cases:
            entre = page.texte[c.end():x.debut] if case_en_tete else re.sub(
                _FIN_D_OPTION, "", page.texte[x.fin:c.start()])
            place = c.end() <= x.debut if case_en_tete else c.start() >= x.fin
            if place and not entre.strip():
                a_elle[x] = c
    return len(a_elle) == len(options) and o in a_elle and a_elle[o]["cochee"] is not None


def _nomme_la_personne(champ: ChampV1, titre: str) -> bool:
    """« Client ☒ M. », « Vous êtes ☒ marié » : la personne tient lieu de titre."""
    personne = _CONJOINT if champ.cle.startswith("conjoint_") else _CLIENT
    return personne.fullmatch(titre) is not None


def _coche_oui(
    page: Page, champ: ChampV1, o: Mention, options: list[Mention], debut: int, fin: int
) -> bool:
    """« Marié : ☒ Oui ☐ Non », seul sur sa ligne."""
    titre = page.texte[debut:o.debut].strip()
    return (
        champ.cle in CHOIX and len(options) == 1
        and (not titre or _nomme_la_personne(champ, titre))
        and _OUI_COCHE.fullmatch(page.texte, o.fin, fin) is not None
    )


def _ligne_voisine(page: Page, numero: int, pas: int) -> int:
    """La première ligne non vide au-dessus ou en dessous."""
    for n in range(numero + pas, numero + 20 * pas, pas):
        if page.ligne(n)[:200].strip():
            return n
    return numero + pas


def _groupe_sans_conflit(page: Page, champ: ChampV1, o: Mention, numero: int) -> bool:
    """Les options des lignes voisines ont aussi leur case, et aucune autre n'est cochée."""
    for pas in (-1, 1):
        for n in range(numero + pas, numero + 10 * pas, pas):
            debut, fin = page.bornes(n)
            autres = _options(page, champ, debut, min(fin, debut + 300))
            cases = list(_CASE.finditer(page.texte, debut, min(fin, debut + 300)))
            if not cases:
                sans_titre = champ.genre == "choix" and _que_des_options(page, champ, numero)
                if _que_des_options(page, champ, n) or (sans_titre and autres):
                    return False
                if page.texte[debut:fin].strip():
                    break
            if autres and any(c["cochee"] for c in cases):
                return False
    return True


def _en_liste(page: Page, champ: ChampV1, o: Mention, voisines: list[Mention]) -> bool:
    """« Enfants : 1 2 3 », « 3 ans 8 ans » : plusieurs réponses possibles, aucune désignée."""
    if champ.cle == "annee_revenus":
        return False
    if (re.match(r"(?:[ \t/|,;]|\b(?:ou|et)\b)+(?:[b-z_] )?[0-9]", page.apres(o.fin))
            or re.search(r"[0-9](?:[ \t/|,;]|\b(?:ou|et)\b)+(?:[b-z_] )?$", page.avant(o.debut))):
        return True
    unite = r"\s?(?:ans?|annees?)\b" if champ.cle == "horizon_placement_ans" else r"\s?enfants?\b"
    return re.match(unite, page.apres(o.fin)) is not None and any(
        v.valeur != o.valeur and re.match(unite, page.apres(v.fin)) for v in voisines)


def _bonne_colonne(page: Page, champ: ChampV1, o: Mention, options: list[Mention]) -> bool:
    """Deux options sur une ligne : seul un tableau « Client | Conjoint » dit à qui est chacune."""
    if len({x.valeur for x in options}) < 2:
        return True
    numero = page.numero_de_ligne(o.debut)
    debut, _ = page.bornes(numero)
    cellules = page.ligne(numero).split("\t")
    if len(cellules) != 3 or not any(
        _TITRES_DE_COLONNES.search(page.ligne(n)) for n in range(max(0, numero - 40), numero)
    ):
        return False
    def colonne(x: Mention) -> int:
        return page.texte.count("\t", debut, x.debut)
    return (
        sorted(map(colonne, options)) == [1, 2]
        and colonne(o) == (2 if champ.cle.startswith("conjoint_") else 1)
    )


def _que_des_options(page: Page, champ: ChampV1, numero: int) -> bool:
    """La ligne ne contient que des options, avec au plus une marque ou une unité."""
    debut, fin = page.bornes(numero)
    if not 0 < fin - debut < 100:
        return False
    options = _options(page, champ, debut, fin, annonce=True)
    if champ.genre == "entier" and champ.maximum is not None:
        options = [o for o in options if o.valeur <= champ.maximum]  # « 45 000 » n'est pas une durée
    reste, place = "", debut
    for o in options:
        reste += re.sub(_FIN_D_OPTION, "", page.texte[place:o.debut]) + " "
        place = o.fin
    reste += re.sub(_FIN_D_OPTION, "", page.texte[place:fin])
    return bool(options) and not re.search(r"[a-z0-9]{2}", reste)


def _que_des_marques(ligne: str) -> bool:
    return bool(ligne.strip()) and not re.search(r"[a-z]{2}|[0-9]", ligne)


def _parle_du_champ(
    page: Page, champ: ChampV1, o: Mention, avant: str, numero: int, *, coche: bool
) -> bool:
    """Un nombre seul ne dit pas de quoi il parle : il faut un mot du champ, ou son titre."""
    if champ.cle in CHOIX:
        return True
    titre = _titre(page, numero) if coche and not re.search(r"[a-z]{3}", avant) else ""
    if champ.genre == "choix":
        annonce = f"{titre} {avant} {page.apres(o.fin).partition(chr(10))[0]}"
        if _TRANCHE.search(f"{titre} {avant}"):
            return True
        return not _AUTRE_TAUX.search(f"{annonce} {page.ligne(numero)[:500]}") and not (
            coche and titre)
    avant_attendu, apres_attendu = ENTIERS[champ.cle]
    apres = page.apres(o.fin).partition("\n")[0]
    if re.search(avant_attendu, avant) or re.match(apres_attendu, apres):
        return True
    if not coche or re.search(r"[a-z]{3}", avant):
        return False
    if titre:
        return re.search(avant_attendu, titre) is not None
    return champ.cle == "horizon_placement_ans" and re.match(r" ?ans\b", apres) is not None


def _titre(page: Page, numero: int) -> str:
    """La ligne qui annonce une liste de cases : la première sans case, en remontant."""
    for n in range(numero - 1, max(-1, numero - 12), -1):
        ligne = page.ligne(n)[:200]
        if ligne.strip() and not _CASE.search(ligne):
            return ligne
    return ""


# --- Les dates et les textes


def _date_ecrite(page: Page, iso: str) -> bool:
    d = date.fromisoformat(iso)
    jour, mois = f"0?{d.day}", f"0?{d.month}"
    formes = (
        rf"{jour} ?([/.-]) ?{mois} ?\1 ?{d.year}",
        rf"(?<![0-9] ){d.day:02} {d.month:02} {d.year}(?! [0-9])",
        rf"{jour}(?:er)?\s+(?:{_MOIS[d.month - 1]})\.?\s+{d.year}",
        re.escape(iso),
    )
    return any(re.search(rf"(?<![0-9])(?<![0-9][/.-]){f}(?![0-9])", page.texte) for f in formes)


def _texte_ecrit(page: Page, valeur: str) -> bool:
    # Un code postal a la forme d'un montant : suivi d'un euro, c'en est un.
    return any(not _SUIVI_D_EURO.match(page.apres(fin)) for _, fin in page.places(valeur))
