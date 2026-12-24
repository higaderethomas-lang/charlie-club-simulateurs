"""LE SCHÉMA DE DÉTENTION DES SOCIÉTÉS DU FOYER : qui détient quoi, directement ou non.

Deux fonctions, depuis la fiche seule :

- `schema_de_detention` : les personnes du foyer, les sociétés, et les liens de détention lus aux
  statuts (`Societe.associes`) : un associé qui nomme un membre du foyer est un lien personne ->
  société ; un associé qui porte le SIREN ou la dénomination d'une autre société de la fiche est
  un lien société -> société. Le dirigeant sans part lue reste lié, sans pourcentage (« Président
  ») ;
- `revenus_et_creances_du_foyer` : par personne, les dividendes et le compte courant que les
  sociétés lui versent ou lui doivent (la ligne de l'associé, sinon le montant de la société
  ramené à sa part).

RIEN N'EST INVENTÉ : une part illisible reste inconnue (le lien se dessine sans pourcentage), une
société sans valeur n'en reçoit pas. Une société dont la valeur est déjà comptée par une autre
(une filiale d'une holding du foyer) n'entre pas une seconde fois au patrimoine : la holding la
porte dans sa propre valeur.
"""

from __future__ import annotations

import re

from calculateurs_charlie.quote_parts import champ_associe, quote_part_associe, total_parts


def _texte(valeur) -> str:
    if valeur is None:
        return ""
    return str(getattr(valeur, "valeur", valeur) or "").strip()


def _personnes_du_foyer(fiche) -> list[dict]:
    """Les personnes du foyer (identifiant, nom affiché, noms reconnus), dans l'ordre de la fiche.
    """
    personnes = []
    for cle in ("personne_1", "personne_2"):
        identite = getattr(fiche, cle, None)
        if identite is None:
            continue
        prenom = _texte(getattr(identite, "prenoms", None)).split(" ")[0]
        nom = _texte(getattr(identite, "nom_usage", None)) or _texte(getattr(identite, "nom_naissance", None))
        if not (prenom or nom):
            continue
        noms = [" ".join(x for x in (prenom, nom) if x)]
        naissance = _texte(getattr(identite, "nom_naissance", None))
        if naissance and naissance != nom:
            noms.append(" ".join(x for x in (prenom, naissance) if x))
        personnes.append({"id": cle, "nom": " ".join(x for x in (prenom, nom.upper()) if x), "noms": noms})
    return personnes


def _mots(texte: str) -> frozenset[str]:
    from calculateurs_charlie.texte.normalisation import sans_accents

    return frozenset(m for m in re.split(r"[^a-z0-9]+", sans_accents(texte or "").lower()) if len(m) > 1)


def _nom_de_l_associe(associe) -> str:
    return " ".join(x for x in (_texte(champ_associe(associe, "prenom")), _texte(champ_associe(associe, "nom"))) if x)


def _personne_de(nom: str, personnes: list[dict]) -> str | None:
    """L'identifiant de la personne du foyer que ce nom désigne, ou None. Même
    rapprochement que la quote-part du foyer : des ensembles de mots, dans un sens ou dans
    l'autre ; un nom qui en désigne deux (le seul nom de famille d'un couple) ne tranche
    pas."""
    mots = _mots(nom)
    if not mots:
        return None
    trouves = {
        p["id"] for p in personnes
        for n in p["noms"]
        if (cible := _mots(n)) and (mots <= cible or cible <= mots) and len(mots & cible) >= min(2, len(cible))
    }
    return next(iter(trouves)) if len(trouves) == 1 else None


def _siren(valeur) -> str:
    return re.sub(r"\D", "", str(valeur or ""))


def _societe_de(associe, societes: list, rang_propre: int) -> int | None:
    """Le rang de la société que cet associé désigne (SIREN, sinon dénomination), ou None."""
    from calculateurs_charlie.patrimoine_professionnel import _designent_la_meme_societe

    siren = _siren(champ_associe(associe, "siren"))
    for i, s in enumerate(societes):
        if i == rang_propre:
            continue
        if siren and len(siren) == 9 and _siren(getattr(s, "siren", None)) == siren:
            return i
    nom = _nom_de_l_associe(associe)
    for i, s in enumerate(societes):
        if i != rang_propre and nom and _designent_la_meme_societe(nom, getattr(s, "denomination", None)):
            return i
    return None


def _qualite_de(personne: dict, societe) -> str | None:
    for d in getattr(societe, "dirigeants", None) or []:
        nom = " ".join(x for x in (_texte(champ_associe(d, "prenom")), _texte(champ_associe(d, "nom"))) if x)
        if _personne_de(nom, [personne]) and champ_associe(d, "qualite"):
            return str(champ_associe(d, "qualite")).strip()
    gerant = _texte(getattr(societe, "gerant", None))
    if gerant and _personne_de(gerant, [personne]):
        return "Gérant"
    return None


def schema_de_detention(fiche) -> dict:
    """Les personnes, les sociétés et les liens de détention.

    `{"personnes": [{"id", "nom"}], "societes": [{"id", "rang", "denomination"}], "liens": [{"de",
    "vers", "pct", "droit", "qualite"}]}` : `de` est un identifiant de personne (« personne_1 »)
    ou de société (« societe_<rang> »), `pct` la part du capital (None : non lue). Une société
    sans lien avec le foyer (ni directement ni par une société du foyer) n'y figure pas.
    """
    personnes = _personnes_du_foyer(fiche)
    societes = list(getattr(fiche, "societes", None) or [])
    liens: list[dict] = []
    for rang, s in enumerate(societes):
        associes = list(getattr(s, "associes", None) or [])
        total = total_parts(associes)
        lies = set()
        for a in associes:
            pct = quote_part_associe(a, total)
            droit = champ_associe(a, "droit")
            autre = _societe_de(a, societes, rang)
            if autre is not None:
                liens.append({"de": f"societe_{autre}", "vers": f"societe_{rang}", "pct": pct, "droit": droit, "qualite": None})
                continue
            qui = _personne_de(_nom_de_l_associe(a), personnes)
            if qui is not None:
                personne = next(p for p in personnes if p["id"] == qui)
                liens.append({"de": qui, "vers": f"societe_{rang}", "pct": pct, "droit": droit, "qualite": _qualite_de(personne, s)})
                lies.add(qui)
        # Le dirigeant qui ne figure pas aux statuts lus : lié, sans part.
        for p in personnes:
            if p["id"] in lies:
                continue
            qualite = _qualite_de(p, s)
            if qualite and not any(l["vers"] == f"societe_{rang}" and l["de"].startswith("societe_") for l in liens):
                liens.append({"de": p["id"], "vers": f"societe_{rang}", "pct": None, "droit": None, "qualite": qualite})
    # Ne garder que les sociétés atteintes depuis le foyer.
    atteintes: set[str] = set()
    frontiere = {p["id"] for p in personnes}
    while frontiere:
        suivants = {l["vers"] for l in liens if l["de"] in frontiere} - atteintes
        atteintes |= suivants
        frontiere = suivants
    return {
        "personnes": [{"id": p["id"], "nom": p["nom"]} for p in personnes],
        "societes": [
            {"id": f"societe_{rang}", "rang": rang, "denomination": getattr(s, "denomination", None) or "Société"}
            for rang, s in enumerate(societes) if f"societe_{rang}" in atteintes
        ],
        "liens": [l for l in liens if l["vers"] in atteintes],
    }


def revenus_et_creances_du_foyer(fiche, schema: dict | None = None) -> list[dict]:
    """Ce que chaque société détenue EN DIRECT verse ou doit à chaque personne du foyer.

    `[{"personne", "societe", "dividendes_annuels", "compte_courant"}]` : la ligne de
    l'associé quand elle le dit, sinon le montant de la société ramené à la part de la
    personne (statuts). Rien quand ni l'un ni l'autre n'est connu."""
    schema = schema or schema_de_detention(fiche)
    societes = list(getattr(fiche, "societes", None) or [])
    personnes = _personnes_du_foyer(fiche)
    lignes = []
    for lien in schema["liens"]:
        if not lien["de"].startswith("personne_"):
            continue
        rang = int(lien["vers"].split("_")[1])
        s = societes[rang]
        personne = next(p for p in personnes if p["id"] == lien["de"])
        associe = next(
            (a for a in getattr(s, "associes", None) or [] if _personne_de(_nom_de_l_associe(a), [personne])),
            None,
        )
        part = lien["pct"]

        def montant(champ_associe_, champ_societe):
            lu = champ_associe(associe, champ_associe_) if associe is not None else None
            if lu is not None:
                return float(lu)
            total = getattr(s, champ_societe, None)
            if total is None or part is None:
                return None
            return round(float(total) * part / 100.0, 2)

        dividendes = montant("dividendes_annuels", "dividendes_annuels")
        courant = montant("compte_courant", "compte_courant_associe")
        if dividendes is None and courant is None:
            continue
        lignes.append({
            "personne": lien["de"],
            "societe": getattr(s, "denomination", None),
            "dividendes_annuels": dividendes,
            "compte_courant": courant,
        })
    return lignes
