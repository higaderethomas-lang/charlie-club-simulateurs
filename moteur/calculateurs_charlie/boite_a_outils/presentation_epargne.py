"""La présentation des calculs d'épargne : assurance-vie, rachat, PER, enveloppes."""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.assurance_vie import ResultatAssuranceVie
from calculateurs_charlie.boite_a_outils.enveloppes import ResultatEnveloppes
from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr
from calculateurs_charlie.boite_a_outils.presentation import (
    LIBELLE_TOTAL_VERSE,
    LIBELLE_TOTAL_VERSE_CONTRAT_EXISTANT,
    _pfu_nomme_une_fois,
    MENTION_AMF_SIMULATION,
    Graphique,
    BAS,
    HAUT,
    Kpi,
    Presentation,
    Serie,
    Tableau,
    _colonnes_comparees,
)
from calculateurs_charlie.fiscalite.assurance_vie_rachat import FiscaliteRachat
from calculateurs_charlie.fiscalite.per_sortie import (
    SOURCE_DEBLOCAGES,
    SOURCE_SORTIE_CAPITAL,
    ResultatPerSortie,
    SortieCapital,
    SortieRente,
)

_OPTIONS = {
    "forfaitaire": "le prélèvement forfaitaire",
    "bareme": "l'option pour le barème",
    "indifferent": "l'une ou l'autre voie (écart de moins d'un euro)",
}


def _lignes(*lignes) -> tuple[tuple[str, ...], ...]:
    return tuple(l for l in lignes if l is not None)


# --- Le rachat ---------------------------------------------------------------------


def _tableau_rachat(f: FiscaliteRachat, titre: str = "Du rachat au net perçu") -> Tableau:
    mixte = f.produits_avant_2017 > 0 and f.produits_apres_2017 > 0
    return Tableau(
        titre=titre,
        colonnes=("Ligne", "Montant"),
        lignes=_lignes(
            ("Montant du rachat", eur(f.montant_rachat)),
            ("dont capital versé, non imposé", eur(f.montant_rachat - f.produits)),
            ("dont produits", eur(f.produits)),
            ("Produits des primes versées avant le 27/09/2017", eur(f.produits_avant_2017)) if mixte else None,
            ("Produits des primes versées depuis le 27/09/2017", eur(f.produits_apres_2017)) if mixte else None,
            ("Abattement annuel sur les produits", eur(-f.abattement)) if f.abattement > 0 else None,
            (
                f"Produits imposables des primes anciennes (prélèvement libératoire de "
                f"{pct_fr(f.taux_pfl_avant_2017_pct)}, sur option)",
                eur(f.imposable_avant_2017),
            ) if f.produits_avant_2017 > 0 else None,
            ("Produits imposables à 7,5 %", eur(f.imposable_taux_reduit)) if f.imposable_taux_reduit > 0 else None,
            ("Produits imposables à 12,8 %", eur(f.imposable_taux_plein)) if f.imposable_taux_plein > 0 else None,
            ("Impôt, voie forfaitaire", eur(-f.impot_forfaitaire)),
            ("Impôt, option pour le barème", eur(-f.impot_bareme)) if f.impot_bareme is not None else None,
            (
                "Produits déjà soumis aux prélèvements sociaux (fonds en euros)",
                eur(-f.produits_deja_soumis),
            ) if f.produits_deja_soumis > 0 else None,
            (
                f"Prélèvements sociaux ({pct_fr(f.taux_ps_pct)} de {eur(f.base_prelevements_sociaux)})",
                eur(-f.prelevements_sociaux),
            ),
            ("Net perçu", eur(f.net_percu)),
        ),
    )


def lecture_rachat(f: FiscaliteRachat) -> list[str]:
    lignes = [
        f"Sur un rachat de {eur(f.montant_rachat)}, {eur(f.produits)} sont des produits : "
        "seuls eux sont imposés, jamais le capital versé."
    ]
    if f.abattement > 0:
        lignes.append(
            f"Le contrat a plus de huit ans : l'abattement annuel efface {eur(f.abattement)} de "
            "produits à l'impôt (pas aux prélèvements sociaux)."
        )
    if f.produits_apres_2017 > 0 and f.duree_contrat == "plus_de_8_ans" and f.fraction_taux_reduit_pct < 100:
        lignes.append(
            f"Les primes dépassent 150 000 € : {pct_fr(f.fraction_taux_reduit_pct)} des produits "
            "des primes récentes restent à 7,5 %, le reste à 12,8 % (art. 200 A du CGI)."
        )
    lignes.append(
        f"Prélèvements sociaux : {eur(f.prelevements_sociaux)} ({pct_fr(f.taux_ps_pct)}), "
        f"impôt par la voie forfaitaire : {eur(f.impot_forfaitaire)}."
    )
    if f.option_conseillee is not None and f.impot_bareme is not None:
        voie = _OPTIONS[f.option_conseillee]
        # Primes toutes d'avant le 27/09/2017 : la voie forfaitaire est le prélèvement
        # LIBÉRATOIRE sur option (art. 125-0 A du CGI), pas le PFU.
        if f.option_conseillee == "forfaitaire" and f.produits_apres_2017 <= 0 < f.produits_avant_2017:
            voie = f"le prélèvement libératoire de {pct_fr(f.taux_pfl_avant_2017_pct)}, sur option"
        lignes.append(
            f"Au barème du foyer, l'impôt serait de {eur(f.impot_bareme)} : la voie la moins "
            f"chère est {voie}, net perçu {eur(f.net_percu)}."
        )
    else:
        lignes.append(f"Net perçu : {eur(f.net_percu)}.")
    if f.prelevement_a_la_source > 0:
        lignes.append(
            f"Au rachat, l'assureur retient {eur(f.prelevement_a_la_source)} d'acompte d'impôt ; "
            "la déclaration de revenus régularise."
        )
    return lignes


@_pfu_nomme_une_fois
def presenter_rachat_complet(
    f: FiscaliteRachat, *, mode: str = "montant", avertissements: tuple[str, ...] = ()
) -> Presentation:
    titre_mode = {
        "total": "Rachat total",
        "optimise_abattement": "Rachat sous l'abattement",
    }.get(mode, "Rachat")
    lecture = lecture_rachat(f)
    if mode == "optimise_abattement":
        lecture.insert(
            0,
            f"Le plus gros rachat sans impôt sur le revenu cette année : {eur(f.montant_rachat)}, "
            "dont les produits égalent l'abattement disponible.",
        )
    kpis = [
        Kpi("Net perçu", eur(f.net_percu), sens=HAUT),
        Kpi("Imposition totale", eur(f.imposition_retenue), sens=BAS),
        Kpi("Taux effectif sur le rachat", pct_fr(f.taux_effectif_pct)),
    ]
    if mode != "montant":
        kpis.insert(0, Kpi(titre_mode, eur(f.montant_rachat)))
    graphiques = ()
    if f.imposition_bareme is not None:
        graphiques = (
            _colonnes_comparees(
                "Imposition du rachat : voie forfaitaire et barème",
                ("Voie forfaitaire", "Option pour le barème"),
                (f.imposition_forfaitaire, f.imposition_bareme),
                lecture="Prélèvements sociaux compris, identiques dans les deux voies.",
            ),
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=(
            "Les produits du rachat sont ceux du contrat au jour du rachat (règle de "
            "proportion de l'art. 125-0 A du CGI) ; entre primes anciennes et récentes, ils "
            "suivent le relevé de l'assureur quand il est connu, sinon le prorata des primes.",
            "Les primes s'apprécient au 31 décembre de l'année qui précède le rachat, nettes "
            "des remboursements (art. 200 A, 1 B du CGI).",
            "Le seuil de 150 000 € s'apprécie sur les primes de tous les contrats de "
            "l'assuré ; à défaut d'indication, celles de ce contrat servent de référence.",
            "L'abattement est annuel et commun à tous les contrats de l'assuré : celui déjà "
            "utilisé cette année vient en moins.",
            "L'option pour le barème est globale (tous les revenus de capitaux mobiliers du "
            "foyer) : le calcul suppose ce rachat seul ; la CSG déductible l'année suivante "
            "n'est pas chiffrée.",
            "Pour les primes d'avant le 27/09/2017, la voie forfaitaire est le prélèvement "
            "libératoire, sur option ; à défaut, le barème.",
        ),
        tableau=_tableau_rachat(f),
        avertissements=avertissements,
        graphiques=graphiques,
    )


# --- L'assurance-vie projetée ---------------------------------------------------------


_MODES_RACHAT = {
    "aucun": "aucun rachat",
    "montant_fixe": "un rachat programmé chaque année",
    "optimise_abattement": "le rachat optimisé sous l'abattement, chaque année après huit ans",
}


@_pfu_nomme_une_fois
def presenter_assurance_vie(r: ResultatAssuranceVie, *, avertissements: tuple[str, ...] = ()) -> Presentation:
    rt = r.rachat_total
    kpis = [
        Kpi(f"Valeur au terme ({ans_fr(float(r.duree_ans))})", eur(r.valeur_finale), sens=HAUT),
        Kpi(LIBELLE_TOTAL_VERSE_CONTRAT_EXISTANT if r.contrat_existant else LIBELLE_TOTAL_VERSE, eur(r.total_verse)),
    ]
    if rt is not None:
        kpis.append(Kpi("Net d'un rachat total au terme", eur(rt.net_percu), sens=HAUT))
    if r.total_rachats_bruts > 0:
        kpis.append(Kpi("Rachats nets perçus", eur(r.total_rachats_nets), sens=HAUT))
    lecture = [
        (
            f"Aux hypothèses de {pct_fr(r.rendement_fonds_euros_pct)} sur le fonds en euros et "
            f"{pct_fr(r.rendement_unites_compte_pct)} sur les unités de compte "
            f"({pct_fr(r.part_unites_compte_pct)} des versements), le contrat vaut "
            f"{eur(r.valeur_finale)} au bout de {ans_fr(float(r.duree_ans))}."
        ),
        (
            f"Les frais prélevés sur la durée : {eur(r.total_frais)} ; les prélèvements sociaux "
            f"du fonds en euros, au fil de l'eau : {eur(r.total_prelevements_fil_de_l_eau)}."
        ),
    ]
    if r.contrat_existant:
        # CE QUE COMPTE LE TOTAL VERSÉ D'UN CONTRAT EXISTANT : ses primes déjà versées, pas sa
        # valeur actuelle.
        projetes = max(0.0, r.total_verse - r.primes_de_depart)
        lecture.append(
            f"Le total versé compte les {eur(r.primes_de_depart)} de primes déjà versées sur le contrat"
            + (f" et les {eur(projetes)} versés sur la durée" if projetes > 0 else "")
            + f" ; sa valeur au départ est de {eur(r.valeur_initiale)}."
        )
    if r.total_rachats_bruts > 0:
        lecture.append(
            f"Avec {_MODES_RACHAT[r.mode_rachat]}, le client perçoit {eur(r.total_rachats_bruts)} "
            f"bruts, {eur(r.total_rachats_nets)} nets d'impôt et de prélèvements sociaux."
        )
    elif r.mode_rachat == "optimise_abattement":
        lecture.append(
            "Aucun rachat optimisé sur la durée : l'abattement ne s'ouvre qu'après huit ans "
            "d'ancienneté du contrat."
        )
    if rt is not None:
        lecture.append(
            f"Un rachat total au terme laisserait {eur(rt.net_percu)} nets : {eur(rt.produits)} "
            f"de produits, {eur(rt.imposition_retenue)} d'impôt et de prélèvements sociaux."
        )
    if r.rente_annuelle_brute is not None:
        if r.rente is not None:
            lecture.append(
                f"Converti en rente viagère au taux de {pct_fr(r.taux_conversion_pct)} de "
                f"l'assureur, le capital sert {eur(r.rente.rente_annuelle_brute)} par an, "
                f"{eur(r.rente.rente_annuelle_nette)} nets ({eur(r.rente.rente_mensuelle_nette)} par "
                "mois), une part seulement étant imposable selon l'âge au premier versement."
            )
        else:
            lecture.append(
                f"Converti en rente viagère au taux de {pct_fr(r.taux_conversion_pct)} de "
                f"l'assureur, le capital sert {eur(r.rente_annuelle_brute)} bruts par an ; l'âge "
                "au premier versement et le revenu du foyer chiffrent la rente nette."
            )
    lecture.append(
        "Les rendements sont des hypothèses de projection, pas des promesses : les unités de "
        "compte ne garantissent pas le capital."
    )
    tableau = Tableau(
        titre="Le contrat année par année",
        colonnes=(
            "Année", "Versé cumulé", "Frais", "Prélèvements sociaux", "Fonds en euros",
            "Unités de compte", "Valeur", "Rachat brut", "Rachat net",
        ),
        lignes=tuple(
            (
                str(l.annee),
                eur(l.verse_cumule),
                eur(l.frais_entree + l.frais_gestion + l.frais_arbitrage),
                eur(l.prelevements_sociaux_fil_de_l_eau),
                eur(l.valeur_fonds_euros),
                eur(l.valeur_unites_compte),
                eur(l.valeur),
                eur(l.rachat_brut),
                eur(l.rachat_net),
            )
            for l in r.lignes
        ),
    )
    tableaux = []
    if rt is not None:
        tableaux.append(_tableau_rachat(rt, "Un rachat total au terme"))
    if r.rente is not None:
        rv = r.rente
        tableaux.append(
            Tableau(
                titre="La sortie en rente viagère au terme",
                colonnes=("Ligne", "Montant"),
                lignes=_lignes(
                    ("Valeur du contrat au terme", eur(r.valeur_finale)),
                    (
                        ("Prélèvements sociaux dus au dénouement (produits non encore soumis)",
                         eur(-r.prelevements_a_la_conversion))
                        if r.prelevements_a_la_conversion > 0
                        else None
                    ),
                    ("Capital converti", eur(r.capital_converti)),
                    ("Taux de conversion de l'assureur", pct_fr(r.taux_conversion_pct)),
                    ("Rente annuelle brute", eur(rv.rente_annuelle_brute)),
                    (f"Part imposable ({pct_fr(rv.fraction_imposable_pct)}, art. 158, 6 du CGI)", eur(rv.part_imposable)),
                    ("Impôt du foyer sur la rente", eur(-rv.impot_sur_rente)),
                    (f"Prélèvements sociaux ({pct_fr(rv.taux_ps_pct)})", eur(-rv.prelevements_sociaux)),
                    ("Rente annuelle nette", eur(rv.rente_annuelle_nette)),
                ),
            )
        )
    hypotheses = [
        "Capitalisation mensuelle, versements en début de mois ; intérêts du fonds en euros "
        "et prélèvements sociaux inscrits en fin d'année ; rachats en fin d'année.",
        f"Législation constante : les taux de {r.annee_legislation} (prélèvements sociaux de "
        f"{pct_fr(r.taux_ps_pct)} sur l'assurance-vie, impôt) valent pour toute la durée.",
        "Un rachat se prend sur les deux poches au prorata de leur valeur.",
        "L'abattement après huit ans est supposé entier pour ce contrat (il est commun à "
        "tous les contrats de l'assuré).",
        "Les versements projetés sont postérieurs au 27/09/2017.",
        *(
            (
                "Les primes déjà versées sur le contrat ne sont pas connues : elles sont prises égales "
                "à sa valeur au départ, sans produits ; la fiscalité d'un rachat en dépend.",
            )
            if r.primes_supposees
            else ()
        ),
        MENTION_AMF_SIMULATION,
    ]
    if r.rente_annuelle_brute is not None:
        hypotheses.insert(
            -1,
            "La rente est celle du taux de conversion lu sur la proposition de "
            "l'assureur : aucune table de mortalité n'est supposée ici. Le dénouement en "
            "rente exonère les produits d'impôt sur le revenu (art. 125-0 A, I du CGI) ; les "
            "prélèvements sociaux restent dus sur ceux qui ne les ont pas encore supportés.",
        )
    graphiques = ()
    if len(r.lignes) >= 2:
        graphiques = (
            Graphique(
                titre="La valeur du contrat, par poche",
                nature="colonnes_empilees",
                abscisses=tuple(str(l.annee) for l in r.lignes),
                series=(
                    Serie("Fonds en euros", tuple(l.valeur_fonds_euros for l in r.lignes)),
                    Serie("Unités de compte", tuple(l.valeur_unites_compte for l in r.lignes)),
                ),
                lecture="Valeur en fin d'année, après rachat, aux hypothèses de rendement retenues.",
            ),
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=tuple(hypotheses),
        tableau=tableau,
        tableaux=tuple(tableaux),
        avertissements=avertissements,
        graphiques=graphiques,
    )


# --- La sortie du PER -----------------------------------------------------------------


_CAS = {
    "retraite": "à la retraite",
    "residence_principale": "pour l'acquisition de la résidence principale",
    "accident_de_la_vie": "pour un accident de la vie",
}


def _tableau_capital(c: SortieCapital, titre: str) -> Tableau:
    return Tableau(
        titre=titre,
        colonnes=("Ligne", "Montant"),
        lignes=_lignes(
            ("Capital", eur(c.capital)),
            ("dont versements déduits (au barème)", eur(c.part_versements_deduits)),
            ("dont versements non déduits (non imposés)", eur(c.part_versements_non_deduits))
            if c.part_versements_non_deduits > 0 else None,
            ("dont gains", eur(c.part_gains)),
            (
                "Impôt au barème de la part versements, ajoutée directement",
                eur(-c.impot_bareme_sans_quotient),
            ) if c.quotient_retenu else None,
            (
                "Impôt au barème de la part versements"
                + (", par le système du quotient (retenu)" if c.quotient_retenu else "")
                + (f", sur {c.fractionnement_ans} années" if c.fractionnement_ans > 1 else ""),
                eur(-c.impot_bareme),
            ),
            ("Prélèvement forfaitaire de 12,8 % sur les gains", eur(-c.impot_gains)),
            ("Prélèvements sociaux sur les gains", eur(-c.prelevements_sociaux)),
            ("Capital net", eur(c.net)),
        ),
    )


def _tableau_rente(rv: SortieRente, titre: str) -> Tableau:
    return Tableau(
        titre=titre,
        colonnes=("Ligne", "Montant"),
        lignes=_lignes(
            ("Capital converti", eur(rv.capital_converti)),
            ("Taux de conversion de l'assureur", pct_fr(rv.taux_conversion_pct)),
            ("Rente annuelle brute", eur(rv.rente_annuelle_brute)),
            ("dont rente des versements déduits (régime des pensions)", eur(rv.part_titre_gratuit))
            if rv.part_titre_gratuit > 0 else None,
            ("dont rente des versements non déduits (titre onéreux)", eur(rv.part_titre_onereux))
            if rv.part_titre_onereux > 0 else None,
            ("Abattement de 10 % des pensions", eur(-rv.abattement_pension)) if rv.abattement_pension > 0 else None,
            ("Base imposable au barème", eur(rv.base_impot)),
            ("Impôt du foyer sur la rente", eur(-rv.impot_revenu)),
            (
                f"Prélèvements sociaux ({pct_fr(rv.taux_ps_pct)} de la fraction de "
                f"{pct_fr(rv.fraction_rvto_pct)})",
                eur(-rv.prelevements_sociaux),
            ),
            ("Rente annuelle nette", eur(rv.rente_annuelle_nette)),
            ("Rente mensuelle nette", eur(rv.rente_mensuelle_nette)),
        ),
    )


@_pfu_nomme_une_fois
def presenter_per_sortie(r: ResultatPerSortie, *, avertissements: tuple[str, ...] = ()) -> Presentation:
    c = r.capital_total
    kpis = [Kpi("Capital net", eur(c.net), sens=HAUT), Kpi("Imposition du capital", eur(c.imposition), sens=BAS)]
    if r.rente is not None:
        kpis.append(Kpi("Rente mensuelle nette", eur(r.rente.rente_mensuelle_nette), sens=HAUT))
    lecture = [
        f"Le PER vaut {eur(r.capital)} : {eur(r.versements_deduits)} de versements déduits, "
        + (f"{eur(r.versements_non_deduits)} de versements non déduits, " if r.versements_non_deduits > 0 else "")
        + f"{eur(r.gains)} de gains."
    ]
    if r.cas == "accident_de_la_vie":
        lecture.append(
            f"Débloqué pour un accident de la vie, le capital est exonéré d'impôt sur le revenu : "
            f"seuls les gains supportent les prélèvements sociaux ({eur(c.prelevements_sociaux)}). "
            f"Net : {eur(c.net)}."
        )
    else:
        lecture.append(
            f"En capital {_CAS[r.cas]}"
            + (f", pris en {c.fractionnement_ans} fois" if c.fractionnement_ans > 1 else "")
            + f" : {eur(c.impot_bareme)} d'impôt au barème sur la part versements, "
            f"{eur(c.impot_gains + c.prelevements_sociaux)} sur les gains ; net {eur(c.net)}."
        )
        if c.quotient_retenu:
            lecture.append(
                f"Le système du quotient (art. 163-0 A du CGI) ramène l'impôt de la part "
                f"versements de {eur(c.impot_bareme_sans_quotient)} à {eur(c.impot_bareme)} : "
                "à demander sur la déclaration."
            )
        if c.fractionnement_ans == 1 and c.part_versements_deduits > 0:
            lecture.append(
                "Pris en une fois, le capital s'ajoute au revenu d'une seule année : le "
                "fractionner sur plusieurs années allège la progressivité du barème."
            )
    if r.rente is not None:
        rv = r.rente
        lecture.append(
            f"En rente viagère, au taux de conversion de {pct_fr(rv.taux_conversion_pct)} : "
            f"{eur(rv.rente_annuelle_brute)} bruts par an, {eur(rv.rente_annuelle_nette)} nets, soit "
            f"{eur(rv.rente_mensuelle_nette)} par mois."
        )
        if rv.rente_annuelle_nette > 0:
            annees = c.net / rv.rente_annuelle_nette
            lecture.append(
                f"La rente nette rejoint le capital net au bout d'environ "
                f"{ans_fr(round(annees, 1))} de service : le repère pour arbitrer."
            )
    if r.mixte_capital is not None and r.mixte_rente is not None:
        lecture.append(
            f"En mixte ({pct_fr(r.mixte_part_capital_pct)} en capital) : {eur(r.mixte_capital.net)} "
            f"nets en capital, puis {eur(r.mixte_rente.rente_mensuelle_nette)} nets par mois."
        )
    lecture.append(r.age_au_deces_regime)

    tableaux = []
    if r.rente is not None:
        tableaux.append(_tableau_rente(r.rente, "La sortie en rente viagère"))
    if r.mixte_capital is not None and r.mixte_rente is not None:
        tableaux.append(_tableau_capital(r.mixte_capital, "Mixte : la part en capital"))
        tableaux.append(_tableau_rente(r.mixte_rente, "Mixte : la part en rente"))
    if c.fractionnement_ans > 1:
        tableaux.append(
            Tableau(
                titre="Le capital fractionné, année par année",
                colonnes=("Année", "Capital brut", "Impôt au barème", "Impôt sur les gains",
                          "Prélèvements sociaux", "Net"),
                lignes=tuple(
                    (str(a.annee), eur(a.capital_brut), eur(a.impot_bareme), eur(a.impot_gains),
                     eur(a.prelevements_sociaux), eur(a.net))
                    for a in c.annees
                ),
            )
        )
    if r.projection:
        tableaux.append(
            Tableau(
                titre="L'épargne jusqu'à la sortie",
                colonnes=("Année", "Valeur", "Versé cumulé"),
                lignes=tuple((str(a), eur(v), eur(vc)) for a, v, vc in r.projection),
            )
        )
    hypotheses = [
        f"Législation constante : le barème des revenus {r.annee_revenus} et les prélèvements "
        f"sociaux de {pct_fr(r.taux_ps_pct)} sur les gains valent l'année de la sortie.",
        f"Le revenu du foyer hors PER ({eur(r.revenu_imposable_hors_per)}) est celui de l'année "
        "de la sortie ; il se répète chaque année d'un capital fractionné.",
        "Les gains sont au prélèvement forfaitaire de 12,8 % ; l'option pour le barème, "
        "globale, n'est pas chiffrée ici.",
        "Le système du quotient suppose qu'aucun capital de même nature n'a été perçu dans "
        "les trois années précédentes (BOI-RSA-PENS-30-10-20, § 160) ; il ne s'applique pas "
        "à un capital fractionné.",
        "Les versements qui ont dépassé le plafond sont traités comme déduits, sauf option "
        "pour la non-déduction lors du versement (BOI-RSA-PENS-30-10-20, § 110).",
        "La rente est celle du taux de conversion lu sur la proposition de "
        "l'assureur : aucune table de mortalité n'est supposée. L'abattement de 10 % est "
        "plafonné par foyer, sur toutes ses pensions.",
        f"Sources : {SOURCE_SORTIE_CAPITAL} ; {SOURCE_DEBLOCAGES}.",
    ]
    if r.mixte_rente is not None:
        hypotheses.append(
            "Mixte : la rente est chiffrée sur une année pleine sans la part en capital (les "
            "années qui suivent la sortie en capital)."
        )
    if r.projection:
        hypotheses.append(MENTION_AMF_SIMULATION)
    colonnes = [("Capital", c.net)]
    if r.rente is not None:
        colonnes.append(("Rente, sur dix ans", r.rente.rente_annuelle_nette * 10))
    graphiques = ()
    if len(colonnes) > 1:
        graphiques = (
            _colonnes_comparees(
                "Le net du capital et dix ans de rente",
                tuple(l for l, _ in colonnes),
                tuple(v for _, v in colonnes),
                lecture="Dix années de rente nette, sans actualisation, pour situer le capital.",
            ),
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=tuple(hypotheses),
        tableau=_tableau_capital(c, "La sortie en capital"),
        tableaux=tuple(tableaux),
        avertissements=avertissements,
        graphiques=graphiques,
    )


# --- Les enveloppes comparées ----------------------------------------------------------


@_pfu_nomme_une_fois
def presenter_enveloppes(r: ResultatEnveloppes) -> Presentation:
    meilleure = next(l for l in r.lignes if l.cle == r.meilleure)
    avec_economie = any(l.economie_entree > 0 for l in r.lignes)
    reel = r.inflation_pct is not None
    kpis = [
        Kpi(LIBELLE_TOTAL_VERSE, eur(r.total_verse)),
        Kpi(f"Le plus net : {meilleure.libelle}", eur(meilleure.net_avec_economie), sens=HAUT),
    ]
    livrets = [l for l in r.lignes if l.taux_pct is not None]
    lecture = [
        f"Le même effort ({eur(r.total_verse)} versés en {ans_fr(float(r.duree_ans))}) laisse le "
        f"plus dans {meilleure.libelle} : {eur(meilleure.net_avec_economie)} nets"
        + (", économie d'impôt du PER comprise." if meilleure.economie_entree > 0 else "."),
        f"Les enveloppes de marché sont projetées à l'hypothèse de {pct_fr(r.rendement_pct)} par "
        "an, sans garantie du capital ; les livrets au taux réglementé en vigueur, garanti mais "
        "révisable.",
    ]
    for l in livrets[:1]:
        lecture.append(f"{l.libelle} : {eur(l.net_terme)} nets, sans impôt ni prélèvements sociaux.")
    per = next((l for l in r.lignes if l.cle == "per"), None)
    if per is not None:
        lecture.append(
            f"PER : {eur(per.net_terme)} nets à la sortie en capital, plus {eur(per.economie_entree)} "
            "d'impôt économisé à l'entrée ; un placement bloqué jusqu'à la retraite, sauf "
            "déblocage anticipé."
        )
    colonnes = ["Enveloppe", "Versé", "Capital au terme", "Impôt et prélèvements à la sortie", "Net au terme"]
    if avec_economie:
        colonnes += ["Économie d'impôt à l'entrée", "Net, économie comprise"]
    if reel:
        colonnes.append("En euros d'aujourd'hui")
    tableau = Tableau(
        titre="Le même effort, enveloppe par enveloppe",
        colonnes=tuple(colonnes),
        lignes=tuple(
            (l.libelle, eur(l.verse), eur(l.capital_terme), eur(l.fiscalite_sortie), eur(l.net_terme))
            + ((eur(l.economie_entree), eur(l.net_avec_economie)) if avec_economie else ())
            + ((eur(l.net_reel),) if reel else ())
            for l in r.lignes
        ),
    )
    hypotheses = [
        *(f"{l.libelle} : {l.note}" for l in r.lignes),
        f"Législation constante : les taux de {r.annee} valent pour toute la durée.",
        "Versements en début de mois, capitalisation mensuelle au taux équivalent ; les "
        "frais de gestion retenus s'appliquent à l'assurance-vie et au PER.",
        "L'économie d'impôt du PER est un ordre de grandeur à la tranche marginale.",
        MENTION_AMF_SIMULATION,
    ]
    if reel:
        hypotheses.insert(-1, f"L'inflation de {pct_fr(r.inflation_pct)} par an est une hypothèse.")
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=tuple(hypotheses),
        tableau=tableau,
        avertissements=r.avertissements,
        graphiques=(
            Graphique(
                titre="Le net au terme, par enveloppe",
                nature="barres",
                abscisses=tuple(l.libelle for l in r.lignes),
                series=(Serie("Net" + (", économie comprise" if avec_economie else ""),
                              tuple(l.net_avec_economie for l in r.lignes)),),
                lecture="Après impôt et prélèvements sociaux de sortie, aux hypothèses retenues.",
            ),
        ),
    )
