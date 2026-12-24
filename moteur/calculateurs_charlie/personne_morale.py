"""Une fiche dont le client est une société : la société, son représentant légal, ses bénéficiaires
effectifs.

En général, `societes[]` désigne des sociétés détenues par des personnes physiques. Ici, la
société est le client et `personne_1` son représentant légal ; les bénéficiaires effectifs sont
dans `personne_morale.associes[]`.
"""

from __future__ import annotations

from calculateurs_charlie.schemas.fiche_client import FicheClient, Societe, premier_prenom


def titulaire_deduit(avoir, fiche: FicheClient) -> str:
    """À qui est un avoir, déduit du nom lu sur le contrat : l'une des deux personnes, le couple, ou
    `inconnu` quand le nom ne départage pas.
    """
    import re

    from calculateurs_charlie.texte.normalisation import sans_accents

    if avoir.titulaire != "inconnu" or not (avoir.titulaire_nom or "").strip():
        return avoir.titulaire

    def mots(texte) -> set[str]:
        return set(re.findall(r"[a-z]+", sans_accents(str(texte or "")).lower()))

    lu = mots(avoir.titulaire_nom)
    if fiche.personne_2 is None:
        return avoir.titulaire
    prenoms = {
        cle: mots(premier_prenom(p.prenoms.valeur))
        for cle, p in (("personne_1", fiche.personne_1), ("personne_2", fiche.personne_2))
    }
    nommees = [cle for cle, m in prenoms.items() if m and m <= lu]
    if len(nommees) == 2 or {"m", "mme"} <= lu or {"monsieur", "madame"} <= lu:
        return "commun"
    return nommees[0] if nommees else avoir.titulaire


def est_fiche_de_societe(fiche: FicheClient) -> bool:
    """La fiche est-elle celle d'une société ? Un particulier qui détient une SCI n'en est pas une.
    """
    return fiche.personne_morale is not None

from calculateurs_charlie.texte.formes_juridiques import cle_nom as _cle_nom


def cle_societe(societe: Societe) -> str | None:
    """Ce qui identifie une société, ou None : le SIREN, sinon la dénomination normalisée (l'ordre
    des mots ne compte pas, la forme juridique compte).
    """
    siren = (societe.siren or "").strip()
    if siren:
        return siren
    nom = (societe.denomination or "").strip()
    return _cle_nom(nom) if nom else None


def societe_par_cle(fiche: FicheClient, cle: str | None) -> Societe | None:
    """La société de `societes[]` qui porte cette clé (SIREN ou nom), ou None."""
    if not cle:
        return None
    for societe in fiche.societes or []:
        if cle_societe(societe) == cle:
            return societe
        siren = (societe.siren or "").strip()
        nom = (societe.denomination or "").strip()
        if (siren and siren == cle) or (nom and _cle_nom(nom) == cle):
            return societe
    return None


# --- Le statut réglementaire d'une société cliente : US Person ---


# Le siège d'une société aux États-Unis, tel qu'une adresse l'écrit.
_ETATS_UNIS = ("etats unis", "etats-unis", "usa", "u s a", "united states")


def _siege_hors_etats_unis(siege: str | None) -> bool | None:
    """Le siège est-il hors des États-Unis ? None quand aucun siège n'est connu."""
    from calculateurs_charlie.texte.normalisation import sans_diacritiques

    texte = " ".join("".join(c if c.isalnum() or c == "-" else " " for c in sans_diacritiques(siege or "").lower()).split())
    if not texte:
        return None
    mots = f" {texte} "
    return not any(f" {pays} " in mots for pays in _ETATS_UNIS)


# Une nationalité américaine, telle qu'un registre l'écrit.
_NATIONALITE_AMERICAINE = ("americaine", "americain", "american", "etats unienne", "us") + _ETATS_UNIS


def us_person_deduite(nationalite: str | None, pays_residence: str | None) -> bool | None:
    """Le statut US Person d'un bénéficiaire effectif, déduit du registre : nationalité américaine ou
    résidence aux États-Unis. La naissance aux États-Unis, autre critère FATCA, n'y figure pas :
    elle se déclare.
    """
    from calculateurs_charlie.texte.normalisation import sans_diacritiques

    if _siege_hors_etats_unis(pays_residence) is False:
        return True
    texte = " ".join("".join(c if c.isalnum() else " " for c in sans_diacritiques(nationalite or "").lower().lower()).split())
    if not texte:
        return None
    mots = f" {texte} "
    return any(f" {n.replace('-', ' ')} " in mots for n in _NATIONALITE_AMERICAINE)
