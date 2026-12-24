"""Le préremplissage de l'épargne par la fiche client.

`preremplissage` ré-importe chaque nom."""

from __future__ import annotations

import re
from datetime import date
from calculateurs_charlie.schemas.fiche_client import AvoirFinancier, FicheClient
from calculateurs_charlie.texte.formats_fr import annees_revolues, euro
from calculateurs_charlie.texte.formats_fr import date_courte as _date_fr
from .preremplissage_retraite import (
    ObjetCalcul,
    Preremplissage,
    _EnConflit,
    _Situation,
    _court,
    _date,
    _foyer,
    _lire,
    _retraite_envisagee,
)
from .preremplissage_budget import _versement_mensuel
from .preremplissage_per import _proposer, _souscripteurs_per


# L'âge du taux plein tel que le relevé de carrière l'écrit : « 64 ans », « 64 ans et 3
# mois ». Les années pleines suffisent au calculateur (un âge entier).
_AGE_EN_ANNEES = re.compile(r"^\s*(\d{2,3})\s*ans?\b", re.IGNORECASE)


def _age_du_releve(brut: str | None) -> int | None:
    if not brut:
        return None
    lu = _AGE_EN_ANNEES.match(str(brut))
    return int(lu.group(1)) if lu else None


_TYPES_CONTRAT = {"assurance_vie": "Assurance-vie", "capitalisation": "Contrat de capitalisation"}


def _age_au_depart(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    """L'âge au début du service de la rente : l'âge du taux plein du relevé de carrière, sinon l'âge
    à la retraite envisagée. None sinon.
    """
    sp = fiche.situation_professionnelle_1
    taux_plein = _age_du_releve(sp.age_depart_taux_plein)
    if taux_plein is not None:
        p.poser(
            "age_depart",
            taux_plein,
            f"âge du taux plein au relevé de carrière ({str(sp.age_depart_taux_plein).strip()})",
        )
        return
    try:
        naissance = _date(_lire(fiche.personne_1.date_naissance))
        annee, depart = _retraite_envisagee(fiche)
    except _EnConflit:
        return
    if naissance is not None and annee is not None:
        if depart is not None:
            if depart >= jour:
                p.poser(
                    "age_depart",
                    annees_revolues(naissance, depart),
                    f"âge à la retraite envisagée ({_date_fr(depart)})",
                )
            return
        if annee > jour.year:
            p.poser(
                "age_depart",
                annee - naissance.year,
                f"âge atteint dans l'année de la retraite envisagée ({annee})",
            )
        return
    # À défaut, l'âge de départ déclaré.
    declare = fiche.recueil_declaratif.valeurs_declarees.get("age_depart_retraite")
    if declare is not None and isinstance(declare.valeur, int) and not isinstance(declare.valeur, bool):
        p.poser("age_depart", declare.valeur, f"âge de départ déclaré par le client ({declare.valeur} ans)")
        return
    # En dernier, l'âge légal de la génération (`retraite.diagnostic.depart_retenu`). Un départ
    # déjà passé ne se propose pas.
    from calculateurs_charlie.retraite.diagnostic import depart_retenu

    rien_de_dit = sp.date_retraite_envisagee.valeur in (None, "")
    if naissance is not None and rien_de_dit and "retrait" not in str(sp.statut.valeur or "").lower():
        legal = depart_retenu(None, None, naissance)
        if legal is not None and legal >= jour:
            p.poser(
                "age_depart",
                annees_revolues(naissance, legal),
                f"âge légal de départ de sa génération ({_date_fr(legal)})",
            )


def _contrat_projete(c: AvoirFinancier, jour: date) -> ObjetCalcul:
    nom = _court((c.intitule or c.etablissement or "").strip())
    type_lib = _TYPES_CONTRAT.get(c.type, "Contrat")
    detail = f"{type_lib} {nom}".strip()
    o = Preremplissage()
    if c.valeur is not None and c.valeur > 0:
        o.poser("valeur_initiale", round(float(c.valeur), 2), f"valeur du contrat ({detail})")
        if c.total_versements is not None and c.total_versements > 0:
            o.poser("primes_initiales", round(float(c.total_versements), 2), f"primes versées ({detail})")
        if c.montant_unites_compte is not None and c.montant_unites_compte >= 0:
            part = min(100.0, round(float(c.montant_unites_compte) / float(c.valeur) * 100.0, 1))
            o.poser("part_unites_compte_pct", part, "répartition du relevé (unités de compte)")
    ouverture = _date(c.date_ouverture)
    if ouverture is not None and ouverture <= jour:
        o.poser(
            "anciennete_initiale_ans",
            annees_revolues(ouverture, jour),
            f"calculée depuis la date d'ouverture ({_date_fr(ouverture)})",
        )
        if ouverture >= date(2017, 9, 27):
            o.poser("primes_avant_2017", 0.0, f"contrat ouvert le {_date_fr(ouverture)}")
    if c.frais_versement_pct is not None and 0 <= c.frais_versement_pct < 100:
        o.poser("frais_entree_pct", float(c.frais_versement_pct), "frais sur versement du contrat")
    if c.frais_gestion_annuels_pct is not None and 0 <= c.frais_gestion_annuels_pct < 100:
        for cle in ("frais_gestion_fonds_euros_pct", "frais_gestion_unites_compte_pct"):
            o.poser(cle, float(c.frais_gestion_annuels_pct), "frais de gestion annuels du contrat")
    mensuel = _versement_mensuel(c.versement_programme_montant, c.versement_programme_periodicite)
    if mensuel is not None:
        o.poser("versement_mensuel", mensuel, "versement programmé du contrat, ramené au mois")
    morceaux = [type_lib] + ([nom] if nom else [])
    if c.valeur is not None and c.valeur > 0:
        morceaux.append(euro(c.valeur))
    return ObjetCalcul(libelle=", ".join(morceaux), valeurs=o.valeurs, non_repris=o.non_repris)


def _contrats_projetes(fiche: FicheClient, p: Preremplissage, jour: date) -> None:
    lignes = [
        a
        for a in fiche.patrimoine_financier
        if a.type in _TYPES_CONTRAT and a.titulaire != "personne_2" and a.statut != "a_confirmer"
    ]
    _proposer(
        p, [_contrat_projete(a, jour) for a in lignes], libelle="Contrat projeté",
        motif="contrats au dossier : choisissez le contrat projeté",
    )


def _per_du_client(fiche: FicheClient, p: Preremplissage) -> None:
    """Le PER qui sort : sa valeur et ses versements. Sans indication contraire, les versements sont
    supposés déduits.
    """
    objets = []
    for a in fiche.patrimoine_financier:
        if a.type != "per" or a.statut == "a_confirmer" or a.titulaire == "personne_2":
            continue
        if a.valeur is None or a.valeur <= 0:
            continue
        nom = _court((a.intitule or a.etablissement or "").strip())
        o = Preremplissage()
        o.poser("valeur_per", round(float(a.valeur), 2), f"valeur du PER{' ' + nom if nom else ''}")
        non_deduits = a.versements_non_deduits
        if a.total_versements is not None and a.total_versements > 0 and non_deduits is not None and non_deduits >= 0:
            # Le reste des versements a été déduit.
            o.poser(
                "versements_deduits", round(max(0.0, float(a.total_versements) - float(non_deduits)), 2),
                "versements du PER, moins leur part non déduite",
            )
            o.poser("versements_non_deduits", round(min(float(non_deduits), float(a.total_versements)), 2),
                    "versements non déduits du PER")
        elif a.total_versements is not None and a.total_versements > 0:
            o.poser(
                "versements_deduits",
                round(float(a.total_versements), 2),
                "versements du PER",
                note="Supposés tous déduits, le cas courant : reportez la part non déduite "
                "dans le champ voisin.",
            )
        elif non_deduits is not None and non_deduits > 0:
            o.poser("versements_non_deduits", round(float(non_deduits), 2), "versements non déduits du PER")
        objets.append(
            ObjetCalcul(
                libelle=", ".join(["PER"] + ([nom] if nom else []) + [euro(a.valeur)]),
                valeurs=o.valeurs,
                non_repris=o.non_repris,
            )
        )
    _proposer(p, objets, libelle="PER qui sort", motif="PER au dossier : choisissez celui qui sort")


def _epargne_et_retraite(fiche: FicheClient, sortie_calc, s: _Situation, jour: date) -> None:
    av = sortie_calc("assurance_vie")
    _foyer(av, s, avec_revenu=True, avec_annee=True)
    if s.commune is not None:
        av.poser("couple", s.commune[0], s.commune[1])
    _contrats_projetes(fiche, av, jour)

    per = sortie_calc("per_sortie")
    _foyer(per, s, avec_revenu=True, avec_annee=True)
    _per_du_client(fiche, per)
    depart = Preremplissage()
    _age_au_depart(fiche, depart, jour)
    if "age_depart" in depart.valeurs:
        v = depart.valeurs["age_depart"]
        per.poser("age_liquidation", v.valeur, v.detail)

    env = sortie_calc("comparaison_enveloppes")
    if s.tmi is not None:
        env.poser("tmi_pct", s.tmi[0], s.tmi[1], alerte=s.tmi_alerte)
    if s.commune is not None:
        env.poser("couple", s.commune[0], s.commune[1])
    # LE PLAFOND DU PER, COMME LE CALCULATEUR PER : même souscripteur, même statut, mêmes
    # revenus, plafond de l'avis ; versements à partir de l'année du jour (l'année de
    # législation du comparateur, par défaut).
    _souscripteurs_per(fiche, env, s, annee_plafond=jour.year, enveloppes=True)

    rachat = sortie_calc("rachat_assurance_vie")
    _foyer(rachat, s, avec_revenu=True, avec_annee=True)
