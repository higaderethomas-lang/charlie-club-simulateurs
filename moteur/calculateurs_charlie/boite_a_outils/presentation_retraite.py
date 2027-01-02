"""La présentation d'un diagnostic retraite : âges comparés, détail de la pension, génération,
réversion.
"""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.boite_a_outils.presentation import (
    MENTION_AMF_SIMULATION,
    Graphique,
    BAS,
    HAUT,
    Kpi,
    Presentation,
    Serie,
    Tableau,
)
from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.bareme_sam import SOURCE_COEFFICIENTS
from calculateurs_charlie.retraite.dates import age_en_mots
from calculateurs_charlie.retraite.diagnostic import LIBELLES_STATUT, ResultatDiagnostic, Scenario
from calculateurs_charlie.texte.formats_fr import date_courte

_NIVEAUX_CSG = {
    "exoneration": "exonération",
    "reduit": "taux réduit",
    "median": "taux médian",
    "normal": "taux normal",
}

_TERRITOIRES = {
    "metropole": "métropole",
    "guadeloupe_martinique_reunion": "Guadeloupe, Martinique et La Réunion",
    "guyane": "Guyane",
}


def _mois(n: float | None) -> str:
    return eur(None if n is None else n / 12)


def _taux_base(s: Scenario) -> str:
    if s.base is not None:
        return pct_fr(s.base.taux.taux_pct)
    if s.base_points is not None:
        return pct_fr(round(s.base_points.coefficient * 100, 2)) + " des points"
    return "-"


def _base_affichee(s: Scenario) -> str:
    if s.base_brute is not None:
        return eur(s.base_brute)
    if s.base_borne is not None:
        return f"au plus {eur(s.base_borne)}"
    return "-"


def _tableau_scenarios(r: ResultatDiagnostic) -> Tableau:
    lignes = []
    for i, s in enumerate(r.scenarios):
        libelle = s.libelle + (" (retenu)" if i == r.principal else "")
        lignes.append(
            (
                libelle,
                date_courte(s.date_depart),
                age_en_mots(*s.age),
                str(s.trimestres_tous_regimes) if r.trimestres_acquis is not None else "-",
                _taux_base(s),
                _base_affichee(s),
                eur(s.complementaire_brute) if s.complementaire_brute is not None else "-",
                _mois(s.brut_annuel),
                _mois(s.net_annuel),
                pct_fr(s.taux_remplacement_pct) if s.taux_remplacement_pct is not None else "-",
            )
        )
    return Tableau(
        titre="Les âges de départ comparés",
        colonnes=(
            "Départ",
            "Date d'effet",
            "Âge",
            "Trimestres",
            "Taux de base",
            "Base brute par an",
            "Complémentaire brute par an",
            "Total brut par mois",
            "Total net par mois",
            "Taux de remplacement",
        ),
        lignes=tuple(lignes),
    )


def _tableau_detail(r: ResultatDiagnostic, s: Scenario) -> Tableau:
    lignes: list[tuple[str, str]] = []
    b = s.base
    if b is not None:
        if b.sam is not None:
            origine = {
                "declare": "déclaré",
                "salaires": "calculé sur les salaires",
                "estime": "estimé par le revenu brut actuel",
            }.get(r.sam_origine or "", "")
            lignes.append((f"Salaire annuel moyen ({origine})", eur(b.sam)))
        else:
            lignes.append(("Salaire annuel moyen", "non connu"))
        lignes.append(("Taux de la pension de base", pct_fr(b.taux.taux_pct)))
        if b.taux.trimestres_decote:
            lignes.append(("Trimestres de décote", str(b.taux.trimestres_decote)))
        lignes.append(
            (
                "Prorata de durée",
                f"{min(b.trimestres_regime, b.trimestres_requis)} / {b.trimestres_requis}",
            )
        )
        if b.trimestres_surcote:
            lignes.append(
                (f"Surcote ({b.trimestres_surcote} trimestres)", pct_fr(b.surcote_pct))
            )
        if b.minimum_contributif is not None and b.minimum_contributif.applique:
            lignes.append(
                (
                    "Minimum contributif" + (" majoré" if b.minimum_contributif.majore else ""),
                    eur(b.minimum_contributif.montant_annuel),
                )
            )
        if b.majoration_enfants_pct:
            lignes.append(("Majoration pour trois enfants", pct_fr(b.majoration_enfants_pct)))
        lignes.append(("Pension de base brute par an", _base_affichee(s)))
    if s.base_points is not None:
        bp = s.base_points
        lignes.append(("Points de base (CNAVPL)", _points(bp.points_total)))
        lignes.append(("Valeur du point", f"{bp.valeur_point} €".replace(".", ",")))
        if bp.coefficient != 1:
            lignes.append(("Coefficient (décote ou surcote)", pct_fr(round(bp.coefficient * 100, 2))))
        lignes.append(("Pension de base brute par an", _base_affichee(s)))
    for c in (s.complementaire, s.complementaire_2):
        if c is None:
            continue
        nom = P.NOMS_REGIMES_POINTS.get(c.regime, c.regime)
        if c.points_acquis is not None:
            lignes.append((f"Points {nom} acquis (relevé)", _points(c.points_acquis)))
        if c.points_projetes:
            lignes.append((f"Points {nom} projetés d'ici au départ", _points(c.points_projetes)))
        lignes.append((f"Valeur de service du point {nom}", f"{c.valeur_point} €".replace(".", ",")))
        if c.coefficient != 1:
            sens = "minoration" if c.coefficient < 1 else "majoration"
            lignes.append((f"Coefficient de {sens} {nom}", pct_fr(round(c.coefficient * 100, 2))))
        if c.majoration_enfants:
            lignes.append(
                (
                    "Majoration pour enfants"
                    + (" (points projetés)" if c.regime == "agirc_arrco" else ""),
                    eur(c.majoration_enfants),
                )
            )
        lignes.append((f"Complémentaire {nom} brute par an", eur(c.pension_annuelle_brute)))
    lignes.append(("Total brut par an", eur(s.brut_annuel)))
    t = r.taux_csg
    if t is not None and s.net_annuel is not None:
        lignes.append(
            (
                f"CSG ({_NIVEAUX_CSG[t.niveau]}), CRDS et CASA",
                pct_fr(round(t.total_base_pct, 2)),
            )
        )
        if s.complementaire_brute and r.statut == "salarie" and t.niveau in ("median", "normal"):
            lignes.append(
                (
                    "Cotisation maladie sur la complémentaire",
                    pct_fr(P.COTISATION_MALADIE_COMPLEMENTAIRE_PCT),
                )
            )
        lignes.append(("Total net par an", eur(s.net_annuel)))
        lignes.append(("Total net par mois", eur(s.net_mensuel)))
    return Tableau(
        titre=f"Le détail de la pension retenue ({s.libelle.lower()})",
        colonnes=("Ligne", "Valeur"),
        lignes=tuple(lignes),
    )


def _points(n: float | None) -> str:
    if n is None:
        return "-"
    texte = f"{n:,.2f}".replace(",", " ").replace(".", ",")
    return texte.removesuffix(",00")


def _tableau_generation(r: ResultatDiagnostic) -> Tableau:
    g = r.generation
    lignes = [
        ("Génération", g.libelle),
        ("Âge légal de départ", age_en_mots(*g.age_legal)),
        ("Premier départ possible", date_courte(r.date_age_legal)),
        ("Durée requise pour le taux plein", f"{g.trimestres_requis} trimestres"),
        ("Âge du taux plein automatique", age_en_mots(*P.AGE_TAUX_PLEIN_AUTOMATIQUE)),
        ("Date du taux plein automatique", date_courte(r.date_taux_plein_automatique)),
    ]
    if r.date_duree_atteinte is not None:
        lignes.append(("Durée requise atteinte (activité continue)", date_courte(r.date_duree_atteinte)))
    return Tableau(
        titre="Les paramètres de la génération",
        colonnes=("Paramètre", "Valeur"),
        lignes=tuple(lignes),
    )


def _tableau_reversion(r: ResultatDiagnostic) -> Tableau | None:
    rv = r.reversion
    if rv is None:
        return None
    lignes = []
    if rv.base_annuelle is not None:
        lignes.append(
            (
                f"Base ({pct_fr(rv.base_taux_pct)})"
                + (", réduite par le plafond de ressources" if rv.base_reduite_par_plafond else ""),
                eur(rv.base_annuelle),
            )
        )
    if rv.complementaire_annuelle is not None and rv.complementaire_taux_pct:
        lignes.append((f"Complémentaire ({pct_fr(rv.complementaire_taux_pct)})", eur(rv.complementaire_annuelle)))
    if not lignes:
        return None
    return Tableau(
        titre="La réversion au conjoint survivant, indicative (brut par an)",
        colonnes=("Part", "Montant"),
        lignes=tuple(lignes),
    )


def _lecture(r: ResultatDiagnostic) -> list[str]:
    g = r.generation
    s = r.scenario_principal
    lecture = [
        f"Génération {g.libelle} : âge légal de {age_en_mots(*g.age_legal)}, soit un premier "
        f"départ possible le {date_courte(r.date_age_legal)}, et {g.trimestres_requis} "
        f"trimestres pour le taux plein, droit en vigueur après la suspension de la réforme "
        f"de 2023 par la loi de financement de la sécurité sociale pour 2026.",
    ]
    if r.trimestres_acquis is not None:
        phrase = (
            f"{r.trimestres_acquis} trimestres acquis au relevé"
            + (f" (fin {r.annee_trimestres})" if r.annee_trimestres else "")
        )
        if r.date_duree_atteinte is not None and r.trimestres_acquis < g.trimestres_requis:
            phrase += (
                f" ; en activité continue, la durée requise est atteinte vers le "
                f"{date_courte(r.date_duree_atteinte)}."
            )
        elif r.trimestres_acquis >= g.trimestres_requis:
            phrase += " : la durée requise est déjà atteinte."
        else:
            phrase += " ; sans activité d'ici au départ, la durée requise n'est pas atteinte."
        lecture.append(phrase)
    if (
        r.trimestres_requis_releve is not None
        and r.trimestres_requis_releve != g.trimestres_requis
    ):
        lecture.append(
            f"Le relevé indique {r.trimestres_requis_releve} trimestres requis ; le droit "
            f"en vigueur en exige {g.trimestres_requis} pour cette génération (un relevé "
            f"édité avant la loi de financement pour 2026 garde l'ancienne durée)."
        )
    depart = (
        f"Départ retenu : {s.libelle.lower()}, le {date_courte(s.date_depart)} à "
        f"{age_en_mots(*s.age)}"
    )
    if s.base is not None:
        if s.base.taux.taux_plein:
            depart += ", au taux plein"
        else:
            depart += (
                f", avec une décote de {s.base.taux.trimestres_decote} trimestres (taux de "
                f"{pct_fr(s.base.taux.taux_pct)})"
            )
        if s.trimestres_surcote:
            depart += f" et une surcote de {pct_fr(s.base.surcote_pct)}"
    lecture.append(depart + ".")
    if s.brut_annuel is not None:
        morceaux = [f"base {_mois(s.base_brute)}"]
        if s.complementaire_brute is not None:
            morceaux.append(f"complémentaire {_mois(s.complementaire_brute)}")
        lecture.append(
            f"Pension brute de {_mois(s.brut_annuel)} par mois ({', '.join(morceaux)})"
            + (
                f", soit {_mois(s.net_annuel)} net par mois après CSG, CRDS et CASA."
                if s.net_annuel is not None
                else "."
            )
        )
    elif s.base_borne is not None and s.base_borne_sans_trimestres:
        # Sans le relevé : la borne dit ce qu'elle suppose, en une phrase.
        lecture.append(
            f"Sans les trimestres du relevé de carrière, la pension de base n'a pas de "
            f"montant : elle ne peut dépasser {_mois(s.base_borne)} par mois à ce départ "
            f"(taux plein, carrière complète, salaire annuel moyen au plafond de la sécurité "
            f"sociale, surcote et majoration pour enfants au plus haut possible)."
        )
    elif s.base_borne is not None:
        lecture.append(
            f"Sans salaire annuel moyen, la pension de base n'a pas de montant : elle ne peut "
            f"dépasser {_mois(s.base_borne)} par mois à ce départ (salaire annuel moyen au "
            f"plafond de la sécurité sociale)."
        )
    if r.taux_csg is not None and s.net_annuel is not None:
        t = r.taux_csg
        territoire = _TERRITOIRES.get(t.territoire, t.territoire)
        if t.rfr_connu:
            lecture.append(
                f"Prélèvements sociaux au {_NIVEAUX_CSG[t.niveau]} ({pct_fr(t.csg_pct)} de "
                f"CSG), seuils {t.annee} de {territoire} appliqués au revenu fiscal de "
                f"référence déclaré."
            )
        else:
            lecture.append(
                "Sans revenu fiscal de référence, la CSG est prise au taux normal : la "
                "pension nette affichée est un minimum."
            )
    if s.taux_remplacement_pct is not None:
        base = "net" if r.revenu_net_annuel else "brut"
        phrase = f"Taux de remplacement : {pct_fr(s.taux_remplacement_pct)} du revenu {base} actuel"
        if s.ecart_annuel is not None and s.ecart_annuel > 0:
            phrase += f", un écart de {_mois(s.ecart_annuel)} net par mois."
        else:
            phrase += "."
        lecture.append(phrase)
    if r.besoin is not None:
        b = r.besoin
        hyp = (
            "sans rendement" if b.rendement_pct == 0 else f"à {pct_fr(b.rendement_pct)} par an"
        )
        phrase = (
            f"Combler cet écart pendant {b.annees_a_couvrir} ans demande un capital de "
            f"{eur(b.capital_au_depart)} au départ ({hyp})"
        )
        if b.effort_mensuel is not None and b.mois_d_epargne > 0:
            phrase += (
                f", soit une épargne de {eur(b.effort_mensuel)} par mois à constituer pendant "
                f"{b.mois_d_epargne} mois"
            )
        lecture.append(phrase + ". Le plan d'épargne retraite en est le support naturel.")
    if r.pension_estimee_releve is not None:
        lecture.append(
            f"Pour comparaison, le relevé de la caisse estime la pension à "
            f"{_mois(r.pension_estimee_releve)} par mois."
        )
    return lecture


def _hypotheses(r: ResultatDiagnostic) -> list[str]:
    h = [
        f"Statut : {LIBELLES_STATUT[r.statut]}.",
        f"Âge légal et durée requise : {P.SOURCE_GENERATIONS}.",
        f"Décote et surcote : {P.SOURCE_TAUX}.",
        f"Montants en euros {r.annee_bareme} : coefficients de revalorisation des salaires "
        f"({SOURCE_COEFFICIENTS.get(r.annee_bareme, '')}), plafond de la sécurité sociale, "
        f"valeurs de point en vigueur ; aucune inflation ni revalorisation future supposée.",
    ]
    if r.jour.year > r.annee_bareme:
        h.append(
            f"Les coefficients de {r.jour.year} ne sont pas encore publiés par l'Assurance retraite : le "
            f"calcul garde ceux de {r.annee_bareme}, avec le plafond et le minimum de la même année."
        )
    if r.taux_csg is not None and r.taux_csg.annee < r.jour.year:
        h.append(
            f"Seuils de CSG de {r.taux_csg.annee} appliqués : ceux de {r.jour.year} ne sont pas encore "
            "chargés pour ce territoire."
        )
    if r.activite_jusqu_au_depart:
        h.append(
            "Trimestres futurs : activité continue jusqu'au départ, quatre trimestres par "
            "année civile et, l'année du départ, les trimestres civils écoulés (un salaire "
            "au-dessus de 600 heures de SMIC par an en valide davantage)."
        )
    else:
        h.append("Aucun trimestre ni point acquis d'ici au départ.")
    if r.sam_origine == "estime":
        h.append(
            "Salaire annuel moyen estimé : le revenu brut actuel, plafonné, pris pour les 25 "
            "meilleures années (carrière plane en euros constants). Une estimation, pas un "
            "droit : le relevé de carrière donne les salaires réels."
        )
    elif r.sam_origine == "salaires":
        h.append(
            "Salaire annuel moyen sur 25 années. Un parent qui a une majoration de durée "
            "d'assurance compte 24 années pour un enfant, 23 pour deux ou plus (départs depuis le "
            "1er septembre 2026, service-public F21552) : sa pension est un peu plus élevée."
        )
    elif r.sam_origine == "declare":
        h.append(
            "Salaire annuel moyen déclaré, réputé plafonné et revalorisé ; il ne change pas "
            "d'un âge de départ à l'autre."
        )
    if r.statut == "salarie":
        h.append(
            f"Agirc-Arrco : {P.SOURCE_AGIRC_ARRCO}. Points futurs au taux contractuel "
            "(6,20 % jusqu'au plafond, 17 % au-delà) divisé par le prix d'achat du point de "
            "l'année, sur le revenu brut déclaré. Coefficient de solidarité supprimé depuis le "
            "1er décembre 2023 ; minoration définitive en cas de départ avant le taux plein."
        )
        h.append(
            "Majoration Agirc-Arrco pour trois enfants : comptée sur les seuls points "
            "projetés (elle porte sur les points acquis depuis 2012, que le relevé ne "
            "distingue pas), plafond de 2 367,48 € par an (valeur de 2025, "
            "celle de novembre 2026 reste à charger)."
        )
    if r.statut == "independant":
        h.append(f"Retraite complémentaire des indépendants : {P.SOURCE_RCI}.")
        h.append(
            f"Points RCI à venir : {P.SOURCE_RCI_ACQUISITION}, sur le revenu d'activité "
            "déclaré, en euros constants."
        )
    if r.statut == "profession_liberale":
        h.append(f"Base des professions libérales : {P.SOURCE_CNAVPL}.")
    if r.section is not None:
        h.append(f"Complémentaire de la section : {P.SOURCE_SECTIONS[r.section]}.")
        if r.scenario_principal.complementaire_borne_basse:
            h.append(
                "Complémentaire de la section : une part des points à venir (règle "
                "proportionnelle que la caisse ne publie pas) ou le coefficient de ce départ "
                "n'est pas connu ; le montant compte ce qui l'est, un minimum."
            )
    if r.carriere_longue is not None:
        h.append(f"Carrière longue : {P.SOURCE_CARRIERE_LONGUE}.")
        h.append(r.carriere_longue.phrase)
    h.append(f"CSG, CRDS, CASA : {P.SOURCE_CSG_PENSIONS}. Le passage au taux supérieur "
             "exige deux années de revenu au-dessus du seuil : non calculé.")
    if r.taux_csg is not None and r.taux_csg.territoire == "guyane":
        h.append("Mayotte n'applique pas la CSG (contribution propre) : seuils de la Guyane pris.")
    h.append(
        "Minimum contributif et plafond tous régimes : "
        + P.dernier_publie(P.MINIMUM_CONTRIBUTIF, r.annee_bareme).source + "."
    )
    if r.reversion is not None:
        h.extend(r.reversion.conditions)
    # Incapacité permanente, C2P, inaptitude : ce qui est retenu, ou l'hypothèse écrite quand
    # rien n'est saisi.
    h.extend(r.hypotheses_liquidation)
    h.extend(r.non_couvert)
    return [x for x in h if x]


def presenter_diagnostic_retraite(
    r: ResultatDiagnostic, *, jour_naissance_connu: bool = True
) -> Presentation:
    """`jour_naissance_connu` : faux quand le calcul part d'un mois de naissance (le
    formulaire) ; l'hypothèse dit alors l'effet d'une naissance un premier du mois."""
    s = r.scenario_principal
    kpis = [
        Kpi("Départ retenu", f"{date_courte(s.date_depart)}, {age_en_mots(*s.age)}"),
    ]
    if s.net_annuel is not None:
        kpis.append(Kpi("Pension nette par mois", eur(s.net_mensuel), sens=HAUT))
    if s.brut_annuel is not None:
        kpis.append(Kpi("Pension brute par mois", eur(s.brut_mensuel), sens=HAUT))
    elif s.base_borne is not None:
        kpis.append(Kpi("Pension de base brute par mois, au plus", _mois(s.base_borne)))
    if s.taux_remplacement_pct is not None:
        kpis.append(Kpi("Taux de remplacement", pct_fr(s.taux_remplacement_pct)))
    if s.ecart_annuel is not None and s.ecart_annuel > 0:
        kpis.append(Kpi("Écart net par mois", _mois(s.ecart_annuel), sens=BAS))
    if r.besoin is not None:
        kpis.append(Kpi("Capital à constituer", eur(r.besoin.capital_au_depart), sens=BAS))
        if r.besoin.effort_mensuel is not None and r.besoin.mois_d_epargne > 0:
            kpis.append(Kpi("Épargne mensuelle à constituer", eur(r.besoin.effort_mensuel), sens=BAS))
    if s.base is not None:
        kpis.append(Kpi("Taux de la pension de base", pct_fr(s.base.taux.taux_pct)))

    tableaux = [_tableau_detail(r, s), _tableau_generation(r)]
    rv = _tableau_reversion(r)
    if rv is not None:
        tableaux.append(rv)

    graphiques = []
    nets = [x.net_annuel for x in r.scenarios]
    bruts = [x.brut_annuel for x in r.scenarios]
    serie = nets if all(v is not None for v in nets) else bruts
    if len(r.scenarios) >= 2 and all(v is not None for v in serie):
        graphiques.append(
            Graphique(
                titre="La pension par mois selon l'âge de départ"
                + (" (net)" if serie is nets else " (brut)"),
                nature="colonnes",
                abscisses=tuple(f"{x.libelle} ({age_en_mots(*x.age)})" for x in r.scenarios),
                series=(Serie("Pension par mois", tuple(round(v / 12, 2) for v in serie)),),
                lecture="Chaque trimestre de plus réduit la décote, puis ouvre la surcote.",
            )
        )
    revenu = r.revenu_net_annuel if s.net_annuel is not None else None
    if revenu and s.net_annuel is not None:
        graphiques.append(
            Graphique(
                titre="Le revenu d'aujourd'hui et la pension retenue (net par mois)",
                nature="colonnes",
                abscisses=("Revenu actuel", "Pension retenue"),
                series=(Serie("Montant", (round(revenu / 12, 2), s.net_mensuel)),),
                lecture=f"L'écart est de {_mois(s.ecart_annuel)} par mois."
                if s.ecart_annuel and s.ecart_annuel > 0
                else "",
            )
        )

    hypotheses = _hypotheses(r)
    if r.besoin is not None:
        hypotheses.append(
            f"Besoin d'épargne : l'écart net comblé du départ jusqu'à {r.age_horizon} ans "
            f"({r.besoin.annees_a_couvrir} ans), capital consommé en entier, rendement de "
            f"{pct_fr(r.besoin.rendement_pct)} ; épargne versée en début de mois jusqu'au "
            "départ ; aucune fiscalité ni aucun frais de l'enveloppe."
        )
        if r.besoin.rendement_pct:
            hypotheses.append(MENTION_AMF_SIMULATION)

    if not jour_naissance_connu:
        hypotheses.insert(
            1,
            "Date de naissance au mois près : la pension prend effet le premier jour du "
            "mois qui suit l'âge atteint ; un assuré né le 1er du mois part un mois plus tôt.",
        )
    hypotheses += list(r.precisions)
    # Des notes de travail ; ce qui explique le calcul est dans `r.precisions`.
    internes = tuple(r.alertes) + tuple(f"Il manque {m}." for m in r.manques)
    avertissements = internes

    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(_lecture(r)),
        hypotheses=tuple(hypotheses),
        tableau=_tableau_scenarios(r),
        avertissements=avertissements,
        internes=internes,
        tableaux=tuple(tableaux),
        graphiques=tuple(graphiques),
    )


# --- La carrière déclarée, sans relevé ---


def presenter_projection_carriere(proj, *, jour_naissance_connu: bool = True) -> Presentation:
    """La présentation sans relevé (`projection_carriere`) : mêmes âges comparés, même détail par
    régime. Une estimation sur la carrière déclarée.
    """
    d = proj.depart_principal
    kpis = [
        Kpi("Départ retenu", f"{date_courte(d.date_depart)}, {age_en_mots(*d.age)}"),
        Kpi("Pension nette par mois", _mois(d.net_annuel), sens=HAUT),
        Kpi("Pension brute par mois", _mois(d.brut_annuel), sens=HAUT),
    ]
    if d.taux_remplacement_pct is not None:
        kpis.append(Kpi("Taux de remplacement", pct_fr(d.taux_remplacement_pct)))
    ecart = None if d.dernier_revenu_net is None else d.dernier_revenu_net - d.net_annuel
    if ecart is not None and ecart > 0:
        kpis.append(Kpi("Écart net par mois", _mois(ecart), sens=BAS))
    kpis.append(Kpi("Trimestres au départ", f"{d.trimestres} sur {d.trimestres_requis}"))

    ages = Tableau(
        titre="Les âges de départ comparés",
        colonnes=(
            "Départ", "Date d'effet", "Âge", "Trimestres", "Base brute par mois",
            "Complémentaire brute par mois", "Total brut par mois", "Total net par mois",
            "Taux de remplacement",
        ),
        lignes=tuple(
            (
                x.libelle + (" (retenu)" if i == proj.principal else ""),
                date_courte(x.date_depart),
                age_en_mots(*x.age),
                str(x.trimestres),
                _mois(x.base_brute),
                _mois(x.complementaire_brute) if x.complementaire_brute else "-",
                _mois(x.brut_annuel),
                _mois(x.net_annuel),
                pct_fr(x.taux_remplacement_pct) if x.taux_remplacement_pct is not None else "-",
            )
            for i, x in enumerate(proj.departs)
        ),
    )
    regimes = Tableau(
        titre="Les pensions par régime au départ retenu",
        colonnes=("Régime", "Points", "Valeur du point", "Coefficient", "Brut par mois", "Net par mois"),
        lignes=tuple(
            (
                P.NOMS_REGIMES_DECLARES.get(x.regime, x.regime),
                f"{round(x.points):,}".replace(",", " ") if x.points else "-",
                str(x.valeur_point).replace(".", ",") if x.valeur_point else "-",
                f"{x.coefficient:.4f}".replace(".", ","),
                _mois(x.brut_annuel),
                _mois(x.net_annuel),
            )
            for x in d.lignes
        ),
    )
    lecture = []
    f = d.formule_base
    if f and f.get("sam"):
        lecture.append(
            f"Pension de base du régime général : salaire annuel moyen de {eur(f['sam'])} x taux de "
            f"{pct_fr(f['taux_pct'])} x {f['trimestres_retenus']} / {f['trimestres_requis']} trimestres"
            + (f", majorée de {pct_fr(f['majoration_enfants_pct'])} pour enfants" if f.get("majoration_enfants_pct") else "")
            + f" = {eur(f['pension_annuelle'])} brut par an."
        )
    fp = d.formule_fonction_publique
    if fp:
        lecture.append(
            f"Pension de la fonction publique : traitement des six derniers mois de {eur(fp['traitement'])} "
            f"x 75 % x {fp['trimestres_retenus']} / {fp['trimestres_requis']} trimestres x "
            f"{str(fp['coefficient']).replace('.', ',')} = {eur(fp['pension_annuelle'])} brut par an."
        )
    if d.surcote_trimestres:
        lecture.append(f"Surcote de {d.surcote_trimestres} trimestres au départ retenu.")
    elif d.decote_trimestres:
        lecture.append(f"Décote de {d.decote_trimestres} trimestres au départ retenu.")

    graphiques = []
    if len(proj.departs) >= 2:
        graphiques.append(Graphique(
            titre="La pension par mois selon l'âge de départ (net)",
            nature="colonnes",
            abscisses=tuple(age_en_mots(*x.age) for x in proj.departs),
            series=(Serie("Pension par mois", tuple(x.net_annuel / 12 for x in proj.departs)),),
            lecture="Chaque trimestre de plus réduit la décote, puis ouvre la surcote.",
        ))
    hypotheses = list(proj.hypotheses) + [
        f"Âge légal et durée requise : {P.SOURCE_GENERATIONS}.",
        f"CSG, CRDS, CASA : {P.SOURCE_CSG_PENSIONS}.",
    ]
    if not jour_naissance_connu:
        hypotheses.insert(
            1,
            "Date de naissance au mois près : la pension prend effet le premier jour du "
            "mois qui suit l'âge atteint.",
        )
    internes = ("Retraite estimée sur la carrière déclarée : le relevé de carrière, une fois saisi, la remplace.",)
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=tuple(hypotheses),
        tableau=ages,
        avertissements=internes,
        internes=internes,
        tableaux=(regimes,),
        graphiques=tuple(graphiques),
    )


# --- Le rachat de trimestres ---

_TRANCHES_RACHAT = {1: "jusqu'à 75 % du plafond", 2: "de 75 % à 100 % du plafond", 3: "au-delà du plafond"}


def presenter_rachat(r) -> Presentation:
    """Le coût au barème, le gain de pension au départ retenu, l'économie d'impôt et la
    récupération (`retraite.rachat_trimestres`)."""
    c = r.cout
    option = "taux et durée d'assurance" if c.option == "taux_duree" else "taux seul"
    kpis = [Kpi("Coût du rachat", eur(r.cout_total), sens=BAS)]
    if r.gain_net_annuel is not None:
        kpis.append(Kpi("Gain de pension nette par mois", _mois(r.gain_net_annuel), sens=HAUT))
    if r.economie_impot is not None:
        kpis.append(Kpi("Économie d'impôt", eur(r.economie_impot), sens=HAUT))
        kpis.append(Kpi("Coût net d'impôt", eur(r.cout_net), sens=BAS))
    if r.annees_recuperation is not None:
        kpis.append(Kpi("Récupération", f"{str(r.annees_recuperation).replace('.', ',')} ans", sens=BAS))
    tableau = None if r.gain_net_annuel is None else Tableau(
        titre="Le rachat",
        colonnes=("", "Sans rachat", "Avec rachat"),
        lignes=(
            ("Trimestres au départ", str(r.trimestres_sans), str(r.trimestres_avec)),
            ("Décote (trimestres)", str(r.decote_sans), str(r.decote_avec)),
            ("Pension brute par mois", _mois(r.pension_brute_sans), _mois(r.pension_brute_avec)),
            ("Pension nette par mois", _mois(r.pension_nette_sans), _mois(r.pension_nette_avec)),
        ),
    )
    detail = Tableau(
        titre="Le coût au barème",
        colonnes=("", ""),
        lignes=(
            ("Âge à la demande", f"{c.age} ans"),
            ("Option", option),
            ("Moyenne des revenus", f"{eur(c.revenu_moyen)} ({_TRANCHES_RACHAT[c.tranche]})"),
            ("Coût d'un trimestre", eur(c.cout_par_trimestre)),
            ("Trimestres rachetés", str(r.trimestres)),
            ("Coût total", eur(r.cout_total)),
        ),
    )
    lecture = [
        f"{r.trimestres} trimestres rachetés ({option}) coûtent {eur(r.cout_total)} au barème, "
        f"soit {eur(c.cout_par_trimestre)} par trimestre à {c.age} ans."
    ]
    internes: tuple[str, ...] = ()
    if r.gain_net_annuel is None:
        internes = ("Le gain de pension se chiffre avec la carrière : année de début et revenu brut d'activité.",)
    else:
        lecture.append(
            f"Au départ du {date_courte(r.date_depart)} ({age_en_mots(*r.age_depart)}), {r.trimestres} trimestres "
            f"rachetés ({option}) font gagner {_mois(r.gain_net_annuel)} nets par mois."
        )
    if r.annees_recuperation is not None:
        lecture.append(
            f"Le coût net d'impôt de {eur(r.cout_net)} se récupère en {str(r.annees_recuperation).replace('.', ',')} ans de retraite."
        )
    elif r.gain_net_annuel is not None and r.gain_net_annuel <= 0:
        lecture.append("À ce départ, le rachat n'augmente pas la pension : le taux plein est déjà acquis.")
    return Presentation(
        kpis=tuple(kpis), lecture=tuple(lecture), hypotheses=r.hypotheses,
        tableau=tableau or detail, tableaux=(detail,) if tableau else (),
        avertissements=internes, internes=internes,
    )
