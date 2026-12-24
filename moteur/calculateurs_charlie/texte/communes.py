"""Le référentiel des communes : commune, code postal, code INSEE, département, sans réseau.

Sources embarquées : le Code officiel géographique de l'INSEE, millésime 2026 (communes depuis
1943, arrondissements, départements, pays), et la base officielle des codes postaux de La Poste.
Une personne née à l'étranger porte le code INSEE du pays (99xxx).
"""

from __future__ import annotations

import csv
import gzip
import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime

from calculateurs_charlie.texte.plis import deplier

MILLESIME = "2026"
_FICHIER = f"communes_{MILLESIME}.csv.gz"

ABSENTE = "absente"
INCONNUE = "inconnue"
AMBIGUE = "ambigue"
HORS_DEPARTEMENT = "hors_departement"
PAYS_INCONNU = "pays_inconnu"


@dataclass(frozen=True)
class LieuDeNaissance:
    """`codes` : les codes INSEE à essayer, du plus précis (arrondissement, code d'alors) au plus
    courant (commune, code d'aujourd'hui) ; vide si rien de sûr.
    """

    codes: tuple[str, ...] = ()
    libelle: str = ""
    actuel: str | None = None
    etranger: bool = False
    raison: str | None = None
    departements: tuple[str, ...] = field(default_factory=tuple)

    @property
    def code(self) -> str | None:
        return self.codes[0] if self.codes else None


def cle_de_lieu(texte: str) -> str:
    """Forme de comparaison d'un nom de lieu : sans accents ni ligatures, en capitales, ponctuation
    ramenée à des espaces, « SAINT » et « SAINTE » abrégés (« ST », « STE »).
    """
    v = re.sub(r"[^A-Z0-9]+", " ", deplier(texte).upper()).strip()
    v = re.sub(r"\bSAINTE\b", "STE", v)
    return re.sub(r"\bSAINT\b", "ST", v)


_table: dict | None = None


def _table_vide() -> dict:
    return {"C": {}, "A": {}, "P": {}, "D": {}, "DL": {}, "L": {}, "CP": {}, "L5": {}, "N": {}, "M": {},
            "NOM": {}, "COURANTS": {}, "ARR": {}, "ACTUEL": {}, "CLES": {}, "ISO": {}}


def _index_des_communes(table: dict) -> None:
    """Les index déduits des lignes lues."""
    for cle, entrees in table["C"].items():
        for code, _debut, fin, actuel, libelle in entrees:
            table["CLES"].setdefault(code, set()).add(cle)
            if actuel:
                table["ACTUEL"].setdefault(code, actuel)
            if not fin and actuel == code:
                table["COURANTS"].setdefault(cle, set()).add(code)
                table["NOM"].setdefault(code, libelle)
    for (ville, numero), code in table["A"].items():
        table["ARR"][code] = (ville, numero)


def _charger() -> dict:
    """Fichier absent : table vide."""
    global _table
    if _table is None:
        from importlib import resources

        table: dict = _table_vide()
        try:
            fichier = resources.files("calculateurs_charlie.texte.donnees") / _FICHIER
            with gzip.open(fichier.open("rb"), "rt", encoding="utf-8") as flux:
                for ligne in csv.reader(flux):
                    nature = ligne[0]
                    if nature == "C":
                        table["C"].setdefault(ligne[1], []).append(tuple(ligne[2:7]))
                    elif nature == "A":
                        table["A"][(ligne[1], int(ligne[2]))] = ligne[3]
                    elif nature == "P":
                        table["P"][ligne[1]] = (ligne[2], ligne[3])
                        if re.fullmatch(r"[A-Z]{2}", ligne[1]):
                            table["ISO"].setdefault(ligne[2], set()).add(ligne[1])
                    elif nature == "D":
                        table["D"][ligne[1]] = ligne[2]
                        table["DL"][ligne[2]] = ligne[3]
                    elif nature == "L":
                        _, code, cp, cle_l5 = ligne
                        table["L"].setdefault(code, []).append((cp, cle_l5))
                        table["CP"].setdefault(cp, []).append((code, cle_l5))
                        if cle_l5:
                            table["L5"].setdefault(cle_l5, []).append((code, cp))
                    elif nature == "N":
                        table["N"].setdefault(ligne[1], set()).add(ligne[2])
                    elif nature == "M":
                        table["M"][ligne[1]] = ligne[2]
        except (FileNotFoundError, ModuleNotFoundError, OSError):
            table = _table_vide()
        _index_des_communes(table)
        _table = table
    return _table


_PARENTS = {"PARIS": "75056", "LYON": "69123", "MARSEILLE": "13055"}
_CP_ARRONDISSEMENT = {"PARIS": ("750", "751"), "LYON": ("6900", None), "MARSEILLE": ("130", None)}
_RE_ARRONDISSEMENT = re.compile(
    r"^(PARIS|LYON|MARSEILLE) (\d{1,2}) ?(?:E|EME|ER|ERE)?(?: ARRONDISSEMENT)?$"
)
_RE_QUEUE = re.compile(r"^(.*?)\s*(?:\(([^()]*)\)|,\s*([^,]+))\s*$")


def departement_de(valeur) -> str | None:
    """Le département d'un code de département ou d'un code postal : « 74 », « 2A », « 974 », « 74700
    » -> « 74 ».
    """
    brut = re.sub(r"\s+", "", str(valeur or "")).upper()
    if brut in ("2A", "2B"):
        return brut
    if not brut.isdigit():
        return None
    if len(brut) == 2 and brut not in ("00", "20"):
        return brut
    if len(brut) == 3 and brut[:2] in ("97", "98"):
        return brut
    if len(brut) == 5:
        if brut.startswith("980"):
            return None
        if brut[:2] in ("97", "98"):
            return brut[:3]
        if brut.startswith("20"):
            return "2A" if brut < "20200" else "2B"
        return brut[:2] if brut[:2] != "00" else None
    return None


def _departement_du_code(code: str) -> str:
    return code[:3] if code[:2] in ("97", "98") else code[:2]


def _jour(valeur) -> str | None:
    """La date de naissance en ISO (« 1960-08-30 »), d'une date, d'un ISO ou d'un JJ/MM/AAAA."""
    if isinstance(valeur, datetime):
        return valeur.date().isoformat()
    if isinstance(valeur, date):
        return valeur.isoformat()
    texte = str(valeur or "").strip()
    for forme in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(texte[:10], forme).date().isoformat()
        except ValueError:
            continue
    return None


_FRANCE = re.compile(r"^(FRANCE|FR|FRA|REPUBLIQUE FRANCAISE)\b")


def _est_la_france(cle: str) -> bool:
    """« France », « France (Métropole) », « France (Guadeloupe) », « FR »."""
    return bool(_FRANCE.match(cle))


_NATIONS_DU_ROYAUME_UNI = frozenset({"ANGLETERRE", "ECOSSE", "PAYS DE GALLES", "IRLANDE DU NORD"})


def _pays(cle: str) -> tuple[str, str] | None:
    if cle in _NATIONS_DU_ROYAUME_UNI:
        return _charger()["P"].get("ROYAUME UNI")
    return _charger()["P"].get(cle)


def _etranger(texte: str) -> LieuDeNaissance:
    trouve = _pays(cle_de_lieu(texte))
    if trouve is None:
        return LieuDeNaissance(libelle=texte.strip(), etranger=True, raison=PAYS_INCONNU)
    return LieuDeNaissance(codes=(trouve[0],), libelle=trouve[1], etranger=True, actuel=trouve[0])


def _arrondissement(ville: str, numero: int) -> LieuDeNaissance | None:
    code = _charger()["A"].get((ville, numero))
    if code is None:
        return None
    rang = "1er" if numero == 1 else f"{numero}e"
    return LieuDeNaissance(codes=(code, _PARENTS[ville]), libelle=f"{ville.title()} {rang} Arrondissement",
                           actuel=code)


def _arrondissement_du_code_postal(ville: str, code_postal: str) -> int | None:
    if not (code_postal.isdigit() and len(code_postal) == 5):
        return None
    prefixe, autre = _CP_ARRONDISSEMENT[ville]
    for p in (prefixe, autre):
        if p and code_postal.startswith(p):
            numero = int(code_postal[len(p):])
            return numero or None
    return None


def lieu_de_naissance(commune, *, departement_ou_code_postal=None, pays=None,
                      date_naissance=None) -> LieuDeNaissance:
    """Le lieu de naissance au Code officiel géographique."""
    brut = " ".join(str(commune or "").split())
    queue = None
    m = _RE_QUEUE.match(brut)
    if m and m[1]:
        brut, queue = m[1], (m[2] or m[3] or "").strip()
    departement = departement_de(departement_ou_code_postal)
    code_postal = re.sub(r"\s+", "", str(departement_ou_code_postal or ""))

    if queue:
        cle_queue = cle_de_lieu(queue)
        d = departement_de(queue) or _charger()["D"].get(cle_queue)
        if d:
            departement = departement or d
        elif _est_la_france(cle_queue):
            pass
        elif _pays(cle_queue) is not None and not pays:
            pays = queue
        elif _pays(cle_de_lieu(brut)) is not None and not pays:
            pays = brut

    if pays and str(pays).strip():
        cle_pays = cle_de_lieu(str(pays))
        if not _est_la_france(cle_pays):
            return _etranger(str(pays))

    cle = cle_de_lieu(brut)
    if not cle:
        return LieuDeNaissance(raison=ABSENTE)

    a = _RE_ARRONDISSEMENT.match(cle)
    if a:
        trouve = _arrondissement(a[1], int(a[2]))
        if trouve is not None:
            return trouve
    if cle in _PARENTS:
        numero = _arrondissement_du_code_postal(cle, code_postal)
        trouve = _arrondissement(cle, numero) if numero else None
        if trouve is not None:
            return trouve

    entrees = _charger()["C"].get(cle) or []
    if not entrees:
        return LieuDeNaissance(libelle=brut, raison=INCONNUE)

    if departement:
        dans = [e for e in entrees
                if _departement_du_code(e[0]) == departement or (e[3] and _departement_du_code(e[3]) == departement)]
        if not dans:
            return LieuDeNaissance(libelle=entrees[0][4], raison=HORS_DEPARTEMENT,
                                   departements=_departements(entrees))
        entrees = dans

    jour = _jour(date_naissance)
    if jour:
        alors = [e for e in entrees if e[1] <= jour and (not e[2] or jour < e[2])]
        if alors:
            entrees = alors

    codes = sorted({e[0] for e in entrees})
    actuels = {e[3] for e in entrees}
    if len(codes) == 1:
        code = codes[0]
        actuel = next((e[3] for e in entrees if e[3]), "")
        return LieuDeNaissance(codes=tuple(dict.fromkeys(c for c in (code, actuel) if c)),
                               libelle=_libelle(entrees, code), actuel=actuel or code)
    if len(actuels) == 1 and "" not in actuels:
        actuel = actuels.pop()
        return LieuDeNaissance(codes=(actuel, *[c for c in codes if c != actuel]),
                               libelle=_libelle(entrees, actuel), actuel=actuel)
    return LieuDeNaissance(libelle=_libelle(entrees, codes[0]), raison=AMBIGUE,
                           departements=_departements(entrees))


def _departements(entrees) -> tuple[str, ...]:
    return tuple(sorted({_departement_du_code(e[3] or e[0]) for e in entrees}))


def _libelle(entrees, code: str) -> str:
    """Le nom de la commune pour ce code, le plus récent."""
    noms = sorted((e for e in entrees if e[0] == code), key=lambda e: e[1])
    return noms[-1][4] if noms else ""


@dataclass(frozen=True)
class Commune:
    """Une commune en vigueur, ou un arrondissement de Paris, Lyon, Marseille."""

    code_insee: str
    nom: str
    departement: str
    codes_postaux: tuple[str, ...] = ()
    code_postal: str | None = None
    code_insee_commune: str = ""
    arrondissement: int | None = None


@dataclass(frozen=True)
class Recherche:
    """Ce que la recherche d'une commune par son nom a trouvé : `commune`, ou rien et `raison`
    (`ABSENTE`, `INCONNUE`, `AMBIGUE`, `HORS_DEPARTEMENT`).
    """

    commune: Commune | None = None
    raison: str | None = None
    departements: tuple[str, ...] = ()
    codes_postaux: tuple[str, ...] = ()

    @property
    def code_postal(self) -> str | None:
        if self.commune is not None:
            return self.commune.code_postal
        return self.codes_postaux[0] if len(self.codes_postaux) == 1 else None


_RE_CODE_POSTAL = re.compile(r"^\d{5}$")


def _cp(valeur) -> str | None:
    brut = re.sub(r"\s+", "", str(valeur or ""))
    return brut if _RE_CODE_POSTAL.match(brut) else None


def _couples(code: str) -> list[tuple[str, str]]:
    """Les couples La Poste (code postal, clé de la ligne 5) d'un code en vigueur ; pour Paris, Lyon,
    Marseille (code de la commune), ceux de tous leurs arrondissements.
    """
    table = _charger()
    if code in _PARENTS.values():
        return [c for arr, (ville, _n) in table["ARR"].items() if _PARENTS[ville] == code
                for c in table["L"].get(arr, [])]
    return table["L"].get(code, [])


def _commune(code: str, codes_postaux: tuple[str, ...] | None = None) -> Commune | None:
    """La commune d'un code en vigueur ou d'un arrondissement ; `codes_postaux` restreint ses codes
    postaux (une localité de la ligne 5).
    """
    table = _charger()
    arrondissement = table["ARR"].get(code)
    if arrondissement is not None:
        ville, numero = arrondissement
        parent = _PARENTS[ville]
        nom = table["NOM"].get(parent, ville.title())
    else:
        parent, numero = code, None
        nom = table["NOM"].get(code)
        if nom is None:
            return None
    couples = _couples(code)
    tous = tuple(sorted({cp for cp, _ in couples}))
    if codes_postaux:
        retenus = tuple(sorted(set(codes_postaux)))
        principal = retenus[0]
    else:
        retenus = tous
        propres = sorted(cp for cp, l5 in couples if not l5)
        principal = (propres or list(tous) or [None])[0]
        if code in _PARENTS.values():
            principal = None
    return Commune(code_insee=code, nom=nom, departement=_departement_du_code(code), codes_postaux=retenus,
                   code_postal=principal, code_insee_commune=parent, arrondissement=numero)


def _actuel(code: str) -> str:
    """Le code en vigueur qui porte aujourd'hui un code d'hier ('' si aucun d'unique)."""
    table = _charger()
    if code in table["NOM"] or code in table["ARR"]:
        return code
    return table["ACTUEL"].get(code, "")


def commune_du_code_insee(code) -> Commune | None:
    """« 74256 » -> Sallanches, ses codes postaux ; « 75112 » -> Paris 12e."""
    brut = re.sub(r"\s+", "", str(code or "")).upper()
    if not re.fullmatch(r"(?:\d{5}|2[AB]\d{3})", brut) or brut.startswith("99"):
        return None
    actuel = _actuel(brut)
    if not actuel:
        return None
    if actuel == brut:
        return _commune(brut)
    noms = _charger()["CLES"].get(brut, set())
    propres = tuple(cp for cp, l5 in _couples(actuel) if l5 and l5 in noms)
    return _commune(actuel, propres or None)


_Candidat = tuple[str, "tuple[str, ...] | None", frozenset]


def _candidats_en_vigueur(cle: str) -> list[_Candidat]:
    table = _charger()
    a = _RE_ARRONDISSEMENT.match(cle)
    if a:
        code = table["A"].get((a[1], int(a[2])))
        return [(code, None, frozenset({_departement_du_code(code)}))] if code else []
    codes = set(table["COURANTS"].get(cle, ())) | set(table["N"].get(cle, ()))
    return [(c, None, frozenset({_departement_du_code(c)})) for c in sorted(codes)]


def _candidats_anciens(cle: str) -> list[_Candidat]:
    """Les anciens lieux de ce nom : la ligne 5 de La Poste (une localité, son code postal), les
    anciens noms du COG (la commune qui les porte aujourd'hui).
    """
    table = _charger()
    par_code: dict[str, tuple[set, set]] = {}
    for code, cp in table["L5"].get(cle, ()):
        cps, deps = par_code.setdefault(code, (set(), set()))
        cps.add(cp)
        deps.add(_departement_du_code(code))
    for code, _debut, fin, actuel, _libelle in table["C"].get(cle, ()):
        if not actuel:
            continue
        cps, deps = par_code.setdefault(actuel, (set(), set()))
        deps.update({_departement_du_code(code), _departement_du_code(actuel)})
    return [(code, tuple(sorted(cps)) or None, frozenset(deps)) for code, (cps, deps) in sorted(par_code.items())]


def _codes_postaux_du_candidat(c: _Candidat) -> set[str]:
    return set(c[1]) if c[1] else {cp for cp, _ in _couples(c[0])}


def _filtrer(candidats: list[_Candidat], departement: str | None, code_postal: str | None) -> list[_Candidat]:
    if code_postal:
        avec = [c for c in candidats if code_postal in _codes_postaux_du_candidat(c)]
        if avec:
            return avec
        deps = departements_du_code_postal(code_postal) or ({departement} if departement else set())
        return [c for c in candidats if c[2] & set(deps)]
    if departement:
        return [c for c in candidats if departement in c[2]]
    return candidats


def _arrondissement_d_un_cp(code: str, code_postal: str | None) -> str:
    """Paris, Lyon, Marseille et un code postal : le code de l'arrondissement."""
    if code_postal and code in _PARENTS.values():
        arrs = {a for a, _ in _charger()["CP"].get(code_postal, ()) if a in _charger()["ARR"]}
        if len(arrs) == 1:
            return arrs.pop()
    return code


def _conclure(candidats: list[_Candidat], code_postal: str | None) -> Recherche:
    codes = {c[0] for c in candidats}
    if len(codes) == 1:
        code = _arrondissement_d_un_cp(codes.pop(), code_postal)
        propres = tuple(sorted({cp for c in candidats if c[1] for cp in c[1]})) or None
        if propres and any(c[1] is None for c in candidats):
            propres = None
        commune = _commune(code, propres)
        if commune is None:
            return Recherche(raison=INCONNUE)
        if code_postal and code_postal in commune.codes_postaux and commune.code_postal != code_postal:
            commune = replace(commune, code_postal=code_postal)
        return Recherche(commune=commune, codes_postaux=commune.codes_postaux)
    cps = set().union(*(_codes_postaux_du_candidat(c) for c in candidats))
    return Recherche(raison=AMBIGUE, departements=tuple(sorted(set().union(*(c[2] for c in candidats)))),
                     codes_postaux=tuple(cps) if len(cps) == 1 else ())


def trouver_commune(commune, *, departement_ou_code_postal=None) -> Recherche:
    """La commune de ce nom (« Sallanches », « Saint-Étienne », « Paris 12e », « Lomme », «
    Sallanches (74) »), départagée au besoin par un département ou un code postal.
    """
    brut = " ".join(str(commune or "").split())
    queue = None
    m = _RE_QUEUE.match(brut)
    if m and m[1]:
        brut, queue = m[1], (m[2] or m[3] or "").strip()
    code_postal = _cp(departement_ou_code_postal)
    departement = departement_de(departement_ou_code_postal)
    if queue and not departement:
        departement = departement_de(queue) or _charger()["D"].get(cle_de_lieu(queue))
    cle = cle_de_lieu(brut)
    if not cle:
        return Recherche(raison=ABSENTE)
    en_vigueur = _candidats_en_vigueur(cle)
    if en_vigueur:
        retenus = _filtrer(en_vigueur, departement, code_postal)
        if retenus:
            return _conclure(retenus, code_postal)
    anciens = _candidats_anciens(cle)
    if not en_vigueur and not anciens:
        return Recherche(raison=INCONNUE)
    retenus = _filtrer(anciens, departement, code_postal)
    if retenus:
        return _conclure(retenus, code_postal)
    tous = en_vigueur + anciens
    return Recherche(raison=HORS_DEPARTEMENT, departements=tuple(sorted(set().union(*(c[2] for c in tous)))))


def codes_postaux(commune, *, departement_ou_code_postal=None) -> tuple[str, ...]:
    """Tous les codes postaux de cette commune (vide si inconnue ou ambiguë)."""
    return trouver_commune(commune, departement_ou_code_postal=departement_ou_code_postal).codes_postaux


def code_postal(commune, *, departement_ou_code_postal=None) -> str | None:
    """Le code postal de cette commune : celui donné s'il est l'un des siens, sinon le bureau
    principal.
    """
    return trouver_commune(commune, departement_ou_code_postal=departement_ou_code_postal).code_postal


def code_insee(commune, code_postal) -> str | None:
    """Le code INSEE d'une commune nommée avec son code postal, s'ils concordent (celui de
    l'arrondissement à Paris, Lyon, Marseille) ; None sinon.
    """
    cp = _cp(code_postal)
    if not cp:
        return None
    trouve = trouver_commune(commune, departement_ou_code_postal=cp).commune
    if trouve is None or cp not in trouve.codes_postaux:
        return None
    return _arrondissement_d_un_cp(trouve.code_insee, cp)


def communes_du_code_postal(code_postal) -> tuple[Commune, ...]:
    """Les communes que dessert un code postal (« 74700 » -> Sallanches, Domancy...), par nom."""
    cp = _cp(code_postal)
    if not cp:
        return ()
    codes = sorted({code for code, _ in _charger()["CP"].get(cp, ())})
    trouvees = [c for c in (_commune(code) for code in codes) if c is not None]
    return tuple(sorted(trouvees, key=lambda c: (cle_de_lieu(c.nom), c.code_insee)))


def ville_du_code_postal(code_postal) -> str | None:
    """Le nom de LA commune d'un code postal (« 75012 » -> « Paris ») ; plusieurs communes ou code
    inconnu : None.
    """
    noms = {(c.code_insee_commune, c.nom) for c in communes_du_code_postal(code_postal)}
    return noms.pop()[1] if len(noms) == 1 else None


def departements_du_code_postal(code_postal) -> tuple[str, ...]:
    """Les départements des communes d'un code postal, selon La Poste (« 01200 » : 01 et 74, un
    bureau sert les deux).
    """
    cp = _cp(code_postal)
    if not cp:
        return ()
    return tuple(sorted({_departement_du_code(code) for code, _ in _charger()["CP"].get(cp, ())}))


def commune_par_debut(texte, code_postal) -> Commune | None:
    """La commune du code postal dont le nom commence par ce texte."""
    cle = cle_de_lieu(" ".join(str(texte or "").split()))
    if not cle:
        return None
    trouvees = {
        c.code_insee_commune: c for c in communes_du_code_postal(code_postal)
        if (cle_de_lieu(c.nom) + " ").startswith(cle + " ")
    }
    return next(iter(trouvees.values())) if len(trouvees) == 1 else None


def est_une_commune(nom) -> bool:
    """Ce nom est-il celui d'une commune française, en vigueur ou ancienne (homonymes compris : «
    Saint-Denis » en est une, quelle qu'elle soit) ?
    """
    cle = cle_de_lieu(" ".join(str(nom or "").split()))
    return bool(cle) and bool(_candidats_en_vigueur(cle) or _candidats_anciens(cle))


_PARTICULES_DE_LIEU = frozenset(
    {"de", "du", "des", "d", "la", "le", "les", "l", "sur", "sous", "en", "lès", "lez", "aux", "au", "et"}
)
_RE_MORCEAUX_DE_LIEU = re.compile(r"([\s\-'()]+)")


def casse_de_lieu(texte: str) -> str:
    """Met un nom de lieu en casse normale : « paris 16e » -> « Paris 16e »."""
    morceaux = _RE_MORCEAUX_DE_LIEU.split(texte.lower())
    sortie: list[str] = []
    premier = True
    for morceau in morceaux:
        if not morceau or _RE_MORCEAUX_DE_LIEU.fullmatch(morceau):
            sortie.append(morceau)
            continue
        if not premier and morceau in _PARTICULES_DE_LIEU:
            sortie.append(morceau)
        elif morceau[0].isalpha():
            sortie.append(morceau[0].upper() + morceau[1:])
        else:
            sortie.append(morceau)
        premier = False
    return "".join(sortie)


def nom_de_lieu_au_propre(brut: str | None, code_postal: str | None = None) -> str | None:
    """Le nom de lieu au propre : « PARIS » -> « Paris », « ecully » -> « Écully »."""
    if not brut or not str(brut).strip():
        return brut
    texte = " ".join(str(brut).split())
    majuscules = any(c.isupper() for c in texte)
    minuscules = any(c.islower() for c in texte)
    if majuscules == minuscules:
        return texte
    commune = trouver_commune(texte, departement_ou_code_postal=code_postal or None).commune
    if commune is not None and cle_de_lieu(commune.nom) == cle_de_lieu(texte):
        return commune.nom
    return casse_de_lieu(texte)


def ville_au_code_postal(brut: str | None, code_postal: str | None) -> str | None:
    """Le nom au référentiel d'une ville écrite d'une seule casse, si son code postal la dessert."""
    texte = " ".join(str(brut or "").split())
    cp = _cp(code_postal)
    if not texte or not cp:
        return None
    if any(c.isupper() for c in texte) == any(c.islower() for c in texte):
        return None
    commune = trouver_commune(texte, departement_ou_code_postal=cp).commune
    if commune is None or cp not in commune.codes_postaux:
        return None
    return commune.nom if cle_de_lieu(commune.nom) == cle_de_lieu(texte) else None
