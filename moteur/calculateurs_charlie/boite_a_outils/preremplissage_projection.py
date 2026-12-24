"""Le préremplissage de la projection par la fiche client.

`preremplissage` ré-importe chaque nom."""

from __future__ import annotations

from datetime import date
from calculateurs_charlie.boite_a_outils.budget import BLOCS_DE_DEPENSES, GRILLE_STANDARD
from calculateurs_charlie.boite_a_outils.capital_restant import capital_du_credit
from calculateurs_charlie.boite_a_outils.projection import NOMBRE_DE_PRETS
from calculateurs_charlie.patrimoine_professionnel import participations, valeur_retenue_du_bien
from calculateurs_charlie.schemas.fiche_client import FicheClient
from calculateurs_charlie.texte.formats_fr import date_courte as _date_fr
from .preremplissage_retraite import (
    Preremplissage,
    _EnConflit,
    _annee,
    _date,
    _eur,
    _motif_fourchette,
    _retraite_envisagee,
)
from .preremplissage_budget import (
    _POSTE_EPARGNE,
    _Ressources,
    _fonciers_hors_des_biens,
    _ressources,
    _versement_mensuel,
)


_NET_APRES_IMPOT = (
    "le bulletin ne dit pas l'impôt prélevé à la source : son net payé, après impôt, "
    "fausserait des revenus comptés avant impôt"
)


def capital_du_jour(c, jour: date) -> tuple[float | None, str | None]:
    """Le capital restant dû d'un prêt à ce jour, et d'où il sort (`capital_du_credit`)."""
    r = capital_du_credit(c, jour)
    if r.valeur is None:
        return None, None
    if r.recalcule:
        reserve = (
            ", mensualité retenue assurance comprise (assurance non connue)"
            if r.assurance_inconnue
            else ""
        )
        return r.valeur, f"capital restant dû recalculé au {_date_fr(jour)}{reserve}"
    quand = f" au {_date_fr(r.date_lue)}" if r.date_lue is not None else ""
    if r.calculable:
        return r.valeur, f"capital restant dû lu{quand}"
    return r.valeur, f"capital restant dû lu{quand}, non recalculé"


# Les impôts que le budget prérempli connaît.
_IMPOTS_DU_BUDGET = (
    ("impot_revenu", "impôt sur le revenu"),
    ("ifi", "impôt sur la fortune immobilière"),
    ("taxe_fonciere", "taxes foncières"),
    ("taxe_habitation", "taxe d'habitation"),
)


def _impots_et_depenses(
    p: Preremplissage, budget: Preremplissage, *, sans_impot_revenu: bool = False
) -> None:
    """Les impôts et les dépenses que le budget connaît déjà.

    Le train de vie n'est sur aucune pièce : les charges connues seules ne sont pas les dépenses
    du foyer.

    `sans_impot_revenu` : la projection recalcule l'impôt sur le revenu, qui n'est donc pas
    repris.
    """
    sommes = [
        (budget.valeurs[cle].valeur, libelle)
        for cle, libelle in _IMPOTS_DU_BUDGET
        if cle in budget.valeurs and not (sans_impot_revenu and cle == "impot_revenu")
    ]
    motif_impot = None if sans_impot_revenu else budget.non_repris.get("impot_revenu")
    if sommes:
        p.poser(
            "impots_annuels",
            float(round(sum(m for m, _ in sommes) * 12.0)),
            ", ".join(libelle for _, libelle in sommes) + ", repris du budget sur douze mois",
            alerte=f"l'impôt sur le revenu n'y est pas : {motif_impot}" if motif_impot else None,
        )
    elif motif_impot:
        p.taire("impots_annuels", motif_impot)

    impots = {cle for cle, _ in _IMPOTS_DU_BUDGET}
    connues = [
        (budget.valeurs[poste.cle].valeur, poste.libelle[0].lower() + poste.libelle[1:])
        for poste in GRILLE_STANDARD
        if poste.bloc in BLOCS_DE_DEPENSES
        and not poste.credit
        and poste.cle not in impots
        and poste.cle in budget.valeurs
    ]
    motif = (
        "le train de vie n'est sur aucune pièce : saisissez les dépenses du foyer, hors "
        "impôts, prêts et épargne ; sans elles, la projection ne place aucun excédent"
    )
    if connues:
        motif += (
            f" (le dossier en connaît {_eur(sum(m for m, _ in connues) * 12.0)} par an : "
            + ", ".join(libelle for _, libelle in connues)
            + ")"
        )
    p.taire("depenses_annuelles", motif)


def _projection(
    fiche: FicheClient,
    p: Preremplissage,
    jour: date,
    fourchette: str | None = None,
    budget: Preremplissage | None = None,
) -> None:
    """Le patrimoine de départ d'une projection.

    Aucune hypothèse n'est posée : ni taux de revalorisation, ni indexation, ni horizon.
    `fourchette` : les revenus annuels déclarés en mots. `budget` : le budget prérempli, dont la
    projection reprend les impôts (`_impots_et_depenses`).
    """
    # Ce que le foyer détient de chaque bien, la règle de tous les totaux.
    biens = [
        valeur_retenue_du_bien(fiche, b)
        for b in fiche.patrimoine_immobilier
        if b.statut != "a_confirmer" and b.valeur_estimee is not None and b.valeur_estimee > 0
    ]
    if biens:
        p.poser(
            "valeur_immobilier", round(float(sum(biens)), 2),
            f"{len(biens)} bien(s) chiffré(s) au dossier",
        )
    placements, liquidites, versements = [], [], 0.0
    for a in fiche.patrimoine_financier:
        if a.statut == "a_confirmer":
            continue
        if a.valeur is not None and a.valeur > 0:
            (liquidites if a.type in ("livret", "compte_courant") else placements).append(
                float(a.valeur)
            )
        mensuel = _versement_mensuel(
            a.versement_programme_montant, a.versement_programme_periodicite
        )
        if mensuel is not None and a.type in _POSTE_EPARGNE:
            versements += mensuel * 12.0
    if placements:
        p.poser(
            "valeur_financier", round(sum(placements), 2),
            f"{len(placements)} placement(s) chiffré(s) au dossier",
        )
    if liquidites:
        p.poser("tresorerie", round(sum(liquidites), 2), "livrets et comptes du dossier")
    if versements > 0:
        p.poser(
            "versements_annuels", round(versements, 2),
            "versements programmés des contrats, sur douze mois",
        )

    lignes = participations(fiche)
    titres = [ligne["valeur"] for ligne in lignes if ligne["valeur"]]
    comptes = [ligne["valeur_compte_courant"] for ligne in lignes if ligne["valeur_compte_courant"]]
    if titres and sum(titres) > 0:
        p.poser(
            "valeur_professionnel", round(float(sum(titres)), 2),
            "capitaux propres des sociétés, ramenés à la part détenue",
        )
    if comptes and sum(comptes) > 0:
        p.poser(
            "valeur_autres", round(float(sum(comptes)), 2),
            "comptes courants d'associé, ramenés à la part détenue",
        )

    en_cours = []
    from calculateurs_charlie.boite_a_outils.preremplissage_succession import dette_dans_le_couple

    for c in fiche.passif:
        # Une dette entre époux sort des deux côtés : dette et créance s'annulent.
        if c.statut == "a_confirmer" or dette_dans_le_couple(fiche, c):
            continue
        fin = _date(c.date_fin)
        if fin is not None and fin < jour:
            continue
        capital, detail = capital_du_jour(c, jour)
        if capital is None or capital <= 0:
            continue
        en_cours.append((c, capital, detail, fin))
    if len(en_cours) > NOMBRE_DE_PRETS:
        p.taire(
            "pret_1_capital",
            f"{len(en_cours)} prêts en cours au dossier, le formulaire en porte "
            f"{NOMBRE_DE_PRETS} : regroupez-les à la main",
        )
    else:
        for i, (c, capital, detail, fin) in enumerate(en_cours, start=1):
            p.poser(f"pret_{i}_capital", round(capital, 2), detail)
            if c.taux_nominal is not None and 0 <= c.taux_nominal < 25:
                p.poser(f"pret_{i}_taux_pct", round(float(c.taux_nominal), 4), "taux nominal du prêt")
            # L'échéance se pose hors assurance, l'assurance à côté. Une assurance inconnue ne se
            # devine pas.
            if c.type == "in_fine":
                p.poser(f"pret_{i}_in_fine", True, "prêt in fine")
                if c.cout_assurance_mensuel is not None and c.cout_assurance_mensuel > 0:
                    p.poser(
                        f"pret_{i}_assurance", round(float(c.cout_assurance_mensuel), 2),
                        "coût mensuel de l'assurance du prêt",
                    )
            elif c.periodicite_echeance in (None, "mensuelle"):
                hors = c.mensualite_hors_assurance
                if hors is None and c.mensualite is not None and c.cout_assurance_mensuel is not None:
                    hors = c.mensualite - c.cout_assurance_mensuel
                if hors is not None and hors > 0:
                    p.poser(f"pret_{i}_mensualite", round(float(hors), 2), "mensualité hors assurance")
                    if c.mensualite is not None and c.mensualite > hors:
                        assurance, quoi = c.mensualite - hors, "mensualité du prêt moins la mensualité hors assurance"
                    else:
                        assurance, quoi = c.cout_assurance_mensuel, "coût mensuel de l'assurance du prêt"
                    if assurance is not None and assurance > 0:
                        p.poser(f"pret_{i}_assurance", round(float(assurance), 2), quoi)
                elif c.mensualite is not None and c.mensualite > 0:
                    p.taire(
                        f"pret_{i}_assurance",
                        f"la part de l'assurance dans la mensualité de {_eur(c.mensualite)} "
                        "n'est pas connue : sans elle, les mensualités projetées sont hors "
                        "assurance, celles du budget la comprennent",
                    )
            if fin is not None:
                p.poser(f"pret_{i}_annee_fin", fin.year, f"dernière mensualité le {_date_fr(fin)}")

    # Les revenus du foyer sur l'année. Les revenus de capitaux n'y sont pas : les placements
    # fructifient déjà à leur taux.
    r = _ressources(fiche)
    parts, motif = _revenus_annuels(r)
    if parts:
        p.poser(
            "revenus_annuels",
            round(sum(m for m, _ in parts), 2),
            _detail_annuel(parts),
            alerte=_fonciers_hors_des_biens(fiche, r.loyers),
        )
    elif motif:
        p.taire("revenus_annuels", motif)
    elif fourchette:
        p.taire("revenus_annuels", _motif_fourchette(fourchette))
    if budget is not None and ("revenus_annuels" in p.valeurs or "revenus_annuels" in p.non_repris):
        _impots_et_depenses(p, budget, sans_impot_revenu="revenu_imposable" in p.valeurs)

    # L'année du départ : la date du taux plein du relevé de carrière quand elle est à venir,
    # sinon la retraite envisagée.
    sp = fiche.situation_professionnelle_1
    taux_plein = _annee(sp.date_depart_taux_plein)
    if taux_plein is not None and taux_plein > jour.year:
        p.poser(
            "annee_retraite",
            taux_plein,
            f"départ au taux plein au relevé de carrière ({str(sp.date_depart_taux_plein).strip()})",
        )
        _revenus_de_retraite(fiche, p, r, taux_plein)
        return
    try:
        annee, depart = _retraite_envisagee(fiche)
    except _EnConflit:
        annee = depart = None
    if annee is not None and annee > jour.year:
        p.poser(
            "annee_retraite",
            annee,
            f"retraite envisagée le {_date_fr(depart)}" if depart else f"retraite envisagée en {annee}",
        )
        _revenus_de_retraite(fiche, p, r, annee)


def _revenus_annuels(r: _Ressources) -> tuple[list[tuple[float, str]], str | None]:
    """(les revenus du foyer sur l'année, chacun avec sa source ; motif de silence). Même
    règle que les revenus du mois : une personne qui manque fait taire le total."""
    if r.inconnues:
        return [], (r.inconnues[0].motif if r.quelque_chose_de_connu else None)
    apres_impot = _NET_APRES_IMPOT if r.apres_impot else None
    for motif in (r.benefices_motif, r.pension_manquante, apres_impot):
        if motif:
            return [], motif
    parts = [(a.annuel, a.source) for a in r.personnes if a.poste and a.annuel > 0]
    if r.benefices is not None:
        parts.append((r.benefices[2], r.benefices[3]))
    if r.pensions is not None:
        parts.append((r.pensions[2], r.pensions[3]))
    if r.loyers is not None:
        parts.append((r.loyers[0], f"loyers de {r.loyers[1]} bien(s) du dossier"))
    return parts, None


def _detail_annuel(parts: list[tuple[float, str]]) -> str:
    """Les sources d'une somme sur l'année, séparées par un point-virgule."""
    sources = list(dict.fromkeys(s for _, s in parts))
    return sources[0] if len(sources) == 1 else "somme sur l'année : " + " ; ".join(sources)


def _revenus_de_retraite(
    fiche: FicheClient, p: Preremplissage, r: _Ressources, annee_depart: int
) -> None:
    """Les revenus du foyer après le départ, en euros d'aujourd'hui : pension estimée par le relevé
    de carrière, pension d'un conjoint déjà retraité, loyers.

    Un conjoint encore en activité fait taire le champ : le formulaire n'a qu'une date de départ.
    """
    sp = fiche.situation_professionnelle_1
    pension = sp.pension_estimee_annuelle
    if pension is None or pension <= 0:
        p.taire(
            "revenus_retraite_annuels",
            "la pension estimée n'est pas au dossier (relevé de situation individuelle) : "
            "indiquez-la, ou zéro",
        )
        return
    taux_plein = _date(sp.date_depart_taux_plein)
    pour = (
        f", pour un départ au taux plein en {taux_plein.year}"
        if taux_plein is not None and taux_plein.year != annee_depart
        else ""
    )
    parts = [(float(pension), f"pension estimée du relevé de carrière{pour}")]
    if len(r.personnes) > 1:
        conjoint = r.personnes[1]
        if conjoint.inconnu or conjoint.poste is not None or conjoint.couvert:
            p.taire(
                "revenus_retraite_annuels",
                "le conjoint a ses propres revenus d'activité et ne part pas forcément la "
                "même année : les revenus de retraite du foyer se composent à la main",
            )
            return
        if conjoint.retraite:
            # Sans mariage ni PACS, l'avis ne porte pas la pension du concubin.
            manque = r.pension_manquante or (
                "la pension du conjoint retraité n'est sur aucune pièce : elle manquerait "
                "au foyer"
                if r.pensions is None
                else None
            )
            if manque:
                p.taire("revenus_retraite_annuels", manque)
                return
            conjoint_source = r.pensions[3].replace("pensions", "pension du conjoint", 1)
            parts.append((r.pensions[2], conjoint_source))
    if r.loyers is not None:
        parts.append((r.loyers[0], f"loyers de {r.loyers[1]} bien(s) du dossier"))
    p.poser("revenus_retraite_annuels", round(sum(m for m, _ in parts), 2), _detail_annuel(parts))
