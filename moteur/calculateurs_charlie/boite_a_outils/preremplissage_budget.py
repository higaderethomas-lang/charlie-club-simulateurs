"""Le préremplissage du budget par la fiche client.

`preremplissage` ré-importe chaque nom."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from calculateurs_charlie.fiscalite.revenu_du_foyer import (
    LIBELLE_SOURCE_DU_REVENU,
    credits_en_cours,
    revenu_annuel_foyer,
    revenus_exhaustifs,
    source_du_revenu_annuel,
)
from calculateurs_charlie.patrimoine_professionnel import montant_retenu_du_bien
from calculateurs_charlie.schemas.commun import ChampExtrait
from calculateurs_charlie.schemas.fiche_client import FicheClient
from calculateurs_charlie.texte.vocabulaires import valeurs_canoniques
from calculateurs_charlie.texte.normalisation import sans_diacritiques
from .preremplissage_retraite import (
    Preremplissage,
    _Activite,
    _DU_BULLETIN,
    _EnConflit,
    _NATURES_SANS_LOYERS_A_SOI,
    _STATUTS_PROFESSIONNELS,
    _activite,
    _annuel_au_mois,
    _attestation,
    _biens_loues,
    _entier,
    _eur,
    _imposition_commune,
    _lire,
    _lire_ou_motif,
    _nombre,
    _revenu_du_dirigeant,
    _situation_pro,
    _statut_canonique,
)


_STATUTS_CANONIQUES = frozenset(valeurs_canoniques("statut"))


# Les motifs que plusieurs calculateurs disent pareil.
_IMPOT_DEJA_PRELEVE = (
    "déjà prélevé à la source sur le salaire du bulletin, qui ne dit pas combien : "
    "saisissez ce qui reste à payer"
)


@dataclass
class _Ressources:
    """Ce que le foyer gagne, lu une fois pour le budget, le crédit et la projection."""

    personnes: list[_Activite]
    # Les deux personnes déclarent ensemble (mariées ou pacsées) : l'avis est celui des deux.
    # Sinon il n'est que celui de la personne 1.
    commun: bool = False
    # (mensuel, détail, annuel, source) des montants qui n'appartiennent qu'au foyer.
    benefices: tuple[float, str | None, float, str] | None = None
    benefices_motif: str | None = None
    # Les BIC-BNC de l'avis mis de côté (un meublé, sans doute), et pourquoi.
    benefices_ecartes: str | None = None
    pensions: tuple[float, str | None, float, str] | None = None
    pensions_motif: str | None = None
    # Les loyers des biens de la fiche, sur l'année, et combien de biens les portent.
    loyers: tuple[float, int] | None = None

    @property
    def inconnues(self) -> list[_Activite]:
        return [a for a in self.personnes if a.inconnu]

    @property
    def apres_impot(self) -> bool:
        return any(a.apres_impot for a in self.personnes)

    @property
    def quelque_chose_de_connu(self) -> bool:
        """Au moins un revenu ou un statut est connu."""
        return (
            any(not a.inconnu for a in self.personnes)
            or self.benefices is not None
            or self.pensions is not None
        )

    @property
    def pension_manquante(self) -> str | None:
        """Le motif d'une pension de retraite que le foyer perçoit et qu'aucune pièce ne
        chiffre : celle d'un retraité quand l'avis n'en porte pas, ou celle d'un
        concubin retraité, que l'avis de l'autre ne porte jamais."""
        if self.pensions_motif:
            return self.pensions_motif
        if self.pensions is None and any(a.retraite for a in self.personnes):
            return "la pension de retraite n'est sur aucune pièce : elle manquerait au foyer"
        if not self.commun and len(self.personnes) > 1 and self.personnes[1].retraite:
            return (
                "la pension du conjoint retraité n'est pas sur l'avis du dossier : sans "
                "mariage ni Pacs, chacun déclare la sienne"
            )
        return None


def _au_foyer(
    champ: ChampExtrait | None, quoi: str
) -> tuple[tuple[float, str | None, float, str] | None, str | None]:
    """Un montant annuel du foyer : (mensuel, détail du mois, annuel, source nommée), ou
    le motif d'un conflit. `quoi` nomme le revenu dans une somme (« pensions »)."""
    mensuel, detail, motif = _annuel_au_mois(champ)
    if motif:
        return None, motif
    if mensuel is None or mensuel <= 0:
        return None, None
    attest = _attestation(champ)
    return (
        mensuel,
        f"{quoi}, {detail}",
        float(_lire(champ)),
        f"{quoi} ({attest})" if attest else quoi,
    ), None


def _loyers(fiche: FicheClient) -> tuple[float, int] | None:
    """Les loyers encaissés des biens, sur l'année, à la part du foyer (`montant_retenu_du_bien`).

    Le revenu foncier net de l'avis ne convient pas : les charges qu'il déduit (intérêts, taxe
    foncière) ont leurs propres postes et compteraient deux fois.
    """
    loyers = [montant_retenu_du_bien(fiche, b, b.revenus_locatifs_annuels) for b in _biens_loues(fiche)]
    return (round(sum(loyers), 2), len(loyers)) if loyers else None


def _fonciers_hors_des_biens(fiche: FicheClient, loyers: tuple[float, int] | None) -> str | None:
    """Les loyers que l'avis porte au-delà des loyers bruts des biens connus.

    Un revenu foncier net ne dépasse pas les loyers bruts des biens qui le produisent : au-delà,
    un bien manque à la fiche. Des parts de société civile l'expliquent aussi.
    """
    try:
        foncier = _nombre(_lire(fiche.revenus.revenus_fonciers))
    except _EnConflit:
        return None
    if foncier is None or foncier <= 0:
        return None
    if any(
        b.nature in _NATURES_SANS_LOYERS_A_SOI and b.statut != "a_confirmer"
        for b in fiche.patrimoine_immobilier
    ):
        return None
    comptes = loyers[0] if loyers is not None else 0.0
    if foncier <= comptes:
        return None
    if loyers is None:
        return (
            f"l'avis d'imposition porte {_eur(foncier)} de revenus fonciers nets qu'aucun "
            "bien loué du dossier n'explique : leurs loyers ne sont pas comptés ici"
        )
    return (
        f"l'avis d'imposition porte {_eur(foncier)} de revenus fonciers nets, plus que les "
        f"loyers des biens du dossier ({_eur(comptes)} par an) : un bien loué manque "
        "peut-être, ses loyers ne sont pas comptés ici"
    )


def _est_professionnel(sp) -> bool:
    """Une activité dont le revenu se déclare en BIC-BNC : un statut d'indépendant ou de
    dirigeant, ou le bénéfice d'une entreprise à l'impôt sur le revenu lu au bilan."""
    if _statut_canonique(sp) in _STATUTS_PROFESSIONNELS:
        return True
    pro = _revenu_du_dirigeant(sp)
    return pro is not None and pro[2]


def _ressources(fiche: FicheClient) -> _Ressources:
    rev = fiche.revenus
    commun = _imposition_commune(fiche)
    benefices, benefices_motif = _au_foyer(rev.bic_bnc_ba, "BIC, BNC et BA")
    # Des BIC sans activité professionnelle au foyer fiscal viennent le plus souvent d'un meublé.
    # Ses loyers sont déjà ceux du bien : ce bénéfice est mis de côté.
    declarants = [fiche.situation_professionnelle_1] + (
        [fiche.situation_professionnelle_2] if commun else []
    )
    ecartes = None
    # La supposition ne vaut que si chaque déclarant a un statut connu et qu'aucun n'est
    # indépendant ou dirigeant.
    statuts_connus = all(_statut_canonique(sp) in _STATUTS_CANONIQUES for sp in declarants)
    if (
        benefices is not None
        and statuts_connus
        and not any(_est_professionnel(sp) for sp in declarants)
    ):
        benefices = None
        ecartes = (
            "BIC-BNC de l'avis sans activité professionnelle au foyer : sans doute un "
            "meublé, dont les loyers sont ceux des biens"
            if _loyers(fiche) is not None
            else "BIC-BNC de l'avis sans activité professionnelle au foyer : sans doute "
            "un meublé, saisissez ses loyers encaissés en revenus fonciers"
        )
    a_l_avis = benefices is not None
    personnes = [_activite(fiche, 1, benefices_a_l_avis=a_l_avis)]
    if fiche.personne_2 is not None:
        personnes.append(_activite(fiche, 2, benefices_a_l_avis=a_l_avis and commun))
    pensions, pensions_motif = _au_foyer(rev.pensions_retraites, "pensions")
    return _Ressources(
        personnes=personnes,
        commun=commun,
        benefices=benefices,
        benefices_motif=benefices_motif,
        benefices_ecartes=ecartes,
        pensions=pensions,
        pensions_motif=pensions_motif,
        loyers=_loyers(fiche),
    )


def _somme(parts: list[tuple[float, str | None]]) -> tuple[float, str | None]:
    """La somme de plusieurs montants mensuels, et ce qui les atteste, en une phrase."""
    total = round(sum(m for m, _ in parts), 2)
    details = [d for _, d in parts if d]
    uniques = list(dict.fromkeys(details))
    if len(parts) == 2 and len(uniques) == 1 and uniques[0].startswith("net payé du bulletin"):
        return total, f"somme des deux bulletins, chacun : {uniques[0]}"
    return total, " ; ".join(uniques) if uniques else None


# Combien d'échéances par an, pour ramener un versement programmé au mois. Même lecture
# que les dérivations de la fiche : un mot reconnu, sinon rien.
_PAR_AN = (("mensu", 12), ("trimestr", 4), ("semestr", 2), ("annu", 1))


def _versement_mensuel(montant: float | None, periodicite: str | None) -> float | None:
    if montant is None or montant <= 0:
        return None
    texte = (periodicite or "mensuelle").lower()
    par_an = next((n for mot, n in _PAR_AN if mot in texte), None)
    if par_an is None:
        return None
    return round(montant * par_an / 12, 2)


# Où se range le versement programmé d'un placement, par type d'avoir.
_POSTE_EPARGNE = {
    "livret": "epargne_livrets",
    "pea": "epargne_livrets",
    "compte_titres": "epargne_livrets",
    "assurance_vie": "epargne_assurance_vie",
    "capitalisation": "epargne_assurance_vie",
    "per": "epargne_retraite",
    "epargne_salariale": "epargne_salariale",
}


_ECHEANCES_PAR_AN = {"mensuelle": 12, "trimestrielle": 4, "semestrielle": 2, "annuelle": 1}


def _cotisations_de_protection(fiche: FicheClient, p: Preremplissage, r: _Ressources) -> None:
    """La complémentaire santé et la prévoyance que le foyer paie lui-même.

    Un contrat collectif ne se reprend pas : sa part salariale est déjà retenue sur le salaire
    net. Un contrat qui ne dit pas s'il est individuel ou collectif est tu quand le foyer a un
    employeur. La garantie emprunteur est dans l'échéance du prêt.
    """
    salarie = any(a.poste == "salaires" for a in r.personnes)
    for poste, types, libelle in (
        ("sante", ("mutuelle_sante",), "complémentaire santé individuelle"),
        ("autres_engagements", ("prevoyance",), "prévoyance individuelle"),
    ):
        montants, douteux = [], False
        for c in fiche.couvertures:
            if c.statut == "a_confirmer" or (c.type or "") not in types:
                continue
            if c.cotisation_annuelle is None or c.cotisation_annuelle <= 0:
                continue
            souscription = sans_diacritiques(c.souscription or "").lower().strip()
            if souscription == "collective":
                continue
            if souscription != "individuelle" and salarie:
                douteux = True
                continue
            montants.append(float(c.cotisation_annuelle))
        if douteux:
            p.taire(
                poste,
                "un contrat ne dit pas s'il est individuel ou collectif : la part d'un contrat "
                "d'entreprise est déjà retenue sur le salaire",
            )
        elif montants:
            p.poser(
                poste,
                round(sum(montants) / 12.0, 2),
                f"cotisations de {libelle}, montant annuel divisé par douze",
            )
    if "sante" not in p.valeurs and "sante" not in p.non_repris and any(
        (sp := _situation_pro(fiche, rang)) is not None
        and (sp.prevoyance_mutuelle_mensuelle or 0) > 0
        for rang in range(1, len(r.personnes) + 1)
    ):
        p.taire(
            "sante",
            "la mutuelle d'entreprise du bulletin est déjà retenue sur le salaire net",
        )


def _budget(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    """Ce que la fiche sait déjà du budget : revenus, impôt, loyers, taxe foncière, cotisations,
    échéances et versements programmés.

    Le train de vie n'est sur aucune pièce : un budget prérempli n'est jamais complet.
    """
    # Les revenus d'activité : un par personne, à sa source la plus probante, rangé au
    # poste que son statut dit. La moitié d'un foyer n'est pas son revenu : un poste dont
    # une personne manque se tait (`_ressources`).
    r = _ressources(fiche)
    manque = {a.poste: a.motif for a in r.inconnues if a.poste}
    for poste in ("salaires", "revenus_professionnels"):
        parts = [(a.mensuel, a.detail) for a in r.personnes if a.poste == poste and not a.inconnu]
        if poste == "revenus_professionnels" and r.benefices is not None:
            parts.append(r.benefices[:2])
        if poste in manque:
            if r.quelque_chose_de_connu:
                p.taire(poste, manque[poste] or "")
            continue
        if poste == "revenus_professionnels" and (r.benefices_motif or r.benefices_ecartes):
            if not parts or r.benefices_motif:
                p.taire(poste, r.benefices_motif or r.benefices_ecartes or "")
                continue
        if parts:
            p.poser(poste, *_somme(parts))

    # Sans mariage ni PACS, l'avis est celui de la personne 1 seule.
    concubin = r.personnes[1] if len(r.personnes) > 1 and not r.commun else None
    seul = " (avis de la personne 1 seule)" if concubin is not None else ""
    rev = fiche.revenus
    for poste, champ in (
        ("pensions_retraite", rev.pensions_retraites),
        ("pensions_recues", rev.pensions_alimentaires_percues),
        # Les revenus de capitaux mobiliers de l'avis. Les intérêts d'un livret restent sur le
        # livret : ils ne sont pas un revenu du mois.
        ("revenus_financiers", rev.revenus_capitaux_mobiliers),
        ("impot_revenu", rev.impot_net),
        ("ifi", rev.ifi),
        ("pension_versee", rev.pensions_alimentaires_versees),
    ):
        valeur, detail, motif = _annuel_au_mois(champ)
        if poste == "impot_revenu" and valeur is not None and valeur > 0:
            # Les revenus du budget sont avant impôt : l'impôt de l'avis en sort ici, une fois. Un
            # net payé après prélèvement l'a déjà perdu.
            if r.apres_impot:
                p.taire(poste, _IMPOT_DEJA_PRELEVE)
                continue
            if concubin is not None and (concubin.a_une_activite or concubin.retraite):
                p.taire(
                    poste,
                    "l'impôt du conjoint est sur son propre avis, sans mariage ni Pacs : "
                    "celui du dossier ne dit que la personne 1",
                )
                continue
        if poste == "pensions_retraite" and concubin is not None and concubin.retraite:
            p.taire(poste, r.pension_manquante or "")
            continue
        if valeur is not None and valeur > 0:
            p.poser(poste, valeur, f"{detail}{seul}")
        elif motif:
            p.taire(poste, motif)

    if r.loyers is not None:
        total, nombre = r.loyers
        p.poser(
            "revenus_fonciers",
            round(total / 12.0, 2),
            f"loyers de {nombre} bien(s) du dossier, montant annuel divisé par douze",
            alerte=_fonciers_hors_des_biens(fiche, r.loyers),
        )
    else:
        foncier, _detail, _motif = _annuel_au_mois(rev.revenus_fonciers)
        if foncier is not None and foncier > 0:
            p.taire(
                "revenus_fonciers",
                "l'avis ne donne que le revenu foncier net de charges, déjà déduites "
                "ailleurs dans ce budget : saisissez les loyers encaissés",
            )

    _cotisations_de_protection(fiche, p, r)

    # L'assiette du taux d'endettement (`fiscalite.revenu_du_foyer`), quand l'avis est celui de
    # tout le foyer.
    revenu, _manquants = revenu_annuel_foyer(fiche)
    if revenu is not None and revenu > 0:
        # Sans l'avis de l'année, la somme des postes n'est qu'une borne basse : le taux
        # d'endettement se compte alors sur les revenus encaissés du budget.
        if concubin is not None and (concubin.a_une_activite or concubin.retraite):
            p.taire(
                "revenu_annuel_foyer",
                "l'avis du dossier ne dit que la personne 1, sans mariage ni Pacs : le taux "
                "d'endettement se compte sur les revenus encaissés du budget",
            )
        elif not revenus_exhaustifs(fiche, jour):
            p.taire(
                "revenu_annuel_foyer",
                "l'avis d'imposition de l'année n'est pas au dossier : les revenus connus n'en "
                "sont qu'une partie, le taux d'endettement se compte sur les revenus encaissés "
                "du budget",
            )
        else:
            source = source_du_revenu_annuel(fiche)
            attest = _attestation(rev.revenu_brut_global) if source == "avis" else None
            p.poser(
                "revenu_annuel_foyer",
                round(float(revenu), 2),
                f"{LIBELLE_SOURCE_DU_REVENU[source]}"
                + (f" ({attest})" if attest else "")
                + ", celui du bilan patrimonial",
            )

    p1 = fiche.personne_1
    if p1.loyer_mensuel is not None and p1.loyer_mensuel > 0:
        loyer = float(p1.loyer_mensuel) + float(p1.charges_locatives_mensuelles or 0.0)
        p.poser("loyer", round(loyer, 2), "quittance de loyer, charges comprises")

    biens = [b for b in fiche.patrimoine_immobilier if b.statut != "a_confirmer"]
    # À la part du foyer, comme la valeur du bien.
    taxes = [
        montant_retenu_du_bien(fiche, b, b.taxe_fonciere_annuelle)
        for b in biens if b.taxe_fonciere_annuelle is not None
    ]
    if taxes and sum(taxes) > 0:
        p.poser(
            "taxe_fonciere",
            round(sum(taxes) / 12.0, 2),
            "avis de taxe foncière, montant annuel divisé par douze",
        )

    # Les échéances des prêts en cours, par poste. Un prêt immobilier ne se range que si le foyer
    # n'a que sa résidence principale, ou aucun bien qui le soit.
    a_principale = any(b.nature == "residence_principale" for b in biens)
    a_autre_bien = any(b.nature != "residence_principale" for b in biens)
    par_poste: dict[str, float] = {}
    immobilier_ambigu = False
    # Une dette entre époux ne sort pas du foyer (`dette_dans_le_couple`).
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import dette_dans_le_couple

    for c in credits_en_cours(fiche.passif, jour):
        if c.mensualite is None or c.mensualite <= 0 or dette_dans_le_couple(fiche, c):
            continue
        par_an = _ECHEANCES_PAR_AN.get(c.periodicite_echeance or "mensuelle")
        if par_an is None:
            continue
        mensuel = float(c.mensualite) * par_an / 12.0
        if c.type == "consommation":
            poste = "credit_consommation"
        elif c.type == "immobilier":
            if a_principale and not a_autre_bien:
                poste = "credit_residence_principale"
            elif a_autre_bien and not a_principale:
                poste = "credit_immobilier_locatif"
            else:
                immobilier_ambigu = True
                continue
        else:
            poste = "autres_emprunts"
        par_poste[poste] = par_poste.get(poste, 0.0) + mensuel
    for poste, montant in par_poste.items():
        p.poser(poste, round(montant, 2), "mensualités des prêts en cours, ramenées au mois")
    if immobilier_ambigu:
        motif = (
            "prêts immobiliers au dossier : à répartir entre la résidence principale "
            "et les autres biens"
        )
        p.taire("credit_residence_principale", motif)
        p.taire("credit_immobilier_locatif", motif)

    # Les versements programmés des contrats, et l'épargne disponible.
    epargne: dict[str, float] = {}
    disponible = 0.0
    for a in fiche.patrimoine_financier:
        if a.statut == "a_confirmer":
            continue
        poste = _POSTE_EPARGNE.get(a.type)
        mensuel = _versement_mensuel(
            a.versement_programme_montant, a.versement_programme_periodicite
        )
        if poste is not None and mensuel is not None:
            epargne[poste] = epargne.get(poste, 0.0) + mensuel
        if a.type in ("livret", "compte_courant") and a.valeur is not None and a.valeur > 0:
            disponible += float(a.valeur)
    for poste, montant in epargne.items():
        p.poser(poste, round(montant, 2), "versements programmés des contrats, ramenés au mois")
    # L'épargne salariale du bulletin est déjà retenue sur le salaire net, ou versée par
    # l'employeur : elle n'est pas un versement du budget.
    if "epargne_salariale" not in p.valeurs and any(
        a.source == _DU_BULLETIN
        and (sp := _situation_pro(fiche, rang)) is not None
        and (sp.epargne_salariale_montant_mensuel or 0) > 0
        for rang, a in enumerate(r.personnes, start=1)
    ):
        p.taire(
            "epargne_salariale",
            "le montant lu sur le bulletin est retenu sur le salaire net ou versé par "
            "l'employeur : il ne sort pas du budget du mois",
        )
    if disponible > 0:
        p.poser("epargne_disponible", round(disponible, 2), "livrets et comptes du dossier")

    # Les personnes au foyer : titulaires et personnes à charge.
    charge, motif = _lire_ou_motif(fiche.situation_familiale.personnes_a_charge)
    if motif:
        p.taire("personnes_foyer", motif)
    elif _entier(charge) is not None and _entier(charge) >= 0:
        adultes = 2 if fiche.personne_2 is not None else 1
        p.poser(
            "personnes_foyer",
            adultes + _entier(charge),
            "titulaires du dossier et personnes à charge",
        )
