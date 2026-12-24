"""Le préremplissage de l'immobilier par la fiche client.

`preremplissage` ré-importe chaque nom."""

from __future__ import annotations

from calculateurs_charlie.schemas.fiche_client import FicheClient
from .preremplissage_retraite import (
    Preremplissage,
    _Situation,
    _lire,
    _lire_ou_motif,
    _lu,
    _motif_fourchette,
)
from .preremplissage_budget import _Ressources, _ressources, _somme
from .preremplissage_projection import _NET_APRES_IMPOT


def _revenus_mensuels(
    fiche: FicheClient,
    p: Preremplissage,
    r: _Ressources | None = None,
    fourchette: str | None = None,
    *,
    partiel_signale: bool = False,
) -> None:
    """Les revenus mensuels du foyer avant impôt : revenu d'activité de chaque personne, BIC-BNC et
    pensions de l'avis.

    Si le revenu d'une personne du foyer est inconnu, rien ne se pose. Les loyers n'y sont pas :
    une banque n'en retient qu'une part, qui se saisit.
    """
    r = r or _ressources(fiche)
    if r.inconnues:
        if partiel_signale and r.quelque_chose_de_connu and not (
            r.benefices_motif or r.pension_manquante or r.apres_impot
        ):
            # Pour le tableau d'un prêt, ce qui est connu est une borne basse : le taux d'effort
            # n'en est que plus prudent.
            parts = [(a.mensuel, a.detail) for a in r.personnes if a.poste and not a.inconnu and a.mensuel > 0]
            if r.benefices is not None:
                parts.append(r.benefices[:2])
            if r.pensions is not None:
                parts.append(r.pensions[:2])
            if parts:
                total, detail = _somme(parts)
                manque = (r.inconnues[0].motif or "").split(" : ")[0] or "un revenu du foyer n'est pas connu"
                p.poser(
                    "revenus_mensuels", total, detail,
                    note=f"{manque[:1].upper() + manque[1:]} : seuls les revenus connus sont comptés, ajoutez-le.",
                )
                return
        if r.quelque_chose_de_connu:
            p.taire("revenus_mensuels", r.inconnues[0].motif or "")
        elif fourchette:
            # Seule une fourchette de revenus est déclarée : le montant exact se saisit.
            p.taire("revenus_mensuels", _motif_fourchette(fourchette, mensuel=True))
        return
    apres_impot = _NET_APRES_IMPOT if r.apres_impot else None
    for motif in (r.benefices_motif, r.pension_manquante, apres_impot):
        if motif:
            p.taire("revenus_mensuels", motif)
            return
    parts = [(a.mensuel, a.detail) for a in r.personnes if a.poste and a.mensuel > 0]
    if r.benefices is not None:
        parts.append(r.benefices[:2])
    if r.pensions is not None:
        parts.append(r.pensions[:2])
    if not parts:
        if fourchette:
            p.taire("revenus_mensuels", _motif_fourchette(fourchette, mensuel=True))
        return
    total, detail = _somme(parts)
    if r.loyers is not None:
        detail = f"{detail}, hors loyers (la part retenue se décide à la main)"
    p.poser("revenus_mensuels", total, detail)


def _immobilier(fiche: FicheClient, calc, s: _Situation, ressources: _Ressources) -> None:
    """L'immobilier et le crédit : acquisition, frais, locatif, relais et lissage.

    Le département du bien est supposé celui du domicile, à corriger au besoin. La primo-accession
    ne se pose qu'en négatif : ne pas connaître de résidence principale ne prouve pas qu'il n'y en
    a pas eu dans les deux ans.
    """
    from calculateurs_charlie.fiscalite.frais_notaire import departement_du_code_postal

    lu, _ = _lire_ou_motif(fiche.personne_1.code_postal)
    departement = departement_du_code_postal(lu) if isinstance(lu, str) else None
    if departement is not None:
        numero = 20 if departement in ("2A", "2B") else int(departement)
        for cle in ("frais_notaire", "capacite_acquisition", "investissement_locatif", "pret_relais"):
            calc(cle).poser(
                "departement",
                numero,
                f"département du domicile ({lu.strip()})",
                note="à changer si le bien est dans un autre département",
            )
    proprietaire = any(
        b.nature == "residence_principale" and b.statut != "a_confirmer" for b in fiche.patrimoine_immobilier
    )
    if proprietaire:
        for cle in ("frais_notaire", "capacite_acquisition"):
            calc(cle).poser(
                "premiere_propriete",
                False,
                "résidence principale au dossier",
                note="propriétaire de sa résidence principale : pas une première propriété",
            )

    # Le prêt à taux zéro : les occupants et le revenu fiscal de référence de l'avis.
    capacite = calc("capacite_acquisition")
    if s.situation is not None and s.enfants is not None:
        personnes = (2 if s.situation[0] == "couple" else 1) + int(s.enfants[0])
        capacite.poser("personnes", personnes, "foyer fiscal : adultes et enfants à charge")
    rfr, motif = _lire_ou_motif(fiche.revenus.revenu_fiscal_reference)
    if motif:
        capacite.taire("revenu_fiscal_reference", motif)
    elif isinstance(rfr, (int, float)) and rfr >= 0:
        annee = _lire(fiche.revenus.annee_reference)
        capacite.poser(
            "revenu_fiscal_reference",
            round(float(rfr), 2),
            f"avis d'imposition des revenus {annee}" if annee else "avis d'imposition",
            note="le prêt à taux zéro retient l'avis de l'année N-2 de l'offre",
        )

    # Le locatif : l'impôt du foyer au barème complet, et le statut du loueur meublé.
    locatif = calc("investissement_locatif")
    for champ, lu_foyer, motif in (
        ("situation", s.situation, s.situation_motif),
        ("nombre_parts", s.parts, s.parts_motif),
        ("domicile", s.domicile, s.domicile_motif),
        ("revenu_imposable", s.revenu, s.revenu_motif),
    ):
        if lu_foyer is not None:
            locatif.poser(champ, lu_foyer[0], lu_foyer[1])
        elif motif:
            locatif.taire(champ, motif)
    activite = []
    for champ in (fiche.revenus.salaires_personne_1, fiche.revenus.salaires_personne_2, fiche.revenus.bic_bnc_ba):
        # Une valeur en conflit se lit comme une absence.
        valeur = _lu(champ)
        if isinstance(valeur, (int, float)) and valeur > 0:
            activite.append(float(valeur))
    if activite:
        locatif.poser(
            "autres_revenus_activite",
            round(sum(activite), 2),
            "avis d'imposition : salaires et bénéfices professionnels",
        )

    # Le relais et le lissage : les revenus et les échéances du foyer.
    _revenus_mensuels(fiche, calc("pret_relais"), ressources, s.revenu_fourchette)
    _revenus_mensuels(fiche, calc("lissage_prets"), ressources, s.revenu_fourchette)
