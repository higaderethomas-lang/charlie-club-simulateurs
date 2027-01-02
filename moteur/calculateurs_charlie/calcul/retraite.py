"""Retraite : le diagnostic et le rachat de trimestres."""

from __future__ import annotations

from datetime import date

from calculateurs_charlie.boite_a_outils.presentation import Presentation
from calculateurs_charlie.boite_a_outils.presentation_retraite import (
    presenter_diagnostic_retraite,
    presenter_projection_carriere,
    presenter_rachat,
)
from calculateurs_charlie.calcul.saisie import (
    CalculRefuse,
    lire_booleen,
    lire_entier,
    lire_nombre,
    lire_texte,
    parts_du_foyer,
    refus_nomme,
)
from calculateurs_charlie.horloge import aujourd_hui
from calculateurs_charlie.retraite.diagnostic import _territoire, annee_de_bareme, diagnostiquer
from calculateurs_charlie.retraite.prelevements import taux_sur_pension
from calculateurs_charlie.retraite.projection_carriere import Periode, projeter_simulateur
from calculateurs_charlie.retraite.rachat_trimestres import RACHAT_TRIMESTRES_MAX, simuler_rachat


def calcul_diagnostic_retraite(p: dict) -> Presentation:
    """Les âges de départ comparés, à partir du relevé ou de la carrière déclarée."""
    annee = lire_entier(p, "annee_naissance")
    mois = lire_entier(p, "mois_naissance")
    manquants = []
    if annee is None:
        manquants.append("l'année de naissance")
    if mois is None:
        manquants.append("le mois de naissance")
    if manquants:
        raise refus_nomme(manquants, "")
    jour = aujourd_hui()
    if not 1 <= mois <= 12:
        raise CalculRefuse("Le mois de naissance va de 1 à 12.")
    if annee < 1955 or annee > jour.year:
        raise CalculRefuse("Diagnostic réservé aux personnes nées depuis 1955.")
    mois_depart = lire_entier(p, "mois_depart_envisage") or 0
    if not 0 <= mois_depart <= 11:
        raise CalculRefuse("Le mois de l'âge de départ envisagé va de 0 à 11.")
    for cle, libelle in (
        ("trimestres_acquis", "Les trimestres acquis"),
        ("trimestres_regime", "Les trimestres au régime de base"),
        ("trimestres_cotises", "Les trimestres cotisés"),
        ("enfants_eleves", "Le nombre d'enfants"),
        ("points_c2p", "Les points du compte professionnel de prévention"),
        ("trimestres_cotises_handicap", "Les trimestres cotisés en situation de handicap"),
    ):
        v = lire_entier(p, cle)
        if v is not None and v < 0:
            raise CalculRefuse(f"{libelle} ne peut pas être négatif.")
    taux_incapacite = lire_nombre(p, "taux_incapacite_pct")
    if taux_incapacite is not None and not 0 <= taux_incapacite <= 100:
        raise CalculRefuse("Le taux d'incapacité permanente va de 0 à 100 %.")
    derive = lire_nombre(p, "derive_regimes_pct")
    if derive is not None and not 0 <= derive < 100:
        raise CalculRefuse("La dérive des régimes va de 0 à moins de 100 % par an.")
    liquidation = {
        "taux_incapacite_pct": taux_incapacite,
        "points_c2p": lire_entier(p, "points_c2p"),
        "inaptitude_reconnue": lire_booleen(p, "inaptitude_reconnue"),
        "handicap_50_pct": lire_booleen(p, "handicap_50_pct"),
        "trimestres_cotises_handicap": lire_entier(p, "trimestres_cotises_handicap"),
        "derive_regimes_pct": derive,
    }
    statut = lire_texte(p, "statut") or "salarie"
    if statut == "fonctionnaire" or (
        lire_entier(p, "trimestres_acquis") is None
        and lire_entier(p, "annee_debut_activite") is not None
    ):
        # Sans relevé, la carrière déclarée se projette ; les trimestres d'un relevé priment.
        manquants = []
        if lire_entier(p, "annee_debut_activite") is None:
            manquants.append("l'année de début de l'activité")
        if statut == "fonctionnaire" and lire_nombre(p, "traitement_indiciaire_annuel") is None:
            manquants.append("le traitement indiciaire brut annuel")
        elif statut != "fonctionnaire" and lire_nombre(p, "revenu_brut_annuel") is None:
            manquants.append("le revenu d'activité brut annuel")
        if manquants:
            raise refus_nomme(manquants, "")
        valeurs = {
            "statut": statut,
            **{
                c: lire_entier(p, c)
                for c in (
                    "annee_debut_activite",
                    "mois_debut_activite",
                    "annee_debut_anterieure",
                    "annee_fin_anterieure",
                    "enfants_eleves",
                    "age_depart_envisage",
                )
            },
            "mois_depart_envisage": mois_depart,
            **{
                c: lire_nombre(p, c)
                for c in (
                    "revenu_debut_activite",
                    "evolution_revenu_pct",
                    "traitement_indiciaire_annuel",
                    "revenu_brut_annuel",
                    "revenu_net_annuel",
                    "revenu_debut_anterieur",
                    "revenu_fin_anterieur",
                    "revenu_fiscal_reference",
                    "nombre_parts",
                    "primes_annuelles",
                )
            },
            **{
                c: lire_texte(p, c)
                for c in (
                    "section_liberale",
                    "categorie_fonction_publique",
                    "statut_anterieur",
                    "section_anterieure",
                    "domicile",
                )
            },
            "mere": lire_booleen(p, "mere") is True,
            **liquidation,
        }
        proj = projeter_simulateur(valeurs, naissance=date(annee, mois, 2), jour=jour)
        if proj is None:
            raise CalculRefuse(
                "La carrière déclarée ne se projette pas : un revenu au moins est nécessaire."
            )
        return presenter_projection_carriere(proj, jour_naissance_connu=False)
    activite = lire_booleen(p, "activite_jusqu_au_depart")
    horizon = lire_entier(p, "age_horizon")
    rendement = lire_nombre(p, "rendement_pct")
    # Le jour de naissance n'est pas demandé : le 2 du mois est le cas général, un assuré né le
    # 1er part un mois plus tôt.
    r = diagnostiquer(
        naissance=date(annee, mois, 2),
        jour=jour,
        statut=statut,
        trimestres_acquis=lire_entier(p, "trimestres_acquis"),
        annee_trimestres=lire_entier(p, "annee_trimestres"),
        trimestres_regime=lire_entier(p, "trimestres_regime"),
        trimestres_cotises=lire_entier(p, "trimestres_cotises"),
        activite_jusqu_au_depart=True if activite is None else activite,
        sam=lire_nombre(p, "sam"),
        estimer_sam_par_revenu=lire_booleen(p, "estimer_sam") is True,
        revenu_brut_annuel=lire_nombre(p, "revenu_brut_annuel"),
        revenu_net_annuel=lire_nombre(p, "revenu_net_annuel"),
        points_agirc_arrco=lire_nombre(p, "points_agirc_arrco"),
        points_rci=lire_nombre(p, "points_rci"),
        points_cnavpl=lire_nombre(p, "points_cnavpl"),
        section=lire_texte(p, "section_liberale"),
        points_section=lire_nombre(p, "points_section"),
        points_section_asv=lire_nombre(p, "points_section_asv"),
        enfants=lire_entier(p, "enfants_eleves"),
        age_depart_envisage=lire_entier(p, "age_depart_envisage"),
        mois_depart_envisage=mois_depart,
        rfr=lire_nombre(p, "revenu_fiscal_reference"),
        nombre_parts=lire_nombre(p, "nombre_parts"),
        domicile=lire_texte(p, "domicile"),
        pension_estimee_releve=lire_nombre(p, "pension_estimee_releve"),
        ressources_conjoint=lire_nombre(p, "ressources_conjoint"),
        **liquidation,
        **({"age_horizon": horizon} if horizon is not None else {}),
        **({"rendement_pct": rendement} if rendement is not None else {}),
    )
    if r is None:
        raise CalculRefuse(
            "Le statut choisi n'est pas couvert, ou la date de naissance n'est pas lisible."
        )
    return presenter_diagnostic_retraite(r, jour_naissance_connu=False)


def calcul_rachat_trimestres(p: dict) -> Presentation:
    """Le coût d'un rachat de trimestres, le gain de pension et le délai de récupération."""
    annee, mois = lire_entier(p, "annee_naissance"), lire_entier(p, "mois_naissance")
    n = lire_entier(p, "trimestres_rachetes")
    manquants = [
        libelle
        for valeur, libelle in (
            (annee, "l'année de naissance"),
            (mois, "le mois de naissance"),
            (n, "le nombre de trimestres à racheter"),
        )
        if valeur is None
    ]
    if manquants:
        raise refus_nomme(manquants, "")
    if not 1 <= n <= RACHAT_TRIMESTRES_MAX:
        raise CalculRefuse(f"Un rachat porte sur 1 à {RACHAT_TRIMESTRES_MAX} trimestres.")
    if not 1 <= mois <= 12:
        raise CalculRefuse("Le mois de naissance va de 1 à 12.")
    jour = aujourd_hui()
    statut = lire_texte(p, "statut") or "salarie"
    brut = lire_nombre(p, "revenu_brut_annuel")
    annee_debut = lire_entier(p, "annee_debut_activite")
    # Sans carrière déclarée, le coût et l'économie d'impôt se donnent seuls.
    periodes = (
        [
            Periode(
                statut,
                date(annee_debut, lire_entier(p, "mois_debut_activite") or 1, 1),
                None,
                lire_nombre(p, "revenu_debut_activite"),
                brut,
            )
        ]
        if annee_debut is not None and brut is not None
        else []
    )
    bareme = annee_de_bareme(jour)
    parts, situation = parts_du_foyer(p)
    age = lire_entier(p, "age_depart_envisage")
    r = simuler_rachat(
        trimestres=n,
        option=lire_texte(p, "option_rachat") or "taux_seul",
        revenu_moyen=lire_nombre(p, "revenu_moyen") or brut or 0.0,
        jour=jour,
        naissance=date(annee, mois, 2),
        projection_kwargs={
            "periodes": periodes,
            "annee_bareme": bareme,
            "taux": taux_sur_pension(
                rfr=lire_nombre(p, "revenu_fiscal_reference"),
                nombre_parts=parts,
                annee=jour.year,
                territoire=_territoire(lire_texte(p, "domicile")),
            ),
            "evolution_pct": lire_nombre(p, "evolution_revenu_pct") or 0.0,
            "enfants": lire_entier(p, "enfants_eleves"),
            "mere": lire_booleen(p, "mere") is True,
            "age_envisage": None if age is None else (age, 0),
            "revenu_net_actuel": lire_nombre(p, "revenu_net_annuel"),
            "revenu_brut_actuel": brut,
        },
        revenu_imposable=lire_nombre(p, "revenu_imposable"),
        nombre_parts=parts,
        situation=situation,
        annee_revenus=jour.year - 1,
        domicile=lire_texte(p, "domicile"),
    )
    if r is None:
        raise CalculRefuse("Le rachat se demande de 20 à 66 ans (barème des demandes de l'année).")
    return presenter_rachat(r)
