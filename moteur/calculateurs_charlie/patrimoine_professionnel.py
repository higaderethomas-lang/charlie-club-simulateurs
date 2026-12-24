"""Ce que le foyer détient de ses sociétés.

Les capitaux propres lus au bilan sont ceux de la société entière ; seule la quote-part du foyer
lui appartient. La situation professionnelle porte les chiffres (capitaux propres, compte courant,
résultat), `societes[]` l'identité juridique (SIREN, forme, associés et parts) : ce module
rapproche les deux. Il n'invente aucune quote-part.
"""

from __future__ import annotations

import re
from calculateurs_charlie.quote_parts import champ_associe, quote_part_associe, total_parts
from calculateurs_charlie.texte.jetons_noms import jetons, normaliser
from calculateurs_charlie.texte.formes_juridiques import (
    TOUTES_FORMES,
    memes_denominations,
    mots as mots_du_libelle,
    nom_de_personne_morale,
    nom_recoupe_denomination,
)

# La nature de bien immobilier qui désigne des parts de société, et non un immeuble. Sa valeur
# peut déjà être comptée en participation.
NATURE_PARTS_DE_SOCIETE = "parts_sci"

# Ce que les statuts écrivent quand l'associé ne détient pas la pleine propriété.
LIBELLE_DROIT = {
    "nue_propriete": "nue-propriété",
    "usufruit": "usufruit",
}


def _mots(nom: str | None) -> frozenset[str]:
    """Les mots signifiants d'un nom, en ensemble : l'ordre du nom et des prénoms ne compte pas."""
    trouves = jetons(nom or "")
    if trouves:
        return frozenset(trouves)
    propre = normaliser(nom or "").strip()
    return frozenset({propre}) if propre else frozenset()


def _salarie(situation) -> bool:
    """La situation est-elle celle d'un salarié (« Salarié(e) ») ? Un dirigeant assimilé
    salarié n'en est pas un ici : il décrit sa société."""
    statut = getattr(getattr(situation, "statut", None), "valeur", None)
    return isinstance(statut, str) and normaliser(statut).strip().lower().startswith("salari")


def societe_de_la_situation(fiche, situation):
    """La société de `societes[]` que cette situation professionnelle décrit, ou None : par le SIREN
    d'abord, par la dénomination sinon.
    """
    if situation is None:
        return None
    siren = (getattr(situation, "siren_entreprise", None) or "").replace(" ", "").strip()
    denomination = (getattr(situation, "denomination_entreprise", None) or "").strip()
    if not denomination and not _salarie(situation):
        employeur = getattr(situation, "employeur", None)
        lu = getattr(employeur, "valeur", None) if employeur is not None else None
        denomination = lu.strip() if isinstance(lu, str) else ""
    for societe in getattr(fiche, "societes", None) or []:
        siren_societe = (societe.siren or "").replace(" ", "").strip()
        if siren and siren_societe:
            if siren == siren_societe:
                return societe
            # Deux SIREN connus et différents sont deux sociétés, même si les noms se ressemblent.
            continue
        # Faute de SIREN, le nom sans sa forme, sauf deux formes qui se contredisent.
        if memes_denominations(denomination, societe.denomination):
            return societe
    return _societe_d_exercice_de_la_personne(fiche, situation, siren, denomination)


def _valeur_de(champ) -> str:
    valeur = getattr(champ, "valeur", champ)
    return valeur if isinstance(valeur, str) else ""


def _societe_d_exercice_de_la_personne(fiche, situation, siren: str, denomination: str):
    """La société d'exercice d'une personne non salariée : son nom de famille est écrit dans la
    dénomination, et une seule société non civile à ce nom est dirigée par elle. Deux SIREN connus
    et différents ne se rapprochent jamais ; plusieurs candidates : aucune.
    """
    if not denomination or _salarie(situation):
        return None
    rang = next((r for r in (1, 2) if getattr(fiche, f"situation_professionnelle_{r}", None) is situation), None)
    personne = getattr(fiche, f"personne_{rang}", None) if rang else None
    if personne is None:
        return None
    nom = _mots(_valeur_de(getattr(personne, "nom_usage", None)) or _valeur_de(getattr(personne, "nom_naissance", None)))
    prenom = next(iter(jetons(_valeur_de(getattr(personne, "prenoms", None)))), None)
    if not nom or not prenom or not nom <= _mots(denomination):
        return None

    def dirigee_par_elle(societe) -> bool:
        noms = [f"{getattr(d, 'prenom', None) or ''} {getattr(d, 'nom', None) or ''}"
                for d in (getattr(societe, "dirigeants", None) or [])] + [getattr(societe, "gerant", None) or ""]
        return any(nom <= _mots(n) and prenom in _mots(n) for n in noms)

    candidates = [
        s for s in getattr(fiche, "societes", None) or []
        if getattr(s, "statut", None) != "a_confirmer"
        and not (siren and (s.siren or "").replace(" ", "").strip())
        and not est_societe_civile(s.denomination, s.forme)
        and nom <= _mots(s.denomination)
        and dirigee_par_elle(s)
    ]
    return candidates[0] if len(candidates) == 1 else None


def quote_part_du_foyer(societe, identites) -> float | None:
    """Le pourcentage de cette société détenu en direct par les membres du foyer, ou None quand il
    est inconnu (ce qui n'est pas zéro).

    `identites` : les noms des membres. Un associé est reconnu quand ses mots signifiants
    recouvrent ceux d'un membre, ou l'inverse. Les parts des membres s'additionnent.
    """
    if societe is None:
        return None
    associes = list(getattr(societe, "associes", None) or [])
    if not associes:
        return None
    cibles = [m for m in (_mots(nom) for nom in identites) if m]
    if not cibles:
        return None
    total = total_parts(associes)
    detenu = 0.0
    reconnu = False
    for associe in associes:
        mots = _mots(champ_associe(associe, "nom"))
        if not mots or not any(mots <= cible or cible <= mots for cible in cibles):
            continue
        part = quote_part_associe(associe, total)
        if part is None:
            # Un membre reconnu dont la part est illisible rend le total indéterminable :
            # l'ignorer minorerait la quote-part.
            return None
        reconnu = True
        detenu += part
    return detenu if reconnu else None


def nomme_un_membre_du_foyer(nom: str | None, identites) -> bool:
    """Ce nom désigne-t-il un membre du foyer ? Même rapprochement que `quote_part_du_foyer`."""
    mots = _mots(nom)
    if not mots:
        return False
    cibles = [cible for cible in (_mots(n) for n in identites) if cible]
    return any(mots <= cible or cible <= mots for cible in cibles)


def associes_du_foyer(societe, identites) -> list:
    """Les lignes d'associés de cette société qui désignent un membre du foyer, dans l'ordre des
    statuts.
    """
    if societe is None:
        return []
    return [
        associe
        for associe in getattr(societe, "associes", None) or []
        if nomme_un_membre_du_foyer(champ_associe(associe, "nom"), identites)
    ]


def valeur_des_titres(situation, quote_part: float | None) -> float | None:
    """Les capitaux propres ramenés à ce que le foyer détient. Quote-part inconnue ou hors ]0 ; 100]
    : la valeur entière.
    """
    if situation is None:
        return None
    # La valeur estimée des titres (100 % de la société) l'emporte sur l'actif net comptable, qui
    # n'est qu'un repli.
    capitaux = getattr(situation, "valeur_estimee", None)
    if capitaux is None:
        capitaux = getattr(situation, "capitaux_propres", None)
    if capitaux is None:
        return None
    if not quote_part_exploitable(quote_part):
        return capitaux
    return capitaux * quote_part / 100


def quote_part_exploitable(quote_part: float | None) -> bool:
    """La quote-part permet-elle de ramener un montant, ou la valeur reste-t-elle entière ?"""
    return quote_part is not None and 0 < quote_part <= 100


def valeur_du_compte_courant(situation, quote_part: float | None) -> float | None:
    """Le compte courant d'associé, ramené à la quote-part du foyer.

    Le champ est le total de la société. Quote-part inconnue ou hors ]0 ; 100] : la valeur reste
    entière. C'est une approximation : un compte courant n'est pas nécessairement proportionnel au
    capital.
    """
    if situation is None:
        return None
    solde = getattr(situation, "compte_courant_associe", None)
    if solde is None:
        return None
    if not quote_part_exploitable(quote_part):
        return solde
    return solde * quote_part / 100


def _sans_lien_civil(fiche) -> bool:
    """Le foyer est-il sans lien civil (union libre, concubinage, séparation, divorce) ? Une
    situation non renseignée ne permet pas de conclure et n'exclut personne.
    """
    from calculateurs_charlie.texte.vocabulaires import famille

    situation = _champ(getattr(fiche, "situation_familiale", None), "situation_matrimoniale")
    return famille("situation_matrimoniale", situation) in ("union_libre", "separation")


def identites_du_foyer(fiche) -> list[str]:
    """Les noms des membres du foyer, pour reconnaître un associé. Sans lien civil
    (`_sans_lien_civil`), le second membre ne compte pas.
    """
    personnes = [getattr(fiche, "personne_1", None)]
    if not _sans_lien_civil(fiche):
        personnes.append(getattr(fiche, "personne_2", None))
    noms = []
    for identite in personnes:
        if identite is None:
            continue
        nom = _champ(identite, "nom_usage") or _champ(identite, "nom_naissance")
        entier = " ".join(p for p in (_champ(identite, "prenoms"), nom) if p).strip()
        if entier:
            noms.append(entier)
    return noms


def societe_du_bien(fiche, bien):
    """La société qui détient ce bien (`BienImmobilier.societe_detentrice`), ou None."""
    cle = getattr(bien, "societe_detentrice", None)
    if not cle:
        return None
    from calculateurs_charlie.personne_morale import societe_par_cle

    return societe_par_cle(fiche, cle)


# « Détenu à 50 % », « Indivision, détenu à 33,33 % », « Par SCI X, détenu à 50 % » : la
# quote-part que `mode_detention` porte.
_RE_QUOTE_PART_ECRITE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")


def quote_part_ecrite(mode_detention) -> float | None:
    """La quote-part du bien écrite dans sa détention, en %, ou None (hors ]0 ; 100] aussi)."""
    texte = str(getattr(mode_detention, "valeur", mode_detention) or "")
    m = _RE_QUOTE_PART_ECRITE.search(texte)
    if not m:
        return None
    try:
        part = float(m.group(1).replace(",", "."))
    except ValueError:
        return None
    return part if 0 < part <= 100 else None


def valeur_retenue_du_bien(fiche, bien) -> float | None:
    """Ce que le foyer détient d'un bien immobilier.

    `valeur_estimee` est la valeur du bien entier ; elle est ramenée à la quote-part écrite
    (`quote_part_ecrite`), puis, pour un bien de société, à la part du foyer dans la société
    (`quote_part_du_foyer`). Quote-part inconnue : la valeur entière.
    """
    valeur = getattr(bien, "valeur_estimee", None)
    if valeur is None:
        return None
    return valeur * part_retenue_du_bien(fiche, bien)


def part_retenue_du_bien(fiche, bien) -> float:
    """La part du bien que le foyer détient, en fraction (1.0 : le bien entier) : la quote-part
    écrite sur la ligne, multipliée, pour un bien de société, par la part du foyer dans la
    société. Les loyers et la taxe foncière suivent la même part. Inconnue : 1.0.
    """
    part = 1.0
    ecrite = quote_part_ecrite(getattr(bien, "mode_detention", None))
    if ecrite is not None and ecrite < 100:
        part = ecrite / 100
    societe = societe_du_bien(fiche, bien)
    if societe is None:
        return part
    du_foyer = quote_part_du_foyer(societe, identites_du_foyer(fiche))
    if not quote_part_exploitable(du_foyer):
        return part
    return part * du_foyer / 100


def montant_retenu_du_bien(fiche, bien, montant) -> float | None:
    """Un montant d'un bien (loyers, taxe foncière) ramené à la part du foyer ; None reste None."""
    if montant is None:
        return None
    return float(montant) * part_retenue_du_bien(fiche, bien)


def _champ(objet, cle: str) -> str:
    """Un champ d'identité, `ChampExtrait` ou chaîne nue, rendu en texte propre."""
    brut = getattr(objet, cle, None)
    valeur = getattr(brut, "valeur", brut)
    return str(valeur).strip() if valeur else ""


def _situations(fiche) -> list:
    return [
        sp
        for sp in (
            getattr(fiche, "situation_professionnelle_1", None),
            getattr(fiche, "situation_professionnelle_2", None),
        )
        if sp is not None
    ]


def droits_demembres_du_foyer(societe, identites) -> list[dict]:
    """Les membres du foyer dont les statuts disent qu'ils ne détiennent pas la pleine propriété. La
    fonction signale le démembrement sans le valoriser (le barème fiscal est à l'art. 669 du CGI).
    """
    if societe is None:
        return []
    cibles = [m for m in (_mots(nom) for nom in identites) if m]
    if not cibles:
        return []
    trouves = []
    for associe in getattr(societe, "associes", None) or []:
        droit = champ_associe(associe, "droit")
        if droit in (None, "", "pleine_propriete"):
            continue
        mots_associe = _mots(champ_associe(associe, "nom"))
        if not mots_associe or not any(
            mots_associe <= cible or cible <= mots_associe for cible in cibles
        ):
            continue
        trouves.append(
            {
                "nom": champ_associe(associe, "nom"),
                "droit": droit,
                "libelle": LIBELLE_DROIT.get(droit, str(droit)),
            }
        )
    return trouves


def participations(fiche) -> list[dict]:
    """Ce que le foyer détient de chaque société dont il porte les chiffres.

    Une ligne par situation professionnelle qui porte un montant : la société reconnue, la
    quote-part lue aux statuts, les deux valeurs retenues (titres, compte courant).
    `detention_totale_supposee` : la valeur est retenue entière faute de quote-part exploitable.
    """
    identites = identites_du_foyer(fiche)
    # Une société comptée par ses biens immobiliers ne l'est pas une seconde fois par ses titres
    # (`titres_comptes_par_les_biens`). Le compte courant d'associé, créance sur la société, reste
    # compté.
    par_les_biens = {id(s) for s in societes_chiffrees_par_leurs_biens(fiche)}
    lignes = []
    non_rattachees = []
    for situation in _situations(fiche):
        capitaux = getattr(situation, "capitaux_propres", None)
        compte_courant = getattr(situation, "compte_courant_associe", None)
        if capitaux is None and compte_courant is None:
            continue
        societe = societe_de_la_situation(fiche, situation)
        part = quote_part_du_foyer(societe, identites)
        comptes_par_les_biens = societe is not None and id(societe) in par_les_biens
        lignes.append(
            {
                "denomination": getattr(situation, "denomination_entreprise", None)
                or (getattr(societe, "denomination", None) if societe else None),
                "forme": getattr(situation, "forme_entreprise", None)
                or (getattr(societe, "forme", None) if societe else None),
                "societe": societe,
                "capitaux_propres": capitaux,
                "compte_courant": compte_courant,
                "quote_part": part,
                "valeur": None if comptes_par_les_biens else valeur_des_titres(situation, part),
                "titres_comptes_par_les_biens": comptes_par_les_biens,
                "valeur_compte_courant": valeur_du_compte_courant(situation, part),
                "detention_totale_supposee": not quote_part_exploitable(part),
                "droits_demembres": droits_demembres_du_foyer(societe, identites),
            }
        )
        if societe is None:
            non_rattachees.append((situation, lignes[-1]))
    _participations_par_les_comptes_de_la_societe(fiche, lignes, identites, par_les_biens, non_rattachees)
    # Une société dont les statuts ne nomment aucun membre du foyer ne lui appartient pas.
    lignes = [
        ligne for ligne in lignes
        if ligne["societe"] is None or not le_foyer_n_en_detient_rien(fiche, ligne["societe"])
    ]
    # La valeur d'une filiale est déjà dans celle de sa mère, quand celle-ci est au foyer et
    # valorisée (`schema_detention`).
    return _sans_les_filiales_comptees_par_leur_mere(fiche, lignes)


def _sans_les_filiales_comptees_par_leur_mere(fiche, lignes: list[dict]) -> list[dict]:
    from calculateurs_charlie.schema_detention import schema_de_detention

    societes = list(getattr(fiche, "societes", None) or [])
    if len(societes) < 2:
        return lignes
    rang = {id(s): i for i, s in enumerate(societes)}
    valorisees = {
        rang[id(l["societe"])] for l in lignes
        if l["societe"] is not None and id(l["societe"]) in rang and l["valeur"] is not None
    }
    liens = schema_de_detention(fiche)["liens"]

    def comptee_par_sa_mere(societe) -> bool:
        i = rang.get(id(societe))
        if i is None:
            return False
        meres = [int(l["de"].split("_")[1]) for l in liens if l["vers"] == f"societe_{i}" and l["de"].startswith("societe_")]
        return bool(meres) and all(m in valorisees for m in meres)

    return [l for l in lignes if l["societe"] is None or not comptee_par_sa_mere(l["societe"])]


def _participations_par_les_comptes_de_la_societe(
    fiche, lignes: list[dict], identites, par_les_biens, non_rattachees=()
) -> None:
    """Les lignes issues des comptes que la société porte elle-même. Une situation non rattachée qui
    désigne la même société s'y rattache ; deux SIREN connus et différents restent deux sociétés.
    La détention totale n'est supposée que si les associés sont inconnus.
    """
    from calculateurs_charlie.personne_morale import est_fiche_de_societe

    if est_fiche_de_societe(fiche):
        return
    par_societe = {id(l["societe"]): l for l in lignes if l["societe"] is not None}
    for societe in getattr(fiche, "societes", None) or []:
        capitaux = getattr(societe, "capitaux_propres", None)
        if capitaux is None and getattr(societe, "valeur_estimee", None) is None:
            continue
        comptes_par_les_biens = id(societe) in par_les_biens
        deja = par_societe.get(id(societe))
        if deja is None:
            deja = _rattacher_une_situation(non_rattachees, societe, identites, comptes_par_les_biens)
            if deja is not None:
                par_societe[id(societe)] = deja
        if deja is not None:
            if deja["capitaux_propres"] is None or getattr(societe, "valeur_estimee", None) is not None:
                if deja["capitaux_propres"] is None:
                    deja["capitaux_propres"] = capitaux
                deja["valeur"] = None if comptes_par_les_biens else valeur_des_titres(societe, deja["quote_part"])
            continue
        part = quote_part_du_foyer(societe, identites)
        lignes.append(
            {
                "denomination": getattr(societe, "denomination", None),
                "forme": getattr(societe, "forme", None),
                "societe": societe,
                "capitaux_propres": capitaux,
                "compte_courant": getattr(societe, "compte_courant_associe", None),
                "quote_part": part,
                "valeur": None if comptes_par_les_biens else valeur_des_titres(societe, part),
                "titres_comptes_par_les_biens": comptes_par_les_biens,
                "valeur_compte_courant": valeur_du_compte_courant(societe, part),
                "detention_totale_supposee": not quote_part_exploitable(part),
                "droits_demembres": droits_demembres_du_foyer(societe, identites),
            }
        )


def le_foyer_n_en_detient_rien(fiche, societe) -> bool:
    """Les statuts nomment des associés et aucun n'est un membre du foyer.

    On ne conclut pas quand aucun associé n'est nommé, ou qu'un associé est une personne morale
    par laquelle le foyer peut détenir. Le foyer se reconnaît sous son nom d'usage comme sous son
    nom de naissance.
    """
    associes = [
        nom for nom in (champ_associe(a, "nom") for a in getattr(societe, "associes", None) or [])
        if _mots(nom)
    ]
    identites = _noms_du_foyer_sous_toutes_leurs_formes(fiche)
    cibles = [m for m in (_mots(nom) for nom in identites) if m]
    if not associes or not cibles:
        return False
    if any(nomme_un_membre_du_foyer(nom, identites) for nom in associes):
        return False
    noms_du_foyer = set().union(*cibles)
    autres = [
        s.denomination for s in getattr(fiche, "societes", None) or []
        if s is not societe and s.denomination
    ]
    for nom in associes:
        if not nom_de_personne_morale(nom):
            continue
        if _mots(nom) & noms_du_foyer or any(_designent_la_meme_societe(nom, d) for d in autres):
            return False
    return True


def _noms_du_foyer_sous_toutes_leurs_formes(fiche) -> list[str]:
    """`identites_du_foyer`, plus chaque membre sous son nom de naissance. Même exclusion sans lien
    civil.
    """
    noms = list(identites_du_foyer(fiche))
    personnes = [getattr(fiche, "personne_1", None)]
    if not _sans_lien_civil(fiche):
        personnes.append(getattr(fiche, "personne_2", None))
    for identite in personnes:
        if identite is None:
            continue
        naissance = _champ(identite, "nom_naissance")
        if naissance:
            noms.append(" ".join(p for p in (_champ(identite, "prenoms"), naissance) if p))
    return noms


def _designent_la_meme_societe(nom: str | None, denomination: str | None) -> bool:
    """Deux libellés désignent-ils la même société ? Les formes juridiques retirées, les mêmes mots
    dans le même ordre, un mot pouvant être abrégé (« Invest. » pour « Investissements », trois
    lettres au moins). Deux formes écrites et différentes (« SAS Roux », « SCI Roux ») sont deux
    sociétés.
    """
    lus, lus_societe = mots_du_libelle(nom), mots_du_libelle(denomination)
    formes = set(lus) & TOUTES_FORMES
    formes_societe = set(lus_societe) & TOUTES_FORMES
    if formes and formes_societe and not formes & formes_societe:
        return False
    noyau = [m for m in lus if m not in TOUTES_FORMES]
    noyau_societe = [m for m in lus_societe if m not in TOUTES_FORMES]
    if not noyau or len(noyau) != len(noyau_societe):
        return False
    for a, b in zip(noyau, noyau_societe):
        court, long = sorted((a, b), key=len)
        if a != b and not (len(court) >= 3 and long.startswith(court)):
            return False
    return True


def _rattacher_une_situation(non_rattachees, societe, identites, comptes_par_les_biens):
    """La ligne d'une situation non rattachée qui désigne cette société, rattachée à elle et
    revalorisée à la part de ses statuts ; None sinon. Deux SIREN connus et différents ne
    se rapprochent jamais par le nom (même règle que `societe_de_la_situation`)."""
    siren_societe = (getattr(societe, "siren", None) or "").replace(" ", "").strip()
    for situation, ligne in non_rattachees:
        if ligne["societe"] is not None:
            continue
        siren = (getattr(situation, "siren_entreprise", None) or "").replace(" ", "").strip()
        if siren and siren_societe and siren != siren_societe:
            continue
        if not _designent_la_meme_societe(
            getattr(situation, "denomination_entreprise", None), getattr(societe, "denomination", None)
        ):
            continue
        part = quote_part_du_foyer(societe, identites)
        ligne.update(
            societe=societe,
            quote_part=part,
            valeur=None if comptes_par_les_biens else valeur_des_titres(situation, part),
            titres_comptes_par_les_biens=comptes_par_les_biens,
            valeur_compte_courant=valeur_du_compte_courant(situation, part),
            detention_totale_supposee=not quote_part_exploitable(part),
            droits_demembres=droits_demembres_du_foyer(societe, identites),
        )
        if ligne["forme"] is None:
            ligne["forme"] = getattr(societe, "forme", None)
        return ligne
    return None


def societes_non_valuees(fiche) -> list:
    """Les sociétés de la fiche qu'aucun bilan ne chiffre : des actifs réels et non valorisés. Le
    rapprochement est celui de `societe_de_la_situation`.
    """
    valuees = {
        id(ligne["societe"])
        for ligne in participations(fiche)
        if ligne["societe"] is not None and ligne["capitaux_propres"] is not None
    }
    en_immobilier = {id(s) for s in societes_chiffrees_par_l_immobilier(fiche)}
    # Une société dont le foyer ne détient aucune part n'est pas un actif du foyer, valué ou
    # non.
    return [
        s for s in (getattr(fiche, "societes", None) or [])
        if id(s) not in valuees and id(s) not in en_immobilier
        and not le_foyer_n_en_detient_rien(fiche, s)
    ]


def societes_portees_par_l_immobilier(fiche, *, chiffrees_seulement: bool = False) -> list:
    """Les sociétés civiles dont les PARTS figurent au patrimoine immobilier : une ligne `parts_sci`
    qui NOMME la société, valorisée ou non (`chiffrees_seulement` : seulement valorisée).
    """
    libelles = [
        (getattr(b, "adresse", None) or "").strip()
        for b in getattr(fiche, "patrimoine_immobilier", None) or []
        if getattr(b, "nature", None) == NATURE_PARTS_DE_SOCIETE
        and (not chiffrees_seulement or getattr(b, "valeur_estimee", None) is not None)
    ]
    # Un bien valorisé dont la ligne nomme sa société (`societe_detentrice`) la chiffre. Sans
    # `chiffrees_seulement`, un bien non valorisé suffit.
    detentrices = {
        id(s)
        for b in getattr(fiche, "patrimoine_immobilier", None) or []
        if (not chiffrees_seulement or getattr(b, "valeur_estimee", None) is not None)
        and (s := societe_du_bien(fiche, b)) is not None
    }
    # Une société civile seulement : une société d'exploitation peut porter le même nom de
    # famille.
    return [
        s for s in (getattr(fiche, "societes", None) or [])
        if id(s) in detentrices
        or (
            getattr(s, "denomination", None)
            and est_societe_civile(s.denomination, getattr(s, "forme", None))
            and any(l and nom_recoupe_denomination(l, s.denomination) for l in libelles)
        )
    ]


def societes_chiffrees_par_leurs_biens(fiche) -> list:
    """Les sociétés qui détiennent un bien valorisé de la fiche, reconnues par `societe_detentrice`,
    jamais par un nom.
    """
    detentrices = {
        id(s)
        for b in getattr(fiche, "patrimoine_immobilier", None) or []
        if getattr(b, "valeur_estimee", None) is not None
        and (s := societe_du_bien(fiche, b)) is not None
    }
    return [s for s in (getattr(fiche, "societes", None) or []) if id(s) in detentrices]


def societes_chiffrees_par_l_immobilier(fiche) -> list:
    """Les sociétés dont les PARTS sont déjà chiffrées au patrimoine immobilier : une ligne
    `parts_sci` valorisée qui NOMME la société. Le nom seul rapproche : sans nom recoupé, rien
    n'est rapproché, et la société reste comptée comme non chiffrée.
    """
    return societes_portees_par_l_immobilier(fiche, chiffrees_seulement=True)


def est_societe_civile(*noms) -> bool:
    """Ce libellé désigne-t-il une société civile ? « SCI » comme forme ou dans le nom, ou le mot «
    civile » en toutes lettres.
    """
    lus = set()
    for nom in noms:
        lus |= set(mots_du_libelle(nom))
    return bool(lus & {"sci"}) or "civile" in lus
