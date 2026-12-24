"""Le préremplissage du PER par la fiche client.

`preremplissage` ré-importe chaque nom."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

from calculateurs_charlie.schemas.fiche_client import FicheClient, premier_prenom
from calculateurs_charlie.texte.formats_fr import annees_revolues
from calculateurs_charlie.texte.formats_fr import date_courte as _date_fr
from calculateurs_charlie.texte.vocabulaires import normaliser
from calculateurs_charlie.texte.normalisation import sans_diacritiques
from .preremplissage_retraite import (
    ObjetCalcul,
    Preremplissage,
    _STATUTS_PROFESSIONNELS,
    _Situation,
    _attestation,
    _date,
    _imposition_commune,
    _lire_ou_motif,
    _nombre,
    _revenu_du_dirigeant,
    _situation_pro,
    _statut_canonique,
    _statut_par_la_societe,
)


# Le statut du PER (plafond 163 quatervicies ou 154 bis), depuis le statut de la fiche. « Chef
# d'entreprise » n'y est pas : un président de SAS est assimilé salarié, un gérant majoritaire de
# SARL est non salarié.
_STATUT_PER = {
    "Salarié(e)": "salarie",
    "Fonctionnaire": "salarie",
    "Travailleur non salarié (TNS)": "tns",
    "Profession libérale": "tns",
}


def _statut_per(fiche: FicheClient, p: Preremplissage, rang: int = 1) -> None:
    """Le statut du PER (163 quatervicies ou 154 bis) d'une personne du foyer.

    La forme de la société décide quand elle est connue (`_statut_par_la_societe`) ; sinon le
    statut lu fait foi.
    """
    pro = _situation_pro(fiche, rang)
    if pro is None:
        return
    lu, motif = _lire_ou_motif(pro.statut)
    if motif:
        p.taire("statut", motif)
        return
    if not isinstance(lu, str):
        return
    canonique = normaliser("statut", lu)
    if canonique in _STATUTS_PROFESSIONNELS:
        tranche = _statut_par_la_societe(fiche, pro)
        if tranche is not None:
            code, detail, pourquoi = tranche
            if code is not None:
                p.poser("statut", code, detail)
                return
            # Des statuts qui disent un gérant minoritaire contredisent le statut lu : rien ne se
            # pose.
            if pourquoi and (canonique == "Chef d'entreprise" or "minoritaire" in pourquoi):
                p.taire("statut", pourquoi)
                return
    code = _STATUT_PER.get(canonique or "")
    if code is not None:
        p.poser("statut", code, _attestation(pro.statut))
    elif canonique == "Chef d'entreprise":
        p.taire(
            "statut",
            "chef d'entreprise : salarié ou non salarié selon la forme sociale",
        )


# Les statuts dont le bénéfice est déclaré en BIC, BNC ou BA sur l'avis du foyer.
_STATUTS_AU_BENEFICE = ("Travailleur non salarié (TNS)", "Profession libérale")


def _proposer(p: Preremplissage, objets: list[ObjetCalcul], *, libelle: str, motif: str) -> None:
    """Un calcul qui porte sur un seul bien : s'il n'y en a qu'un, il se pose d'office ; s'il y en a
    plusieurs, ils se proposent.
    """
    seul = objets[0] if len(objets) == 1 else None
    objets = [o for o in objets if o.valeurs]
    if len(objets) == 1:
        seul = objets[0]
    if seul is not None and len(objets) <= 1:
        # Posé d'office : ses valeurs, et ce qu'il tait.
        p.valeurs.update(seul.valeurs)
        for champ, pourquoi in seul.non_repris.items():
            if champ not in p.valeurs:
                p.non_repris.setdefault(champ, pourquoi)
        return
    if not objets:
        return
    p.objets = objets
    p.objet_libelle = libelle
    for champ in sorted({c for o in objets for c in o.valeurs}):
        p.taire(champ, f"{len(objets)} {motif}")


def _revenus_pro_per(
    fiche: FicheClient, rang: int, statut: str, s: _Situation, o: Preremplissage,
    annee_plafond: int | None = None,
) -> None:
    """Les revenus professionnels qui fixent le plafond, à l'année que le texte vise.

    Pour un salarié, le plafond d'une année se calcule sur les revenus de la précédente (art. 163
    quatervicies). Pour un non-salarié, c'est le bénéfice de l'année même (art. 154 bis). Quand
    l'avis connu n'est pas de l'année visée, ses revenus en tiennent lieu et la note le dit.

    `annee_plafond` : l'année des versements dont on cherche le plafond, celle de l'avis par
    défaut.
    """
    if s.annee is None:
        return
    annee_avis = s.annee[0]
    annee = annee_plafond if annee_plafond is not None else annee_avis
    if statut == "salarie":
        champ = fiche.revenus.salaires_personne_1 if rang == 1 else fiche.revenus.salaires_personne_2
        lu, motif = _lire_ou_motif(champ)
        n = _nombre(lu)
        if motif and annee - 1 == annee_avis:
            o.taire("revenus_professionnels", motif)
            return
        if not motif and n is not None and n > 0:
            attest = _attestation(champ)
            exacte = annee - 1 == annee_avis
            o.poser(
                "revenus_professionnels",
                round(n, 2),
                f"salaires {annee_avis} de l'avis" + ("" if exacte else ", les derniers connus")
                + (f" ({attest})" if attest else ""),
                note=(
                    f"Ils fixent le plafond des versements de {annee}." if exacte else
                    f"Le plafond des versements de {annee} se calcule sur les salaires de "
                    f"{annee - 1} : ceux de {annee_avis}, les derniers connus, en tiennent lieu."
                ),
            )
            return
        o.taire(
            "revenus_professionnels",
            f"le plafond d'un salarié se calcule sur ses revenus de {annee - 1}, que l'avis "
            f"au dossier ({annee_avis}) ne porte pas",
        )
        return
    sp = _situation_pro(fiche, rang)
    if sp is not None and sp.exercice_reference in (annee, annee_avis):
        pro = _revenu_du_dirigeant(sp)
        if pro is not None:
            exercice = sp.exercice_reference
            o.poser(
                "revenus_professionnels", round(pro[0], 2), pro[1],
                note=None if exercice == annee else (
                    f"Le plafond des versements de {annee} se calcule sur le bénéfice de {annee} : "
                    f"celui de {exercice}, le dernier connu, en tient lieu."
                ),
            )
            return
    rev = fiche.revenus
    # Un chef d'entreprise que sa société fait non salarié est un gérant majoritaire à
    # l'IS (le calcul du dirigeant ne retient que celle-là) : sa rémunération est dans
    # les salaires de l'avis.
    a_l_is = sp is not None and (
        sans_diacritiques(sp.regime_fiscal or "").lower().strip() == "is"
        or _statut_canonique(sp) == "Chef d'entreprise"
    )
    if a_l_is:
        champ = rev.salaires_personne_1 if rang == 1 else rev.salaires_personne_2
        quoi = "rémunération de gérant déclarée en salaires"
    else:
        # L'autre déclarant de l'avis, quand il y en a un : un concubin n'y est pas.
        autre = 2 if rang == 1 else 1
        autre_sp = _situation_pro(fiche, autre) if _imposition_commune(fiche) else None
        if autre_sp is not None and _statut_canonique(autre_sp) in _STATUTS_AU_BENEFICE:
            o.taire(
                "revenus_professionnels",
                "les deux personnes déclarent un bénéfice : l'avis ne dit pas la part de "
                "chacune",
            )
            return
        champ, quoi = rev.bic_bnc_ba, "BIC, BNC et BA"
    lu, motif = _lire_ou_motif(champ)
    n = _nombre(lu)
    if motif:
        o.taire("revenus_professionnels", motif)
    elif n is not None and n > 0:
        attest = _attestation(champ)
        o.poser(
            "revenus_professionnels",
            round(n, 2),
            f"{quoi} {annee_avis}" + ("" if annee == annee_avis else ", les derniers connus")
            + (f" ({attest})" if attest else ""),
            note=None if annee == annee_avis else (
                f"Le plafond des versements de {annee} se calcule sur le bénéfice de {annee} : "
                f"celui de {annee_avis}, le dernier connu, en tient lieu."
            ),
        )
    else:
        o.taire(
            "revenus_professionnels",
            f"le bénéfice de {annee} n'est ni sur un bilan ni sur l'avis du dossier",
        )


_STATUTS_PER_LIBELLES = {"salarie": "salarié", "tns": "non salarié"}


def _souscripteurs_per(
    fiche: FicheClient, p: Preremplissage, s: _Situation, *, jour: date | None = None,
    annee_plafond: int | None = None, enveloppes: bool = False,
) -> None:
    """Le PER est celui d'une personne du foyer : statut, revenus, âge et plafonds sont les siens.

    Les deux membres d'un couple marié ou pacsé se proposent quand chacun peut verser. Si un seul le
    peut, il est retenu, et la note le nomme. Un concubin ne se propose pas : l'avis n'est pas celui
    de son foyer fiscal.

    `jour` date les âges. `enveloppes` : pour le comparateur, qui demande le plafond de l'avis sous un
    autre nom, et l'épargne déjà placée de la même personne.
    """
    commune = fiche.personne_2 is not None and _imposition_commune(fiche)
    candidats = []
    for rang in (1, 2) if commune else (1,):
        o = Preremplissage()
        _statut_per(fiche, o, rang)
        statut = o.valeurs.get("statut")
        if statut is not None:
            _revenus_pro_per(fiche, rang, statut.valeur, s, o, annee_plafond)
        _plafond_de_l_avis(fiche, o, rang, "plafond_per" if enveloppes else "plafond_avis")
        if commune and not o.valeurs and not o.non_repris and _a_un_salaire(fiche, rang):
            o.taire("statut", "cette personne a un salaire, sans que son statut dise son plafond : à choisir")
        candidats.append((rang, o))
    # Les personnes que la fiche décrit comme pouvant verser. Sans aucune, le client.
    retenus = [(rang, o) for rang, o in candidats if o.valeurs or o.non_repris] or candidats[:1]
    for rang, o in retenus:
        if enveloppes:
            _deja_place(fiche, o, rang)
        else:
            _plafond_du_conjoint(fiche, o, rang)
            _ages_per(fiche, o, rang, jour)
    if len(retenus) == 1:
        rang, o = retenus[0]
        if commune:
            _nommer_le_souscripteur(fiche, o, rang)
        p.valeurs.update(o.valeurs)
        for champ, pourquoi in o.non_repris.items():
            p.non_repris.setdefault(champ, pourquoi)
        return
    p.objet_libelle = "Souscripteur du PER"
    for rang, o in retenus:
        statut = o.valeurs.get("statut")
        morceaux = [_prenom(fiche, rang) or ("Titulaire" if rang == 1 else "Conjoint")] + (
            [_STATUTS_PER_LIBELLES[statut.valeur]] if statut is not None else []
        )
        p.objets.append(
            ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)
        )
    for champ in sorted({c for _, o in retenus for c in o.valeurs}):
        p.taire(champ, f"{len(retenus)} personnes au foyer : choisissez le souscripteur du PER")


def _personne(fiche: FicheClient, rang: int):
    return fiche.personne_1 if rang == 1 else fiche.personne_2


def _prenom(fiche: FicheClient, rang: int) -> str | None:
    return premier_prenom(_personne(fiche, rang).prenoms.valeur)


def _a_un_salaire(fiche: FicheClient, rang: int) -> bool:
    rev = fiche.revenus
    lu, motif = _lire_ou_motif(rev.salaires_personne_1 if rang == 1 else rev.salaires_personne_2)
    return motif is None and (_nombre(lu) or 0) > 0


def _nommer_le_souscripteur(fiche: FicheClient, o: Preremplissage, rang: int) -> None:
    """La personne retenue d'office se lit sous son statut et sous son âge."""
    prenom = _prenom(fiche, rang)
    if rang == 1:
        qui = prenom or "du client"
    else:
        qui = "du conjoint" + (f" ({prenom})" if prenom else "")
    note = f"le PER est supposé celui {'de ' if qui == prenom else ''}{qui}"
    poses = [c for c in ("statut", "age_souscripteur") if c in o.valeurs]
    for champ in poses or list(o.valeurs)[:1]:
        v = o.valeurs[champ]
        o.valeurs[champ] = replace(v, note=f"{note}. {v.note}" if v.note else note)


def _plafond_de_l_avis(fiche: FicheClient, o: Preremplissage, rang: int, cle: str) -> None:
    """Le plafond d'épargne retraite que l'avis imprime pour ce déclarant."""
    lu = _plafond_lu(fiche, rang)
    if lu is not None:
        o.poser(
            cle,
            lu[0],
            "plafond d'épargne retraite de l'avis" + (f" ({lu[1]})" if lu[1] else ""),
            note="Il vaut pour les versements de l'année qui suit les revenus de l'avis.",
        )


def _plafond_du_conjoint(fiche: FicheClient, o: Preremplissage, rang: int) -> None:
    """Le plafond de l'autre déclarant : un couple imposé ensemble peut le mutualiser."""
    lu = _plafond_lu(fiche, 3 - rang) if _imposition_commune(fiche) else None
    if lu is not None:
        o.poser("plafond_conjoint", lu[0], "plafond d'épargne retraite du conjoint, sur l'avis")


def _plafond_lu(fiche: FicheClient, rang: int) -> tuple[float, str | None] | None:
    rev = fiche.revenus
    champ = rev.plafond_epargne_retraite if rang == 1 else rev.plafond_epargne_retraite_personne_2
    valeur, motif = _lire_ou_motif(champ)
    n = _nombre(valeur)
    if n is None or n < 0 or motif:
        return None
    return round(n, 2), _attestation(champ)


def _ages_per(fiche: FicheClient, o: Preremplissage, rang: int, jour: date | None) -> None:
    """L'âge du souscripteur et celui de son conjoint : depuis 2026, un versement à 70 ans ne se
    déduit plus, et la mutualisation est sans objet quand l'un des deux a 70 ans (loi de finances
    pour 2026)."""
    if jour is None:
        return
    propre = _age_de(_personne(fiche, rang), jour)
    if propre is not None:
        o.poser("age_souscripteur", *propre)
    autre = _age_de(_personne(fiche, 3 - rang), jour) if _imposition_commune(fiche) else None
    if autre is not None:
        o.poser("age_conjoint", *autre)


def _age_de(identite, jour: date) -> tuple[int, str] | None:
    lue, _ = _lire_ou_motif(identite.date_naissance) if identite is not None else (None, None)
    naissance = _date(lue)
    if naissance is None or naissance > jour:
        return None
    return annees_revolues(naissance, jour), f"calculé depuis la date de naissance ({_date_fr(naissance)})"


def _deja_place(fiche: FicheClient, p: Preremplissage, rang: int) -> None:
    """Le solde du Livret A et les versements cumulés du PEA de la personne. La valeur d'un PEA
    n'est pas ce qui y a été versé. Un avoir sans titulaire connu est compté au client.
    """
    soldes: list[float] = []
    versements: list[float] = []
    pea_sans_versements = False
    for a in fiche.patrimoine_financier:
        if a.statut == "a_confirmer" or (a.titulaire == "personne_2") != (rang == 2):
            continue
        intitule = " ".join(sans_diacritiques(a.intitule or "").lower().replace("-", " ").split())
        # Un « PEA-PME » n'est pas un PEA : son plafond est distinct.
        livret_a = a.nature_avoir == "livret_a" or (a.nature_avoir is None and re.search(r"\blivret a\b", intitule))
        if a.type == "livret" and livret_a and a.valeur is not None:
            soldes.append(max(0.0, float(a.valeur)))
        elif a.type == "pea" and "pme" not in intitule and a.nature_avoir != "pea_pme":
            if a.total_versements is not None and a.total_versements >= 0:
                versements.append(float(a.total_versements))
            else:
                pea_sans_versements = True
    if soldes:
        p.poser("solde_livret_a", round(sum(soldes), 2), "solde du Livret A au dossier")
    if versements:
        p.poser("verse_pea", round(sum(versements), 2), "versements cumulés du PEA au dossier")
    elif pea_sans_versements:
        p.taire("verse_pea", "le PEA du dossier ne dit pas ses versements cumulés")
