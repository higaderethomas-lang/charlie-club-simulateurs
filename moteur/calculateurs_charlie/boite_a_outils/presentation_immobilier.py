"""La présentation des calculs immobiliers sur la durée : locatif, lissage, relais."""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.investissement_locatif import (
    COMPOSANTS_USAGE,
    LIBELLE_COURT,
    LIBELLE_ZONE_ABC,
    LMNP_REEL,
    LMP,
    MEUBLE_MICRO,
    NU_MICRO,
    NU_REEL,
    SCI_IS,
    ResultatInvestissementLocatif,
    libelle_regime,
    lecture_investissement_locatif,
)
from calculateurs_charlie.boite_a_outils.montage_credit import (
    ResultatLissage,
    ResultatRelais,
    lecture_lissage,
    lecture_relais,
)
from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr
from calculateurs_charlie.boite_a_outils.taux_usure import hypothese_usure
from calculateurs_charlie.boite_a_outils.presentation import (
    _pfu_nomme_une_fois,
    MENTION_AMF_SIMULATION,
    Graphique,
    BAS,
    HAUT,
    Kpi,
    Presentation,
    Serie,
    Tableau,
    _hypothese_refaction,
)


def _mois(n: int) -> str:
    return f"{n} mois"


@_pfu_nomme_une_fois
def presenter_investissement_locatif(r: ResultatInvestissementLocatif) -> Presentation:
    applicables = [s for s in r.scenarios if s.applicable]
    meilleur = next((s for s in applicables if s.regime == r.meilleur_regime), None)

    kpis = [
        Kpi("Régime le plus favorable", LIBELLE_COURT.get(r.meilleur_regime, "-") if meilleur else "-"),
    ]
    if meilleur is not None:
        kpis += [
            Kpi("Enrichissement net", eur(meilleur.enrichissement_net), sens=HAUT),
            Kpi("Taux de rendement interne", pct_fr(meilleur.tri_pct) if meilleur.tri_pct is not None else "-"),
            Kpi(
                "Effort net d'épargne mensuel moyen" if meilleur.effort_mensuel_moyen > 0 else "Excédent mensuel moyen",
                eur(abs(meilleur.effort_mensuel_moyen)),
                sens=BAS if meilleur.effort_mensuel_moyen > 0 else HAUT,
            ),
        ]
    kpis += [
        Kpi("Rendement brut", pct_fr(r.rendement_brut_pct), sens=HAUT),
        Kpi("Rendement net de charges", pct_fr(r.rendement_net_pct), sens=HAUT),
    ]

    comparatif = Tableau(
        titre=f"Les régimes comparés sur {ans_fr(float(r.horizon_ans))}, revente comprise",
        colonnes=(
            "Régime",
            "Impôts et prélèvements cumulés",
            "Effort net d'épargne mensuel, année 1",
            "Effort net d'épargne mensuel moyen",
            "Impôt de la revente",
            "Net de revente",
            "Enrichissement net",
            "Taux de rendement interne",
            "Rentabilité nette d'impôt",
        ),
        lignes=tuple(
            (
                libelle_regime(s.regime),
                eur(s.impots_cumules),
                eur(s.effort_mensuel_annee_1),
                eur(s.effort_mensuel_moyen),
                eur(s.sortie.impot_plus_value) if s.sortie else "-",
                eur(s.sortie.net_revente) if s.sortie else "-",
                eur(s.enrichissement_net),
                pct_fr(s.tri_pct) if s.tri_pct is not None else "-",
                pct_fr(s.rentabilite_nette_nette_pct) if s.rentabilite_nette_nette_pct is not None else "-",
            )
            if s.applicable
            else (libelle_regime(s.regime), f"Non ouvert : {s.motif}", "", "", "", "", "", "", "")
            for s in r.scenarios
        ),
    )

    financement = Tableau(
        titre="Le plan de financement",
        colonnes=("Ligne", "Montant"),
        lignes=tuple(
            ligne
            for ligne in (
                ("Prix du bien", eur(r.prix)),
                (
                    "Frais d'acquisition" + (" (calculés)" if r.frais_acquisition_calcules else ""),
                    eur(r.frais_acquisition),
                ),
                ("Travaux", eur(r.travaux)) if r.travaux > 0 else None,
                ("Mobilier", eur(r.mobilier)) if r.mobilier > 0 else None,
                ("Frais de dossier et de garantie", eur(r.frais_bancaires)) if r.frais_bancaires > 0 else None,
                ("Coût total", eur(r.cout_total)),
                ("Apport", eur(r.apport)),
                ("Emprunt", eur(r.emprunt)),
                ("Mensualité, assurance comprise", eur(r.mensualite)) if r.emprunt > 0 else None,
            )
            if ligne is not None
        ),
    )

    revente = Tableau(
        titre=f"La revente au bout de {ans_fr(float(r.horizon_ans))}",
        colonnes=("Régime", "Prix de vente", "Capital restant dû", "Plus-value", "Impôt", "Net pour l'investisseur"),
        lignes=tuple(
            (
                libelle_regime(s.regime),
                eur(s.sortie.prix_vente),
                eur(s.sortie.capital_restant_du),
                eur(s.sortie.plus_value),
                eur(s.sortie.impot_plus_value),
                eur(s.sortie.net_revente),
            )
            for s in applicables
            if s.sortie is not None
        ),
    )

    def annuel(s) -> Tableau:
        societe = s.regime == SCI_IS
        return Tableau(
            titre=f"Année par année : {libelle_regime(s.regime)}",
            colonnes=(
                "Année",
                "Loyers encaissés",
                "Charges",
                "Frais financiers",
                "Amortissement déduit",
                "Résultat fiscal",
                "Reports en fin d'année",
                "Impôt de la société et distribution" if societe else "Impôt et prélèvements",
                "Trésorerie après impôt",
                "Capital restant dû",
            ),
            lignes=tuple(
                (
                    str(a.millesime),
                    eur(a.loyers),
                    eur(-a.charges),
                    eur(-a.frais_financiers),
                    eur(-a.amortissement_deduit) if a.amortissement_deduit else "-",
                    eur(a.resultat_fiscal),
                    eur(a.reports) if a.reports else "-",
                    eur(
                        a.impot_societes + a.impot_distribution
                        if societe
                        else a.impot_revenu + a.prelevements_sociaux + a.cotisations_sociales
                    ),
                    eur(a.tresorerie_apres_impot),
                    eur(a.capital_restant_du),
                )
                for a in s.annees
            ),
        )

    tableaux = (financement, revente, *(annuel(s) for s in applicables))

    graphiques: list[Graphique] = []
    if applicables:
        graphiques.append(
            Graphique(
                titre="Enrichissement net par régime, revente comprise",
                nature="colonnes",
                abscisses=tuple(LIBELLE_COURT[s.regime] for s in applicables),
                series=(Serie("Enrichissement net", tuple(float(s.enrichissement_net) for s in applicables)),),
                lecture="Ce que l'opération laisse à l'investisseur, apport rendu, tous flux et impôts déduits.",
            )
        )
        abscisses = tuple(str(a.millesime) for a in applicables[0].annees)
        series = []
        for s in applicables:
            cumul, valeurs = 0.0, []
            for a in s.annees:
                cumul += a.tresorerie_apres_impot
                valeurs.append(cumul)
            series.append(Serie(LIBELLE_COURT[s.regime], tuple(valeurs)))
        if len(abscisses) >= 2:
            graphiques.append(
                Graphique(
                    titre="Trésorerie cumulée après impôt, avant revente",
                    nature="courbe",
                    abscisses=abscisses,
                    series=tuple(series),
                    lecture="Sous zéro, ce que l'investisseur a sorti de sa poche depuis l'achat.",
                )
            )

    millesimes = (
        f"Législation constante : barème de l'impôt sur le revenu des revenus {r.millesime_ir} et "
        f"prélèvements sociaux de {r.millesime_ps} appliqués à toutes les années ; un barème "
        "n'existe que pour les années publiées."
    )
    impot = (
        "Impôt sur le revenu calculé au barème complet du foyer, avec et sans l'opération "
        "(décote, quotient familial et réfaction outre-mer compris)."
        if r.mode_impot == "bareme"
        else f"Impôt sur le revenu à la tranche marginale déclarée ({pct_fr(r.tmi_pct)}) : un "
        "déficit imputé ou un revenu qui change de tranche s'en écarte. Le revenu imposable "
        "du foyer donne le calcul exact."
    )
    composants = ", ".join(f"{nom.lower()} {round(part * 100)} % sur {duree} ans" for nom, part, duree in COMPOSANTS_USAGE)
    regimes = {s.regime for s in applicables}
    hypotheses = [millesimes, impot]
    if r.mode_impot != "bareme":
        hypotheses += list(_hypothese_refaction(r.refaction_outre_mer_pct, r.refaction_ecartee))
    if regimes & {NU_REEL}:
        hypotheses.append(
            "Location nue au réel : le déficit hors intérêts s'impute sur le revenu global "
            "dans la limite de 10 700 € par an (21 400 € pour une rénovation énergétique "
            "éligible), le reste sur les revenus fonciers des dix années suivantes ; le bien "
            "reste loué jusqu'au 31 décembre de la troisième année suivant l'imputation. La "
            "société civile à l'impôt sur le revenu suit la même fiscalité."
        )
    if regimes & {NU_MICRO, MEUBLE_MICRO}:
        hypotheses.append(
            "Régimes micro : abattement de 30 % (foncier, loyers jusqu'à 15 000 €) ou de 50 % "
            "(meublé de longue durée, recettes jusqu'au plafond du millésime) ; ils "
            "supposent ces seuls loyers au foyer."
        )
    if regimes & {LMNP_REEL, LMP, SCI_IS}:
        hypotheses.append(
            f"Amortissement par composants, ventilation d'usage comptable (aucune grille "
            f"fiscale ne la fixe) : terrain {pct_fr(r.part_terrain_pct)} non amortissable, "
            f"puis {composants} ; mobilier et travaux sur leur durée ; années pleines."
        )
    if LMNP_REEL in regimes:
        hypotheses.append(
            "Meublé non professionnel : l'amortissement ne crée pas de déficit (art. 39 C). "
            "Depuis 2027, celui du logement est limité à 2,5 % de sa valeur et à 10 000 € par an pour tout "
            "le foyer, et ce qui n'est pas déduit est perdu (sauf résidence étudiante, senior ou "
            "médicalisée) ; le déficit s'impute sur les revenus de location meublée des dix "
            "années suivantes ; les amortissements de l'immeuble déduits minorent le prix "
            "d'acquisition à la revente (cessions depuis le 15/02/2025, hors résidences "
            "services exclues par la loi)."
        )
    if LMP in regimes and r.cotisations_lmp == "bareme":
        zone = "en outre-mer hors Mayotte" if r.zone_ssi == "outre_mer" else "en métropole"
        hypotheses.append(
            f"Loueur professionnel : cotisations des artisans et commerçants {zone}, barème "
            f"{r.millesime_ssi} de la sécurité sociale des indépendants (urssaf.fr) sur le "
            "résultat avant cotisations abattu de 26 %, CSG-CRDS et formation professionnelle "
            "comprises ; cotisations minimales dues en déficit ; déduites du résultat imposable, "
            "sauf la CSG non déductible et la CRDS. Hors Acre et bases forfaitaires des deux "
            "premières années."
            + (
                " Les exonérations et abattements propres à l'outre-mer ne sont pas appliqués : "
                "le montant est un majorant."
                if r.zone_ssi == "outre_mer"
                else ""
            )
        )
    elif LMP in regimes and r.cotisations_lmp == "taux_saisi":
        hypotheses.append(
            "Loueur professionnel : cotisations sociales au taux global retenu, "
            "sur le résultat positif, à la place du barème des indépendants."
        )
    if r.pinel is not None:
        p = r.pinel
        limite = {"m2": "5 500 € par mètre carré", "300 000": "300 000 €"}.get(p.limite or "")
        denormandie = (r.dispositif or "").startswith("denormandie")
        hypotheses.append(
            f"Réduction {'Denormandie' if denormandie else 'Pinel'}{' outre-mer' if p.outre_mer else ''} "
            f"(CGI, art. 199 novovicies) : {pct_fr(p.taux_total_pct)} d'une base de {eur(p.base)} "
            + ("(prix, frais d'acquisition et travaux" if denormandie else "(prix et frais d'acquisition")
            + (f", bornée à {limite}" if limite else "")
            + "), acquisition et achèvement "
            + ("des travaux " if denormandie else "")
            + "l'année des premiers loyers ; imputée sur les seuls "
            "régimes de location nue, micro-foncier compris ; "
            + (
                "bornée chaque année à l'impôt du foyer, l'excédent est perdu"
                if r.mode_impot == "bareme"
                else "imputée en entier, l'impôt du foyer n'étant pas connu"
            )
            + (
                f". Plafond de loyer de la zone {LIBELLE_ZONE_ABC[r.zone_abc]} contrôlé : "
                f"{eur(r.plafond_loyer_mensuel)} par mois, charges non comprises, surface "
                "habitable portée de 4 m² d'annexes ; ressources du locataire non vérifiées"
                if r.plafond_loyer_mensuel is not None and r.zone_abc in LIBELLE_ZONE_ABC
                else ". Plafonds de loyer et de ressources du locataire non vérifiés"
            )
            + " ; autres niches du foyer non comptées au plafonnement global."
            + ("" if p.surface_verifiee else " Surface non saisie : la base n'est pas bornée au mètre carré.")
        )
    if SCI_IS in regimes:
        hypotheses.append(
            "Société civile à l'impôt sur les sociétés : apport et comptes courants rendus "
            "sans impôt à la sortie, résultats non distribués mis en réserve puis distribués "
            "au prélèvement forfaitaire unique ; option irrévocable passé le cinquième "
            "exercice ; frais de tenue de la société compris dans les charges indiquées."
        )
    hypotheses += [
        "Revente au prix retenu, ou au prix d'achat revalorisé au taux retenu ; ni frais "
        "d'agence ni indemnité de remboursement anticipé (au plus six mois d'intérêts et "
        "3 % du capital restant dû).",
        "Enrichissement net : somme des flux de l'investisseur, apport compris, net de "
        "revente au terme ; taux de rendement interne sur ces mêmes flux.",
        ("Hors CSG déductible" if r.pinel is not None else "Hors dispositifs de réduction d'impôt, CSG déductible")
        + " des revenus du patrimoine et impôt sur la fortune immobilière.",
        MENTION_AMF_SIMULATION,
    ]

    avertissements = tuple(a for s in applicables for a in s.avertissements) + r.controles_dispositif

    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_investissement_locatif(r),
        hypotheses=tuple(hypotheses),
        tableau=comparatif,
        avertissements=avertissements,
        internes=r.controles_dispositif,
        tableaux=tableaux,
        graphiques=tuple(graphiques),
    )


def presenter_lissage(r: ResultatLissage) -> Presentation:
    def ligne(p) -> tuple[str, ...]:
        return (f"Mois {p.du_mois} à {p.au_mois}", eur(p.principal), eur(p.autres), eur(p.total))

    colonnes = ("Période", "Prêt principal", "Autres prêts", "Total")
    kpis = [
        Kpi("Mensualité lissée", eur(r.echeance_lissee), sens=BAS),
        Kpi("Sans lissage, au départ", eur(r.premiere_echeance_sans_lissage), sens=BAS),
        Kpi("Sans lissage, au plus lourd", eur(r.echeance_max_sans_lissage), sens=BAS),
        Kpi("Écart d'intérêts du lissage", eur(r.surcout_lissage), sens=BAS),
    ]
    if r.taux_effort_pct is not None:
        kpis.append(Kpi("Taux d'effort", pct_fr(r.taux_effort_pct)))
    avertissements = []
    if r.depasse_hcsf:
        avertissements.append(
            "Le financement sort des repères HCSF (35 % d'effort, 25 ans) : un signal, pas un refus."
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_lissage(r),
        hypotheses=(
            "Mensualités hors assurance. Les autres prêts gardent leur échéancier propre ; "
            "seul le prêt principal est modulé.",
            "Le principal ne paie jamais moins que ses intérêts du mois (pas "
            "d'amortissement négatif).",
            "Taux nominal proportionnel, terme échu.",
        ),
        tableau=Tableau(titre="Les paliers lissés", colonnes=colonnes, lignes=tuple(ligne(p) for p in r.paliers)),
        avertissements=tuple(avertissements),
        # Repère HCSF : un avertissement.
        internes=tuple(avertissements),
        tableaux=(
            Tableau(
                titre="Sans lissage",
                colonnes=colonnes,
                lignes=tuple(ligne(p) for p in r.paliers_sans_lissage),
            ),
        ),
        graphiques=(
            Graphique(
                titre="La mensualité de chaque palier, lissée",
                nature="colonnes_empilees",
                abscisses=tuple(f"{p.du_mois}-{p.au_mois}" for p in r.paliers),
                series=(
                    Serie("Prêt principal", tuple(p.principal for p in r.paliers)),
                    Serie("Autres prêts", tuple(p.autres for p in r.paliers)),
                ),
            ),
        ),
    )


def presenter_relais(r: ResultatRelais) -> Presentation:
    kpis = [
        Kpi("Relais disponible", eur(r.relais_disponible)),
        Kpi("Prêt complémentaire", eur(r.pret_complementaire)),
        Kpi("Coût du relais", eur(r.cout_relais), sens=BAS),
        Kpi("Reste à la vente", eur(r.reste_a_la_vente), sens=HAUT),
    ]
    if r.effort_hcsf is not None:
        kpis.append(Kpi("Taux d'effort HCSF", pct_fr(r.effort_hcsf)))
    lignes = [
        ("Valeur estimée du bien vendu", eur(r.valeur_bien_vendu)),
        (f"Relais ({pct_fr(r.quotite_pct)} de la valeur)", eur(r.relais_brut)),
    ]
    if r.crd_au_dela_du_relais > 0:
        lignes.append(("Prêt en cours soldé par le relais", eur(-r.relais_brut)))
        lignes.append(("Prêt en cours à rembourser à la vente", eur(r.crd_au_dela_du_relais)))
    elif r.capital_restant_du_repris > 0:
        lignes.append(("Prêt en cours soldé", eur(-r.capital_restant_du_repris)))
    lignes += [
        ("Relais disponible pour l'achat", eur(r.relais_disponible)),
        ("Prix du bien acheté", eur(r.prix_achat)),
        ("Frais d'acquisition", eur(r.frais_acquisition)),
        ("Coût de l'achat", eur(r.cout_achat)),
        ("Apport", eur(r.apport)),
        ("Prêt complémentaire", eur(r.pret_complementaire)),
        ("Mensualité du prêt complémentaire", eur(r.mensualite_complementaire)),
        (
            "Intérêts du relais par mois" if r.mode_relais == "interets_payes" else "Intérêts du relais (capitalisés)",
            eur(r.mensualite_relais if r.mode_relais == "interets_payes" else r.cout_relais),
        ),
        ("À rembourser à la vente", eur(r.a_rembourser_a_la_vente)),
    ]
    avertissements = []
    if r.crd_au_dela_du_relais > 0:
        avertissements.append(
            f"Le prêt en cours ({eur(r.capital_restant_du_repris)}) dépasse le relais "
            f"({eur(r.relais_brut)}) : {eur(r.crd_au_dela_du_relais)} restent dus et se "
            "remboursent à la vente, en plus du relais."
        )
    if r.depasse_hcsf:
        avertissements.append("Le financement sort du repère HCSF de 35 % : un signal, pas un refus.")
    controles = [c for c in (r.usure_relais, r.usure_complementaire) if c is not None]
    avertissements += [c.message for c in controles if c.depasse is not False]
    sous_le_seuil = tuple(c.message for c in controles if c.depasse is False)
    usure = (
        (
            "TAEG du relais et du prêt complémentaire hors frais de dossier et de garantie "
            "(ils le relèvent). " + hypothese_usure(controles[0]),
        )
        if controles
        else ()
    )
    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_relais(r) + sous_le_seuil,
        hypotheses=usure + (
            f"Quotité du relais : {pct_fr(r.quotite_pct)} de la valeur estimée ; aucune règle "
            "ne la fixe, c'est la politique de la banque (souvent 50 à 80 %).",
            f"Durée du relais : {_mois(r.duree_relais_mois)} ; la vente le rembourse en une "
            "fois, quel que soit son prix.",
            "HCSF (art. 4 bis, depuis le 01/01/2024) : un relais d'une quotité d'au plus 80 % "
            "de la valeur nette du capital restant dû sort du taux d'effort ; au-delà, ses "
            "intérêts y entrent.",
            "Frais d'acquisition calculés sur le prix du bien acheté, hors frais de garantie "
            "et de dossier.",
        ),
        tableau=Tableau(titre="Le plan de financement", colonnes=("Ligne", "Montant"), lignes=tuple(lignes)),
        avertissements=tuple(avertissements),
        # Repère HCSF et usure : des avertissements.
        internes=tuple(a for a in avertissements if a.startswith("Le financement sort")) + tuple(
            c.message for c in controles if c.depasse is not False
        ),
    )
