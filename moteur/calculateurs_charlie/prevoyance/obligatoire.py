"""Ce que les régimes OBLIGATOIRES versent, par statut, au barème de l'année.

Une fonction par statut, qui rend les mêmes trois blocs :
- l'arrêt de travail, en tranches de jours (le régime de base, l'employeur à part) ;
- l'invalidité, en pension annuelle brute (totale, et partielle quand le régime la distingue) ;
- le décès, en capitaux et en droits des survivants (réversion, allocation veuvage, rentes
  de la caisse).

Les montants des tranches d'arrêt sont NETS de CSG et de CRDS (ils se comparent au revenu
net) ; une pension d'invalidité est brute, son net se calcule avec le taux de CSG du foyer
(`taux_prelevements_pension`). Rien n'est supposé : une base absente (revenu, points)
retire sa part et l'écrit dans `manques`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from calculateurs_charlie.prevoyance import parametres as P
from calculateurs_charlie.prevoyance.periodes import Tranche
from calculateurs_charlie.texte.normalisation import sans_diacritiques

STATUTS = (
    "salarie",
    "dirigeant_assimile",
    "fonctionnaire",
    "independant",
    "profession_liberale",
    "sans_activite",
)
LIBELLES_STATUT = {
    "salarie": "salarié du privé (régime général)",
    "dirigeant_assimile": "dirigeant assimilé salarié (président de SAS, gérant minoritaire de SARL)",
    "fonctionnaire": "fonctionnaire titulaire",
    "independant": "artisan, commerçant ou gérant majoritaire (Sécurité sociale des indépendants)",
    "profession_liberale": "profession libérale réglementée (CNAVPL et sa section)",
    "sans_activite": "sans activité professionnelle ou retraité",
}
CAISSES = (
    "carmf", "carpimko", "cavec", "cipav", "carpv", "cavom", "cavp", "cprn",
    "carcdsf_dentiste", "carcdsf_sage_femme", "cnbf", "autre_section",
)
LIBELLES_CAISSE = {
    "carmf": "CARMF (médecins)",
    "carpimko": "CARPIMKO (auxiliaires médicaux)",
    "cavec": "CAVEC (experts-comptables et commissaires aux comptes)",
    "cipav": "CIPAV",
    "carpv": "CARPV (vétérinaires)",
    "cavom": "CAVOM (officiers ministériels)",
    "cavp": "CAVP (pharmaciens)",
    "cprn": "CPRN (notaires)",
    "carcdsf_dentiste": "CARCDSF (chirurgiens-dentistes)",
    "carcdsf_sage_femme": "CARCDSF (sages-femmes)",
    "cnbf": "CNBF (avocats)",
    "autre_section": "autre section",
}
SITUATIONS_COUPLE = ("seul", "marie", "pacse", "concubin")
# LA CAUSE DE L'ARRÊT ET DE L'INVALIDITÉ : la maladie ordinaire par défaut ; l'affection de
# longue durée allonge les indemnités (congé de longue maladie d'un fonctionnaire) ; l'accident
# du travail et la maladie professionnelle ont leurs propres indemnités, leur rente d'incapacité
# et leurs rentes aux ayants droit (accident de service d'un fonctionnaire). Un indépendant ou
# un libéral n'a pas de couverture propre des accidents du travail : la maladie ordinaire
# s'applique, et c'est dit.
CAUSES_ARRET = ("maladie", "affection_longue_duree", "accident_travail")
LIBELLES_CAUSE = {
    "maladie": "maladie ordinaire",
    "affection_longue_duree": "affection de longue durée",
    "accident_travail": "accident du travail ou maladie professionnelle",
}
# La fonction publique d'un fonctionnaire titulaire : l'État (code des pensions civiles et
# militaires), la territoriale et l'hospitalière (CNRACL).
FONCTIONS_PUBLIQUES = ("etat", "territoriale", "hospitaliere")
LIBELLES_FONCTION = {
    "etat": "fonction publique de l'État",
    "territoriale": "fonction publique territoriale (CNRACL)",
    "hospitaliere": "fonction publique hospitalière (CNRACL)",
}


@dataclass(frozen=True)
class DroitsArret:
    obligatoire: tuple[Tranche, ...]
    employeur: tuple[Tranche, ...]
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class DroitsInvalidite:
    totale_annuelle: float | None
    partielle_annuelle: float | None
    notes: tuple[str, ...] = ()
    # Une rente d'accident du travail est exonérée de CSG, de CRDS et d'impôt : son net est
    # son brut.
    exoneree: bool = False
    # LA PERTE TOTALE ET IRRÉVERSIBLE D'AUTONOMIE : la pension de 3e catégorie du régime
    # général, celle de la 2e majorée pour tierce personne (art. L341-4 et L355-1 CSS). None :
    # le régime ne la distingue pas de l'invalidité totale (elle en vaut alors au moins le
    # montant).
    ptia_annuelle: float | None = None


@dataclass(frozen=True)
class Capital:
    libelle: str
    montant: float


@dataclass(frozen=True)
class RenteSurvivant:
    """Une rente servie aux survivants, et à quelles conditions elle court."""

    libelle: str
    annuelle: float
    # Qui la reçoit : "conjoint_55" (le conjoint marié, à partir de 55 ans), "conjoint_55_ou_2_enfants"
    # (Agirc-Arrco), "veuvage" (le conjoint marié de moins de 55 ans, deux ans au plus),
    # "conjoint" (sans condition d'âge), "enfants" (tant qu'ils sont à charge).
    regle: str
    marie_seulement: bool = True
    plafond_ressources_annuel: float | None = None
    # L'âge où la rente cesse : celui du conjoint (« conjoint ») ou de CHAQUE enfant
    # (« enfants »). None : toute la durée.
    age_fin: int | None = None
    # L'âge où la rente d'un enfant qui poursuit ses études cesse (« 25 ans s'il étudie »),
    # quand le texte de la caisse le prévoit ; joue sous l'hypothèse d'études du diagnostic.
    age_fin_etudes: int | None = None


@dataclass(frozen=True)
class DroitsDeces:
    capitaux: tuple[Capital, ...]
    rentes: tuple[RenteSurvivant, ...]
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Droits:
    arret: DroitsArret | None
    invalidite: DroitsInvalidite | None
    deces: DroitsDeces
    manques: tuple[str, ...] = ()
    hypotheses: tuple[str, ...] = ()


def _net(montant_brut: float, jour: date) -> float:
    return montant_brut * (1 - P.prelevements_ij_pct(jour) / 100)


def _jour_net(revenu_net_annuel: float) -> float:
    return revenu_net_annuel / 365


# --- Salarié, dirigeant assimilé ------------------------------------------------------------


def ij_regime_general_brute(revenu_brut_annuel: float, jour: date) -> tuple[float, bool] | None:
    """L'indemnité journalière brute d'un salarié et si le plafond joue, ou None (Smic du
    jour non chargé). Salaire journalier de base : trois mois de brut divisés par 91,25 ;
    plafond : 1,4 Smic mensuel par mois, soit 4,2 Smic sur 91,25 jours."""
    # Le Smic du dernier jour du mois qui précède l'arrêt (art. R323-4) ; à défaut, celui du jour.
    veille = jour.replace(day=1) - timedelta(days=1)
    smic = P.en_vigueur(P.SMIC_MENSUEL, veille) or P.en_vigueur(P.SMIC_MENSUEL, jour)
    if smic is None:
        return None
    r = P.IJ_REGIME_GENERAL
    sjb = revenu_brut_annuel / 4 / 91.25
    plafond = r.plafond_en_smic * smic * 3 / 91.25
    retenu = min(sjb, plafond)
    return round(retenu * r.taux_pct / 100, 2), sjb > plafond


def _invalidite_rg(revenu_moyen: float | None, revenu_brut: float | None, annee: int, jour: date) -> tuple[DroitsInvalidite | None, list[str], list[str]]:
    manques, hyp = [], []
    bareme = P.en_vigueur_objet(P.INVALIDITE_REGIME_GENERAL, jour)
    plafond = P.pass_annuel(annee)
    if bareme is None or plafond is None:
        return None, manques, hyp
    if revenu_moyen is not None and revenu_moyen > 0:
        sam = min(revenu_moyen, plafond)
    elif revenu_brut is not None and revenu_brut > 0:
        sam = min(revenu_brut, plafond)
        hyp.append(
            "Pension d'invalidité estimée sur le revenu brut actuel, plafonné, pris pour le "
            "salaire annuel moyen des dix meilleures années (le relevé de carrière le donne)."
        )
    else:
        manques.append("le revenu brut, qui fixe la pension d'invalidité")
        return DroitsInvalidite(None, None, ()), manques, hyp

    def borne(pct: float, maximum: float) -> float:
        return round(min(max(sam * pct / 100, bareme.minimum_mensuel * 12), maximum * 12), 2)

    notes = (
        f"Invalidité de 2e catégorie (incapacité d'exercer toute activité) : "
        f"{bareme.categorie_2_pct:g} % du salaire annuel moyen ; 1re catégorie (activité "
        f"réduite possible) : {bareme.categorie_1_pct:g} %. La 3e catégorie ajoute "
        f"{_eur(bareme.tierce_personne_mensuelle)} par mois pour l'assistance d'une tierce personne.",
    )
    return (
        DroitsInvalidite(
            totale_annuelle=borne(bareme.categorie_2_pct, bareme.maximum_2_mensuel),
            partielle_annuelle=borne(bareme.categorie_1_pct, bareme.maximum_1_mensuel),
            notes=notes,
            ptia_annuelle=round(
                borne(bareme.categorie_2_pct, bareme.maximum_2_mensuel) + bareme.tierce_personne_mensuelle * 12, 2
            ),
        ),
        manques,
        hyp,
    )


def _maintien_employeur(ij: list[Tranche], debut: int, j1: int, j2: int, salaire_jour: float) -> list[Tranche]:
    """Le complément de l'employeur : 90 % puis 66,66 % du salaire, sous déduction des
    indemnités du jour, découpé partout où l'indemnité change."""
    m = P.MAINTIEN_EMPLOYEUR
    paliers = ((debut, debut + j1 - 1, m.taux_1_pct), (debut + j1, debut + j1 + j2 - 1, m.taux_2_pct))
    sortie = []
    for du, au, taux in paliers:
        coupes = sorted({du} | {t.du_jour for t in ij if du < t.du_jour <= au} | {t.au_jour + 1 for t in ij if du < t.au_jour + 1 <= au})
        for i, d in enumerate(coupes):
            f = coupes[i + 1] - 1 if i + 1 < len(coupes) else au
            verse = sum(t.par_jour for t in ij if t.couvre(d))
            sortie.append(Tranche(d, f, round(max(salaire_jour * taux / 100 - verse, 0.0), 2)))
    return sortie


def ij_accident_travail(revenu_brut_annuel: float, annee: int, jour: date) -> tuple[float, float, bool] | None:
    """(indemnité brute du 1er au 28e jour, à partir du 29e, plafond atteint) d'un accident
    du travail, ou None (plafond de l'année non chargé)."""
    a = P.IJ_ACCIDENT_TRAVAIL
    plafond_pass = P.pass_annuel(annee)
    pct = P.en_vigueur(P.PLAFOND_SJR_AT_PCT_PASS, jour)
    if plafond_pass is None or pct is None:
        return None
    sjr = revenu_brut_annuel / 12 / a.diviseur_mensuel
    plafond = plafond_pass * pct / 100
    retenu = min(sjr, plafond)
    net = sjr * (1 - a.forfait_net_pct / 100)
    return (
        round(min(retenu * a.taux_1_pct / 100, net), 2),
        round(min(retenu * a.taux_2_pct / 100, net), 2),
        sjr > plafond,
    )


def salaire_utile_at(salaire_annuel: float, jour: date) -> float | None:
    """Le salaire annuel des rentes d'accident du travail : porté au minimum, compté en
    entier jusqu'à deux fois ce minimum, pour un tiers de deux à huit fois."""
    r = P.en_vigueur_objet(P.RENTE_INCAPACITE, jour)
    if r is None:
        return None
    mini = r.salaire_minimum
    s = max(salaire_annuel, mini)
    return round(min(s, 2 * mini) + max(min(s, 8 * mini) - 2 * mini, 0.0) / 3, 2)


def taux_utile(taux_incapacite_pct: float) -> float:
    """La moitié du taux jusqu'à 50 %, une fois et demie au-delà."""
    t = min(max(taux_incapacite_pct, 0.0), 100.0)
    return t / 2 if t <= 50 else 25 + (t - 50) * 1.5


def _invalidite_at(revenu_brut, taux_incapacite_pct, jour) -> tuple[DroitsInvalidite | None, list[str], list[str]]:
    manques, hyp = [], []
    r = P.en_vigueur_objet(P.RENTE_INCAPACITE, jour)
    if r is None:
        return None, manques, hyp
    if not revenu_brut:
        manques.append("le salaire brut, qui fixe la rente d'incapacité permanente")
        return DroitsInvalidite(None, None, (), exoneree=True), manques, hyp
    taux = 100.0 if taux_incapacite_pct is None else float(taux_incapacite_pct)
    if taux_incapacite_pct is None:
        hyp.append(
            "Accident du travail : rente d'incapacité permanente comptée pour une incapacité "
            "de 100 % (le taux fixé par la caisse se saisit)."
        )
    utile = salaire_utile_at(revenu_brut, jour)
    if taux < r.taux_minimum_rente_pct:
        return (
            DroitsInvalidite(None, None, (
                f"Incapacité permanente de {taux:g} %, sous 10 % : une indemnité en capital "
                "(de 483,38 € à 4 833,18 € depuis le 1er avril 2026), pas de rente.",
            ), exoneree=True),
            manques,
            hyp,
        )
    rente = round(utile * taux_utile(taux) / 100, 2)
    notes = (
        f"Rente d'incapacité permanente (accident du travail) : salaire annuel retenu de "
        f"{_eur(utile)}, taux d'incapacité de {taux:g} % (taux utile de "
        f"{taux_utile(taux):g} %), exonérée de CSG, de CRDS et d'impôt. Pour un état "
        "consolidé à partir du 1er novembre 2026, une part liée au déficit fonctionnel s'ajoute, "
        "selon un barème de points : elle n'est pas comptée ici (service-public F14840).",
    )
    return DroitsInvalidite(rente, None, notes, exoneree=True), manques, hyp


def _rentes_at(revenu_brut, jour) -> tuple[RenteSurvivant, ...]:
    """Les rentes aux ayants droit d'un salarié décédé d'un accident du travail."""
    if not revenu_brut:
        return ()
    utile = salaire_utile_at(revenu_brut, jour)
    if utile is None:
        return ()
    return (
        RenteSurvivant("Rente au conjoint (accident du travail)", round(utile * P.RENTE_AT_CONJOINT_PCT / 100, 2),
                       "at_conjoint", marie_seulement=False),
        RenteSurvivant("Rentes d'orphelin (accident du travail)", utile, "at_enfants", marie_seulement=False,
                       age_fin=P.RENTE_AT_AGE_FIN_ENFANT),
    )


def _salarie(*, assimile: bool, annee, jour, revenu_brut_annuel, revenu_net_annuel,
             revenu_moyen_invalidite, anciennete_ans, enfants_a_charge, cause="maladie",
             taux_incapacite_pct=None, **_) -> Droits:
    manques, hyp, notes = [], [], []
    r = P.IJ_REGIME_GENERAL
    at = cause == "accident_travail"
    obligatoire: list[Tranche] = []
    employeur: list[Tranche] = []
    if revenu_brut_annuel is not None and revenu_brut_annuel > 0:
        if at:
            ij = ij_accident_travail(revenu_brut_annuel, annee, jour)
            if ij is not None:
                a = P.IJ_ACCIDENT_TRAVAIL
                b1, b2, plafonnee = ij
                n1, n2 = round(_net(b1, jour), 2), round(_net(b2, jour), 2)
                obligatoire += [Tranche(1, a.jours_taux_1, n1), Tranche(a.jours_taux_1 + 1, P.HORIZON_ARRET_JOURS, n2)]
                notes.append(
                    f"Accident du travail ou maladie professionnelle : indemnités sans carence, "
                    f"dès le lendemain de l'accident, {_eur2(b1)} brut par jour ({_eur2(n1)} net) "
                    f"jusqu'au {a.jours_taux_1}e jour, {_eur2(b2)} ({_eur2(n2)} net) ensuite, "
                    "jusqu'à la guérison ou la consolidation ; le jour de l'accident est payé "
                    "par l'employeur"
                    + (" ; le salaire retenu est plafonné." if plafonnee else ".")
                )
                if jour < date(2026, 11, 1):
                    notes.append(
                        "Pour un accident survenu à partir du 1er novembre 2026, le salaire "
                        "journalier retenu est plafonné à 0,226 % du plafond annuel de la "
                        "sécurité sociale (décret n° 2026-909) : les indemnités d'un haut "
                        "salaire baissent, le complément de l'employeur monte."
                    )
                if jour >= date(2027, 1, 1):
                    notes.append("Accident survenu depuis le 1er janvier 2027 : indemnités servies quatre ans au plus.")
        else:
            ij = ij_regime_general_brute(revenu_brut_annuel, jour)
            if ij is not None:
                brute, plafonnee = ij
                nette = round(_net(brute, jour), 2)
                # 360 INDEMNITÉS (R323-1), servies à partir du 4e jour : jusqu'au 363e jour.
                # L'affection de longue durée court trois ans de date à date.
                fin = (
                    P.DUREE_IJ_ALD_JOURS if cause == "affection_longue_duree"
                    else r.carence_jours + r.duree_jours
                )
                obligatoire.append(Tranche(r.carence_jours + 1, fin, nette))
                notes.append(
                    f"Indemnités journalières de la sécurité sociale : {_eur2(brute)} brut par jour "
                    f"({_eur2(nette)} net), du {r.carence_jours + 1}e au {fin}e jour"
                    + (" ; le salaire retenu est plafonné à 1,4 Smic." if plafonnee else ".")
                )
                if cause == "affection_longue_duree":
                    notes.append(
                        "Affection de longue durée exonérante : indemnités pendant trois ans, "
                        "carence retenue au seul premier arrêt sur trois ans. Une affection de "
                        "longue durée non exonérante est indemnisée un an au plus pour les arrêts "
                        "prescrits depuis le 15 octobre 2026."
                    )
        if obligatoire and not assimile and revenu_net_annuel:
            m = P.MAINTIEN_EMPLOYEUR
            if anciennete_ans is None:
                manques.append("l'ancienneté chez l'employeur, qui ouvre le maintien de salaire")
            elif anciennete_ans >= m.anciennete_min_ans:
                j1, j2 = m.durees_pour(anciennete_ans)
                d1 = 1 if at else m.carence_jours + 1
                employeur = _maintien_employeur(obligatoire, d1, j1, j2, _jour_net(revenu_net_annuel))
                notes.append(
                    f"Maintien de salaire par l'employeur (ancienneté de {anciennete_ans} an"
                    f"{'s' if anciennete_ans > 1 else ''}) : 90 % pendant {j1} jours puis "
                    f"66,66 % pendant {j2} jours, à partir du {_ordinal(d1)} jour"
                    + (" (aucune carence après un accident du travail)" if at else "")
                    + ", indemnités journalières comprises. Une convention collective peut faire mieux."
                )
                hyp.append(
                    "Le maintien de salaire, exprimé sur le salaire brut, est rapporté au "
                    "salaire net au même pourcentage."
                )
            else:
                notes.append("Moins d'un an d'ancienneté : pas de maintien de salaire légal par l'employeur.")
        elif obligatoire and assimile:
            notes.append(
                "Un mandataire social sans contrat de travail n'a pas de maintien de salaire "
                "légal : seules les indemnités de la sécurité sociale courent."
            )
    elif assimile:
        manques.append(
            "la rémunération du mandat : sans rémunération (dividendes seuls), le dirigeant "
            "n'acquiert aucune indemnité journalière"
        )
    else:
        manques.append("le salaire brut, qui fixe les indemnités journalières")
    notes.append(
        "Arrêts de travail prescrits pour 31 jours au plus, prolongés par 62 jours au plus, "
        "depuis le 1er septembre 2026 (loi n° 2025-1403, art. 81) : la durée d'indemnisation "
        "n'est pas changée."
    )

    if at:
        invalidite, m2, h2 = _invalidite_at(revenu_brut_annuel, taux_incapacite_pct, jour)
    else:
        invalidite, m2, h2 = _invalidite_rg(revenu_moyen_invalidite, revenu_brut_annuel, annee, jour)
    manques += m2
    hyp += h2

    capital = P.en_vigueur(P.CAPITAL_DECES_REGIME_GENERAL, jour)
    capitaux = (Capital("Capital décès de la sécurité sociale", capital),) if capital else ()
    rentes = list(_rentes_regime_general(jour))
    notes_deces = ()
    if at:
        rentes += list(_rentes_at(revenu_brut_annuel, jour))
        notes_deces = (
            "Décès dû à un accident du travail : rente de 40 % du salaire annuel au conjoint, "
            "au partenaire de Pacs ou au concubin (60 % à partir de 55 ans), de 25 % par enfant "
            "pour les deux premiers et 20 % au-delà jusqu'à 20 ans, 85 % au plus en tout ; "
            "exonérées d'impôt et de prélèvements ; frais funéraires remboursés jusqu'à "
            "2 003 € ; le capital décès s'y ajoute.",
        )
    return Droits(
        arret=DroitsArret(tuple(obligatoire), tuple(employeur), tuple(notes)),
        invalidite=invalidite,
        deces=DroitsDeces(capitaux, tuple(rentes), notes_deces),
        manques=tuple(manques),
        hypotheses=tuple(hyp),
    )


def _ordinal(n: int) -> str:
    return "1er" if n == 1 else f"{n}e"


def _rentes_regime_general(jour: date) -> tuple[RenteSurvivant, ...]:
    """L'allocation veuvage ; la réversion s'ajoute à part."""
    v = P.en_vigueur_objet(P.VEUVAGE, jour)
    if v is None:
        return ()
    return (
        RenteSurvivant(
            "Allocation veuvage",
            round(v.mensuel * 12, 2),
            "veuvage",
            plafond_ressources_annuel=round(v.plafond_trimestriel * 4, 2),
        ),
    )


# --- Fonctionnaire ----------------------------------------------------------------------------


def trimestres_requis(annee_naissance: int | None) -> int | None:
    """Les trimestres du taux plein de la génération, ceux du moteur retraite."""
    if annee_naissance is None:
        return None
    from calculateurs_charlie.retraite.regime_general import generation_de

    gen = generation_de(date(annee_naissance, 7, 1))
    return None if gen is None else gen.trimestres_requis


def pension_fp_acquise(traitement: float | None, trimestres: int | None, annee_naissance: int | None) -> float | None:
    """Dernier traitement x 75 % x trimestres liquidables / trimestres du taux plein."""
    requis = trimestres_requis(annee_naissance)
    if not traitement or not trimestres or not requis:
        return None
    return round(traitement * P.TAUX_PENSION_FP_PCT / 100 * min(trimestres / requis, 1.0), 2)


def _fonctionnaire(*, revenu_net_annuel, revenu_brut_annuel, enfants_a_charge, jour, cause="maladie",
                   fonction_publique=None, traitement_indiciaire_brut_annuel=None,
                   trimestres_acquis=None, annee_naissance=None, taux_incapacite_pct=None, **_) -> Droits:
    f = P.FONCTIONNAIRE
    manques, notes, hyp = [], [], []
    fonction = fonction_publique if fonction_publique in FONCTIONS_PUBLIQUES else None
    if fonction is None:
        manques.append(
            "la fonction publique (État, territoriale, hospitalière) : les règles les moins "
            "favorables des trois sont retenues"
        )
    traitement = traitement_indiciaire_brut_annuel
    part = 1.0
    if traitement and revenu_brut_annuel:
        part = min(float(traitement) / float(revenu_brut_annuel), 1.0)
    obligatoire: list[Tranche] = []
    if revenu_net_annuel:
        j = _jour_net(revenu_net_annuel)

        def verse(pct_traitement: float, pct_primes: float) -> float:
            return round(j * (part * pct_traitement + (1 - part) * pct_primes) / 100, 2)

        if cause == "affection_longue_duree":
            clm = P.CONGE_LONGUE_MALADIE[fonction or "territoriale"]
            obligatoire.append(Tranche(1, clm.plein_jours, verse(100.0, clm.plein_primes_pct)))
            obligatoire.append(Tranche(clm.plein_jours + 1, clm.plein_jours + clm.reduit_jours, verse(clm.reduit_pct, clm.reduit_primes_pct)))
            notes.append(
                f"Congé de longue maladie, sans jour de carence : traitement à 100 % un an puis "
                f"{clm.reduit_pct:g} % deux ans"
                + (" (primes à 33 % puis 60 %)" if fonction == "etat" else "")
                + ". Congé de longue durée (cancer, maladie mentale, tuberculose, poliomyélite, "
                "déficit immunitaire grave) : 100 % trois ans puis 50 % deux ans."
            )
        elif cause == "accident_travail":
            obligatoire.append(Tranche(1, P.HORIZON_ARRET_JOURS, verse(100.0, 0.0)))
            notes.append(
                "Accident de service ou maladie professionnelle (congé pour invalidité "
                "temporaire imputable au service) : tout le traitement, sans durée maximale, "
                "jusqu'à la reprise ou la retraite pour invalidité."
            )
        else:
            obligatoire.append(Tranche(f.carence_jours + 1, f.plein_jours, verse(f.plein_pct, f.plein_pct)))
            obligatoire.append(Tranche(f.plein_jours + 1, f.plein_jours + f.demi_jours, verse(f.demi_pct, f.demi_pct)))
            notes.append(
                "Congé de maladie ordinaire (les trois fonctions publiques) : un jour de "
                "carence, 90 % du traitement pendant trois mois, puis 50 % pendant neuf mois."
            )
        if part < 1.0:
            hyp.append(
                f"Traitement indiciaire : {pct_fr_simple(part * 100)} de la rémunération brute ; "
                "les primes suivent les règles de chaque congé, comptées pour rien quand la "
                "collectivité les fixe."
            )
        else:
            hyp.append(
                "Le pourcentage du congé s'applique à tout le revenu net (primes comprises) : "
                "le traitement indiciaire hors primes, s'il est saisi, affine le calcul."
            )
    else:
        manques.append("le revenu net, qui fixe le traitement maintenu")

    # La retraite pour invalidité.
    base = traitement or revenu_brut_annuel
    invalidite = None
    if base:
        if not traitement:
            hyp.append(
                "Retraite pour invalidité calculée sur la rémunération brute, primes comprises : "
                "le traitement indiciaire hors primes la donne au plus juste."
            )
        acquise = pension_fp_acquise(base, trimestres_acquis, annee_naissance)
        minimum = round(base * P.MINIMUM_INVALIDITE_FP_PCT / 100, 2)
        pension = max(acquise or 0.0, minimum)
        texte = (
            f"Retraite pour invalidité : {P.TAUX_PENSION_FP_PCT:g} % du traitement au prorata "
            f"des trimestres liquidables, sans décote, au moins {P.MINIMUM_INVALIDITE_FP_PCT:g} % "
            f"du traitement pour une invalidité de {P.SEUIL_INVALIDITE_FP_MINIMUM_PCT:g} % et "
            "plus ; servie à vie."
        )
        if acquise is None:
            texte += (
                " Trimestres ou année de naissance non connus : le minimum de "
                f"{P.MINIMUM_INVALIDITE_FP_PCT:g} % est retenu."
            )
        if cause == "accident_travail":
            taux = 100.0 if taux_incapacite_pct is None else float(taux_incapacite_pct)
            rente = base * min(max(taux, 0.0), 100.0) / 100
            pension = min(pension + rente, float(base))
            texte += (
                f" Invalidité imputable au service : une rente viagère de {taux:g} % du "
                "traitement s'y ajoute, l'ensemble plafonné au traitement."
            )
        invalidite = DroitsInvalidite(round(pension, 2), None, (texte,))
    else:
        manques.append("la rémunération brute, qui fixe la retraite pour invalidité")

    # Le capital décès.
    enfants = max(int(enfants_a_charge or 0), 0)
    capitaux = []
    if revenu_brut_annuel:
        if fonction == "etat":
            montant = max(revenu_brut_annuel, f.capital_deces_minimum)
            if cause == "accident_travail":
                montant *= 3
            montant += enfants * f.capital_deces_par_enfant
            libelle = "Capital décès de la fonction publique de l'État"
        else:
            montant = revenu_brut_annuel + enfants * f.capital_deces_par_enfant
            libelle = "Capital décès de la fonction publique"
        capitaux.append(Capital(libelle, round(montant, 2)))
        notes_deces = [
            "Capital décès : la rémunération brute des douze derniers mois"
            + (", 16 036 € au moins, triplée en cas de décès en service" if fonction == "etat" else "")
            + f", majorée de {_eur2(f.capital_deces_par_enfant)} par enfant de moins de 21 ans "
            "(enfants à charge comptés) ; un tiers au conjoint ou au partenaire de Pacs, deux "
            "tiers aux enfants."
        ]
    elif fonction == "etat":
        capitaux.append(Capital("Capital décès de la fonction publique de l'État (au moins)", f.capital_deces_minimum))
        notes_deces = ["Capital décès : la rémunération brute des douze derniers mois, 16 036 € au moins."]
    else:
        notes_deces = ["Capital décès : la rémunération brute des douze derniers mois, non connue."]
    notes_deces.append(
        "Un fonctionnaire titulaire ne relève pas de l'assurance vieillesse du régime général : "
        "pas d'allocation veuvage."
    )
    return Droits(
        arret=DroitsArret(tuple(obligatoire), (), tuple(notes)),
        invalidite=invalidite,
        deces=DroitsDeces(tuple(capitaux), (), tuple(notes_deces)),
        manques=tuple(manques),
        hypotheses=tuple(hyp),
    )


def pct_fr_simple(n: float) -> str:
    return f"{round(n):d} %"


# --- Sans activité ----------------------------------------------------------------------------


def _sans_activite(**_) -> Droits:
    return Droits(
        arret=None,
        invalidite=None,
        deces=DroitsDeces(
            (),
            (),
            ("Sans activité professionnelle ni indemnisation, aucun capital décès n'est versé "
             "par le régime de base.",),
        ),
    )


# --- Le point d'entrée ------------------------------------------------------------------------


def droits(*, statut: str, caisse: str | None, annee: int, jour: date, revenu_brut_annuel,
           revenu_net_annuel, revenu_moyen_invalidite, anciennete_ans, enfants_a_charge,
           cause: str = "maladie", **options) -> Droits:
    """`options` : fonction_publique, traitement_indiciaire_brut_annuel, trimestres_acquis,
    annee_naissance, taux_incapacite_pct, classe_prevoyance, points_prevoyance."""
    cause = cause if cause in CAUSES_ARRET else "maladie"
    commun = dict(
        annee=annee, jour=jour, revenu_brut_annuel=revenu_brut_annuel,
        revenu_net_annuel=revenu_net_annuel, revenu_moyen_invalidite=revenu_moyen_invalidite,
        anciennete_ans=anciennete_ans, enfants_a_charge=enfants_a_charge, cause=cause, **options,
    )
    if statut == "salarie":
        return _salarie(assimile=False, **commun)
    if statut == "dirigeant_assimile":
        return _salarie(assimile=True, **commun)
    if statut == "fonctionnaire":
        return _fonctionnaire(**commun)
    if statut == "independant":
        from calculateurs_charlie.prevoyance.independants import droits_ssi

        return droits_ssi(**commun)
    if statut == "profession_liberale":
        from calculateurs_charlie.prevoyance.independants import droits_liberal

        return droits_liberal(caisse=caisse, **commun)
    return _sans_activite()


def non_couvert(statut: str, caisse: str | None, cause: str = "maladie") -> tuple[str, ...]:
    commun = ["Mayotte : Smic et règles d'arrêt propres, non distingués."]
    if cause == "accident_travail" and statut in ("independant", "profession_liberale"):
        commun.append(
            "Accident du travail : un indépendant ou un libéral n'a pas de couverture propre "
            "(sauf assurance volontaire) ; les règles de la maladie s'appliquent."
        )
    if statut == "fonctionnaire":
        commun.append(
            "Fonctionnaire : minimum garanti de pension et majoration pour tierce personne "
            "non calculés ; agent contractuel : choisir le statut salarié."
        )
    if statut in ("salarie", "dirigeant_assimile"):
        commun.append(
            "Garanties de la convention collective et du contrat collectif de l'entreprise : "
            "à saisir comme contrats en place, elles ne se devinent pas."
        )
    if statut == "profession_liberale" and caisse in (None, "autre_section"):
        commun.append(
            "Section libérale non reconnue : seules les indemnités du régime commun des "
            "professions libérales (jusqu'au 90e jour) sont calculées."
        )
    return tuple(commun)


def taux_prelevements_pension(rfr, parts, annee: int, domicile: str | None) -> float:
    """CSG, CRDS et Casa d'une pension d'invalidité, au taux du foyer : celui des pensions
    de retraite (`retraite.prelevements`), au taux normal quand le revenu fiscal de
    référence n'est pas connu (le net est alors un minimum)."""
    from calculateurs_charlie.retraite.prelevements import taux_sur_pension

    territoire = {"guyane_mayotte": "guyane"}.get(domicile or "", domicile)
    t = taux_sur_pension(rfr=rfr, nombre_parts=parts, annee=annee, territoire=territoire)
    if t is None:
        return 9.1
    return t.total_base_pct


def age_legal_retraite(annee_naissance: int) -> int:
    """L'âge légal de la génération, en années pleines (la pension d'invalidité s'arrête à
    cet âge, la retraite la remplace) : celui du moteur retraite."""
    from calculateurs_charlie.retraite.regime_general import generation_de

    gen = generation_de(date(annee_naissance, 7, 1))
    if gen is None:
        return 64
    ans, mois = gen.age_legal
    return ans + (1 if mois else 0)


def date_de_l_age_legal(naissance: date) -> date:
    """LE JOUR OÙ L'ÂGE LÉGAL EST ATTEINT, AU MOIS PRÈS.

    La génération se lit à la date de naissance exacte, l'âge en années et mois (CSS, art. L.
    161-17-2, `retraite.regime_general.generation_de`)."""
    from calendar import monthrange

    from calculateurs_charlie.retraite.regime_general import generation_de

    gen = generation_de(naissance)
    ans, mois = gen.age_legal if gen is not None else (64, 0)
    rang = naissance.month - 1 + mois
    annee, mois_du_jour = naissance.year + ans + rang // 12, rang % 12 + 1
    return date(annee, mois_du_jour, min(naissance.day, monthrange(annee, mois_du_jour)[1]))


def plafond_madelin(statut: str, benefice, annee: int):
    if statut not in ("independant", "profession_liberale"):
        return None
    from calculateurs_charlie.prevoyance.independants import madelin

    return madelin(benefice, annee)


def sources(statut: str, caisse: str | None, annee: int, cause: str = "maladie") -> tuple[str, ...]:
    s = []
    if statut in ("salarie", "dirigeant_assimile"):
        s += [P.IJ_REGIME_GENERAL.source, P.SOURCE_PRELEVEMENTS_IJ, P.SOURCE_SMIC]
        if statut == "salarie":
            s.append(P.MAINTIEN_EMPLOYEUR.source)
        if cause == "accident_travail":
            s += [P.IJ_ACCIDENT_TRAVAIL.source, P.RENTE_INCAPACITE[-1][1].source, P.SOURCE_RENTES_AT]
        else:
            s.append(P.INVALIDITE_REGIME_GENERAL[-1][1].source)
        if cause == "affection_longue_duree":
            s.append(P.SOURCE_ALD)
        s += [P.SOURCE_CAPITAL_DECES_RG, P.VEUVAGE[-1][1].source]
    elif statut == "fonctionnaire":
        s += [P.FONCTIONNAIRE.source_maladie]
        if cause != "maladie":
            s.append(P.SOURCE_FP_CONGES)
        s += [P.SOURCE_INVALIDITE_FP, P.FONCTIONNAIRE.source_deces, P.SOURCE_CAPITAL_DECES_CNRACL]
    elif statut in ("independant", "profession_liberale"):
        from calculateurs_charlie.prevoyance.independants import sources_independants

        s += list(sources_independants(statut, caisse))
        if cause == "affection_longue_duree":
            s.append(P.SOURCE_ALD)
    s.append(P.SOURCE_UC)
    return tuple(s)


def _eur(n: float) -> str:
    from calculateurs_charlie.texte.formats_fr import euro

    return euro(n)


def _eur2(n: float) -> str:
    """Un montant au centime (une indemnité journalière)."""
    entier, dec = f"{n:,.2f}".split(".")
    return entier.replace(",", " ") + "," + dec + " €"


# --- Les survivants : réversion et rentes, année par année ------------------------------------


def reversions_acquises(
    *,
    statut: str,
    jour: date,
    annee: int,
    annee_naissance: int | None,
    trimestres_acquis: int | None,
    sam: float | None,
    points_complementaire: float | None,
    traitement: float | None = None,
) -> tuple[tuple[RenteSurvivant, ...], tuple[str, ...], tuple[str, ...]]:
    """La réversion des droits ACQUIS au décès, calculée par le moteur retraite : (rentes,
    hypothèses, manques). Régime de base (54 %) sur les trimestres acquis au taux plein ;
    Agirc-Arrco ou retraite complémentaire des indépendants (60 %) sur les points acquis."""
    from calculateurs_charlie.retraite import parametres as R
    from calculateurs_charlie.retraite.complementaires import valeur_point
    from calculateurs_charlie.retraite.regime_general import calculer_pension, generation_de

    if statut == "fonctionnaire":
        return _reversion_fonctionnaire(traitement, trimestres_acquis, annee_naissance)
    if statut not in ("salarie", "dirigeant_assimile", "independant"):
        return (), (), ()
    rentes, hyp, manques = [], [], []
    if trimestres_acquis and sam and annee_naissance:
        gen = generation_de(date(annee_naissance, 7, 1))
        pension = None
        if gen is not None:
            pension = calculer_pension(
                sam=sam,
                trimestres_tous_regimes=trimestres_acquis,
                trimestres_regime=trimestres_acquis,
                trimestres_requis=gen.trimestres_requis,
                mois_avant_age_automatique=0,
                annee_bareme=annee,
            )
        if pension is not None and pension.pension_annuelle_brute is not None:
            regle = R.REVERSION["salarie"]
            montant = pension.pension_annuelle_brute * regle.base_pct / 100
            minimum = R.dernier_publie(R.REVERSION_RG_MINIMUM_ANNUEL, annee)
            maximum = R.dernier_publie(R.REVERSION_RG_MAXIMUM_ANNUEL, annee)
            if minimum is not None and trimestres_acquis >= 60:
                montant = max(montant, minimum)
            if maximum is not None:
                montant = min(montant, maximum)
            rentes.append(
                RenteSurvivant(
                    "Réversion du régime de base",
                    round(montant, 2),
                    "reversion_base",
                    plafond_ressources_annuel=R.dernier_publie(R.PLAFOND_RESSOURCES_REVERSION_RG, annee),
                )
            )
            hyp.append(
                f"Réversion du régime de base : 54 % de la pension acquise au décès "
                f"({trimestres_acquis} trimestres, au taux plein, salaire annuel moyen de "
                f"{_eur(sam)}), servie au conjoint marié à partir de 55 ans, écrêtée par le "
                "plafond de ressources (revenu du conjoint pris pour ses ressources)."
            )
    elif not trimestres_acquis:
        manques.append(
            "les trimestres acquis au relevé de carrière, qui chiffrent la réversion du régime "
            "de base"
        )
    if points_complementaire:
        regime = "rci" if statut == "independant" else "agirc_arrco"
        lu = valeur_point(R.VALEURS_POINT[regime], jour)
        if lu is not None:
            montant = points_complementaire * lu[1] * 0.60
            nom = "retraite complémentaire des indépendants" if regime == "rci" else "Agirc-Arrco"
            rentes.append(RenteSurvivant(f"Réversion {nom}", round(montant, 2), regime))
            hyp.append(
                f"Réversion {nom} : 60 % des points acquis au décès "
                f"({points_complementaire:,.0f} points à {lu[1]} €)".replace(",", " ").replace(".", ",")
                + ", au conjoint marié"
                + (" dès 55 ans, ou sans condition d'âge avec deux enfants à charge." if regime == "agirc_arrco" else " dès 55 ans, sous deux plafonds de ressources.")
            )
    else:
        manques.append("les points de retraite complémentaire, qui chiffrent sa réversion")
    return tuple(rentes), tuple(hyp), tuple(manques)


def _reversion_fonctionnaire(traitement, trimestres, annee_naissance):
    """La réversion d'un fonctionnaire (50 % de la pension acquise, au conjoint marié, sans
    condition d'âge) et la pension temporaire d'orphelin (10 % par enfant, jusqu'à 21 ans)."""
    acquise = pension_fp_acquise(traitement, trimestres, annee_naissance)
    if acquise is None:
        return (), (), (
            "les trimestres liquidables et l'année de naissance, qui chiffrent la réversion "
            "et les pensions d'orphelin d'un fonctionnaire",
        )
    rentes = (
        RenteSurvivant("Réversion de la pension de fonctionnaire", round(acquise * P.REVERSION_FP_PCT / 100, 2), "conjoint"),
        RenteSurvivant("Pensions d'orphelin de la fonction publique", round(acquise * P.ORPHELIN_FP_PCT / 100, 2),
                       "enfants", marie_seulement=False, age_fin=P.ORPHELIN_FP_AGE_FIN),
    )
    hyp = (
        f"Réversion d'un fonctionnaire : 50 % de la pension acquise au décès ({_eur(acquise)} "
        f"par an, {trimestres} trimestres), au conjoint marié, sans condition d'âge ni de "
        "ressources, perdue en cas de nouvelle vie de couple.",
        "Pensions d'orphelin de la fonction publique : 10 % de la pension acquise par enfant, "
        "jusqu'à 21 ans.",
    )
    return rentes, hyp, ()


@dataclass(frozen=True)
class RentesAnnuelles:
    par_annee: tuple[float, ...]
    totaux: tuple[tuple[str, float], ...]
    notes: tuple[str, ...] = ()
    # CE QUE CHAQUE RENTE VERSE LA PREMIÈRE ANNÉE : (libellé, « conjoint » ou « enfants »,
    # montant), pour dire le revenu des survivants au lendemain du décès, pension de conjoint et
    # rentes éducation à part.
    premiere_annee: tuple[tuple[str, str, float], ...] = ()


def rentes_survivants(
    *,
    rentes: tuple[RenteSurvivant, ...],
    annee: int,
    jour: date,
    situation_couple: str,
    annee_naissance_conjoint: int | None,
    revenu_conjoint: float,
    enfants: int,
    duree: int,
    age_plus_jeune_enfant: int | None = None,
    ages_enfants: tuple[int, ...] | None = None,
    age_fin_etudes: int | None = None,
) -> RentesAnnuelles:
    """Ce que chaque rente verse, année après année du maintien de revenu, selon l'âge du
    conjoint, son lien (seul le mariage ouvre la réversion et l'allocation veuvage) et ses
    ressources.

    Chaque année ne compte que les enfants encore sous l'âge de fin. `ages_enfants` : l'âge de
    chacun aujourd'hui ; absent, tous à l'âge du plus jeune (une borne haute, que l'appelant
    dit). `age_fin_etudes` : l'hypothèse d'études du foyer ; une rente qui court « jusqu'à 25
    ans s'il étudie » court jusqu'à cet âge-là, borné par celui du texte, jamais en deçà de son
    âge de fin sans études."""
    if ages_enfants is not None and len(ages_enfants) != enfants:
        ages_enfants = None
    if ages_enfants is None and age_plus_jeune_enfant is not None:
        ages_enfants = (age_plus_jeune_enfant,) * enfants

    def sous_age_fin(r: RenteSurvivant, k: int) -> int:
        """Les enfants que la rente sert l'année k."""
        if r.age_fin is None or ages_enfants is None:
            return enfants
        fin = r.age_fin
        if r.age_fin_etudes is not None and age_fin_etudes is not None:
            fin = max(fin, min(r.age_fin_etudes, age_fin_etudes))
        return sum(1 for a in ages_enfants if a + k < fin)
    marie = situation_couple == "marie"
    lie = situation_couple in ("marie", "pacse")
    age0 = None if annee_naissance_conjoint is None else jour.year - annee_naissance_conjoint
    par_annee = [0.0] * duree
    totaux: dict[str, float] = {}
    premiere: dict[tuple[str, str], float] = {}
    notes: list[str] = []
    plafond = P.pass_annuel(annee) or 0.0
    besoin_age = False
    for r in rentes:
        for k in range(duree):
            age = None if age0 is None else age0 + k
            montant = 0.0
            servis = sous_age_fin(r, k) if r.regle in ("enfants", "at_enfants") else enfants
            if r.regle in ("enfants", "at_enfants") and servis == 0:
                continue
            if r.regle == "enfants":
                montant = r.annuelle * servis
            elif r.regle == "at_conjoint":
                if situation_couple == "seul":
                    continue
                montant = r.annuelle
                if age is not None and age >= P.AGE_REVERSION:
                    montant = r.annuelle * P.RENTE_AT_CONJOINT_55_PCT / P.RENTE_AT_CONJOINT_PCT
            elif r.regle == "at_enfants":
                pct = P.RENTE_AT_ENFANT_1_2_PCT * min(servis, 2) + P.RENTE_AT_ENFANT_3_PLUS_PCT * max(servis - 2, 0)
                conjoint_pct = 0.0
                if situation_couple != "seul":
                    conjoint_pct = P.RENTE_AT_CONJOINT_55_PCT if (age is not None and age >= P.AGE_REVERSION) else P.RENTE_AT_CONJOINT_PCT
                pct = min(pct, P.RENTE_AT_TOTAL_MAX_PCT - conjoint_pct)
                montant = r.annuelle * pct / 100
            elif r.regle == "veuvage":
                if marie and age0 is not None and age0 < P.AGE_REVERSION and (
                    k < 2 or (age0 >= 50 and age is not None and age < P.AGE_REVERSION)
                ):
                    if r.plafond_ressources_annuel is None or revenu_conjoint <= r.plafond_ressources_annuel:
                        montant = r.annuelle
                elif marie and age0 is None:
                    besoin_age = True
            elif r.regle in ("reversion_base", "rci", "agirc_arrco"):
                if not marie:
                    continue
                if age is None:
                    besoin_age = True
                    if not (r.regle == "agirc_arrco" and enfants >= P.ENFANTS_REVERSION_SANS_AGE_AGIRC_ARRCO):
                        continue
                ouvert = (age is not None and age >= P.AGE_REVERSION) or (
                    r.regle == "agirc_arrco" and enfants >= P.ENFANTS_REVERSION_SANS_AGE_AGIRC_ARRCO
                )
                if not ouvert:
                    continue
                montant = r.annuelle
                if r.regle == "reversion_base" and r.plafond_ressources_annuel is not None:
                    montant = max(0.0, min(montant, r.plafond_ressources_annuel - revenu_conjoint))
                if r.regle == "rci" and revenu_conjoint >= 2 * plafond:
                    montant = 0.0
            elif r.regle == "conjoint":
                if not (marie or (lie and not r.marie_seulement)):
                    continue
                if r.age_fin is not None:
                    if age is None:
                        besoin_age = True
                        continue
                    if age >= r.age_fin:
                        continue
                montant = r.annuelle
            par_annee[k] += montant
            totaux[r.libelle] = totaux.get(r.libelle, 0.0) + montant
            if k == 0 and montant:
                nature = "enfants" if r.regle in ("enfants", "at_enfants") else "conjoint"
                premiere[(r.libelle, nature)] = premiere.get((r.libelle, nature), 0.0) + montant
    if situation_couple in ("pacse", "concubin") and any(r.regle in ("reversion_base", "agirc_arrco", "rci", "veuvage") for r in rentes):
        notes.append(
            "Ni la réversion ni l'allocation veuvage ne sont dues à un partenaire de Pacs ou à "
            "un concubin : seul le mariage les ouvre."
        )
    if besoin_age:
        notes.append("L'âge du conjoint n'est pas connu : la réversion, qui dépend de ses 55 ans, n'est pas comptée.")
    return RentesAnnuelles(
        tuple(par_annee), tuple(totaux.items()), tuple(notes),
        tuple((libelle, nature, round(m, 2)) for (libelle, nature), m in premiere.items()),
    )


# La caisse d'une profession libérale réglementée, reconnue au libellé de la profession.
# Une profession absente de cette liste se tait : la caisse se choisit à la main.
_CAISSE_DE_LA_PROFESSION = (
    # Les libellés qui contiennent un autre métier passent d'abord (« chirurgien-dentiste »,
    # « médecin vétérinaire »).
    (("chirurgien-dentiste", "chirurgien dentiste", "dentiste", "orthodontiste"), "carcdsf_dentiste"),
    (("veterinaire",), "carpv"),
    (("medecin", "chirurgien", "psychiatre", "pediatre", "radiologue", "anesthesiste",
      "cardiologue", "dermatologue", "gynecologue", "ophtalmologue"), "carmf"),
    (("infirmier", "infirmiere", "kinesitherapeute", "kine", "masseur", "orthophoniste",
      "orthoptiste", "pedicure", "podologue"), "carpimko"),
    (("expert-comptable", "expert comptable", "commissaire aux comptes"), "cavec"),
    (("architecte", "psychologue", "osteopathe", "ergotherapeute", "psychomotricien",
      "dieteticien", "geometre", "ingenieur conseil", "guide de haute montagne",
      "moniteur de ski"), "cipav"),
    # Les six autres sections.
    (("commissaire de justice", "huissier", "commissaire-priseur", "commissaire priseur",
      "greffier", "administrateur judiciaire", "mandataire judiciaire"), "cavom"),
    (("pharmacien",), "cavp"),
    (("notaire",), "cprn"),
    (("sage-femme", "sage femme", "maieuticien"), "carcdsf_sage_femme"),
    (("avocat",), "cnbf"),
)


def caisse_de_la_profession_libre(profession: str | None) -> str | None:
    texte = sans_diacritiques(profession or "").lower().lower()
    if not texte:
        return None
    for mots, caisse in _CAISSE_DE_LA_PROFESSION:
        if any(m in texte for m in mots):
            return caisse
    return None
