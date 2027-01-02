"""La présentation d'un diagnostic de prévoyance : périodes d'un arrêt, invalidité, décès.

`en_donnees` rend le résultat en données nues.
"""

from __future__ import annotations

import math
from datetime import date

from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.boite_a_outils.presentation import (
    BAS,
    HAUT,
    Graphique,
    Kpi,
    Presentation,
    Serie,
    Tableau,
)
from calculateurs_charlie.prevoyance import parametres as P
from calculateurs_charlie.prevoyance.diagnostic import ResultatPrevoyance, diagnostiquer
from calculateurs_charlie.prevoyance.obligatoire import (
    LIBELLES_CAISSE,
    LIBELLES_CAUSE,
    LIBELLES_FONCTION,
    LIBELLES_STATUT,
)


# --- Lecture du formulaire ----------------------------------------------------------------


def _nombre(p: dict, cle: str) -> float | None:
    v = p.get(cle)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return float(v)


def _entier(p: dict, cle: str) -> int | None:
    v = _nombre(p, cle)
    return None if v is None or v != int(v) else int(v)


def _texte(p: dict, cle: str) -> str | None:
    v = p.get(cle)
    return v if isinstance(v, str) and v.strip() else None


def diagnostiquer_depuis_le_formulaire(p: dict, jour: date) -> ResultatPrevoyance | None:
    """Le diagnostic des valeurs du formulaire (aucune n'est obligatoire ; le statut vide
    vaut salarié, le cas le plus courant, et l'hypothèse le dit)."""
    options = {}
    for cle in ("taux_maintien_pct",):
        v = _nombre(p, cle)
        if v is not None:
            options[cle] = v
    for cle in ("age_fin_etudes",):
        v = _entier(p, cle)
        if v is not None:
            options[cle] = v
    situation = _texte(p, "situation_couple")
    cause = _texte(p, "cause_arret")
    if cause:
        options["cause_arret"] = cause
    return diagnostiquer(
        statut=_texte(p, "statut") or "salarie",
        jour=jour,
        caisse_liberale=_texte(p, "caisse_liberale"),
        annee_naissance=_entier(p, "annee_naissance"),
        anciennete_ans=_entier(p, "anciennete_ans"),
        revenu_net_annuel=_nombre(p, "revenu_net_annuel"),
        revenu_brut_annuel=_nombre(p, "revenu_brut_annuel"),
        revenu_moyen_invalidite=_nombre(p, "revenu_moyen_invalidite"),
        frais_professionnels_annuels=_nombre(p, "frais_professionnels_annuels"),
        situation_couple=situation,
        revenu_net_conjoint=_nombre(p, "revenu_net_conjoint"),
        annee_naissance_conjoint=_entier(p, "annee_naissance_conjoint"),
        enfants_a_charge=_entier(p, "enfants_a_charge") or 0,
        enfants_moins_de_14_ans=_entier(p, "enfants_moins_de_14_ans"),
        age_plus_jeune_enfant=_entier(p, "age_plus_jeune_enfant"),
        age_aine_enfant=_entier(p, "age_aine_enfant"),
        capital_restant_du=_nombre(p, "capital_restant_du"),
        capital_assure_deces=_nombre(p, "capital_assure_deces"),
        capital_deces_contrats=_nombre(p, "capital_deces_contrats"),
        rente_conjoint_contrats=_nombre(p, "rente_conjoint_contrats"),
        rente_education_contrats=_nombre(p, "rente_education_contrats"),
        ij_contrats_jour=_nombre(p, "ij_contrats_jour"),
        franchise_contrats_jours=_entier(p, "franchise_contrats_jours"),
        rente_invalidite_contrats=_nombre(p, "rente_invalidite_contrats"),
        contrats_sans_montant=_entier(p, "contrats_sans_montant") or 0,
        assurance_vie=_nombre(p, "assurance_vie"),
        trimestres_acquis=_entier(p, "trimestres_acquis"),
        points_retraite_complementaire=_nombre(p, "points_retraite_complementaire"),
        revenu_fiscal_reference=_nombre(p, "revenu_fiscal_reference"),
        nombre_parts=_nombre(p, "nombre_parts"),
        domicile=_texte(p, "domicile"),
        duree_maintien_ans=_entier(p, "duree_maintien_ans"),
        fonction_publique=_texte(p, "fonction_publique"),
        traitement_indiciaire_brut_annuel=_nombre(p, "traitement_indiciaire_brut_annuel"),
        classe_prevoyance=_entier(p, "classe_prevoyance"),
        points_prevoyance=_nombre(p, "points_prevoyance"),
        taux_incapacite_pct=_nombre(p, "taux_incapacite_pct"),
        # Contrats individuels, contrat collectif, besoins saisis.
        ij_contrats_fin_jour=_entier(p, "ij_contrats_fin_jour"),
        franchise_accident_contrats_jours=_entier(p, "franchise_accident_contrats_jours"),
        franchise_hospitalisation_contrats_jours=_entier(p, "franchise_hospitalisation_contrats_jours"),
        rente_invalidite_33_contrats=_nombre(p, "rente_invalidite_33_contrats"),
        rente_invalidite_66_contrats=_nombre(p, "rente_invalidite_66_contrats"),
        rente_invalidite_ptia_contrats=_nombre(p, "rente_invalidite_ptia_contrats"),
        capital_invalidite_contrats=_nombre(p, "capital_invalidite_contrats"),
        collectif_assiette=_texte(p, "collectif_assiette"),
        collectif_capital_deces_pct=_nombre(p, "collectif_capital_deces_pct"),
        capital_deces_collectifs=_nombre(p, "capital_deces_collectifs"),
        collectif_ij_pct=_nombre(p, "collectif_ij_pct"),
        ij_collectifs_jour=_nombre(p, "ij_collectifs_jour"),
        collectif_ij_franchise_jours=_entier(p, "collectif_ij_franchise_jours"),
        collectif_ij_fin_jour=_entier(p, "collectif_ij_fin_jour"),
        collectif_invalidite_cat1_pct=_nombre(p, "collectif_invalidite_cat1_pct"),
        collectif_invalidite_cat2_pct=_nombre(p, "collectif_invalidite_cat2_pct"),
        collectif_invalidite_cat3_pct=_nombre(p, "collectif_invalidite_cat3_pct"),
        rente_invalidite_collectifs=_nombre(p, "rente_invalidite_collectifs"),
        collectif_rente_education_pct=_nombre(p, "collectif_rente_education_pct"),
        collectif_rente_conjoint_pct=_nombre(p, "collectif_rente_conjoint_pct"),
        maintien_salaire_jours=_entier(p, "maintien_salaire_jours"),
        besoin_arret_mensuel=_nombre(p, "besoin_arret_mensuel"),
        besoin_invalidite_annuel=_nombre(p, "besoin_invalidite_annuel"),
        besoin_deces_capital=_nombre(p, "besoin_deces_capital"),
        besoin_deces_revenu_annuel=_nombre(p, "besoin_deces_revenu_annuel"),
        **options,
    )


# --- Mots -------------------------------------------------------------------------------------


def _ordinal(n: int) -> str:
    return "1er" if n == 1 else f"{n:,}".replace(",", " ") + "e"


def libelle_periode(du: int, au: int) -> str:
    if du == au:
        return f"{_ordinal(du)} jour"
    return f"Du {_ordinal(du)} au {_ordinal(au)} jour"


def _mois(n: float | None) -> str:
    return eur(None if n is None else n / 12)


def _au_moins(texte: str, borne: bool) -> str:
    """Un montant qui n'est qu'un minimum se dit « au moins »."""
    return f"au moins {texte}" if borne else texte


def _fourchette(f: tuple[float, float] | None, au_plus: bool = False) -> str:
    if f is None:
        return "-"
    bas, haut = f
    if au_plus:
        # Le bas n'est plus une borne vraie quand une rente est comptée au minimum.
        return f"au plus {eur(haut)}"
    if round(bas) == round(haut):
        return eur(bas)
    return f"de {eur(bas)} à {eur(haut)}"


def _ecart_mots(f: tuple[float, float] | None, au_plus: bool = False) -> str:
    """Un écart dit dans les deux sens : ce qui manque, ou l'excédent. `au_plus` : l'écart
    n'est qu'un maximum (une rente comptée au minimum), seul le haut se dit."""
    if f is None:
        return "-"
    bas, haut = f
    if haut <= 0:
        return "couvert" + (f" (excédent de {eur(-haut)})" if haut < 0 and not au_plus else "")
    if au_plus or bas < 0 < haut:
        return f"jusqu'à {eur(haut)} à couvrir"
    return _fourchette(f) + " à couvrir"


def _qui(r: ResultatPrevoyance) -> str:
    texte = LIBELLES_STATUT[r.statut]
    if r.caisse and r.caisse in LIBELLES_CAISSE:
        texte += f", {LIBELLES_CAISSE[r.caisse]}"
    if r.fonction_publique in LIBELLES_FONCTION:
        texte += f", {LIBELLES_FONCTION[r.fonction_publique]}"
    return texte


def _pension(r: ResultatPrevoyance) -> str:
    """Le nom de la prestation d'invalidité du statut et de la cause."""
    if r.statut == "fonctionnaire":
        return "Retraite pour invalidité"
    if r.cause_arret == "accident_travail" and r.statut in ("salarie", "dirigeant_assimile"):
        return "Rente d'incapacité permanente"
    return "Pension d'invalidité"


# --- Tableaux ---------------------------------------------------------------------------------


def _tableau_arret(r: ResultatPrevoyance) -> Tableau | None:
    a = r.arret
    if a is None or not a.periodes:
        return None
    lignes = []
    for p in a.periodes:
        lignes.append(
            (
                libelle_periode(p.du_jour, p.au_jour),
                _au_moins(eur(p.obligatoire_jour * P.JOURS_PAR_MOIS), p.obligatoire_au_moins),
                _employeur(p),
                eur(p.collectif_jour * P.JOURS_PAR_MOIS) if p.collectif_jour else "-",
                _au_moins(eur(p.contrats_jour * P.JOURS_PAR_MOIS), p.contrats_au_moins)
                if p.contrats_jour else ("non chiffré" if p.contrats_au_moins else "-"),
                _au_moins(eur(p.total_mensuel), p.au_plus),
                eur(p.besoin_mensuel) if p.besoin_mensuel is not None else "-",
                _ecart_mois(p.ecart_mensuel, p.au_plus),
            )
        )
    return Tableau(
        titre="L'arrêt de travail, période par période (net par mois)",
        colonnes=("Période", "Régime obligatoire", "Employeur", "Contrats collectifs", "Contrats individuels",
                  "Total", "Revenu à maintenir", "Écart"),
        lignes=tuple(lignes),
    )


def _employeur(p) -> str:
    if p.employeur_jour:
        return _au_moins(eur(p.employeur_jour * P.JOURS_PAR_MOIS), p.employeur_au_moins)
    # Un maintien de salaire possible, que l'ancienneté inconnue ne permet pas de chiffrer.
    return "non chiffré" if p.employeur_au_moins else "-"


def _ecart_mois(e: float | None, au_plus: bool = False) -> str:
    if e is None:
        return "-"
    if e <= 0.5:
        return "couvert"
    return f"au plus {eur(e)}" if au_plus else eur(e)


def _plus(texte: str, borne: bool) -> str:
    return f"au plus {texte}" if borne else texte


def _tableau_invalidite(r: ResultatPrevoyance) -> Tableau | None:
    i = r.invalidite
    if i is None:
        return None
    lignes = []
    nom = _pension(r)
    if i.obligatoire_brute_annuelle is not None:
        b = i.obligatoire_au_moins
        lignes.append((f"{nom} totale, brute par mois", _au_moins(_mois(i.obligatoire_brute_annuelle), b)))
        if i.obligatoire_partielle_annuelle is not None:
            lignes.append((f"{nom} partielle, brute par mois", _au_moins(_mois(i.obligatoire_partielle_annuelle), b)))
        lignes.append((f"{nom} totale, nette par mois", _au_moins(_mois(i.obligatoire_nette_annuelle), b)))
    else:
        lignes.append((f"{nom} du régime obligatoire", "non chiffrée"))
    if i.contrats_annuels:
        lignes.append(("Rente des contrats, par mois", _mois(i.contrats_annuels)))
    if i.besoin_annuel is not None:
        lignes.append(("Revenu à maintenir, par mois", _mois(i.besoin_annuel)))
    if i.ecart_annuel is not None:
        lignes.append(("Écart par mois", "couvert" if i.ecart_annuel <= 0 else _plus(_mois(i.ecart_annuel), i.au_plus)))
        if i.ecart_cumule and i.annees_jusqu_a_la_retraite:
            lignes.append(
                (f"Écart cumulé jusqu'à la retraite ({i.annees_jusqu_a_la_retraite} ans)", _plus(eur(i.ecart_cumule), i.au_plus))
            )
    return Tableau(
        titre="L'invalidité (incapacité d'exercer toute activité)",
        colonnes=("Ligne", "Montant"),
        lignes=tuple(lignes),
    )


def _tableau_invalidite_par_taux(r: ResultatPrevoyance) -> Tableau | None:
    """L'invalidité niveau par niveau : la pension des régimes (nette), les rentes des contrats
    collectifs et individuels, le total et l'écart, par mois."""
    i = r.invalidite
    if i is None or not i.par_taux:
        return None
    lignes = []
    for n in i.par_taux:
        par_groupe = {x.groupe: x for x in n.lignes}

        def cell(groupe: str) -> str:
            x = par_groupe.get(groupe)
            return _au_moins(_mois(x.annuelle), x.au_moins) if x else "-"

        lignes.append((
            n.libelle.removeprefix("En cas d'"),
            cell("regimes"), cell("collectifs"), cell("individuels"),
            _au_moins(_mois(n.total_annuel), n.au_plus),
            "couvert" if n.ecart_annuel is not None and n.ecart_annuel <= 0.5
            else (_plus(_mois(n.ecart_annuel), n.au_plus) if n.ecart_annuel is not None else "-"),
        ))
    return Tableau(
        titre="L'invalidité, niveau par niveau (par mois)",
        colonnes=("Niveau", "Régimes obligatoires (net)", "Contrats collectifs", "Contrats individuels", "Total", "Écart"),
        lignes=tuple(lignes),
    )


def _tableau_deces(r: ResultatPrevoyance) -> Tableau:
    d = r.deces
    lignes = []
    credits = d.credits_a_rembourser
    if credits is not None:
        lignes.append(("Crédits restant à rembourser par le foyer", _fourchette(credits)))
    if d.perte_revenus is not None:
        lignes.append(
            (
                f"Revenus manquants aux survivants sur {d.duree_ans} ans, rentes déduites",
                _plus(eur(d.perte_revenus), d.au_plus),
            )
        )
    lignes.append(("Besoin en capital", _fourchette(d.besoin, d.au_plus) if d.besoin is not None else "-"))
    for c in d.capitaux:
        lignes.append((c.libelle, eur(c.montant)))
    lignes.append(("Capitaux versés au décès", eur(d.capitaux_total)))
    lignes.append(("Écart", _ecart_mots(d.ecart, d.au_plus)))
    return Tableau(titre="Le décès : besoins et capitaux", colonnes=("Ligne", "Montant"), lignes=tuple(lignes))


def _tableau_rentes(r: ResultatPrevoyance) -> Tableau | None:
    d = r.deces
    if not d.rentes:
        return None
    return Tableau(
        titre=f"Les rentes des survivants, cumulées sur {d.duree_ans} ans (déjà déduites des revenus manquants)",
        colonnes=("Rente", "Total sur la durée"),
        lignes=tuple((x.libelle, _au_moins(eur(x.montant), d.rentes_au_moins)) for x in d.rentes),
    )


def _tableau_madelin(r: ResultatPrevoyance) -> Tableau | None:
    m = r.madelin
    if m is None:
        return None
    return Tableau(
        titre="La fiscalité d'un contrat de prévoyance « Madelin »",
        colonnes=("Ligne", "Montant"),
        lignes=(
            (
                "Cotisations déductibles du bénéfice, par an" + (" (au moins)" if m.plafond_au_moins else ""),
                eur(m.plafond),
            ),
            ("Plafond absolu de l'année", eur(m.plafond_maximum)),
        ),
    )


# Le jour qui illustre un arrêt long : le quatrième mois, passées la carence, le maintien
# de salaire légal et le relais des caisses libérales au 91e jour.
JOUR_REPERE = 105


def periode_du_jour(r: ResultatPrevoyance, jour: int):
    if r.arret is None:
        return None
    for p in r.arret.periodes:
        if p.du_jour <= jour <= p.au_jour:
            return p
    return None


# --- Phrases ----------------------------------------------------------------------------------


def _lecture(r: ResultatPrevoyance) -> list[str]:
    lecture = [f"Statut : {_qui(r)}. Droits au barème {r.annee_bareme}."]
    if r.cause_arret != "maladie":
        lecture.append(f"Cause étudiée : {LIBELLES_CAUSE[r.cause_arret]}.")
    a = r.arret
    if a is not None and a.besoin_mensuel is not None:
        pires = [p for p in a.periodes if p.ecart_mensuel is not None and p.ecart_mensuel > 0.5]
        if pires:
            p = periode_du_jour(r, JOUR_REPERE)
            if p is not None and p.ecart_mensuel is not None and p.ecart_mensuel > 0.5:
                lecture.append(
                    f"Arrêt de travail : pour un revenu à maintenir de {eur(a.besoin_mensuel)} par "
                    f"mois, il manque {_plus(eur(p.ecart_mensuel), p.au_plus)} par mois au "
                    f"quatrième mois d'arrêt ({_au_moins(eur(p.total_mensuel), p.au_plus)} perçus)."
                )
            else:
                lecture.append(
                    f"Arrêt de travail : le revenu à maintenir de {eur(a.besoin_mensuel)} par mois "
                    "est couvert au quatrième mois d'arrêt ; le manque se concentre sur les "
                    "premiers jours."
                )
            if a.perte_sur_l_horizon:
                lecture.append(
                    "Sur trois ans d'arrêt, le revenu manquant cumulé atteint "
                    f"{_plus(eur(a.perte_sur_l_horizon), a.perte_au_plus)}."
                )
        else:
            lecture.append("Arrêt de travail : le revenu à maintenir est couvert sur toute la durée montrée.")
    i = r.invalidite
    if i is not None and i.ecart_annuel is not None:
        if i.ecart_annuel > 0:
            lecture.append(
                f"Invalidité totale : {_au_moins(_mois(i.couverture_annuelle), i.au_plus)} net par "
                f"mois, soit {_plus(_mois(i.ecart_annuel), i.au_plus)} de moins que le revenu à "
                "maintenir."
            )
        else:
            lecture.append("Invalidité totale : le revenu à maintenir est couvert.")
    d = r.deces
    if d.besoin is not None:
        besoin = _fourchette(d.besoin, d.au_plus)
        # « un besoin en capital de 30 000 € », mais « de 10 000 € à 20 000 € » et « au plus 20
        # 000 € » portent déjà leur préposition.
        if not besoin.startswith(("de ", "au plus ")):
            besoin = f"de {besoin}"
        lecture.append(
            f"Décès : un besoin en capital {besoin}, face à "
            f"{eur(d.capitaux_total)} de capitaux versés ; écart : {_ecart_mots(d.ecart, d.au_plus)}."
        )
    if r.madelin is not None:
        lecture.append(
            f"Les cotisations d'un contrat de prévoyance « Madelin » se déduisent du bénéfice "
            f"jusqu'à {eur(r.madelin.plafond)} par an"
            + (" au moins" if r.madelin.plafond_au_moins else "")
            + " ; ses prestations sont alors imposables."
        )
    return lecture


def _hypotheses(r: ResultatPrevoyance) -> list[str]:
    h = [
        f"Revenu à maintenir : {pct_fr(r.taux_maintien_pct)} du revenu net d'activité, frais "
        "professionnels fixes en sus s'ils sont indiqués.",
        f"Indemnités journalières nettes de CSG et de CRDS ({pct_fr(P.prelevements_ij_pct(r.jour))}) ; un mois compte 30,4 jours "
        "(365/12) ; montants en euros de l'année, sans revalorisation.",
        "Pension d'invalidité nette de CSG, CRDS et Casa au taux du revenu fiscal de référence "
        "(taux normal s'il n'est pas connu : le net est alors un minimum) ; servie jusqu'à "
        "l'âge légal de la retraite.",
        "Indemnités des contrats versées après leur franchise jusqu'au 1 095e jour, ou jusqu'au dernier jour indemnisé saisi.",
    ]
    h.extend(r.hypotheses)
    h.extend(n for n in _notes(r))
    h.append(
        "Fiscalité : indemnités journalières et pensions d'invalidité imposables (sauf "
        "affection de longue durée ; accident du travail : indemnités imposables pour moitié, "
        "rentes exonérées) ; capital décès de la sécurité sociale exonéré ; "
        "prestations d'un contrat facultatif exonérées, d'un contrat collectif obligatoire ou "
        "« Madelin » imposables (art. 80 quinquies, 154 bis et 158 du code général des impôts)."
    )
    h.extend(r.non_couvert)
    h.append("Sources : " + " ; ".join(r.sources) + f". Relu le {P.RELU_LE}.")
    return [x for x in dict.fromkeys(h) if x]


def _notes(r: ResultatPrevoyance) -> list[str]:
    n = []
    if r.arret is not None:
        n.extend(r.arret.notes)
    if r.invalidite is not None:
        n.extend(r.invalidite.notes)
    n.extend(r.deces.notes)
    return n


def presenter_diagnostic_prevoyance(r: ResultatPrevoyance) -> Presentation:
    kpis = []
    a = r.arret
    if a is not None and a.besoin_mensuel is not None:
        kpis.append(Kpi("Revenu net à maintenir par mois", eur(a.besoin_mensuel)))
        p = periode_du_jour(r, JOUR_REPERE)
        if p is not None and p.ecart_mensuel is not None:
            kpis.append(Kpi("Arrêt de travail : manque par mois au 4e mois", _ecart_mois(p.ecart_mensuel, p.au_plus), sens=BAS))
    if r.invalidite is not None and r.invalidite.couverture_annuelle is not None:
        kpis.append(
            Kpi(
                "Invalidité totale : revenu net par mois",
                _au_moins(_mois(r.invalidite.couverture_annuelle), r.invalidite.au_plus),
            )
        )
    d = r.deces
    kpis.append(Kpi("Capitaux versés au décès", eur(d.capitaux_total), sens=HAUT))
    if d.ecart is not None:
        kpis.append(Kpi("Décès : capital à couvrir", _ecart_mots(d.ecart, d.au_plus), sens=BAS))

    tableaux = [
        t for t in (_tableau_invalidite(r), _tableau_invalidite_par_taux(r), _tableau_deces(r), _tableau_rentes(r),
                    _tableau_madelin(r)) if t
    ]
    graphiques = []
    if a is not None and a.periodes:
        abscisses = tuple(libelle_periode(p.du_jour, p.au_jour) for p in a.periodes)
        series = [Serie("Régime obligatoire", tuple(round(p.obligatoire_jour * P.JOURS_PAR_MOIS, 2) for p in a.periodes))]
        if any(p.employeur_jour for p in a.periodes):
            series.append(Serie("Employeur", tuple(round(p.employeur_jour * P.JOURS_PAR_MOIS, 2) for p in a.periodes)))
        if any(p.collectif_jour for p in a.periodes):
            series.append(Serie("Contrats collectifs", tuple(round(p.collectif_jour * P.JOURS_PAR_MOIS, 2) for p in a.periodes)))
        if any(p.contrats_jour for p in a.periodes):
            series.append(Serie("Contrats", tuple(round(p.contrats_jour * P.JOURS_PAR_MOIS, 2) for p in a.periodes)))
        graphiques.append(
            Graphique(
                titre="Le revenu pendant un arrêt de travail (net par mois)",
                nature="colonnes_empilees",
                abscisses=abscisses,
                series=tuple(series),
                repere=a.besoin_mensuel,
                repere_libelle="Revenu à maintenir" if a.besoin_mensuel is not None else "",
            )
        )
    # Ce qui manque au diagnostic est rangé parmi les notes internes.
    notes = tuple(r.alertes) + tuple(f"Il manque {m}." for m in r.manques)
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(_lecture(r)),
        hypotheses=tuple(_hypotheses(r)),
        tableau=_tableau_arret(r),
        avertissements=notes,
        internes=notes,
        tableaux=tuple(tableaux),
        graphiques=tuple(graphiques),
    )


# --- Données d'un document --------------------------------------------------------------------


def _revenu_d_activite_connu(r: ResultatPrevoyance) -> bool:
    return bool(r.revenu_net_annuel and r.revenu_net_annuel > 0) or bool(
        r.revenu_brut_annuel and r.revenu_brut_annuel > 0
    )


def en_donnees(r: ResultatPrevoyance) -> dict:
    """Le résultat en données nues (JSON). Aucun montant n'y est recalculé."""
    a, i, d = r.arret, r.invalidite, r.deces
    # Rien n'est connu de ce qu'un arrêt ou une invalidité verserait : ces blocs se taisent, et
    # `manques` dit pourquoi.
    if not _revenu_d_activite_connu(r):
        if a is not None and not any(p.total_mensuel for p in a.periodes):
            a = None
        if i is not None and not (i.obligatoire_brute_annuelle or i.contrats_annuels):
            i = None
    return {
        "statut": r.statut,
        "statut_libelle": _qui(r),
        "cause_arret": r.cause_arret,
        "invalidite_libelle": _pension(r),
        "annee_bareme": r.annee_bareme,
        "situation_couple": r.situation_couple,
        "revenu_net_annuel": r.revenu_net_annuel,
        "taux_maintien_pct": r.taux_maintien_pct,
        "arret": None if a is None else {
            "besoin_mensuel": a.besoin_mensuel,
            "perte_sur_l_horizon": a.perte_sur_l_horizon,
            "perte_au_plus": a.perte_au_plus,
            "periodes": [
                {
                    "libelle": libelle_periode(p.du_jour, p.au_jour),
                    "du": p.du_jour,
                    "au": p.au_jour,
                    "obligatoire_mensuel": round(p.obligatoire_jour * P.JOURS_PAR_MOIS, 2),
                    "employeur_mensuel": round(p.employeur_jour * P.JOURS_PAR_MOIS, 2),
                    "contrats_mensuel": round(p.contrats_jour * P.JOURS_PAR_MOIS, 2),
                    "collectif_mensuel": round(p.collectif_jour * P.JOURS_PAR_MOIS, 2),
                    "total_mensuel": p.total_mensuel,
                    "ecart_mensuel": p.ecart_mensuel,
                    # L'écart n'est qu'un maximum, le total qu'un minimum.
                    "au_plus": p.au_plus,
                }
                for p in a.periodes
            ],
            # Les sources d'indemnités : qui verse, combien par jour, de quel jour à quel jour ;
            # et le besoin saisi.
            "sources": [
                {"groupe": x.groupe, "libelle": x.libelle, "par_jour": x.par_jour, "du": x.du_jour,
                 "au": x.au_jour, "au_moins": x.au_moins, "niveau": x.niveau}
                for x in a.sources
            ],
            "besoin_saisi": a.besoin_saisi,
        },
        "invalidite": None if i is None else {
            "brute_annuelle": i.obligatoire_brute_annuelle,
            "partielle_annuelle": i.obligatoire_partielle_annuelle,
            "nette_annuelle": i.obligatoire_nette_annuelle,
            "contrats_annuels": i.contrats_annuels,
            "couverture_annuelle": i.couverture_annuelle,
            "besoin_annuel": i.besoin_annuel,
            "ecart_annuel": i.ecart_annuel,
            "annees": i.annees_jusqu_a_la_retraite,
            "au_plus": i.au_plus,
            "besoin_saisi": i.besoin_saisi,
            # L'invalidité par taux : chaque niveau, ses sources, son écart.
            "par_taux": [
                {
                    "seuil": n.seuil,
                    "libelle": n.libelle,
                    "lignes": [{"groupe": x.groupe, "libelle": x.libelle, "annuelle": x.annuelle, "au_moins": x.au_moins}
                               for x in n.lignes],
                    "capital": n.capital,
                    "total_annuel": n.total_annuel,
                    "besoin_annuel": n.besoin_annuel,
                    "ecart_annuel": n.ecart_annuel,
                    "au_plus": n.au_plus,
                }
                for n in i.par_taux
            ],
        },
        "deces": {
            "credits_restant_du": d.credits_restant_du,
            "credits_a_rembourser": list(d.credits_a_rembourser) if d.credits_a_rembourser else None,
            "perte_revenus": d.perte_revenus,
            "duree_ans": d.duree_ans,
            "besoin": list(d.besoin) if d.besoin else None,
            "capitaux": [{"libelle": c.libelle, "montant": c.montant} for c in d.capitaux],
            "capitaux_total": d.capitaux_total,
            "rentes": [{"libelle": x.libelle, "montant": x.montant} for x in d.rentes],
            "ecart": list(d.ecart) if d.ecart else None,
            "au_plus": d.au_plus,
            # Le décès en revenus : le besoin des survivants par an, ce que les rentes versent
            # la première année, le reste ; les besoins saisis.
            "besoin_revenus_annuel": d.besoin_revenus_annuel,
            "rentes_premiere_annee": [
                {"libelle": x.libelle, "montant": x.montant, "nature": x.nature} for x in d.rentes_premiere_annee
            ],
            "rentes_premiere_annee_total": d.rentes_premiere_annee_total,
            "ecart_revenus_annuel": d.ecart_revenus_annuel,
            "rentes_au_moins": d.rentes_au_moins,
            "besoin_capital_saisi": d.besoin_capital_saisi is not None,
            "besoin_revenus_saisi": d.besoin_revenus_saisi,
            "revenu_cible_annuel": d.revenu_cible_annuel,
        },
        "madelin": None if r.madelin is None else {
            "plafond": r.madelin.plafond,
            "au_moins": r.madelin.plafond_au_moins,
        },
        "notes": _notes(r),
        "hypotheses": _hypotheses(r),
        "manques": list(r.manques),
    }
