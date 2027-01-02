"""La présentation d'un calcul : chiffres clés, lecture en prose, hypothèses.

Les hypothèses disent ce que le calcul n'a pas compté (réductions d'impôt, débours, exonérations à
qualifier).
"""

from __future__ import annotations

import functools
import re
from dataclasses import dataclass, field, replace
from decimal import ROUND_HALF_UP, Decimal

from calculateurs_charlie.boite_a_outils.acquisition import (
    ResultatCapaciteAcquisition,
    lecture_capacite_acquisition,
)
from calculateurs_charlie.boite_a_outils.amortissement import ResultatAmortissement, lecture_amortissement
from calculateurs_charlie.boite_a_outils.budget import (
    BLOCS_DE_DEPENSES,
    REPERE_ENDETTEMENT_PCT,
    ResultatBudget,
    lecture_budget,
    postes_peu_renseignes,
)
from calculateurs_charlie.boite_a_outils.credit import ResultatCredit, lecture_credit
from calculateurs_charlie.boite_a_outils.dirigeant import (
    GERANT_MAJORITAIRE,
    PRESIDENT_SAS,
    ResultatDirigeant,
)
from calculateurs_charlie.boite_a_outils.epargne import (
    CAPITAL_INITIAL as _EP_CAPITAL_INITIAL,
    DUREE as _EP_DUREE,
    TAUX as _EP_TAUX,
    ResultatEpargne,
    duree_fr,
    lecture_epargne,
)
from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr
from calculateurs_charlie.texte.formats_fr import euro_precis
from calculateurs_charlie.boite_a_outils.projection import (
    CLASSES,
    LIBELLE_CLASSE,
    ResultatProjection,
    lecture_projection,
)
from calculateurs_charlie.boite_a_outils.rente import ResultatRente, lecture_rente
from calculateurs_charlie.boite_a_outils.taux_usure import hypothese_usure
from calculateurs_charlie.fiscalite.cession_titres import ResultatCessionTitres
from calculateurs_charlie.fiscalite.demembrement import ResultatDemembrement
from calculateurs_charlie.fiscalite.droit_partage import ResultatDroitPartage
from calculateurs_charlie.fiscalite.droits_donation import ResultatDonation
from calculateurs_charlie.fiscalite.droits_succession import ResultatSuccession
from calculateurs_charlie.fiscalite.flat_tax import ResultatFlatTax
from calculateurs_charlie.fiscalite.frais_notaire import ResultatFraisNotaire
from calculateurs_charlie.fiscalite.ifi import ResultatIfi
from calculateurs_charlie.fiscalite.impot_revenu import ResultatImpotRevenu
from calculateurs_charlie.fiscalite.lmnp import ABATTEMENT_MICRO_BIC_PCT, SEUIL_RECETTES_LMP, ResultatLmnp
from calculateurs_charlie.fiscalite.per_deduction import ResultatPerDeduction
from calculateurs_charlie.fiscalite.plus_value_immobiliere import ResultatPlusValueImmo
from calculateurs_charlie.fiscalite.revenus_fonciers import ABATTEMENT_MICRO_PCT, ResultatFoncier
from calculateurs_charlie.fiscalite.rente_viagere import (
    LIBELLES_LIEN_REVERSATAIRE,
    PALIERS_RVTO,
    SOURCE_AGE_REVERSION,
    SOURCE_FRACTIONS_RVTO,
    ResultatRenteViagere,
    ReversionRente,
)
from calculateurs_charlie.fiscalite.societe_civile import ResultatSocieteCivile
from calculateurs_charlie.texte.graphique_donnee import valeur_courte


# Le sens d'un chiffre clé : plus haut ou plus bas est favorable.
HAUT = 1
BAS = -1


@dataclass(frozen=True)
class Kpi:
    libelle: str
    valeur: str
    # HAUT, BAS, ou 0 (non déclaré). Sert la comparaison de scénarios.
    sens: int = 0


@dataclass(frozen=True)
class Tableau:
    titre: str
    colonnes: tuple[str, ...]
    lignes: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Serie:
    libelle: str
    # Des NOMBRES, pas des chaînes : le dessin met à l'échelle, il ne relit pas un
    # « 12 500 € ». None = pas de valeur à ce point (le trait s'interrompt).
    valeurs: tuple[float | None, ...]


@dataclass(frozen=True)
class Graphique:
    """Une série de chiffres du résultat, à dessiner.

    Le graphique ne porte AUCUN chiffre que le moteur n'a pas produit : ses valeurs sont celles
    des tableaux voisins, avant formatage.  `nature` : courbe, aire, colonnes, colonnes_empilees
    ou barres ; `unite` : eur, pct ou nombre ; `repere` : une ligne de référence (le repère
    d'endettement à 35 %), avec son libellé.
    """

    titre: str
    nature: str
    abscisses: tuple[str, ...]
    series: tuple[Serie, ...]
    unite: str = "eur"
    lecture: str = ""
    repere: float | None = None
    repere_libelle: str = ""


@dataclass(frozen=True)
class ScenarioCompare:
    """Un scénario d'une comparaison : son nom, et ce qui le DISTINGUE des autres (les
    seuls paramètres dont la valeur diffère d'un scénario à l'autre, « libellé : valeur »)."""

    nom: str
    distinctions: tuple[str, ...] = ()


@dataclass(frozen=True)
class LigneComparee:
    """Un chiffre clé, scénario par scénario. `ecart` : avec deux scénarios, l'écart du
    second au premier, signé (« +795 € », « -2 pt ») ; vide sinon. `meilleur` : l'indice
    du scénario le plus favorable sur cette ligne, quand le sens du chiffre est connu
    (moins d'impôt, plus de net) et que les valeurs diffèrent ; None sinon."""

    indicateur: str
    valeurs: tuple[str, ...]
    ecart: str = ""
    meilleur: int | None = None


@dataclass(frozen=True)
class Comparaison:
    """La comparaison en tableau : une colonne par scénario, une ligne par chiffre clé, et la
    synthèse calculée qui dit l'écart en une phrase.
    """

    scenarios: tuple[ScenarioCompare, ...]
    lignes: tuple[LigneComparee, ...]
    synthese: tuple[str, ...] = ()
    # Le titre du tableau quand ses colonnes ne sont pas des scénarios saisis. Vide : « Les
    # scénarios côte à côte ».
    titre: str = ""


@dataclass(frozen=True)
class Presentation:
    kpis: tuple[Kpi, ...]
    lecture: tuple[str, ...]
    hypotheses: tuple[str, ...]
    tableau: Tableau | None = None
    avertissements: tuple[str, ...] = field(default=())
    # Les tableaux secondaires, après le principal (`tableau`).
    tableaux: tuple[Tableau, ...] = field(default=())
    # Les graphiques du résultat, dans l'ordre de lecture (cf. `Graphique`). Vide pour un résultat
    # qui tient en deux chiffres.
    graphiques: tuple[Graphique, ...] = field(default=())
    # Parmi les `avertissements`, ceux qui parlent de la saisie (donnée manquante, défaut retenu)
    # ou qui signalent un repère (HCSF, usure).
    internes: tuple[str, ...] = field(default=())
    # La comparaison de scénarios, structurée. None hors comparaison.
    comparaison: Comparaison | None = None


# LE TOTAL VERSÉ, UNE SEULE CONVENTION : épargne, assurance-vie et enveloppes comptent le capital
# de départ dans les versements cumulés.
LIBELLE_TOTAL_VERSE = "Total versé, capital de départ compris"
# Un contrat d'assurance-vie EXISTANT : son « capital de départ » serait sa valeur, quand le
# total compte ses primes déjà versées.
LIBELLE_TOTAL_VERSE_CONTRAT_EXISTANT = "Total versé, primes déjà versées comprises"


def avec_notes_internes(p: Presentation, notes: tuple[str, ...] | list[str]) -> Presentation:
    """Ajoute des notes internes, qui sont aussi des avertissements."""
    notes = tuple(n for n in notes if n)
    if not notes:
        return p
    return replace(
        p,
        avertissements=p.avertissements + tuple(n for n in notes if n not in p.avertissements),
        internes=p.internes + notes,
    )


# Un seul nom pour le prélèvement forfaitaire unique. La première occurrence, dans l'ordre de
# lecture (tuiles, lecture, hypothèses, tableaux, graphiques, avertissements), s'écrit «
# prélèvement forfaitaire unique (PFU) », les suivantes « PFU ». Le prélèvement forfaitaire
# LIBÉRATOIRE (primes d'avant le 27/09/2017) est un autre objet : il n'est pas touché.
_PFU = re.compile(
    r"\b[Pp]rélèvement forfaitaire(?: unique)?(?: \(PFU\))?(?! libératoire| obligatoire| non)"
    r"|\bPFU\b"
)


def _pfu_en_ordre(textes: list[str]) -> list[str]:
    vu = False

    def un(m: re.Match) -> str:
        nonlocal vu
        if vu:
            return "PFU"
        vu = True
        majuscule = m.group(0)[0] == "P" and m.group(0) != "PFU"
        return ("P" if majuscule else "p") + "rélèvement forfaitaire unique (PFU)"

    return [_PFU.sub(un, t) for t in textes]


def pfu_une_fois(p: Presentation) -> Presentation:
    """La présentation, le prélèvement forfaitaire unique nommé en entier une fois."""
    textes: list[str] = []
    for k in p.kpis:
        textes += [k.libelle, k.valeur]
    textes += list(p.lecture) + list(p.hypotheses)
    tableaux = ((p.tableau,) if p.tableau else ()) + p.tableaux
    for t in tableaux:
        textes += [t.titre, *t.colonnes, *(c for ligne in t.lignes for c in ligne)]
    for g in p.graphiques:
        textes += [g.titre, *g.abscisses, *(s.libelle for s in g.series), g.lecture]
    textes += list(p.avertissements) + list(p.internes)
    if not any(_PFU.search(t) for t in textes):
        return p
    it = iter(_pfu_en_ordre(textes))

    def n(k: int) -> tuple[str, ...]:
        return tuple(next(it) for _ in range(k))

    kpis = tuple(Kpi(*n(2), sens=k.sens) for k in p.kpis)
    lecture = n(len(p.lecture))
    hypotheses = n(len(p.hypotheses))

    def tab(t: Tableau) -> Tableau:
        titre = n(1)[0]
        colonnes = n(len(t.colonnes))
        lignes = tuple(n(len(ligne)) for ligne in t.lignes)
        return replace(t, titre=titre, colonnes=colonnes, lignes=lignes)

    tableau = tab(p.tableau) if p.tableau else None
    autres = tuple(tab(t) for t in p.tableaux)

    def graph(g: Graphique) -> Graphique:
        titre = n(1)[0]
        abscisses = n(len(g.abscisses))
        series = tuple(replace(s, libelle=n(1)[0]) for s in g.series)
        return replace(g, titre=titre, abscisses=abscisses, series=series, lecture=n(1)[0])

    graphiques = tuple(graph(g) for g in p.graphiques)
    avertissements = n(len(p.avertissements))
    internes = n(len(p.internes))
    return replace(
        p, kpis=kpis, lecture=lecture, hypotheses=hypotheses, tableau=tableau, tableaux=autres,
        graphiques=graphiques, avertissements=avertissements, internes=internes,
    )


def _pfu_nomme_une_fois(fonction):
    """Décorateur d'un présentateur : sa sortie passe par `pfu_une_fois`."""

    @functools.wraps(fonction)
    def presenter(*args, **kwargs):
        return pfu_une_fois(fonction(*args, **kwargs))

    return presenter


_LIBELLES_DOMICILE = {
    "guadeloupe_martinique_reunion": "Guadeloupe, Martinique ou La Réunion",
    "guyane_mayotte": "Guyane ou Mayotte",
}

# LA MENTION DE L'AMF SUR LES SIMULATIONS DE PERFORMANCES. Projeter la valeur d'un placement
# année après année, c'est illustrer un mécanisme sous une hypothèse de rendement, jamais
# prévoir : la recommandation de l'AMF sur les simulations de performances (art. 44 du règlement
# délégué 2017/565) en fixe les mots, repris tels quels. Elle accompagne chaque calculateur qui
# projette la VALEUR d'un investissement dans le temps (épargne, rente, projection du
# patrimoine) ; un calcul fiscal ou un échéancier de prêt n'en projette pas.
MENTION_AMF_SIMULATION = (
    "L'illustration présentée ne constitue pas une prévision de la performance future de "
    "vos investissements. Elle a seulement pour but d'illustrer les mécanismes de votre "
    "investissement sur la durée de placement. L'évolution de la valeur de votre "
    "investissement pourra s'écarter de ce qui est affiché, à la hausse comme à la baisse."
)


def _hypothese_refaction(taux_pct: float, ecartee: int | None = None) -> tuple[str, ...]:
    """La réfaction outre-mer appliquée à l'impôt marginal d'un calculateur à tranche déclarée, dite
    une fois avec ce qu'elle ne touche pas ; ou écartée, faute de barème chargé pour l'année. Rien
    sans réfaction.
    """
    if ecartee is not None:
        return (
            f"Réfaction outre-mer non appliquée : le barème des revenus {ecartee} n'est "
            "pas encore chargé.",
        )
    if taux_pct <= 0:
        return ()
    return (
        f"Réfaction outre-mer de {pct_fr(taux_pct)} appliquée à l'impôt sur le revenu, "
        "son plafond n'étant pas atteint par le foyer ; les prélèvements sociaux n'en "
        "bénéficient pas.",
    )


def _colonnes_comparees(
    titre: str, libelles: tuple[str, ...], valeurs: tuple[float, ...], *, lecture: str = ""
) -> Graphique:
    """Des montants côte à côte, une colonne chacun, étiquetée de sa valeur (le dessin
    étiquette une série seule) : deux options, ou les étapes d'un calcul."""
    return Graphique(
        titre=titre,
        nature="colonnes",
        abscisses=libelles,
        series=(Serie("Montant", tuple(float(v) for v in valeurs)),),
        lecture=lecture,
    )


def _barres_triees(titre: str, postes, *, libelle_serie: str = "Montant", lecture: str = "") -> Graphique | None:
    """Des catégories sans ordre propre (postes, composantes), de la plus lourde à la
    plus légère : le lecteur lit d'abord ce qui pèse. Une valeur nulle ne se dessine pas,
    et moins de deux barres ne font pas un graphique (la tuile suffit)."""
    gardes = [(libelle, float(v)) for libelle, v in postes if v and v > 0]
    if len(gardes) < 2:
        return None
    # Tri stable : à montant égal, l'ordre reçu (celui de l'écran) départage.
    gardes.sort(key=lambda x: -x[1])
    return Graphique(
        titre=titre,
        nature="barres",
        abscisses=tuple(libelle for libelle, _ in gardes),
        series=(Serie(libelle_serie, tuple(v for _, v in gardes)),),
        lecture=lecture,
    )


def _parts_fr(parts: float) -> str:
    """« 1 part », « 1,5 part », « 2 parts » : le pluriel commence à deux."""
    nombre = f"{parts:g}".replace(".", ",")
    return f"{nombre} part{'s' if parts >= 2 else ''}"


def _ligne_euro_deduit(r: ResultatImpotRevenu) -> str:
    """La tranche, et ce qu'un euro déduit économise vraiment quand la décote ou une réfaction
    outre-mer sous son plafond la modifient.
    """
    tranche = f"Tranche marginale : {pct_fr(r.tmi_pct)}."
    mesure = r.taux_euro_deduit_pct
    if mesure is None or abs(mesure - r.tmi_pct) < 0.5:
        return f"{tranche} Chaque euro déduit (un versement PER par exemple) économise ce taux."
    causes = []
    if r.refaction_outre_mer > 0:
        causes.append("la réfaction outre-mer")
    if r.decote > 0:
        causes.append("la décote")
    if mesure <= 0 and r.impot_du <= 0:
        return (
            f"{tranche} Mais l'impôt est déjà nul : un euro déduit (un versement PER par "
            "exemple) n'économise rien cette année."
        )
    return (
        f"{tranche} Avec {' et '.join(causes) or 'la décote'}, chaque euro déduit (un "
        f"versement PER par exemple) économise en réalité {pct_fr(mesure)}, mesuré sur "
        "1 000 € de revenu en moins."
    )


def presenter_impot_revenu(r: ResultatImpotRevenu, *, parent_isole: bool = False) -> Presentation:
    lecture = [
        (
            f"Pour {eur(r.revenu_imposable)} de revenu imposable et "
            f"{_parts_fr(r.nombre_parts)}, l'impôt au barème des revenus "
            f"{r.annee_revenus} ressort à {eur(r.impot_du)}, soit un taux moyen de "
            f"{pct_fr(r.taux_moyen_pct)}."
        ),
        _ligne_euro_deduit(r),
    ]
    if r.refaction_outre_mer > 0:
        lecture.append(
            f"Domicile fiscal en {_LIBELLES_DOMICILE.get(r.domicile, r.domicile)} : "
            f"la réfaction d'impôt des départements d'outre-mer retire "
            f"{eur(r.refaction_outre_mer)}, avant la décote."
        )
    if r.decote > 0:
        lecture.append(f"La décote réduit l'impôt de {eur(r.decote)}.")
    if r.plafonnement_quotient > 0:
        lecture.append(
            "Le plafonnement du quotient familial s'applique : l'avantage des "
            f"demi-parts est tronqué, l'impôt remonte de {eur(r.plafonnement_quotient)}. "
            "La tranche marginale est donc celle du foyer sans ses demi-parts. "
            + (
                # La case T cochée a son plafond propre, appliqué ici.
                "La demi-part de parent isolé (case T) a son plafond propre, appliqué ici."
                if parent_isole
                else "Les demi-parts sont comptées comme celles d'enfants à charge : parent "
                "isolé, invalidité ou personne seule ayant élevé un enfant ont leur propre "
                "plafond, que refait le diagnostic de l'impôt sur le revenu."
            )
        )

    # La suite de l'avis ne se montre que si une réduction, un crédit ou un prélèvement a été
    # déclaré.
    suite = r.reductions_declarees > 0 or r.credits > 0 or r.prelevement_verse > 0
    if r.reductions_declarees > r.reductions_imputees:
        lecture.append(
            f"Sur {eur(r.reductions_declarees)} de réductions d'impôt, "
            f"{eur(r.reductions_imputees)} s'imputent : une réduction ne dépasse pas "
            "l'impôt et le surplus est perdu, sauf report prévu par son dispositif."
        )
    if r.non_recouvre:
        lecture.append(
            f"L'impôt après réductions ({eur(r.impot_apres_reductions)}) est "
            "inférieur au seuil de mise en recouvrement : il n'est pas réclamé."
        )
    if suite:
        if r.solde > 0:
            lecture.append(
                f"Impôt net : {eur(r.impot_net)}. Après le prélèvement déjà versé, "
                f"il reste {eur(r.solde)} à payer."
            )
        elif r.solde < 0:
            lecture.append(
                f"Impôt net : {eur(r.impot_net)}. Le foyer a déjà versé ou acquis "
                f"davantage : {eur(-r.solde)} lui reviennent."
            )
        else:
            lecture.append(
                f"Impôt net : {eur(r.impot_net)}, déjà entièrement réglé."
            )

    kpis = [
        Kpi("Impôt au barème", eur(r.impot_du), sens=BAS),
        Kpi("Tranche marginale", pct_fr(r.tmi_pct)),
        Kpi("Taux moyen", pct_fr(r.taux_moyen_pct)),
    ]
    tableau = None
    if suite or r.refaction_outre_mer > 0:
        lignes = [
            ("Revenu net imposable", eur(r.revenu_imposable)),
            ("Nombre de parts", f"{r.nombre_parts:g}".replace(".", ",")),
            # « Droits simples » est le mot de l'avis, avant réfaction et décote.
            ("Droits simples (barème, quotient familial plafonné)", eur(r.impot_brut)),
        ]
        if r.refaction_outre_mer > 0:
            lignes.append(("Réfaction outre-mer", eur(-r.refaction_outre_mer)))
        if r.decote > 0:
            lignes.append(("Décote", eur(-r.decote)))
        lignes.append(("Impôt avant réductions", eur(r.impot_du)))
        if suite:
            if r.reductions_declarees > 0:
                lignes.append(("Réductions d'impôt imputées", eur(-r.reductions_imputees)))
            if r.credits > 0:
                lignes.append(("Crédits d'impôt", eur(-r.credits)))
            lignes.append(("Impôt net", eur(r.impot_net)))
            if r.prelevement_verse > 0:
                lignes.append(("Prélèvement déjà versé", eur(-r.prelevement_verse)))
            lignes.append(
                ("Solde à payer" if r.solde >= 0 else "Solde à recevoir", eur(abs(r.solde)))
            )
            kpis.append(Kpi("Impôt net", eur(r.impot_net), sens=BAS))
            kpis.append(
                Kpi(
                    "Solde à payer" if r.solde >= 0 else "Solde à recevoir", eur(abs(r.solde)),
                    sens=BAS if r.solde >= 0 else HAUT,
                )
            )
        tableau = Tableau(
            titre="Du revenu imposable au solde",
            colonnes=("Ligne", "Montant"),
            lignes=tuple(lignes),
        )

    hypotheses = [
        (
            "Réductions et crédits d'impôt imputés tels que déclarés ; le plafonnement "
            "global des avantages fiscaux n'est pas contrôlé ici (il l'est au diagnostic "
            "de l'impôt sur le revenu)."
            if suite
            else "Impôt au barème avant réductions et crédits d'impôt."
        ),
        "CEHR et CDHR non calculées.",
        (
            # LA CASE T AU CALCUL RAPIDE : la demi-part du parent isolé et son plafond propre,
            # par le moteur du quotient familial.
            "Parent isolé (case T) : une demi-part de plus, plafonnée au plafond propre "
            "de la part du premier enfant (art. 194 et 197, I, 2 du CGI). Invalidité et "
            "garde alternée non retenues : elles se saisissent au diagnostic complet."
            if parent_isole
            else "Majorations particulières de parts (parent isolé, invalidité, garde "
            "alternée) non retenues : les demi-parts au-delà des parts de base sont "
            "plafonnées comme celles d'un enfant à charge."
        ),
    ]
    if r.domicile != "metropole":
        hypotheses.append(
            "Réfaction outre-mer appliquée selon le domicile fiscal au 31 décembre "
            "de l'année des revenus."
        )

    # LE BARÈME TRANCHE PAR TRANCHE : où le revenu du foyer se taxe, et ce que chaque
    # tranche coûte. Un foyer tout entier dans la tranche à 0 % n'a rien à y lire.
    tableaux: tuple[Tableau, ...] = ()
    graphiques: tuple[Graphique, ...] = ()
    if len(r.tranches) >= 2:
        lignes_tranches = [
            (f"Tranche à {pct_fr(t.taux_pct)}", eur(t.revenu), eur(t.impot))
            for t in r.tranches
        ]
        if r.plafonnement_quotient > 0:
            lignes_tranches.append(
                ("Plafonnement du quotient familial", "", eur(r.plafonnement_quotient))
            )
        lignes_tranches.append(("Droits simples", eur(r.revenu_imposable), eur(r.impot_brut)))
        tableaux = (
            Tableau(
                titre="Le barème, tranche par tranche",
                colonnes=("Tranche", "Revenu imposé à ce taux", "Impôt"),
                lignes=tuple(lignes_tranches),
            ),
        )
        graphiques = (
            _colonnes_comparees(
                "Impôt au barème, tranche par tranche",
                tuple(f"Tranche à {pct_fr(t.taux_pct)}" for t in r.tranches),
                tuple(t.impot for t in r.tranches),
                lecture=(
                    f"Revenu imposable de {eur(r.revenu_imposable)} réparti entre les "
                    f"tranches du barème des revenus {r.annee_revenus}, quotient familial "
                    f"de {_parts_fr(r.nombre_parts)}"
                    # L'écran montre ces barres à côté de l'impôt APRÈS plafonnement : la
                    # lecture dit l'écart, une valeur du moteur.
                    + (
                        f", avant le plafonnement du quotient familial, qui ajoute "
                        f"{eur(r.plafonnement_quotient)} : droits simples de {eur(r.impot_brut)}."
                        if r.plafonnement_quotient > 0 else "."
                    )
                ),
            ),
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=tuple(hypotheses),
        tableau=tableau,
        tableaux=tableaux,
        graphiques=graphiques,
    )


def presenter_budget(r: ResultatBudget) -> Presentation:
    lignes = []
    for bloc in r.blocs:
        if not bloc.lignes:
            continue
        lignes.append(
            (
                bloc.libelle,
                eur(bloc.total),
                eur(bloc.total * 12.0),
                pct_fr(bloc.part_des_revenus_pct),
            )
        )
    lignes.append(("Reste à vivre", eur(r.reste_a_vivre), eur(r.reste_a_vivre * 12.0), ""))
    lignes.append(
        ("Capacité d'épargne", eur(r.capacite_epargne), eur(r.capacite_epargne * 12.0), "")
    )
    detail = tuple(
        (bloc.libelle, ligne.libelle, eur(ligne.montant))
        for bloc in r.blocs
        for ligne in bloc.lignes
    )
    avertissements = []
    peu = postes_peu_renseignes(r)
    if peu:
        avertissements.append(
            "Peu de postes renseignés en " + ", ".join(b.lower() for b in peu) + " : "
            "la capacité d'épargne affichée est un plafond, pas une mesure."
        )
    if r.depasse_repere_endettement:
        avertissements.append(
            f"Taux d'endettement au-dessus du repère de {pct_fr(REPERE_ENDETTEMENT_PCT)}."
        )
    # Deux taux distincts : ce que le foyer peut épargner, et ce qu'il épargne déjà, quand un
    # versement est déclaré.
    kpis = [
        Kpi("Reste à vivre", eur(r.reste_a_vivre), sens=HAUT),
        Kpi("Capacité d'épargne", eur(r.capacite_epargne), sens=HAUT),
        Kpi("Capacité d'épargne, part des revenus", pct_fr(r.taux_capacite_epargne_pct), sens=HAUT),
    ]
    if r.taux_epargne_pct is not None:
        kpis.append(Kpi("Taux d'épargne programmée", pct_fr(r.taux_epargne_pct)))
    if r.taux_endettement_pct is not None:
        kpis.append(Kpi("Taux d'endettement", pct_fr(r.taux_endettement_pct)))
    if r.reste_a_vivre_par_personne is not None:
        kpis.append(Kpi("Reste à vivre par personne", eur(r.reste_a_vivre_par_personne), sens=HAUT))
    # Deux dessins : l'équilibre du mois (dans l'ordre du calcul, des revenus à ce qui
    # reste), puis les postes de dépense du plus lourd au plus léger.
    equilibre = [
        ("Revenus", r.revenus),
        ("Dépenses contraintes", r.depenses_contraintes),
        ("Autres dépenses", r.depenses_courantes),
        ("Capacité d'épargne", r.capacite_epargne),
    ]
    if r.epargne_programmee > 0:
        equilibre.append(("Épargne déjà programmée", r.epargne_programmee))
    graphiques = [
        _colonnes_comparees(
            "Revenus, dépenses et capacité d'épargne, par mois",
            tuple(libelle for libelle, _ in equilibre),
            tuple(v for _, v in equilibre),
        )
    ]
    postes = _barres_triees(
        "Dépenses du mois, poste par poste",
        [
            (ligne.libelle, ligne.montant)
            for bloc in r.blocs
            if bloc.cle in BLOCS_DE_DEPENSES
            for ligne in bloc.lignes
        ],
        libelle_serie="Par mois",
    )
    if postes is not None:
        graphiques.append(postes)
    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_budget(r),
        hypotheses=(
            "Montants mensuels déclarés ; une dépense annuelle se divise par douze.",
            # Ce que les revenus du budget sont, et ce qu'ils ne sont pas.
            "Revenus encaissés : les postes déclarés, avant impôt (salaires nets, pensions, "
            "loyers encaissés). Ce n'est pas le revenu brut global de l'avis d'imposition, "
            "qui retient les salaires après l'abattement de 10 % et les revenus fonciers "
            "nets de charges.",
            "Dépenses contraintes : impôts, logement, énergie, assurances, abonnements, "
            "crédits, pensions versées, scolarité.",
            "Reste à vivre : revenus moins dépenses contraintes. Capacité d'épargne : "
            "revenus moins toutes les dépenses.",
            (
                "Taux d'endettement : remboursements de crédit, assurance comprise, "
                f"rapportés au revenu annuel du foyer ({eur(r.assiette_endettement)}), "
                "comme au bilan patrimonial."
                if r.assiette_du_foyer
                else "Taux d'endettement : remboursements de crédit, assurance comprise, "
                "rapportés aux revenus encaissés du budget."
            ),
        ),
        tableau=Tableau(
            titre="Budget mensuel",
            colonnes=("Bloc", "Par mois", "Par an", "Part des revenus"),
            lignes=tuple(lignes),
        ),
        avertissements=tuple(avertissements),
        # Repères et notes de saisie.
        internes=tuple(avertissements),
        tableaux=(
            Tableau(
                titre="Détail des postes",
                colonnes=("Bloc", "Poste", "Par mois"),
                lignes=detail,
            ),
        ),
        graphiques=tuple(graphiques),
    )


def presenter_projection(r: ResultatProjection) -> Presentation:
    toutes = (r.depart, *r.annees)
    # Seules les classes qui portent une valeur à un moment de la projection ont leur
    # colonne : quatre colonnes de zéros ne disent rien.
    classes = [c for c in CLASSES if any(a.actifs_par_classe[c] > 0 for a in toutes)]
    patrimoine = Tableau(
        titre="Patrimoine au 31 décembre",
        colonnes=(
            "Année",
            *(LIBELLE_CLASSE[c] for c in classes),
            "Trésorerie",
            "Capital restant dû",
            "Patrimoine net",
        ),
        lignes=tuple(
            (
                str(a.annee),
                *(eur(a.actifs_par_classe[c]) for c in classes),
                eur(a.tresorerie),
                eur(a.capital_restant_du),
                eur(a.patrimoine_net),
            )
            for a in toutes
        ),
    )
    # L'excédent que la trésorerie ne reçoit pas a sa colonne quand il existe.
    non_place = any(a.excedent_non_place > 0 for a in r.annees)
    # L'impôt recalculé et son barème ont leur colonne : une année taxée au dernier barème connu
    # le dit sur sa ligne.
    impot = r.impot_recalcule

    def bareme(a) -> str:
        if a.bareme_impot is None:
            return ""
        return f"{a.bareme_impot} (dernier connu)" if a.bareme_reporte else str(a.bareme_impot)

    budget = Tableau(
        titre="Budget de l'année",
        colonnes=(
            "Année",
            "Revenus",
            "Dépenses",
            *(("Revenu imposable", "Impôt sur le revenu", "Barème") if impot else ()),
            "Mensualités de prêt",
            "Versements",
            "Solde",
            *(("Excédent non placé",) if non_place else ()),
            "Événements",
        ),
        lignes=tuple(
            (
                str(a.annee),
                eur(a.revenus),
                eur(a.depenses),
                *(
                    (eur(a.revenu_imposable or 0.0), eur(a.impot_revenu), bareme(a))
                    if impot
                    else ()
                ),
                eur(a.echeances_prets),
                eur(a.versements),
                eur(a.solde_budget),
                *((eur(a.excedent_non_place),) if non_place else ()),
                ", ".join(a.evenements),
            )
            for a in r.annees
        ),
    )
    fin = r.fin
    abscisses = tuple(str(a.annee) for a in toutes)
    composition = Graphique(
        titre="Composition du patrimoine au 31 décembre",
        nature="colonnes_empilees",
        abscisses=abscisses,
        series=(
            *(
                Serie(LIBELLE_CLASSE[c], tuple(a.actifs_par_classe[c] for a in toutes))
                for c in classes
            ),
            Serie("Trésorerie", tuple(a.tresorerie for a in toutes)),
        ),
    )
    trajectoire = Graphique(
        titre="Patrimoine net et capital restant dû",
        nature="aire",
        abscisses=abscisses,
        series=(
            Serie("Patrimoine net", tuple(a.patrimoine_net for a in toutes)),
            *(
                (Serie("Capital restant dû", tuple(a.capital_restant_du for a in toutes)),)
                if any(a.capital_restant_du > 0 for a in toutes)
                else ()
            ),
        ),
        lecture="Valeurs au 31 décembre de chaque année, sous les hypothèses retenues.",
    )
    graphiques = [trajectoire, composition]
    if impot:
        graphiques.append(
            Graphique(
                titre="Impôt sur le revenu recalculé, par année",
                nature="colonnes",
                abscisses=tuple(str(a.annee) for a in r.annees),
                series=(Serie("Impôt sur le revenu", tuple(a.impot_revenu for a in r.annees)),),
                lecture="Impôt de chaque année au barème de son millésime, ou au dernier "
                "barème connu (colonne « Barème » du budget).",
            )
        )
    return Presentation(
        kpis=(
            Kpi(f"Patrimoine net en {fin.annee}", eur(fin.patrimoine_net), sens=HAUT),
            Kpi(f"Patrimoine net en {r.annee_depart}", eur(r.depart.patrimoine_net)),
            Kpi(f"Capital restant dû en {fin.annee}", eur(fin.capital_restant_du), sens=BAS),
            Kpi(f"Trésorerie en {fin.annee}", eur(fin.tresorerie), sens=HAUT),
            *((Kpi(f"Impôt sur le revenu en {fin.annee}", eur(fin.impot_revenu), sens=BAS),) if impot else ()),
        ),
        lecture=lecture_projection(r),
        hypotheses=(*r.hypotheses, MENTION_AMF_SIMULATION),
        tableau=patrimoine,
        avertissements=r.alertes,
        tableaux=(budget,),
        graphiques=tuple(graphiques),
    )


def presenter_capacite_acquisition(r: ResultatCapaciteAcquisition) -> Presentation:
    avertissements = []
    if r.depasse_duree_repere:
        avertissements.append(
            "Durée au-delà du repère de 25 ans (27 ans quand l'entrée en jouissance est "
            "décalée : construction, travaux)."
        )
    if r.usure is not None and r.usure.depasse is not False:
        avertissements.append(r.usure.message)
    ptz = r.ptz if r.ptz is not None and r.ptz.eligible and r.ptz.montant > 0 else None
    kpis = [
        Kpi("Prix maximal du bien", eur(r.prix_maximal), sens=HAUT),
        Kpi("Capital empruntable", eur(r.capital_empruntable), sens=HAUT),
        Kpi("Mensualité maximale", eur(r.mensualite_maximale)),
        Kpi("Frais d'acquisition", eur(r.frais_acquisition), sens=BAS),
        Kpi("Reste à vivre", eur(r.reste_a_vivre), sens=HAUT),
    ]
    if ptz is not None:
        kpis.insert(2, Kpi("Prêt à taux zéro", eur(ptz.montant), sens=HAUT))
    hypotheses = [
        f"Taux d'effort retenu : {pct_fr(r.taux_effort_pct)} des revenus, assurance "
        "comprise, sur la mensualité la plus lourde (HCSF, décision D-HCSF-2021-7 modifiée). "
        "Le repère de 35 % est un signal, pas une décision d'octroi : 20 % des dossiers "
        "d'une banque peuvent en sortir.",
        "Frais d'acquisition calculés sur le prix (émoluments, droits de mutation, "
        "contribution de sécurité immobilière"
        + (f", taux du département {r.departement}" if r.departement else "")
        + "), hors frais de garantie et de dossier du prêt.",
        "Assurance calculée sur le capital initial.",
        "Reste à vivre : revenus mensuels moins toutes les mensualités de prêt ; aucune "
        "règle ne le fixe, chaque banque a son seuil.",
    ]
    if r.usure is not None:
        hypotheses.append(
            f"TAEG indicatif du prêt principal : {pct_fr(r.usure.taeg_pct)}, taux et "
            "assurance compris, hors frais de dossier et de garantie (ils le relèvent)."
        )
        hypotheses.append(hypothese_usure(r.usure))
    if r.ptz is not None:
        hypotheses.append(
            "Prêt à taux zéro sur les barèmes des offres émises du 1er avril 2025 au "
            "31 décembre 2027 (code de la construction, art. D31-10-2 à D31-10-11) ; zone "
            "du logement et situation du foyer telles que déclarées. Le prêt principal est "
            "lissé avec lui : la mensualité totale reste constante et c'est elle qui tient "
            "dans le taux d'effort."
        )
    lignes = [
        ("Revenus mensuels", eur(r.revenus_mensuels)),
        ("Mensualités déjà en cours", eur(r.charges_credit_existantes)),
        ("Mensualité maximale du nouveau financement", eur(r.mensualite_maximale)),
    ]
    if ptz is not None:
        lignes += [
            ("Prêt principal", eur(r.pret_principal)),
            (f"Prêt à taux zéro (tranche {ptz.tranche}, {pct_fr(ptz.quotite_pct)})", eur(ptz.montant)),
            ("Mensualité totale lissée", eur(r.echeance_totale)),
            ("Dont prêt principal pendant le différé", eur(r.mensualite_principal)),
            ("Mensualité du prêt à taux zéro après différé", eur(ptz.mensualite_apres)),
        ]
    lignes += [
        ("Capital empruntable", eur(r.capital_empruntable)),
        ("Apport", eur(r.apport)),
        ("Budget total", eur(r.budget_total)),
        ("Frais d'acquisition", eur(r.frais_acquisition)),
        ("Prix maximal du bien", eur(r.prix_maximal)),
        ("Reste à vivre mensuel", eur(r.reste_a_vivre)),
    ]
    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_capacite_acquisition(r),
        hypotheses=tuple(hypotheses),
        tableau=Tableau(titre="Du revenu au prix", colonnes=("Ligne", "Montant"), lignes=tuple(lignes)),
        avertissements=tuple(avertissements),
        # Repères et notes de saisie.
        internes=tuple(avertissements),
        graphiques=(_financement_et_cout(r),),
    )


def _financement_et_cout(r: ResultatCapaciteAcquisition) -> Graphique:
    """Les deux faces du budget : ce qui le finance (prêt, apport), ce qu'il paie (le
    bien, ses frais). Les deux colonnes ont la même hauteur, c'est le calcul même."""
    ptz = r.ptz.montant if r.ptz is not None and r.ptz.eligible else 0.0
    series = [Serie("Prêt principal" if ptz > 0 else "Capital empruntable", (r.capital_empruntable - ptz, None))]
    if ptz > 0:
        series.append(Serie("Prêt à taux zéro", (ptz, None)))
    if r.apport > 0:
        series.append(Serie("Apport", (r.apport, None)))
    series.append(Serie("Prix du bien", (None, r.prix_maximal)))
    series.append(Serie("Frais d'acquisition", (None, r.frais_acquisition)))
    return Graphique(
        titre="Le financement et ce qu'il paie",
        nature="colonnes_empilees",
        abscisses=("Financement", "Coût de l'achat"),
        series=tuple(series),
        lecture=f"Budget total de {eur(r.budget_total)}, frais d'acquisition compris.",
    )


@_pfu_nomme_une_fois
def presenter_societe_civile(r: ResultatSocieteCivile) -> Presentation:
    if r.regime_le_moins_impose == "indifferent":
        verdict = "Les deux régimes prélèvent le même montant cette année."
    else:
        nom = (
            "l'impôt sur les sociétés"
            if r.regime_le_moins_impose == "is"
            else "l'impôt sur le revenu"
        )
        verdict = f"Cette année, {nom} prélève {eur(r.ecart)} de moins."
    lecture = [
        (
            f"À l'impôt sur le revenu, le résultat foncier de {eur(r.resultat_foncier)} "
            f"est imposé {eur(r.impot_associes_ir)} chez les associés, qu'il soit "
            "distribué ou non."
        ),
        (
            (
                f"À l'impôt sur les sociétés, l'amortissement de {eur(r.amortissement)} "
                f"ramène le résultat à {eur(r.resultat_fiscal_is)}"
                if r.amortissement > 0
                else f"À l'impôt sur les sociétés, sans amortissement, le résultat "
                f"imposable est de {eur(r.resultat_fiscal_is)}"
            )
            + f" : {eur(r.impot_societes)} d'impôt pour la société, puis "
            f"{eur(r.impot_distribution)} sur les {eur(r.distribution)} distribués."
        ),
        verdict,
        (
            "L'économie annuelle de l'impôt sur les sociétés se paie à la revente : la "
            "plus-value s'y calcule sur la valeur nette comptable, sans abattement "
            "pour durée de détention."
        ),
    ]
    if r.deficit_foncier > 0 or r.deficit_is > 0:
        lecture.insert(
            2,
            f"Déficit de l'année : {eur(r.deficit_foncier)} à l'impôt sur le revenu, "
            f"{eur(r.deficit_is)} à l'impôt sur les sociétés, reportables selon leurs "
            "règles propres.",
        )
    # Une colonne par mode, seulement quand sa donnée est saisie.
    direct = r.net_direct is not None
    demembre = r.net_demembre is not None
    if direct:
        lecture.append(
            f"En direct, sans les {eur(r.frais_societe)} de frais propres à la société, "
            f"l'impôt est de {eur(r.impot_direct)} et il reste {eur(r.net_direct)}."
        )
    if demembre:
        lecture.append(
            f"Parts démembrées : le résultat courant est imposé chez l'usufruitier, "
            f"{eur(r.impot_usufruitier)} à sa tranche de {pct_fr(r.tmi_usufruitier_pct)} ; "
            "le nu-propriétaire n'est pas imposé sur ce résultat."
            + (" Le déficit lui revient." if r.deficit_foncier > 0 else "")
        )
    colonnes = (
        ("En direct", "SCI à l'impôt sur le revenu", "SCI à l'impôt sur les sociétés")
        if direct else ("Impôt sur le revenu", "Impôt sur les sociétés")
    ) + (("SCI à l'IR, parts démembrées",) if demembre else ())

    def ligne(libelle: str, en_direct: str, ir: str, is_: str, dem: str | None = None) -> tuple:
        return (libelle, *((en_direct,) if direct else ()), ir, is_, *((ir if dem is None else dem,) if demembre else ()))

    charges = r.charges + r.interets
    lignes = (
        ligne("Loyers", eur(r.loyers_annuels), eur(r.loyers_annuels), eur(r.loyers_annuels)),
        ligne("Charges et intérêts", eur(-charges), eur(-(charges + r.frais_societe)), eur(-(charges + r.frais_societe))),
        ligne("Amortissement", "-", "-", eur(-r.amortissement)),
        ligne("Résultat imposable", eur(max(0.0, r.loyers_annuels - charges)), eur(r.resultat_foncier), eur(r.resultat_fiscal_is)),
        ligne("Impôt de la société", "-", "-", eur(r.impot_societes)),
        ligne(
            "Impôt des associés", eur(r.impot_direct or 0.0), eur(r.impot_associes_ir), eur(r.impot_distribution),
            eur(r.impot_usufruitier) if demembre else None,
        ),
        ligne(
            "Reste après impôts (société et associés)", eur(r.net_direct or 0.0), eur(r.net_ir), eur(r.net_is),
            eur(r.net_demembre) if demembre else None,
        ),
    )
    impots = ((r.impot_direct,) if direct else ()) + (r.impot_associes_ir, r.impot_societes + r.impot_distribution) + (
        (r.impot_usufruitier,) if demembre else ())
    nets = ((r.net_direct,) if direct else ()) + (r.net_ir, r.net_is) + ((r.net_demembre,) if demembre else ())
    abscisses = (("En direct",) if direct else ()) + ("À l'impôt sur le revenu", "À l'impôt sur les sociétés") + (
        ("Parts démembrées",) if demembre else ())
    return Presentation(
        kpis=(
            Kpi("Écart d'imposition sur l'année", eur(r.ecart)),
            Kpi("Net à l'impôt sur le revenu", eur(r.net_ir), sens=HAUT),
            Kpi("Net à l'impôt sur les sociétés", eur(r.net_is), sens=HAUT),
        ),
        lecture=tuple(lecture),
        hypotheses=(
            "Une année d'exploitation, sur des montants déclarés. Le net est ce qui "
            "reste du résultat après impôts, avant remboursement du capital emprunté.",
            "À l'impôt sur les sociétés, ce net compte aussi ce qui reste dans la "
            "société : l'amortissement et la part du résultat non distribuée ne sont "
            "pas versés aux associés.",
            "La plus-value de cession de l'immeuble n'est pas calculée : c'est la "
            "moitié de la décision.",
            "L'option pour l'impôt sur les sociétés devient irrévocable après le "
            "cinquième exercice.",
            f"Distribution imposée au prélèvement forfaitaire unique de "
            f"{pct_fr(r.taux_pfu_pct)} ; l'option pour le barème n'est pas comparée.",
            *(
                ("Parts démembrées : répartition légale du résultat (art. 8 du CGI), sans "
                 "convention entre usufruitier et nu-propriétaire.",) if demembre else ()
            ),
            *_hypothese_refaction(r.refaction_outre_mer_pct, r.refaction_ecartee),
        ),
        tableau=Tableau(
            titre="Les régimes" if (direct or demembre) else "Les deux régimes",
            colonnes=("Ligne", *colonnes),
            lignes=lignes,
        ),
        # Les options côte à côte : ce que chacune prélève, ce qu'elle laisse.
        graphiques=(
            Graphique(
                titre=(
                    "Les régimes sur l'année : impôts et net pour les associés" if (direct or demembre)
                    else "Les deux régimes sur l'année : impôts et net pour les associés"
                ),
                nature="colonnes",
                abscisses=abscisses,
                series=(
                    Serie("Impôts de l'année", impots),
                    Serie("Reste après impôts", nets),
                ),
            ),
        ),
    )


# Les règles du moteur public que les hypothèses couvrent. Le moteur rend la liste des règles
# prises à leur valeur par défaut ; chacune est dite par l'une des phrases ci-dessous. Une règle
# absente s'affiche sous son nom.
HYPOTHESES_DU_MOTEUR: dict[str, dict[str, str]] = {
    PRESIDENT_SAS: {
        "établissement . taux ATMP": "taux",
        "établissement . taux ATMP . taux collectif": "taux",
        "assimilé salarié . cotisations . ATMP . taux fonctions support": "taux",
        "assimilé salarié . cotisations . prévoyances . santé . montant": "sante",
        "assimilé salarié . cotisations . prévoyances . santé . taux employeur": "sante",
        "assimilé salarié . exonérations . JEI": "exonerations",
        "entreprise . date de création": "exonerations",
        "assimilé salarié . régimes spécifiques . alsace moselle": "regime",
        "assimilé salarié . régimes spécifiques . taux réduits": "regime",
        "assimilé salarié . rémunération . avantages en nature": "nature",
        "entreprise . TVA": "tva",
        "entreprise . salariés . effectif . seuil": "effectif",
        "établissement . commune . département": "effectif",
        "établissement . commune . département . outre-mer": "effectif",
        "situation personnelle . domiciliation fiscale à l'étranger": "france",
    },
    GERANT_MAJORITAIRE: {
        "entreprise . activité . commerciale . débit de tabac": "activite",
        "entreprise . activité . saisonnière": "activite",
        "entreprise . date de création": "exonerations",
        "indépendant . cotisations et contributions . cotisations . exonérations . invalidité": "exonerations",
        "situation personnelle . RSA": "exonerations",
        "indépendant . conjoint collaborateur": "conjoint",
        "indépendant . cotisations et contributions . cotisations facultatives": "facultatives",
        "indépendant . revenus de remplacement": "autres",
        "indépendant . revenus étrangers": "autres",
        "indépendant . dividendes . soumis à cotisations sociales": "",
        "établissement . commune . département": "",
        "établissement . commune . département . outre-mer": "",
        "situation personnelle . domiciliation fiscale à l'étranger": "france",
    },
}

_PHRASES_DU_MOTEUR = {
    "taux": "Accidents du travail : le taux collectif par défaut du moteur public.",
    "sante": "Complémentaire santé : le contrat par défaut du moteur public.",
    "exonerations": "Aucune exonération de début d'activité, de zone ou de situation.",
    "exonerations_hors_zone": "Aucune autre exonération (invalidité, revenu de solidarité active).",
    "regime": "Régime général, hors Alsace-Moselle, sans taux réduit.",
    "nature": "Aucun avantage en nature.",
    "tva": "Société assujettie à la taxe sur la valeur ajoutée (pas de taxe sur les salaires).",
    "effectif": (
        "Effectif sous les seuils qui ajoutent des contributions ; aucun versement "
        "mobilité, qui dépend de la commune."
    ),
    "france": "Dirigeant domicilié fiscalement en France.",
    "activite": "Activité ni saisonnière, ni de débit de tabac.",
    "conjoint": "Pas de conjoint collaborateur.",
    "facultatives": "Aucune cotisation facultative (contrat Madelin, plan d'épargne retraite).",
    "autres": "Aucun revenu de remplacement ni revenu perçu à l'étranger.",
}

_INSECABLE = chr(0xA0)
_FINE = chr(0x202F)  # séparateur de milliers, comme `formats_fr`

_NOM_DU_STATUT = {
    PRESIDENT_SAS: "président de SAS",
    GERANT_MAJORITAIRE: "gérant majoritaire",
}


def _hypotheses_du_moteur(r: ResultatDirigeant) -> list[str]:
    couvertes = dict(HYPOTHESES_DU_MOTEUR.get(r.statut, {}))
    if r.exoneration_outre_mer is not None:
        # L'exonération d'outre-mer EST appliquée : « aucune exonération de zone » serait
        # faux. La phrase dit ce qui reste hors calcul.
        couvertes = {k: ("exonerations_hors_zone" if v == "exonerations" else v) for k, v in couvertes.items()}
    familles: list[str] = []
    inconnues: list[str] = []
    for regle in r.hypotheses_moteur:
        if regle not in couvertes:
            inconnues.append(regle)
        elif couvertes[regle] and couvertes[regle] not in familles:
            familles.append(couvertes[regle])
    ordre = [f for f in _PHRASES_DU_MOTEUR if f in familles]
    phrases = [_PHRASES_DU_MOTEUR[f] for f in ordre]
    if inconnues:
        phrases.append(
            "Autres paramètres laissés à la valeur par défaut du moteur public : "
            + ", ".join(inconnues)
            + "."
        )
    return phrases


_COTISATIONS_EXONEREES = (
    "maladie-maternité, indemnités journalières, retraite de base, allocations familiales "
    "et CSG-CRDS"
)


def _lecture_outre_mer(r: ResultatDirigeant) -> list[str]:
    """Ce que l'exonération d'outre-mer a retranché ; rien si le gérant n'est pas établi outre-mer.
    """
    e, s = r.exoneration_outre_mer, r.scenario
    if e is None:
        return []
    revenu = eur(e.revenu_activite)
    if e.regime == "nulle":
        return [
            f"Établi outre-mer, le gérant n'a droit à aucune exonération propre à "
            f"l'outre-mer : son revenu d'activité, {revenu}, dépasse 250{_INSECABLE}% du "
            "plafond de la sécurité sociale."
        ]
    if e.maladie_faibles_revenus:
        comment = f"la cotisation maladie-maternité, exonérée en entier sous 13{_INSECABLE}% du plafond de la sécurité sociale"
    else:
        taux = f"{e.taux_pct:.0f}{_INSECABLE}%"
        comment = (
            f"{taux} des cotisations {_COTISATIONS_EXONEREES} dues sur la part de son revenu "
            "d'activité sous le plafond de la sécurité sociale"
        )
        if e.regime == "degressive":
            comment += (
                f", exonération dégressive car ce revenu, {revenu}, dépasse 150{_INSECABLE}% "
                "du plafond"
            )
    if e.retraites_faibles_revenus:
        comment += " ; ses retraites de base et complémentaire, exonérées sous 390 EUR de revenu"
    return [
        f"Établi outre-mer, le gérant est exonéré de {eur(s.exoneration_outre_mer)} de "
        f"cotisations : {comment}. Cette exonération est déjà déduite des cotisations "
        "ci-dessus."
    ]


def _hypotheses_outre_mer(r: ResultatDirigeant) -> list[str]:
    if r.exoneration_outre_mer is None:
        return []
    annee = (
        "troisième année civile d'activité, supposée entière hors des vingt-quatre premiers mois"
        if r.anciennete_activite == "troisieme_annee"
        else "quatrième année d'activité ou suivante"
    )
    return [
        "Entreprise établie dans le département d'outre-mer du domicile du foyer : taux "
        "d'outre-mer du moteur public, puis l'exonération des articles L756-4, L756-5, "
        "D756-4 et D756-6 du Code de la sécurité sociale, que le moteur public ne calcule "
        f"pas, chiffrée à partir de ces textes ({annee}).",
    ]


@_pfu_nomme_une_fois
def presenter_remuneration_dirigeant(r: ResultatDirigeant) -> Presentation:
    s, o = r.scenario, r.optimum
    nom = _NOM_DU_STATUT[r.statut]
    lecture = [
        (
            f"Sur {eur(r.resultat_avant_remuneration)} de résultat, une rémunération qui "
            f"coûte {eur(s.cout_remuneration)} à la société laisse {eur(s.remuneration_nette)} "
            f"au {nom} avant impôt, après {eur(s.cotisations)} de cotisations sociales."
        ),
        (
            f"Le reste, {eur(s.resultat_avant_is)}, supporte {eur(s.impot_societes)} "
            f"d'impôt sur les sociétés ; {eur(s.dividendes)} sont distribués"
            + (f", {eur(s.mis_en_reserve)} restent en réserve." if s.mis_en_reserve > 0 else ".")
        ),
        (
            f"Après {eur(s.impot_revenu_remuneration)} d'impôt sur le revenu sur la "
            f"rémunération, {eur(s.prelevements_sociaux_dividendes)} de prélèvements "
            f"sociaux et {eur(s.impot_dividendes)} d'impôt sur le dividende, il reste "
            f"{eur(s.revenu_disponible)} au dirigeant."
        ),
    ]
    if s.dividendes_soumis_cotisations > 0:
        # Les cotisations du dividende se paient avec celles de la rémunération : la phrase dit
        # qu'elles y sont comprises.
        lecture.insert(
            2,
            f"Le dividende dépasse {eur(r.seuil_dividendes_tns or 0.0)}, soit 10 % du "
            f"capital, des primes et des comptes courants : {eur(s.dividendes_soumis_cotisations)} "
            "supportent des cotisations sociales au lieu des prélèvements sociaux. Elles "
            f"sont comprises dans les {eur(s.cotisations)} de cotisations ci-dessus, et se "
            "paient avec celles de la rémunération.",
        )
    # L'exonération d'outre-mer se dit juste après les cotisations dont elle est déduite.
    lecture[1:1] = _lecture_outre_mer(r)
    # LES CONTRAINTES SAISIES : le meilleur partage les respecte, et ce qu'elles coûtent se dit
    # contre le meilleur partage sans elles.
    parmi = "Parmi les partages qui respectent les contraintes saisies" if r.contraint else "Parmi les partages balayés"
    if o.cout_remuneration == s.cout_remuneration:
        lecture.append(f"{parmi}, celui-ci laisse le revenu disponible le plus haut.")
    else:
        lecture.append(
            f"{parmi}, le revenu disponible le plus haut est de "
            f"{eur(o.revenu_disponible)}, pour une rémunération qui coûte "
            f"{eur(o.cout_remuneration)} à la société : {eur(o.revenu_disponible - s.revenu_disponible)} "
            f"de {'plus' if o.revenu_disponible >= s.revenu_disponible else 'moins'} que le partage demandé."
        )
    if r.trimestres_optimum is not None:
        lecture.append(
            f"Ce partage valide {_trimestres_fr(r.trimestres_optimum)} de retraite dans l'année, "
            f"pour {_trimestres_fr(r.trimestres_minimum)} demandés."
        )
    if r.optimum_libre is not None:
        lecture.append(
            f"Sans les contraintes saisies, le meilleur partage laisserait "
            f"{eur(r.optimum_libre.revenu_disponible)} pour une rémunération qui coûte "
            f"{eur(r.optimum_libre.cout_remuneration)} : elles retirent "
            f"{eur(r.optimum_libre.revenu_disponible - o.revenu_disponible)} au revenu "
            "disponible de l'année."
        )
    avertissements = []
    # Sans rémunération, les cotisations minimales restent dues.
    if s.remuneration_nette < 0 and (s.cout_remuneration == 0 or s.dividendes_soumis_cotisations <= 0):
        avertissements.append(
            "Sans rémunération, le gérant majoritaire doit encore des cotisations "
            "minimales : elles sont à sa charge."
        )
    # Chez un gérant majoritaire, la rémunération nette est après toutes les cotisations, celles
    # du dividende comprises. À faible rémunération et fort dividende, elle passe sous zéro.
    if any(x.dividendes_soumis_cotisations > 0 for x in (s, *r.grille)):
        avertissements.append(
            "La rémunération nette s'entend après toutes les cotisations du gérant, celles "
            "dues sur la part du dividende au-delà de 10 % du capital comprises : elle "
            "peut être négative quand la rémunération est faible et le dividende élevé. "
            "Le revenu disponible, lui, compte tout."
        )

    def ligne(x) -> tuple[str, ...]:
        return (
            eur(x.cout_remuneration), eur(x.remuneration_nette), eur(x.dividendes),
            eur(x.prelevements_totaux), eur(x.revenu_disponible),
        )

    lignes_cotisations: tuple[tuple[str, str], ...] = (("dont cotisations sociales", eur(s.cotisations)),)
    if r.exoneration_outre_mer is not None:
        lignes_cotisations = (
            ("dont cotisations sociales, après l'exonération d'outre-mer", eur(s.cotisations)),
            ("Exonération d'outre-mer, déjà déduite", eur(s.exoneration_outre_mer)),
        )

    return Presentation(
        kpis=(
            Kpi("Revenu disponible du dirigeant", eur(s.revenu_disponible), sens=HAUT),
            Kpi("Prélèvements, tous confondus", eur(s.prelevements_totaux), sens=BAS),
            Kpi("Revenu disponible au meilleur partage", eur(o.revenu_disponible), sens=HAUT),
            Kpi("Coût de la rémunération au meilleur partage", eur(o.cout_remuneration)),
        ),
        lecture=tuple(lecture),
        avertissements=tuple(avertissements),
        hypotheses=(
            f"Barèmes et règles de cotisations de {r.annee}. Le dividende de l'exercice se "
            "verse au plus tôt l'année suivante, après l'approbation des comptes : ses "
            "prélèvements sociaux sont ceux des taux votés les plus récents.",
            "Cotisations sociales calculées par le moteur public de l'URSSAF, exécuté "
            "sur cet ordinateur.",
            *_hypotheses_outre_mer(r),
            *_hypotheses_du_moteur(r),
            f"Dividende au prélèvement forfaitaire unique (impôt de 12,8{_INSECABLE}% et "
            f"prélèvements sociaux de {pct_fr(r.taux_ps_pct).replace(' ', _INSECABLE)}) ; "
            "l'option pour le barème "
            "n'est pas comparée.",
            f"Rémunération imposée après la déduction forfaitaire de 10{_INSECABLE}% ; la "
            "contribution exceptionnelle sur les hauts revenus n'est pas calculée.",
            # Une contribution non calculée se dit, comme la CEHR.
            f"La contribution sociale de 3,3{_INSECABLE}% sur l'impôt sur les sociétés, due "
            f"au-delà de 763{_INSECABLE}000{_INSECABLE}€ d'impôt, n'est pas calculée.",
            (
                "Trimestres de retraite validés dans l'année lus au moteur public, sur la "
                "rémunération de chaque partage ; les autres droits (pension, prévoyance) "
                "ne sont pas chiffrés ici."
                if r.trimestres_minimum
                else "Le calcul compare des revenus disponibles. Il ne chiffre pas les droits "
                "que les cotisations ouvrent (retraite, prévoyance), qui diffèrent d'un "
                "statut à l'autre."
            ),
            *(
                (f"Réserve minimum gardée dans la société : {eur(r.reserve_minimum)}, le "
                 "dividende de chaque partage s'arrête avant elle.",)
                if r.reserve_minimum else ()
            ),
        ),
        tableau=Tableau(
            titre="Du résultat au revenu disponible",
            colonnes=("Ligne", "Montant"),
            lignes=(
                ("Résultat avant la rémunération du dirigeant", eur(r.resultat_avant_remuneration)),
                ("Coût de la rémunération", eur(-s.cout_remuneration)),
                *lignes_cotisations,
                ("dont rémunération nette avant impôt", eur(s.remuneration_nette)),
                ("Résultat avant impôt sur les sociétés", eur(s.resultat_avant_is)),
                ("Impôt sur les sociétés", eur(-s.impot_societes)),
                ("Dividende distribué", eur(s.dividendes)),
                ("Mis en réserve", eur(s.mis_en_reserve)),
                ("Prélèvements sociaux sur le dividende", eur(-s.prelevements_sociaux_dividendes)),
                ("Impôt sur le dividende", eur(-s.impot_dividendes)),
                ("Impôt sur le revenu sur la rémunération", eur(-s.impot_revenu_remuneration)),
                ("Revenu disponible du dirigeant", eur(s.revenu_disponible)),
            ),
        ),
        tableaux=(
            Tableau(
                titre="Tous les partages, de tout en dividendes à tout en rémunération",
                colonnes=(
                    "Coût de la rémunération", "Rémunération nette", "Dividende",
                    "Prélèvements", "Revenu disponible",
                ),
                lignes=tuple(ligne(x) for x in r.grille),
            ),
            *_trois_partages_dirigeant(r),
        ),
        graphiques=_graphiques_dirigeant(r),
    )


def _trimestres_fr(n: float | int | None) -> str:
    n = int(n or 0)
    return f"{n}{_INSECABLE}trimestre" + ("s" if n > 1 else "")


def _trois_partages_dirigeant(r: ResultatDirigeant) -> tuple[Tableau, ...]:
    """Tout en rémunération, le partage demandé, tout en dividendes et le meilleur partage balayé,
    côte à côte. Un partage que le moteur n'a pas su évaluer n'y figure pas.
    """
    par_cout = {x.cout_remuneration: x for x in r.grille}
    lignes = []
    for libelle, x in (
        ("Tout en rémunération", par_cout.get(r.resultat_avant_remuneration)),
        ("Partage demandé", r.scenario),
        ("Tout en dividendes", par_cout.get(0.0)),
        ("Meilleur partage", r.optimum),
    ):
        if x is not None:
            lignes.append((
                libelle, eur(x.cout_remuneration), eur(x.dividendes),
                eur(x.prelevements_totaux), eur(x.revenu_disponible),
            ))
    if len(lignes) < 3:
        return ()
    return (
        Tableau(
            titre="Les partages comparés",
            colonnes=(
                "Partage", "Coût de la rémunération", "Dividende", "Prélèvements",
                "Revenu disponible",
            ),
            lignes=tuple(lignes),
        ),
    )


def _en_milliers(v: float, decimales: int) -> str:
    """« 10,5 k€ » à `decimales` chiffres après la virgule (zéros de fin retirés) ;
    au-dessous de mille euros, le montant exact."""
    if abs(v) < 1_000:
        return eur(v)
    nombre = Decimal(str(abs(v) / 1_000)).quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    entier, _, fraction = f"{nombre:f}".partition(".")
    fraction = fraction.rstrip("0")
    texte = f"{int(entier):,}".replace(",", _FINE) + (f",{fraction}" if fraction else "")
    return f"{'-' if v < 0 else ''}{texte}{_INSECABLE}k€"


def _montants_distincts(valeurs: tuple[float, ...]) -> tuple[str, ...]:
    """Des montants en valeur courte, mais deux montants différents ne s'écrivent jamais pareil : on
    prend la première écriture qui les distingue tous, de la plus courte à la plus précise.
    """
    candidats = (
        lambda v: valeur_courte(v, "eur"),
        lambda v: _en_milliers(v, 0),
        lambda v: _en_milliers(v, 1),
        lambda v: _en_milliers(v, 2),
        eur,
    )
    for ecrire in candidats:
        textes = tuple(ecrire(v) for v in valeurs)
        if len(set(textes)) == len(set(valeurs)):
            return textes
    return tuple(eur(v) for v in valeurs)


def _graphiques_dirigeant(r: ResultatDirigeant) -> tuple[Graphique, ...]:
    """Le revenu disponible sur tous les partages balayés, le meilleur marqué d'un
    repère ; puis ce que devient le résultat au partage demandé."""
    s, o = r.scenario, r.optimum
    le_plus_haut = (
        "Parmi les partages qui respectent les contraintes saisies, le revenu disponible le plus haut"
        if r.contraint
        else "Le revenu disponible le plus haut"
    )
    graphiques = []
    if len(r.grille) >= 3:
        graphiques.append(
            Graphique(
                titre="Revenu disponible selon le coût de la rémunération",
                nature="courbe",
                # Le coût de la rémunération en abscisse, en valeur courte.
                abscisses=_montants_distincts(tuple(x.cout_remuneration for x in r.grille)),
                series=(Serie("Revenu disponible", tuple(x.revenu_disponible for x in r.grille)),),
                repere=o.revenu_disponible,
                repere_libelle=f"Meilleur partage : {eur(o.revenu_disponible)}",
                lecture=(
                    "De tout en dividendes, à gauche, à tout en rémunération, à droite. "
                    f"{le_plus_haut}, {eur(o.revenu_disponible)}, "
                    f"correspond à une rémunération qui coûte {eur(o.cout_remuneration)} à "
                    "la société."
                ),
            )
        )
    devenir = _barres_triees(
        "Ce que devient le résultat de la société, au partage demandé",
        [
            ("Revenu disponible du dirigeant", s.revenu_disponible),
            ("Cotisations sociales", s.cotisations),
            ("Impôt sur les sociétés", s.impot_societes),
            ("Impôt sur la rémunération", s.impot_revenu_remuneration),
            ("Prélèvements sociaux du dividende", s.prelevements_sociaux_dividendes),
            ("Impôt sur le dividende", s.impot_dividendes),
            ("Mis en réserve", s.mis_en_reserve),
        ],
        lecture=(
            f"Le résultat de {eur(r.resultat_avant_remuneration)} se partage entre ce que "
            "garde le dirigeant"
            + (", ce qui reste en réserve" if s.mis_en_reserve > 0 else "")
            + " et les prélèvements."
        ),
    )
    if devenir is not None:
        graphiques.append(devenir)
    return tuple(graphiques)


@_pfu_nomme_une_fois
def presenter_per(r: ResultatPerDeduction) -> Presentation:
    lecture = [
        (
            f"Sur un versement de {eur(r.versement)}, {eur(r.versement_deductible)} "
            f"sont déductibles (plafond disponible : {eur(r.plafond_disponible)})."
        ),
        (
            f"L'économie d'impôt est de {eur(r.economie_impot)} : l'effort net d'épargne "
            f"est de {eur(r.effort_net)}, l'impôt finance "
            f"{pct_fr(r.taux_de_financement_pct)} du versement."
        ),
        (
            "Économie calculée en refaisant l'impôt du foyer avec et sans le "
            "versement, pas en « TMI x versement »."
        ),
    ]
    if r.versement_non_deductible > 0:
        # UN EXCÉDENT DE VERSEMENT NE SE REPORTE PAS : seul le plafond NON UTILISÉ se reporte
        # sur les années suivantes (art. 163 quatervicies, I-2). Versé, l'excédent suit le
        # régime des versements non déduits.
        lecture.append(
            f"{eur(r.versement_non_deductible)} dépassent le plafond : ils ne déduisent rien "
            "et ne se reportent pas ; versés, ils suivent le régime des versements non déduits."
        )
    if r.revenus_nets_de_frais is not None:
        lecture.append(
            f"Plafond de {eur(r.plafond_annuel)} : 10 % des revenus de {r.annee_assiette} nets "
            f"de frais professionnels ({eur(r.revenus_saisis)} déclarés, "
            f"{eur(r.revenus_nets_de_frais)} après la déduction forfaitaire de 10 %), "
            "10 % du PASS au moins."
        )
    if r.origine_plafond == "avis":
        lecture.append(
            f"Plafond de l'avis d'imposition retenu : {eur(r.plafond_annuel)}, reports des "
            "années non utilisées compris."
        )
    if r.non_deductible_apres_70_ans:
        lecture.insert(
            0,
            "Versé à 70 ans ou plus, depuis le 1er janvier 2026, le versement ne se déduit "
            "plus (loi de finances pour 2026) : il suit le régime des versements non déduits.",
        )
    if r.mutualisation_ecartee_70_ans:
        lecture.append(
            "Un membre du couple a 70 ans : la mutualisation des plafonds est sans objet "
            "depuis 2026."
        )
    if r.deduit_sur_le_conjoint > 0:
        lecture.append(
            f"{eur(r.deduit_sur_le_conjoint)} du versement utilisent le plafond du conjoint "
            "(mutualisation, à cocher sur la déclaration)."
        )
    # Une note de saisie, et une hypothèse.
    note_age = (
        "Âge du souscripteur non saisi : la déduction suppose qu'il a moins de 70 ans. "
        "Depuis le 1er janvier 2026, un versement fait à 70 ans ou plus ne se déduit plus."
        if r.age_non_saisi_regle_70_ans
        else None
    )
    hypothese_age = (
        ("Souscripteur de moins de 70 ans : depuis le 1er janvier 2026, un versement fait "
         "à 70 ans ou plus ne se déduit plus.",)
        if note_age
        else ()
    )
    return Presentation(
        avertissements=(note_age,) if note_age else (),
        internes=(note_age,) if note_age else (),
        kpis=(
            Kpi("Économie d'impôt", eur(r.economie_impot), sens=HAUT),
            Kpi("Effort net d'épargne", eur(r.effort_net), sens=BAS),
            Kpi("Plafond disponible", eur(r.plafond_disponible)),
        ),
        lecture=tuple(lecture),
        hypotheses=(
            "Les cotisations déjà prises sur le plafond (article 83, abondement, "
            "Madelin) viennent en moins quand elles sont indiquées.",
            "Le plafond du conjoint ne s'ajoute que pour un couple soumis à imposition "
            "commune, sur option de la déclaration.",
            "La sortie du PER est imposée à son tour : "
            "l'avantage d'entrée se rejoue en partie à la sortie.",
            *hypothese_age,
        ),
        tableau=Tableau(
            titre="Du versement à l'économie d'impôt",
            colonnes=("Ligne", "Montant"),
            lignes=tuple(
                ligne
                for ligne in (
                    ("Versement", eur(r.versement)),
                    (
                        ("Cotisations déjà prises sur le plafond", eur(-r.cotisations_deja_deduites))
                        if r.cotisations_deja_deduites > 0
                        else None
                    ),
                    (
                        ("Plafond du conjoint (mutualisation)", eur(r.plafond_conjoint_mutualise))
                        if r.plafond_conjoint_mutualise > 0
                        else None
                    ),
                    ("Plafond de déduction disponible", eur(r.plafond_disponible)),
                    ("Part déductible du versement", eur(r.versement_deductible)),
                    (
                        ("Part au-delà du plafond, non déductible", eur(r.versement_non_deductible))
                        if r.versement_non_deductible > 0
                        else None
                    ),
                    ("Impôt du foyer sans le versement", eur(r.impot_sans_versement)),
                    ("Impôt du foyer avec le versement", eur(r.impot_avec_versement)),
                    ("Économie d'impôt", eur(r.economie_impot)),
                    ("Effort net d'épargne (versement moins économie d'impôt)", eur(r.effort_net)),
                    ("Part du versement financée par l'impôt", pct_fr(r.taux_de_financement_pct)),
                )
                if ligne is not None
            ),
        ),
        # Deux situations comparées : l'impôt de l'année, sans puis avec le versement.
        graphiques=(
            _colonnes_comparees(
                "L'impôt du foyer, sans et avec le versement",
                ("Sans le versement", "Avec le versement"),
                (r.impot_sans_versement, r.impot_avec_versement),
                lecture=f"L'écart entre les deux colonnes est l'économie d'impôt : {eur(r.economie_impot)}.",
            ),
        ),
    )


@_pfu_nomme_une_fois
def presenter_flat_tax(r: ResultatFlatTax) -> Presentation:
    """PFU contre option barème."""
    verdicts = {
        "pfu": "Le PFU est la meilleure option",
        "bareme": "L'option barème est la meilleure option",
        "indifferent": "Les deux options se valent",
    }
    lignes: list[tuple[str, str, str]] = [("Revenu perçu", eur(r.montant), eur(r.montant))]
    if r.abattement_dividendes > 0:
        lignes.append(
            ("Abattement de 40 % des dividendes (option barème seulement)", "-",
             eur(-r.abattement_dividendes))
        )
    if r.csg_deductible > 0 and not r.csg_deductible_annee_suivante:
        lignes.append(
            ("CSG déductible de l'année (6,8 points, option barème seulement)", "-",
             eur(-r.csg_deductible))
        )
    lignes += [
        ("Revenu imposé", eur(r.base_pfu), eur(r.base_bareme)),
        (
            "Taux d'impôt sur le revenu",
            pct_fr(12.8),
            f"barème du foyer (tranche de {pct_fr(r.tmi_pct)})",
        ),
        ("Impôt sur le revenu", eur(r.ir_pfu), eur(r.ir_bareme)),
        (
            f"Prélèvements sociaux ({pct_fr(r.taux_ps_pct)})",
            eur(r.prelevements_sociaux),
            eur(r.prelevements_sociaux),
        ),
        ("Total prélevé", eur(r.total_pfu), eur(r.total_bareme)),
        ("Net perçu", eur(r.montant - r.total_pfu), eur(r.montant - r.total_bareme)),
    ]
    if r.csg_deductible_annee_suivante and r.csg_deductible > 0:
        lignes.append(
            (
                "Économie d'impôt de l'année suivante (CSG déductible), non comptée ci-dessus",
                "-",
                eur(r.economie_csg_annee_suivante),
            )
        )
    return Presentation(
        kpis=(
            Kpi("Prélèvement forfaitaire unique (PFU)", eur(r.total_pfu), sens=BAS),
            Kpi("Option barème", eur(r.total_bareme), sens=BAS),
            Kpi("Écart", eur(r.ecart)),
        ),
        lecture=(
            (
                f"{verdicts[r.option_conseillee]} : {eur(r.total_pfu)} au PFU "
                f"contre {eur(r.total_bareme)} à l'option barème, soit {eur(r.ecart)} "
                "d'écart."
            ),
            (
                f"À l'option barème, le revenu s'ajoute au foyer (tranche marginale "
                f"{pct_fr(r.tmi_pct)}) ; l'impôt est recalculé en entier, pas "
                "estimé par la tranche marginale seule."
            ),
            (
                f"Les prélèvements sociaux ({pct_fr(r.taux_ps_pct)}, soit "
                f"{eur(r.prelevements_sociaux)}) sont identiques dans les deux "
                "options : ils ne départagent pas."
            ),
            *_lecture_csg_flat_tax(r),
        ),
        hypotheses=(
            "L'option barème est globale : elle emporte tous les revenus "
            "mobiliers du foyer de l'année ; la comparaison suppose que ce "
            "revenu est le seul.",
            (
                "CSG déductible de l'année suivante estimée au taux marginal de cette "
                "année, hors du total prélevé."
                if r.csg_deductible_annee_suivante
                else "Prélèvements sociaux prélevés à la source par l'établissement payeur : "
                "la CSG déductible de l'option se déduit l'année même."
            ),
            "Abattements de durée sur titres acquis avant 2018 non appliqués.",
        ),
        tableau=Tableau(
            titre="Les deux options, poste par poste",
            colonnes=("Poste", "PFU", "Option barème"),
            lignes=tuple(lignes),
        ),
        # Deux options côte à côte, chacune en deux étages : les prélèvements sociaux sont les
        # mêmes, l'impôt fait la différence.
        graphiques=(
            Graphique(
                titre="Ce que prélève chaque option",
                nature="colonnes_empilees",
                abscisses=("PFU", "Option barème"),
                series=(
                    Serie("Impôt sur le revenu", (r.ir_pfu, r.ir_bareme)),
                    Serie("Prélèvements sociaux", (r.prelevements_sociaux, r.prelevements_sociaux)),
                ),
                lecture=f"{eur(r.total_pfu)} au PFU, {eur(r.total_bareme)} à l'option barème.",
            ),
        ),
    )


def _lecture_csg_flat_tax(r: ResultatFlatTax) -> tuple[str, ...]:
    """La CSG déductible de l'option barème, dite et chiffrée."""
    if not r.csg_deductible:
        return ()
    if not r.csg_deductible_annee_suivante:
        return (
            f"À l'option barème, {eur(r.csg_deductible)} de CSG (6,8 points) se déduisent du "
            "revenu de l'année : l'impôt au barème en tient compte.",
        )
    phrase = (
        f"À l'option barème, {eur(r.csg_deductible)} de CSG (6,8 points) se déduiront du "
        f"revenu de l'année suivante : environ {eur(r.economie_csg_annee_suivante)} d'impôt "
        "en moins, hors du total prélevé."
    )
    if r.option_conseillee == "pfu" and r.economie_csg_annee_suivante > r.ecart:
        phrase += " En la comptant, l'option barème reprend l'avantage."
    return (phrase,)


def _hypothese_frais_pv(r: ResultatPlusValueImmo) -> str:
    """Les frais d'acquisition retenus, tels qu'ils l'ont été (art. 150 VB, II, 4°)."""
    if r.frais_au_forfait:
        return "Frais d'acquisition au forfait de 7,5 % du prix d'acquisition."
    if r.frais_retenus > 0:
        return "Frais d'acquisition retenus pour leur montant réel."
    return "Aucuns frais d'acquisition ajoutés au prix : ni forfait, ni montant réel."


def _hypothese_travaux_pv(r: ResultatPlusValueImmo) -> str:
    """Le forfait de 15 % ne joue que demandé et au-delà de cinq ans de détention (art. 150 VB, II,
    4°) ; le moteur l'ignore sinon."""
    if r.travaux_au_forfait:
        return (
            "Travaux au forfait de 15 % du prix d'acquisition, le bien étant détenu depuis "
            "plus de cinq ans (art. 150 VB, II, 4° du CGI)."
        )
    if r.travaux_retenus > 0:
        return (
            "Travaux retenus pour leur montant réel, hors de ceux déjà déduits des revenus."
        )
    return "Aucuns travaux ajoutés au prix d'acquisition."


def presenter_pv_immo(r: ResultatPlusValueImmo) -> Presentation:
    from calculateurs_charlie.fiscalite.plus_value_immobiliere import EXONERATIONS

    lecture = [
        (
            f"La plus-value brute est de {eur(r.plus_value_brute)} (prix "
            f"d'acquisition corrigé : {eur(r.prix_acquisition_corrige)})."
        ),
    ]
    if r.amortissements_reintegres > 0:
        lecture.append(
            f"Les {eur(r.amortissements_reintegres)} d'amortissements déduits en location "
            "meublée minorent le prix d'acquisition (cessions depuis le 15 février 2025) : "
            "la plus-value en est majorée d'autant."
        )
    if r.exoneration is not None:
        lecture.append(
            f"Cession exonérée ({EXONERATIONS[r.exoneration]}) : ni impôt ni prélèvements "
            "sociaux, sur la qualification retenue."
        )
    else:
        lecture.append(
            f"Après {r.duree_detention_ans} ans de détention, l'abattement "
            f"atteint {pct_fr(r.abattement_ir_pct)} pour l'impôt et "
            f"{pct_fr(r.abattement_ps_pct)} pour les prélèvements sociaux : "
            f"{eur(r.impot_ir)} d'impôt (19 %), {eur(r.surtaxe)} de surtaxe, "
            f"{eur(r.prelevements_sociaux)} de prélèvements sociaux "
            f"({pct_fr(r.taux_ps_pct)})."
        )
        lecture.append(
            "L'exonération d'impôt est acquise après 22 ans de détention, "
            "celle des prélèvements sociaux après 30 ans."
        )
    hypotheses = [
        "Les exonérations (résidence principale, première cession avec remploi, cession "
        "de moins de 15 000 €, retraités à faibles ressources) relèvent d'une "
        "qualification juridique : elles ne s'appliquent que retenues au dossier.",
        _hypothese_frais_pv(r),
        _hypothese_travaux_pv(r),
    ]
    if r.annee_cession == 2027:
        hypotheses.append(
            "Vente en 2027 d'un logement loué en meublé non professionnel : la plus-value n'est pas imposée si tout le prix est "
            "réemployé dans les neuf mois pour un logement loué sous le statut du bailleur privé (CGI, art. 150 U, V, et 31, I, 1°, i ; loi "
            "n° 2026-1330, art. 17). Ce cas n'est pas calculé ici."
        )
    if r.surtaxe > 0:
        # LA SURTAXE NE VISE PAS UN TERRAIN À BÂTIR (art. 1609 nonies G) ; le moteur ne connaît
        # pas la nature du bien.
        hypotheses.append(
            "La surtaxe sur les plus-values élevées (art. 1609 nonies G du CGI) est calculée "
            "pour un immeuble bâti : la cession d'un terrain à bâtir n'y est pas soumise."
        )
    if r.amortissements_reintegres > 0:
        hypotheses.append(
            "Les forfaits se calculent sur le prix d'acquisition de l'acte, avant la "
            "minoration des amortissements : aucun texte lu ne tranche ce point. Les "
            "résidences étudiantes, seniors et les établissements médico-sociaux sont "
            "hors de la minoration (art. 150 VB, III)."
        )
    frais_libelle = "Frais d'acquisition (forfait 7,5 %)" if r.frais_au_forfait else "Frais d'acquisition (réels)"
    travaux_libelle = "Travaux (forfait 15 %)" if r.travaux_au_forfait else "Travaux (réels)"
    return Presentation(
        kpis=(
            Kpi("Imposition totale", eur(r.imposition_totale), sens=BAS),
            Kpi("Net vendeur", eur(r.net_vendeur), sens=HAUT),
            Kpi("Plus-value brute", eur(r.plus_value_brute)),
        ),
        lecture=tuple(lecture),
        hypotheses=tuple(hypotheses),
        tableau=Tableau(
            titre="De la plus-value à l'imposition",
            colonnes=("Étape", "Impôt sur le revenu", "Prélèvements sociaux"),
            lignes=tuple(
                ligne
                for ligne in (
                    ("Prix de cession", eur(r.prix_vente), eur(r.prix_vente)),
                    ("Prix d'acquisition", eur(-r.prix_achat), eur(-r.prix_achat)),
                    (
                        (
                            "Amortissements déduits, réintégrés",
                            eur(r.amortissements_reintegres),
                            eur(r.amortissements_reintegres),
                        )
                        if r.amortissements_reintegres > 0
                        else None
                    ),
                    ((frais_libelle, eur(-r.frais_retenus), eur(-r.frais_retenus)) if r.frais_retenus > 0 else None),
                    ((travaux_libelle, eur(-r.travaux_retenus), eur(-r.travaux_retenus)) if r.travaux_retenus > 0 else None),
                    ("Plus-value brute", eur(r.plus_value_brute), eur(r.plus_value_brute)),
                    (
                        f"Abattement pour {ans_fr(r.duree_detention_ans)} de détention",
                        pct_fr(r.abattement_ir_pct),
                        pct_fr(r.abattement_ps_pct),
                    ),
                    ("Plus-value imposable", eur(r.pv_imposable_ir), eur(r.pv_imposable_ps)),
                    ("Taux", pct_fr(19.0), pct_fr(r.taux_ps_pct)),
                    ("Impôt et prélèvements", eur(r.impot_ir), eur(r.prelevements_sociaux)),
                    (("Surtaxe des plus-values élevées", eur(r.surtaxe), "-") if r.surtaxe > 0 else None),
                )
                if ligne is not None
            ),
        ),
        graphiques=_graphiques_pv_immo(r),
    )


def _graphiques_pv_immo(r: ResultatPlusValueImmo) -> tuple[Graphique, ...]:
    """Ce que l'abattement pour durée de détention retire de la plus-value, assiette par
    assiette. Sans abattement (moins de six ans), les trois colonnes seraient égales :
    rien à montrer."""
    if r.plus_value_brute <= 0 or (r.abattement_ir_pct <= 0 and r.abattement_ps_pct <= 0):
        return ()
    return (
        _colonnes_comparees(
            "La plus-value, avant et après l'abattement pour durée de détention",
            ("Plus-value brute", "Imposable à l'impôt", "Imposable aux prélèvements sociaux"),
            (r.plus_value_brute, r.pv_imposable_ir, r.pv_imposable_ps),
            lecture=(
                f"Après {ans_fr(r.duree_detention_ans)} de détention : abattement de "
                f"{pct_fr(r.abattement_ir_pct)} pour l'impôt, de "
                f"{pct_fr(r.abattement_ps_pct)} pour les prélèvements sociaux."
            ),
        ),
    )


def presenter_frais_notaire(r: ResultatFraisNotaire) -> Presentation:
    from calculateurs_charlie.fiscalite.frais_notaire import (
        LIBELLE_DEPARTEMENT_OUTRE_MER,
        SOURCE_DMTO,
    )

    type_texte = {
        "ancien": "dans l'ancien",
        "neuf": "dans le neuf",
        "terrain": "pour un terrain acheté à un particulier",
    }[r.type_bien]
    # Les composantes s'additionnent au total affiché. Les émoluments toutes taxes (et dans le
    # tableau, leur TVA) absorbent l'écart : un euro au plus, dans l'arrondi de leur valeur
    # exacte.
    formalites = r.debours + (
        r.formalites_ht * (1.0 + r.tva_emoluments_pct / 100.0) if r.formalites_estimees else 0.0
    )
    formalites = float(round(formalites))
    emoluments_ttc = r.total - r.droits_mutation - r.contribution_securite - formalites
    lieu = ""
    if r.departement:
        nom = LIBELLE_DEPARTEMENT_OUTRE_MER.get(r.departement)
        lieu = f" ({nom})" if nom else f" (département {r.departement})"
    taux_libelle = (
        "taxe de publicité foncière réduite, sur le prix hors TVA"
        if r.type_bien == "neuf"
        else f"taux départemental {pct_fr(r.taux_departemental_pct)}"
        + (", première propriété" if r.premiere_propriete else "")
    )
    lecture = [
        (
            f"Pour {eur(r.prix)} {type_texte}{lieu}, les frais ressortent à "
            f"{eur(r.total)}, soit {pct_fr(r.part_du_prix_pct)} du prix."
        ),
        (
            f"Le détail : {eur(r.droits_mutation)} de droits de mutation ({taux_libelle}), "
            f"{eur(emoluments_ttc)} d'émoluments du notaire (barème tarifé"
            + (f", majoré de {pct_fr(r.majoration_outre_mer_pct)} outre-mer" if r.majoration_outre_mer_pct else "")
            + ")"
            + (f", {eur(formalites)} de formalités et débours" if formalites > 0 else "")
            + f" et {eur(r.contribution_securite)} de contribution de sécurité immobilière."
        ),
    ]
    # L'impôt (droits et contribution de sécurité) n'est l'essentiel que dans l'ancien : dans le
    # neuf, la taxe réduite pèse moins que le notaire et ses formalités.
    impots = r.droits_mutation + r.contribution_securite
    if impots * 2 > r.total:
        lecture.append(
            f"L'essentiel de ces frais est de l'impôt ({eur(impots)}), pas la "
            "rémunération du notaire."
        )
    elif r.type_bien == "neuf":
        lecture.append(
            "Dans le neuf, les droits sont réduits : l'essentiel des frais rémunère le "
            "notaire et ses formalités."
        )
    hypotheses = []
    if r.formalites_estimees:
        hypotheses.append(
            "Formalités et débours estimés par les forfaits du calcul en ligne du notariat "
            "(850 € hors taxe de formalités, 400 € de débours) : le montant réel dépend "
            "de l'acte, le notaire le donne."
        )
    elif formalites == 0:
        hypotheses.append(
            "Hors débours et émoluments de formalités (de l'ordre de 1 250 € selon le "
            "calcul en ligne du notariat), variables selon l'acte."
        )
    if r.departement:
        hypotheses.append(f"Taux du département lu au {SOURCE_DMTO}.")
    if r.type_bien == "neuf":
        hypotheses.append(
            f"Prix saisi toutes taxes, TVA immobilière à {pct_fr(r.tva_immobiliere_pct)} : "
            "la taxe de publicité foncière (0,715 %) porte sur le prix hors TVA "
            "(BOI-ENR-DMTOI-10-10-20-20, § 210). Une TVA à taux réduit (zone ANRU, "
            "quartier prioritaire, location-accession) change ce prix hors TVA."
        )
    else:
        hypotheses.append(
            "La faculté de porter le droit départemental à 5 % (loi de finances 2025, "
            "jusqu'au 31/03/2028) ne s'applique pas à une première propriété destinée à la "
            "résidence principale : elle garde le taux de l'art. 1594 D (4,50 % en général)."
        )
    hypotheses.append(
        "Hors frais de garantie et de dossier du prêt, et hors remise éventuelle du "
        "notaire sur la part du prix au-delà de 100 000 €."
    )
    lignes = [
        (
            f"Droits de mutation ({taux_libelle})",
            eur(r.droits_mutation),
        ),
        ("Émoluments du notaire, hors taxe", eur(r.emoluments_ht)),
        (
            f"TVA sur les émoluments ({pct_fr(r.tva_emoluments_pct)})",
            eur(emoluments_ttc - r.emoluments_ht),
        ),
    ]
    if formalites > 0:
        lignes.append(("Formalités et débours" + (" (estimation)" if r.formalites_estimees else ""), eur(formalites)))
    lignes += [
        ("Contribution de sécurité immobilière", eur(r.contribution_securite)),
        ("Frais d'acquisition", eur(r.total)),
        ("Part du prix", pct_fr(r.part_du_prix_pct)),
    ]
    return Presentation(
        kpis=(
            Kpi("Frais d'acquisition", eur(r.total), sens=BAS),
            Kpi("Part du prix", pct_fr(r.part_du_prix_pct)),
            Kpi("Droits de mutation", eur(r.droits_mutation), sens=BAS),
        ),
        lecture=tuple(lecture),
        hypotheses=tuple(hypotheses),
        tableau=Tableau(
            titre="Les frais, composante par composante",
            colonnes=("Composante", "Montant"),
            lignes=tuple(lignes),
        ),
        graphiques=tuple(
            g
            for g in (
                _barres_triees(
                    "Les frais d'acquisition, composante par composante",
                    [
                        ("Droits de mutation", r.droits_mutation),
                        ("Émoluments du notaire", emoluments_ttc),
                        ("Formalités et débours", formalites),
                        ("Contribution de sécurité immobilière", r.contribution_securite),
                    ],
                    lecture="Émoluments du notaire toutes taxes comprises.",
                ),
            )
            if g is not None
        ),
    )


def presenter_credit(r: ResultatCredit) -> Presentation:
    tableau = Tableau(
        titre="Capital restant dû",
        colonnes=("Année", "Capital restant", "Intérêts versés cumulés"),
        lignes=tuple(
            (str(ligne.annee), eur(ligne.capital_restant), eur(ligne.interets_verses_cumules))
            for ligne in r.amortissement
        ),
    )
    kpis = [
        Kpi("Mensualité", euro_precis(r.mensualite_totale), sens=BAS),
        Kpi("Coût total du crédit", eur(r.cout_total), sens=BAS),
        Kpi("Total remboursé", eur(r.total_rembourse), sens=BAS),
    ]
    if r.taux_effort_pct is not None:
        kpis.append(Kpi("Taux d'effort", pct_fr(r.taux_effort_pct)))
    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_credit(r),
        hypotheses=(
            "Assurance calculée sur le capital initial, constante sur la durée "
            "(une assurance sur capital restant dû coûte moins).",
            "Taux nominal, hors frais de dossier et de garantie : ce n'est pas "
            "un TAEG.",
            "Le repère HCSF (35 % d'effort, 25 ans) est un signal, pas une "
            "décision d'octroi.",
        ),
        tableau=tableau,
        graphiques=(
            Graphique(
                titre="Capital restant dû et intérêts versés, au fil des années",
                nature="aire",
                abscisses=tuple(str(ligne.annee) for ligne in r.amortissement),
                series=(
                    Serie("Capital restant dû", tuple(ligne.capital_restant for ligne in r.amortissement)),
                    Serie(
                        "Intérêts versés cumulés",
                        tuple(ligne.interets_verses_cumules for ligne in r.amortissement),
                    ),
                ),
                lecture="Valeurs en fin d'année de remboursement.",
            ),
        )
        if len(r.amortissement) >= 2
        else (),
    )


def presenter_epargne(r: ResultatEpargne) -> Presentation:
    reel = r.inflation_pct is not None
    tableau = Tableau(
        titre="Projection année par année",
        colonnes=("Année", "Capital", "Versé cumulé", "Gains cumulés")
        + (("Capital en euros d'aujourd'hui",) if reel else ()),
        lignes=tuple(
            # La dernière année d'une durée calculée peut être entamée : ses mois se disent.
            (str(l.annee) if l.mois == 12 else f"{l.annee} ({l.mois}{chr(0xA0)}mois)",
             eur(l.capital), eur(l.verse_cumule), eur(l.gains_cumules))
            + ((eur(l.capital_reel),) if reel else ())
            for l in r.projection
        ),
    )
    duree = duree_fr(r.duree_mois) if r.duree_mois else ans_fr(float(r.duree_ans))
    kpis = [
        Kpi(f"Capital à {duree}", eur(r.capital_final), sens=HAUT),
        Kpi(LIBELLE_TOTAL_VERSE, eur(r.total_verse)),
        Kpi("Gains", eur(r.gains), sens=HAUT),
    ]
    # L'objectif : la grandeur calculée passe en tête.
    if r.versement_calcule:
        kpis.insert(0, Kpi("Versement mensuel nécessaire", eur(r.versement_mensuel), sens=BAS))
    elif r.inconnue == _EP_CAPITAL_INITIAL:
        kpis.insert(0, Kpi("Capital de départ nécessaire", eur(r.capital_initial), sens=BAS))
    elif r.inconnue == _EP_TAUX:
        kpis.insert(0, Kpi("Rendement annuel nécessaire", pct_fr(r.taux_annuel_pct), sens=BAS))
    elif r.inconnue == _EP_DUREE:
        kpis.insert(0, Kpi("Durée nécessaire", duree, sens=BAS))
    if reel:
        kpis.append(Kpi("En euros d'aujourd'hui", eur(r.capital_final_reel), sens=HAUT))
    frais = r.frais_entree_total > 0 or r.frais_gestion_total > 0
    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_epargne(r),
        hypotheses=tuple(
            h
            for h in (
                (
                    "Le rendement est calculé pour atteindre l'objectif, avant fiscalité."
                    if r.inconnue == _EP_TAUX
                    else "Le taux est une hypothèse de projection, affichée avec le résultat."
                ),
                (
                    f"Frais du contrat déduits : {pct_fr(r.frais_entree_pct)} sur les versements, "
                    f"{pct_fr(r.frais_gestion_pct)} par an de gestion, prélevés au mois."
                    if frais
                    else "Hors frais de l'enveloppe."
                ),
                "Hors fiscalité : elle dépend de l'enveloppe (assurance-vie, PEA, "
                "compte-titres, PER).",
                (
                    f"L'inflation de {pct_fr(r.inflation_pct)} par an est une hypothèse."
                    if reel
                    else None
                ),
                "Capitalisation mensuelle au taux équivalent, versement en début "
                "de mois.",
                MENTION_AMF_SIMULATION,
            )
            if h is not None
        ),
        tableau=tableau,
        # Le capital et ce qui a été versé pour le constituer : l'écart entre les deux
        # courbes, ce sont les gains sous l'hypothèse de taux.
        graphiques=(
            Graphique(
                titre="Capital et versements cumulés, année par année",
                nature="aire",
                abscisses=tuple(str(l.annee) for l in r.projection),
                series=(
                    Serie("Capital", tuple(l.capital for l in r.projection)),
                    Serie("Versements cumulés", tuple(l.verse_cumule for l in r.projection)),
                ),
                lecture=(
                    f"Au taux d'hypothèse de {pct_fr(r.taux_annuel_pct)} par an, avant "
                    "fiscalité" + (", frais déduits." if frais else " et frais de l'enveloppe.")
                ),
            ),
        )
        if len(r.projection) >= 2
        else (),
    )


def presenter_amortissement(r: ResultatAmortissement) -> Presentation:
    """L'échéancier du prêt, puis la grille « et si le taux bougeait »."""
    echeancier = Tableau(
        titre="Échéancier, année par année",
        colonnes=(
            "Année",
            "Intérêts",
            "Capital amorti",
            "Assurance",
            "Mensualités de l'année",
            "Capital restant",
        ),
        lignes=tuple(
            (
                str(l.annee),
                eur(l.interets),
                eur(l.capital_amorti),
                eur(l.assurance),
                eur(l.total_verse),
                eur(l.capital_restant),
            )
            for l in r.echeancier
        ),
    )
    grille = Tableau(
        titre="Mensualité selon le taux et la durée",
        colonnes=("Durée", *(pct_fr(t) for t in r.taux_sensibilite)),
        lignes=tuple(
            (ans_fr(duree), *(eur(v) for v in valeurs)) for duree, valeurs in r.sensibilite
        ),
    )

    kpis = [
        Kpi("Mensualité", euro_precis(r.premiere_echeance), sens=BAS),
        Kpi("Coût total", eur(r.cout_total), sens=BAS),
    ]
    if r.taeg_pct is not None:
        kpis.append(Kpi("TAEG", pct_fr(r.taeg_pct)))
    kpis.append(Kpi("Total remboursé", eur(r.total_rembourse), sens=BAS))
    if r.anticipe is not None:
        kpis.append(Kpi("Gain du remboursement anticipé", eur(r.anticipe.economie_interets), sens=HAUT))
    if r.taux_effort_pct is not None:
        kpis.append(Kpi("Taux d'effort", pct_fr(r.taux_effort_pct)))

    avertissements = []
    if r.depasse_hcsf:
        # Le repère de durée n'est pas le même selon qu'il y a un différé.
        repere = "27 ans avec différé" if r.differe_mois > 0 else "25 ans"
        avertissements.append(
            f"Le dossier sort des repères HCSF (35 % d'effort, {repere}) : un "
            "signal pour la préparation du dossier, pas un refus d'octroi."
        )
    if r.anticipe is not None and r.anticipe.economie_interets <= 0:
        avertissements.append(
            "Le remboursement anticipé coûte plus qu'il ne rapporte : "
            "l'indemnité dépasse les intérêts économisés."
        )
    if r.usure is not None and r.usure.depasse is not False:
        avertissements.append(r.usure.message)

    hypotheses = [
        "Mensualité arrondie au centime comme au contrat : la dernière absorbe "
        "l'écart, elle n'est pas égale aux précédentes.",
        "Taux nominal proportionnel (annuel divisé par douze), terme échu : "
        "la convention du crédit immobilier français.",
        "L'indemnité de remboursement anticipé retient le plus faible des deux "
        "plafonds légaux ; un contrat peut prévoir moins, jamais plus, et "
        "certains cas en dispensent (mutation, décès, cessation d'activité).",
        "Le TAEG intègre l'assurance et les frais indiqués ; les autres frais "
        "n'y sont pas. Il ne se compare pas au taux "
        "affiché par la banque mais au seuil de l'usure du trimestre de l'offre.",
        "Repères HCSF : 35 % d'effort assurance comprise, 25 ans, portés à "
        "27 ans quand l'entrée en jouissance est décalée (VEFA, construction, "
        "travaux d'au moins 10 %). La tolérance est appliquée dès qu'un différé "
        "est prévu.",
    ]
    if r.usure is not None:
        hypotheses.append(hypothese_usure(r.usure))
    if r.mode_assurance == "capital_initial":
        hypotheses.append(
            "Assurance sur capital initial, constante : sur capital restant dû, "
            "elle coûterait moins, le choix est dans le formulaire."
        )
    if r.type_pret == "in_fine":
        hypotheses.append(
            "Prêt in fine : le capital se rembourse en une fois au terme, en général par "
            "un placement nanti ; ce placement n'est pas simulé ici. Le taux d'effort se "
            "lit sur les mensualités d'intérêts."
        )
    elif r.differe_mois > 0 and r.type_differe == "total":
        hypotheses.append(
            "Différé total : les intérêts du différé sont capitalisés, puis amortis avec "
            "le capital ; l'assurance reste payée pendant le différé."
        )
    elif r.differe_mois > 0:
        hypotheses.append(
            "Différé partiel : les intérêts sont payés pendant le différé. Un "
            "différé total, qui les capitalise, coûterait davantage."
        )
    graphiques: tuple[Graphique, ...] = ()
    if len(r.echeancier) >= 2:
        abscisses = tuple(str(l.annee) for l in r.echeancier)
        repartition = [
            Serie("Intérêts", tuple(l.interets for l in r.echeancier)),
            Serie("Capital amorti", tuple(l.capital_amorti for l in r.echeancier)),
        ]
        if any(l.assurance > 0 for l in r.echeancier):
            repartition.append(Serie("Assurance", tuple(l.assurance for l in r.echeancier)))
        graphiques = (
            Graphique(
                titre="Capital restant dû à la fin de chaque année du prêt",
                nature="aire",
                abscisses=abscisses,
                series=(Serie("Capital restant dû", tuple(l.capital_restant for l in r.echeancier)),),
            ),
            Graphique(
                titre="Ce que paient les mensualités de chaque année",
                nature="colonnes_empilees",
                abscisses=abscisses,
                series=tuple(repartition),
            ),
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_amortissement(r),
        hypotheses=tuple(hypotheses),
        tableau=echeancier,
        avertissements=tuple(avertissements),
        # Repères HCSF et usure.
        internes=tuple(
            a
            for a in avertissements
            if a.startswith("Le dossier sort des repères")
            or (r.usure is not None and a == r.usure.message)
        ),
        tableaux=(grille,) if r.sensibilite else (),
        graphiques=graphiques,
    )


def presenter_rente(r: ResultatRente) -> Presentation:
    """La rente servie, année par année, et ce qui reste au bout."""
    tableau = Tableau(
        titre="Service de la rente, année par année",
        colonnes=("Âge", "Rente mensuelle", "Rente annuelle", "Capital au 1er janvier", "Capital au 31 décembre"),
        lignes=tuple(
            (
                str(l.age),
                eur(l.rente_mensuelle),
                eur(l.rente_annuelle),
                eur(l.capital_debut),
                eur(l.capital_fin),
            )
            for l in r.projection
        ),
    )
    kpis = []
    if r.fiscalite is not None:
        # Le net, quand il est calculé, passe devant le brut.
        kpis.append(Kpi("Rente nette par mois", eur(r.fiscalite.rente_mensuelle_nette), sens=HAUT))
    kpis.extend(
        [
            Kpi("Rente brute par mois", eur(r.rente_mensuelle), sens=HAUT),
            Kpi("Rente brute par an", eur(r.rente_annuelle), sens=HAUT),
            Kpi("Total perçu", eur(r.total_percu), sens=HAUT),
            Kpi("Capital transmis", eur(r.capital_transmis), sens=HAUT),
            Kpi("Taux de conversion", pct_fr(r.taux_conversion_pct)),
        ]
    )
    if r.fiscalite is not None:
        kpis.append(
            Kpi("Prélèvements sur la rente", pct_fr(r.fiscalite.taux_de_prelevement_pct))
        )
    if r.survie_femmes_pct is not None:
        # Deux valeurs demandent une légende. La rente elle-même ne dépend pas du sexe.
        kpis.append(
            Kpi(
                f"Chance d'atteindre {r.age_cible} ans",
                f"{pct_fr(r.survie_hommes_pct)} homme / "
                f"{pct_fr(r.survie_femmes_pct)} femme",
            )
        )

    avertissements = []
    if r.mode == "epuisement":
        avertissements.append(
            f"Le capital est épuisé à {r.age_cible} ans. Un client qui vit "
            "au-delà n'a plus de rente : c'est le risque que seule une rente "
            "viagère d'assureur transfère."
        )
    if r.survie_femmes_pct is not None and r.survie_femmes_pct > 50.0:
        avertissements.append(
            f"L'âge cible de {r.age_cible} ans est plus court que la durée de "
            "vie de plus d'une cliente sur deux (table des survivants de "
            "l'INSEE) : ce n'est pas un horizon prudent."
        )

    hypotheses = [
        "Le taux de rendement est une hypothèse, pas une "
        "garantie : une année de baisse raccourcit le service.",
        "Retrait programmé, pas rente viagère : aucune table de mortalité, "
        "aucun taux technique, aucun frais sur arrérages ne sont appliqués. "
        "Le taux de conversion rendu se compare au devis d'un assureur.",
        "Rente versée en début de mois, capitalisation au taux équivalent ; "
        "frais de gestion de l'enveloppe non déduits.",
        "Probabilités de survie lues sur la table du moment de l'Insee : elle "
        "sous-estime une génération qui bénéficiera des gains d'espérance de "
        "vie à venir. Aucune interpolation entre les âges publiés.",
        "Le montant d'une rente ne dépend pas du sexe du client : la "
        "tarification différenciée est interdite depuis le 21/12/2012.",
    ]
    if r.fiscalite is None:
        hypotheses.append(
            "Montants avant impôt et prélèvements sociaux : leur fiscalité dépend de "
            "l'origine du capital, pas du montant."
        )
        avertissements.append(
            r.motif_sans_fiscalite
            or "Fiscalité non calculée : renseigner l'origine du capital et la "
            "tranche marginale du foyer."
        )
    else:
        hypotheses.append(
            "Impôt estimé en appliquant la tranche marginale déclarée : la "
            "rente peut faire changer de tranche."
        )
        hypotheses.extend(
            _hypothese_refaction(r.fiscalite.refaction_outre_mer_pct, r.fiscalite.refaction_ecartee)
        )
        if r.fiscalite.regime == "pension":
            hypotheses.append(
                "L'abattement de 10 % est plafonné par foyer (1 000 € depuis les revenus 2026 pour les "
                "retraites, où le calcul range la rente du PER) et porte sur "
                "toutes les pensions : appliqué ici à la seule rente, il est "
                "surestimé si le client perçoit par ailleurs une retraite."
            )
        hypotheses.append(
            "Rente réversible non traitée : le second bénéficiaire ouvre sa "
            "propre fraction imposable, à son propre âge d'entrée."
        )
    hypotheses.append(MENTION_AMF_SIMULATION)

    graphiques: list[Graphique] = []
    if len(r.projection) >= 2:
        # L'âge seul sous l'axe ; le titre dit l'unité.
        ages = tuple(str(l.age) for l in r.projection)
        graphiques.append(
            Graphique(
                titre="Capital restant au 31 décembre, âge par âge",
                nature="aire",
                abscisses=ages,
                series=(Serie("Capital restant", tuple(l.capital_fin for l in r.projection)),),
                lecture=f"Au rendement d'hypothèse de {pct_fr(r.taux_rendement_pct)} par an.",
            )
        )
        # Une rente sans indexation est une ligne droite : pas de graphique.
        if r.indexation_pct > 0:
            graphiques.append(
                Graphique(
                    titre="Rente annuelle versée, âge par âge",
                    nature="colonnes",
                    abscisses=ages,
                    series=(Serie("Rente annuelle", tuple(l.rente_annuelle for l in r.projection)),),
                    lecture=f"Indexée de {pct_fr(r.indexation_pct)} par an.",
                )
            )
    return Presentation(
        kpis=tuple(kpis),
        lecture=lecture_rente(r),
        hypotheses=tuple(hypotheses),
        tableau=tableau,
        avertissements=tuple(avertissements),
        # Repères et notes de saisie.
        internes=tuple(avertissements),
        graphiques=tuple(graphiques),
    )


def presenter_rente_viagere(r: ResultatRenteViagere) -> Presentation:
    """La rente viagère à titre onéreux : sa part imposable, l'impôt du foyer avec et sans elle,
    ses prélèvements sociaux, et ce qui reste."""
    lecture: list[str] = []
    if r.capital_necessaire and r.capital_converti is not None and r.taux_conversion_pct is not None:
        lecture.append(
            f"Pour une rente de {eur(r.rente_annuelle_brute)} par an, il faut convertir "
            f"{eur(r.capital_converti)} au taux de conversion de l'assureur, "
            f"{pct_fr(r.taux_conversion_pct)}."
        )
    elif r.par_conversion and r.capital_converti is not None and r.taux_conversion_pct is not None:
        lecture.append(
            f"Une rente de {eur(r.rente_annuelle_brute)} par an : {eur(r.capital_converti)} "
            f"convertis au taux de conversion de l'assureur, {pct_fr(r.taux_conversion_pct)}."
        )
    if r.age_retenu != r.age_entree_en_jouissance:
        # Rente réversible au conjoint : l'âge de l'AÎNÉ fixe la part (BOFiP, § 70).
        lecture.append(
            f"Rente réversible au conjoint : l'âge de l'aîné des époux au premier "
            f"versement, {r.age_retenu} ans, fixe la part imposable. "
            f"{pct_fr(r.fraction_imposable_pct)} de la rente est imposable, soit "
            f"{eur(r.part_imposable)} sur {eur(r.rente_annuelle_brute)} par an, pendant "
            "toute la durée de la rente."
        )
    else:
        lecture.append(
            f"Premier versement à {r.age_entree_en_jouissance} ans : "
            f"{pct_fr(r.fraction_imposable_pct)} de la rente est imposable, soit "
            f"{eur(r.part_imposable)} sur {eur(r.rente_annuelle_brute)} par an, et cette part "
            "reste la même pour toute la durée de la rente."
        )
    lecture.append(
        f"L'impôt du foyer passe de {eur(r.impot_sans_rente)} à {eur(r.impot_avec_rente)} : "
        f"la rente coûte {eur(r.impot_sur_rente)} d'impôt sur le revenu."
    )
    if r.tmi_avec_rente_pct != r.tmi_sans_rente_pct:
        lecture.append(
            f"Elle fait passer le foyer de la tranche à {pct_fr(r.tmi_sans_rente_pct)} à "
            f"celle à {pct_fr(r.tmi_avec_rente_pct)}."
        )
    domicile = _LIBELLES_DOMICILE.get(r.domicile)
    if domicile and (r.refaction_avec_rente or r.refaction_sans_rente):
        lecture.append(
            f"Foyer domicilié en {domicile} : l'impôt tient compte de la réfaction "
            f"outre-mer, {eur(r.refaction_sans_rente)} sans la rente et "
            f"{eur(r.refaction_avec_rente)} avec, plafond compris."
        )
    lecture.append(
        f"Prélèvements sociaux : {eur(r.prelevements_sociaux)}, soit "
        f"{pct_fr(r.taux_ps_pct)} de la part imposable."
    )
    lecture.append(
        f"Il reste {eur(r.rente_annuelle_nette)} par an, {eur(r.rente_mensuelle_nette)} par "
        f"mois : {pct_fr(r.taux_de_prelevement_pct)} de la rente brute part en impôt et "
        "prélèvements sociaux."
    )
    rv = r.reversion
    if rv is not None:
        lecture.extend(_lecture_reversion(r, rv))

    lignes: list[tuple[str, str]] = []
    if r.par_conversion and r.capital_converti is not None and r.taux_conversion_pct is not None:
        lignes.extend(
            [
                (
                    "Capital nécessaire" if r.capital_necessaire else "Capital converti en rente",
                    eur(r.capital_converti),
                ),
                ("Taux de conversion de l'assureur", pct_fr(r.taux_conversion_pct)),
            ]
        )
    lignes.extend(
        [
            ("Rente annuelle brute", eur(r.rente_annuelle_brute)),
            ("Âge au premier versement", f"{r.age_entree_en_jouissance} ans"),
            *(
                (("Âge retenu (aîné des époux)", f"{r.age_retenu} ans"),)
                if r.age_retenu != r.age_entree_en_jouissance
                else ()
            ),
            ("Part imposable (art. 158, 6 du CGI)", pct_fr(r.fraction_imposable_pct)),
            ("Montant imposable de la rente", eur(r.part_imposable)),
            ("Impôt du foyer sans la rente", eur(r.impot_sans_rente)),
            ("Impôt du foyer avec la rente", eur(r.impot_avec_rente)),
            ("Impôt sur le revenu dû à la rente", eur(r.impot_sur_rente)),
            (f"Prélèvements sociaux ({pct_fr(r.taux_ps_pct)})", eur(r.prelevements_sociaux)),
            ("Rente annuelle nette", eur(r.rente_annuelle_nette)),
            ("Rente mensuelle nette", eur(r.rente_mensuelle_nette)),
        ]
    )
    tableaux: list[Tableau] = []
    if rv is not None:
        tableaux.append(_tableau_reversion(rv))
    paliers = Tableau(
        titre="Part imposable selon l'âge au premier versement",
        colonnes=("Âge au premier versement", "Part imposable"),
        lignes=tuple(
            (
                f"{libelle} (cette rente)" if fraction == r.fraction_imposable_pct else libelle,
                pct_fr(fraction),
            )
            for libelle, fraction in PALIERS_RVTO
        ),
    )
    graphiques = [
        _colonnes_comparees(
            "L'impôt du foyer, sans et avec la rente",
            ("Sans la rente", "Avec la rente"),
            (r.impot_sans_rente, r.impot_avec_rente),
            lecture=f"L'écart entre les deux colonnes est l'impôt dû à la rente : {eur(r.impot_sur_rente)}.",
        )
    ]
    repartition = _barres_triees(
        "Ce que devient la rente brute, par an",
        (
            ("Rente nette", r.rente_annuelle_nette),
            ("Impôt sur le revenu", r.impot_sur_rente),
            ("Prélèvements sociaux", r.prelevements_sociaux),
        ),
    )
    if repartition is not None:
        graphiques.append(repartition)
    kpis = [
        *(
            (Kpi("Capital nécessaire", eur(r.capital_converti)),)
            if r.capital_necessaire and r.capital_converti is not None
            else ()
        ),
        Kpi("Rente nette par mois", eur(r.rente_mensuelle_nette), sens=HAUT),
        Kpi("Rente nette par an", eur(r.rente_annuelle_nette), sens=HAUT),
        Kpi("Part imposable", pct_fr(r.fraction_imposable_pct)),
        Kpi("Impôt dû à la rente", eur(r.impot_sur_rente), sens=BAS),
        Kpi("Prélèvements sociaux", eur(r.prelevements_sociaux), sens=BAS),
    ]
    if rv is not None:
        kpis.append(
            Kpi("Réversion nette par an", eur(rv.reversion_nette_annuelle), sens=HAUT)
            if rv.reversion_nette_annuelle is not None
            else Kpi("Réversion brute par an", eur(rv.rente_reversion_brute), sens=HAUT)
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lecture),
        hypotheses=(
            "Rente viagère à titre onéreux : constituée contre un capital (sortie en rente "
            "d'une assurance-vie, d'un contrat de capitalisation, d'un PER de versements "
            "non déduits, vente en viager). La rente d'un PER de versements déduits suit "
            "le régime des pensions.",
            "La rente est celle du contrat ou de la proposition de l'assureur, ou le "
            "produit du capital par le taux de conversion de l'assureur : aucune table de "
            "mortalité, aucun taux technique, aucun frais n'est supposé.",
            *(
                (
                    "Capital nécessaire : la rente visée divisée par le taux de conversion "
                    "de l'assureur, le même taux qui sert la rente d'un capital.",
                )
                if r.capital_necessaire
                else ()
            ),
            f"Part imposable fixée par l'âge au premier versement ({SOURCE_FRACTIONS_RVTO}).",
            "Impôt refait sur le foyer entier avec et sans la part imposable (barème, "
            "quotient familial, décote, réfaction outre-mer), avant réductions et crédits "
            "d'impôt.",
            "Le revenu du foyer s'entend hors de cette rente.",
            f"Prélèvements sociaux sur la même part imposable, au taux des revenus du "
            f"patrimoine des revenus {r.annee_revenus} ({pct_fr(r.taux_ps_pct)}).",
            "Une année de rente, sans revalorisation : l'impôt des années suivantes suit "
            "les barèmes de ces années-là.",
            *(
                _hypotheses_reversion(rv)
                if rv is not None
                else (
                    "Rente sur une seule tête. Une rente réversible se calcule avec son "
                    "taux de réversion : la part imposable dépend alors de l'âge des deux "
                    f"bénéficiaires ({SOURCE_AGE_REVERSION}).",
                )
            ),
        ),
        tableau=Tableau(
            titre="De la rente brute à la rente nette",
            colonnes=("Ligne", "Montant"),
            lignes=tuple(lignes),
        ),
        tableaux=(*tableaux, paliers),
        graphiques=tuple(graphiques),
    )


def _lecture_reversion(r: ResultatRenteViagere, rv: ReversionRente) -> list[str]:
    """La réversion dite en phrases : chaque nombre est une valeur du résultat."""
    qui = LIBELLES_LIEN_REVERSATAIRE.get(rv.lien, rv.lien)
    lecture = [
        f"Au décès du titulaire, le {qui} reçoit {pct_fr(rv.taux_reversion_pct)} de la "
        f"rente, soit {eur(rv.rente_reversion_brute)} par an."
    ]
    if rv.cout_annuel_reversion is not None and rv.rente_sans_reversion is not None:
        lecture.append(
            f"La réversion a un prix : la même proposition sans réversion sert "
            f"{eur(rv.rente_sans_reversion)} par an, {eur(rv.cout_annuel_reversion)} de plus "
            f"({pct_fr(rv.cout_reversion_pct or 0.0)} de la rente sur une seule tête)."
        )
    if rv.regle_fraction_reversion == "aine":
        regle = "celle du titulaire, fixée par l'âge de l'aîné des époux"
    elif rv.lien == "conjoint":
        regle = (
            f"son âge au premier versement de la réversion, {rv.age_reversataire_a_la_reversion} "
            "ans, plus favorable que celui de l'aîné"
        )
    else:
        regle = f"son âge au premier versement de la réversion, {rv.age_reversataire_a_la_reversion} ans"
    lecture.append(
        f"Part imposable de la réversion : {pct_fr(rv.fraction_reversion_pct)} ({regle}), "
        f"soit {eur(rv.part_imposable_reversion)} par an ; prélèvements sociaux "
        f"{eur(rv.prelevements_sociaux_reversion)}."
    )
    if rv.impot_sur_reversion is not None and rv.reversion_nette_annuelle is not None:
        lecture.append(
            f"Imposé seul, le bénéficiaire paie {eur(rv.impot_sur_reversion)} d'impôt de plus "
            f"sur la réversion : il lui reste {eur(rv.reversion_nette_annuelle)} par an."
        )
    if rv.droits_au_deces == "exoneree":
        lecture.append(
            f"Au décès, la réversion au {qui} ne supporte aucun droit de succession "
            f"({rv.fondement_droits})."
        )
    else:
        lecture.append(
            "Au décès, la réversion à ce bénéficiaire est soumise aux droits de mutation à "
            "titre gratuit, sur sa valeur : une valeur actuarielle non chiffrée ici, que "
            "le notaire ou l'assureur établit."
        )
    return lecture


def _tableau_reversion(rv: ReversionRente) -> Tableau:
    lignes: list[tuple[str, str]] = [
        ("Bénéficiaire", LIBELLES_LIEN_REVERSATAIRE.get(rv.lien, rv.lien).capitalize()),
        ("Taux de réversion", pct_fr(rv.taux_reversion_pct)),
        ("Rente de réversion brute (par an)", eur(rv.rente_reversion_brute)),
    ]
    if rv.rente_sans_reversion is not None and rv.cout_annuel_reversion is not None:
        lignes.extend(
            [
                ("Rente sans réversion (même proposition)", eur(rv.rente_sans_reversion)),
                ("Coût annuel de la réversion", eur(rv.cout_annuel_reversion)),
            ]
        )
    if rv.age_reversataire_a_la_reversion is not None:
        lignes.append(
            ("Âge du bénéficiaire à la réversion", f"{rv.age_reversataire_a_la_reversion} ans")
        )
    lignes.extend(
        [
            ("Part imposable de la réversion", pct_fr(rv.fraction_reversion_pct)),
            ("Montant imposable", eur(rv.part_imposable_reversion)),
            ("Prélèvements sociaux", eur(rv.prelevements_sociaux_reversion)),
        ]
    )
    if rv.impot_sur_reversion is not None and rv.reversion_nette_annuelle is not None:
        lignes.extend(
            [
                ("Impôt dû à la réversion (bénéficiaire seul)", eur(rv.impot_sur_reversion)),
                ("Réversion nette par an", eur(rv.reversion_nette_annuelle)),
            ]
        )
    lignes.append(
        (
            "Droits de succession",
            f"aucun ({rv.fondement_droits})"
            if rv.droits_au_deces == "exoneree"
            else "dus sur la valeur de la réversion, non chiffrée",
        )
    )
    return Tableau(titre="La réversion", colonnes=("Ligne", "Montant"), lignes=tuple(lignes))


def _hypotheses_reversion(rv: ReversionRente) -> tuple[str, ...]:
    hypotheses = [
        "Rente réversible : son montant, et celui de la même rente sans réversion, sont "
        "ceux de l'assureur ; aucune table de mortalité n'est supposée.",
        f"Âge qui fixe la part imposable ({SOURCE_AGE_REVERSION}) : entre époux, celui de "
        "l'aîné à l'entrée en jouissance, pour toute la vie de la rente, ou l'âge du "
        "survivant au premier versement de la réversion s'il est plus favorable ; pour "
        "tout autre bénéficiaire, Pacs compris, son âge au premier versement de la "
        "réversion.",
    ]
    if rv.revenu_imposable_reversataire is not None:
        hypotheses.append(
            "Le bénéficiaire de la réversion est imposé seul, sur une part, aux barème et "
            "millésime du calcul ; des enfants à charge le réduiraient."
        )
    if rv.lien == "conjoint":
        hypotheses.append(
            "Civil (art. 1973 du code civil) : entre époux, la réversion est présumée "
            "consentie à titre gratuit, sauf volonté contraire ; à titre onéreux, le "
            "survivant doit à la communauté ou à la succession une récompense égale à la "
            "valeur de la réversion."
        )
    return tuple(hypotheses)


def _lecture_cession(r: ResultatCessionTitres) -> tuple[str, ...]:
    """Le résultat dit en phrases dont chaque nombre sort du moteur."""
    gagnante = r.bareme if r.option_conseillee == "bareme" else r.pfu
    lignes = [
        (
            f"La plus-value brute est de {eur(r.plus_value_brute)}"
            + (
                f", ramenée à {eur(r.gain_net)} après imputation de "
                f"{eur(r.moins_values_imputees)} de moins-values."
                if r.moins_values_imputees > 0
                else "."
            )
        ),
    ]
    if r.bareme.taux_abattement_pct > 0:
        lignes.append(
            f"À l'option barème, l'abattement de "
            f"{pct_fr(r.bareme.taux_abattement_pct)} retire "
            f"{eur(r.bareme.abattement_duree)} : la base imposable est de "
            f"{eur(r.bareme.base_imposable)}, pas l'abattement lui-même. Sous "
            "prélèvement forfaitaire, aucun abattement de durée ne s'applique."
        )
    if r.abattement_fixe_retenu:
        lignes.append(
            f"L'abattement fixe de dirigeant retire {eur(r.bareme.abattement_fixe)} "
            "dans les deux options : il n'est pas conditionné à l'option barème, "
            "mais il exclut les abattements pour durée de détention."
        )
    elif r.pfu.abattement_fixe > 0:
        # L'abattement fixe perd contre l'abattement de durée AU BARÈME, et seulement là : sous
        # prélèvement forfaitaire il n'a pas d'adversaire, il s'applique.
        lignes.append(
            f"L'abattement fixe de dirigeant retire {eur(r.pfu.abattement_fixe)} "
            "sous prélèvement forfaitaire seulement : à l'option barème, "
            "l'abattement pour durée de détention est plus favorable et les deux "
            "ne se cumulent pas."
        )
    lignes.append(
        f"Prélèvement forfaitaire : {eur(r.pfu.total_preleve)} au total "
        f"({eur(r.pfu.impot_revenu)} d'impôt, {eur(r.pfu.cehr)} de CEHR, "
        f"{eur(r.pfu.cdhr)} de CDHR, {eur(r.pfu.prelevements_sociaux)} de "
        f"prélèvements sociaux à {pct_fr(r.taux_ps_pct)})."
    )
    lignes.append(
        f"Option barème : {eur(r.bareme.total_preleve)} au total "
        f"({eur(r.bareme.impot_revenu)} d'impôt au barème du foyer, tranche "
        f"marginale {pct_fr(r.tmi_pct)}, {eur(r.bareme.cehr)} de CEHR, "
        f"{eur(r.bareme.cdhr)} de CDHR, mêmes prélèvements sociaux)."
    )
    if r.option_conseillee == "indifferent":
        lignes.append(
            "Les deux options se tiennent à moins d'un euro : le choix se fera "
            "sur les autres revenus mobiliers du foyer, que l'option emporte tous."
        )
    else:
        nom = "l'option barème" if r.option_conseillee == "bareme" else "le prélèvement forfaitaire"
        lignes.append(
            f"C'est {nom} qui gagne, de {eur(r.ecart)} : le cédant encaisse "
            f"{eur(gagnante.produit_net_de_cession)} sur un prix de "
            f"{eur(r.prix_cession)}, soit un taux global de "
            f"{pct_fr(gagnante.taux_global_pct)} sur la plus-value."
        )
    if r.bareme.economie_csg_deductible > 0:
        lignes.append(
            f"L'option barème ouvre en plus {eur(r.bareme.csg_deductible)} de CSG "
            f"déductible, soit environ {eur(r.bareme.economie_csg_deductible)} "
            "d'impôt en moins l'année du paiement des prélèvements sociaux, donc "
            "l'année suivante : ce montant n'est pas compté dans le total ci-dessus."
        )
    if r.droits_enregistrement > 0:
        # Le taux dépend de la nature des titres : 3 % sur des parts sociales, 0,1 % sur des
        # actions.
        natures = {
            "parts_sociales": "sur des parts sociales",
            "actions": "sur des actions",
            "preponderance_immobiliere": "sur des titres à prépondérance immobilière",
        }
        lignes.append(
            f"Côté acquéreur, les droits d'enregistrement ressortent à "
            f"{eur(r.droits_enregistrement)} ({pct_fr(r.taux_droits_pct)} "
            f"{natures.get(r.nature_titres, r.nature_titres)}"
            + (
                f", après un abattement de {eur(r.abattement_droits)} au prorata "
                "des parts cédées)."
                if r.abattement_droits > 0
                # Sans le nombre de parts, l'abattement de 23 000 EUR au prorata des parts cédées
                # (art. 726) ne se calcule pas : les droits sont un maximum.
                else (
                    ", sans l'abattement de 23 000 € au prorata des parts cédées : "
                    "nombre de parts non saisi, c'est un maximum)."
                    if r.nature_titres == "parts_sociales"
                    else ")."
                )
            )
            + " Ils ne sont pas à la charge du cédant, mais ils pèsent dans la "
            "négociation du prix."
        )
    return tuple(lignes)


@_pfu_nomme_une_fois
def presenter_cession_titres(r: ResultatCessionTitres) -> Presentation:
    """Les deux options côte à côte : c'est la comparaison qui est le résultat."""
    gagnante = r.bareme if r.option_conseillee == "bareme" else r.pfu
    comparaison = Tableau(
        titre="Prélèvement forfaitaire et option barème, poste par poste",
        colonnes=("Poste", "Prélèvement forfaitaire", "Option barème"),
        lignes=(
            ("Base imposable", eur(r.pfu.base_imposable), eur(r.bareme.base_imposable)),
            (
                "Abattement de durée",
                eur(r.pfu.abattement_duree),
                eur(r.bareme.abattement_duree),
            ),
            (
                "Abattement fixe dirigeant",
                eur(r.pfu.abattement_fixe),
                eur(r.bareme.abattement_fixe),
            ),
            ("Impôt sur le revenu", eur(r.pfu.impot_revenu), eur(r.bareme.impot_revenu)),
            ("CEHR (223 sexies)", eur(r.pfu.cehr), eur(r.bareme.cehr)),
            ("CDHR (224)", eur(r.pfu.cdhr), eur(r.bareme.cdhr)),
            (
                f"Prélèvements sociaux ({pct_fr(r.taux_ps_pct)})",
                eur(r.pfu.prelevements_sociaux),
                eur(r.bareme.prelevements_sociaux),
            ),
            ("Total prélevé", eur(r.pfu.total_preleve), eur(r.bareme.total_preleve)),
            (
                "Plus-value nette après impôt",
                eur(r.pfu.plus_value_nette),
                eur(r.bareme.plus_value_nette),
            ),
            (
                "Produit net encaissé",
                eur(r.pfu.produit_net_de_cession),
                eur(r.bareme.produit_net_de_cession),
            ),
            (
                "Taux global sur la plus-value",
                pct_fr(r.pfu.taux_global_pct),
                pct_fr(r.bareme.taux_global_pct),
            ),
            (
                "CSG déductible (effet N+1)",
                eur(r.pfu.economie_csg_deductible),
                eur(r.bareme.economie_csg_deductible),
            ),
        ),
    )
    libelle_option = {
        "pfu": "Prélèvement forfaitaire",
        "bareme": "Option barème",
        "indifferent": "Les deux se tiennent",
    }[r.option_conseillee]
    return Presentation(
        kpis=(
            Kpi("Produit net encaissé", eur(gagnante.produit_net_de_cession), sens=HAUT),
            Kpi("Option la plus favorable", libelle_option),
            Kpi("Écart entre les deux", eur(r.ecart)),
            Kpi("Plus-value brute", eur(r.plus_value_brute)),
            Kpi("Taux global", pct_fr(gagnante.taux_global_pct)),
            Kpi("Droits d'enregistrement (acquéreur)", eur(r.droits_enregistrement)),
        ),
        lecture=_lecture_cession(r),
        hypotheses=(
            "Les prélèvements sociaux portent sur le gain net avant tout "
            "abattement (art. L. 136-6 du code de la sécurité sociale) : un "
            "abattement fixe qui annule l'impôt les laisse entiers.",
            "L'abattement fixe de dirigeant se compte par société, cessions "
            "échelonnées et compléments de prix compris : ce qui en a déjà été "
            "consommé est déduit.",
            "Le revenu fiscal de référence servant à la CEHR et à la CDHR est "
            "estimé comme le revenu imposable déclaré plus la plus-value "
            "avant ses abattements, qu'il réintègre ; les autres postes du IV de l'article "
            "1417 ne sont pas reconstitués.",
            "L'abattement fixe du dirigeant reste hors de la base de la CDHR "
            "(BOI-IR-CDHR-10, § 160). Pour une plus-value exceptionnelle, comptée pour un "
            "quart, l'administration vise aussi le montant avant cet abattement : la CDHR "
            "peut alors être plus élevée.",
            "Lissage de la CEHR non appliqué (revenu de l'année supérieur à une "
            "fois et demie la moyenne des deux précédentes).",
            "L'option barème est globale : elle emporte tous les revenus "
            "mobiliers du foyer de l'année, que cette comparaison suppose nuls.",
            "Report 150-0 B ter (apport-cession) et sursis 150-0 B (échange) non "
            "traités : ils suspendent l'imposition au lieu de la liquider. Pour un apport fait depuis le "
            "1er janvier 2027, donner les titres peut mettre fin au report, à hauteur du prix qui n'a pas été "
            "réinvesti, si la société a vendu entre trois et huit ans après l'apport.",
            "Régime des plus-values professionnelles d'un associé exerçant dans "
            "une société à l'impôt sur le revenu (151 nonies, 151 septies, "
            "238 quindecies) hors périmètre.",
            "Les droits d'enregistrement sont dus par l'acquéreur, sauf "
            "convention contraire ; les exonérations de l'article 726 "
            "(salariés, restructurations, entreprises en difficulté) ne sont "
            "pas appliquées.",
        ),
        tableau=comparaison,
        avertissements=r.avertissements,
        graphiques=(_graphique_cession(r),),
    )


def _graphique_cession(r: ResultatCessionTitres) -> Graphique:
    """Les deux options côte à côte, chacune empilée de ce qu'elle prélève. Les
    contributions sur les hauts revenus n'ont leur étage que si l'une d'elles en porte."""
    series = [Serie("Impôt sur le revenu", (r.pfu.impot_revenu, r.bareme.impot_revenu))]
    hauts = (r.pfu.cehr + r.pfu.cdhr, r.bareme.cehr + r.bareme.cdhr)
    if any(v > 0 for v in hauts):
        series.append(Serie("Contributions sur les hauts revenus", hauts))
    series.append(
        Serie("Prélèvements sociaux", (r.pfu.prelevements_sociaux, r.bareme.prelevements_sociaux))
    )
    return Graphique(
        titre="Ce que prélève chaque option",
        nature="colonnes_empilees",
        abscisses=("Prélèvement forfaitaire", "Option barème"),
        series=tuple(series),
        lecture=(
            f"{eur(r.pfu.total_preleve)} au prélèvement forfaitaire, "
            f"{eur(r.bareme.total_preleve)} à l'option barème."
        ),
    )


def presenter_succession(r: ResultatSuccession, *, heritiers_meme_part: int | None = None) -> Presentation:
    if r.exonere:
        lecture = (
            (
                f"Le conjoint survivant ou partenaire de Pacs reçoit "
                f"{eur(r.net_transmis)} sans aucun droit : exonération totale "
                "de droits de succession et du prélèvement de l'article 990 I."
            ),
            (
                "L'enjeu se joue au second décès : abattements et clauses "
                "bénéficiaires des enfants s'y préparent."
            ),
        )
    else:
        # La part se dit avec les primes réintégrées (757 B) ; sans part ni primes réintégrées, la
        # phrase se tait.
        assiette = r.part_taxable + r.primes_apres_70_reintegrees
        lecture = []
        if assiette > 0:
            lecture.append(
                f"Sur une part de {eur(r.part_taxable)}"
                + (
                    f" ({eur(assiette)} avec les primes réintégrées)"
                    if r.primes_apres_70_reintegrees > 0 and r.part_taxable > 0
                    else ""
                )
                + f", l'abattement de {eur(r.abattement_applique)} laisse "
                f"{eur(r.base_succession)} taxables : {eur(r.droits_succession)} de "
                "droits de succession."
                if r.part_taxable > 0
                else f"Sur {eur(assiette)} de primes réintégrées, l'abattement de "
                f"{eur(r.abattement_applique)} laisse {eur(r.base_succession)} taxables : "
                f"{eur(r.droits_succession)} de droits de succession."
            )
        if r.capitaux_avant_70 > 0:
            lecture.append(
                f"L'assurance-vie alimentée avant 70 ans ({eur(r.capitaux_avant_70)}) "
                f"suit son propre régime : {eur(r.prelevement_990i)} de "
                "prélèvement (990 I : abattement de 152 500 €, puis 20 % et "
                "31,25 % sur la part taxable au-delà de 700 000 €)."
            )
        if r.primes_apres_70_reintegrees > 0:
            # La part de l'abattement global affectée au bénéficiaire se dit quand elle n'est pas
            # entière.
            part_757b = r.primes_apres_70 - r.primes_apres_70_reintegrees
            abattement_757b = (
                "l'abattement de 30 500 €"
                if part_757b >= 30_500
                else f"sa part de l'abattement global de 30 500 € ({eur(part_757b)})"
            )
            lecture.append(
                f"{eur(r.primes_apres_70_reintegrees)} de primes versées après "
                f"70 ans dépassent {abattement_757b} et rejoignent "
                "l'assiette des droits (757 B) ; les produits restent exonérés."
            )
        lecture.append(
            f"Au total, {eur(r.total)} de droits et prélèvements : le "
            f"bénéficiaire reçoit {eur(r.net_transmis)} nets, soit une ponction "
            f"de {pct_fr(r.taux_global_pct)}."
        )
        lecture = tuple(lecture)
    kpis = (
        Kpi("Droits et prélèvements", eur(r.total), sens=BAS),
        Kpi("Net transmis", eur(r.net_transmis), sens=HAUT),
        Kpi("Ponction globale", pct_fr(r.taux_global_pct)),
    )
    n = heritiers_meme_part
    if n is not None and n >= 2:
        total = round(r.total * n, 2)
        kpis = (
            Kpi(f"Droits des {n} héritiers", eur(total), sens=BAS),
            Kpi("Droits par héritier", eur(r.total), sens=BAS),
            Kpi("Net transmis par héritier", eur(r.net_transmis), sens=HAUT),
            kpis[2],
        )
        lecture = (
            *lecture,
            f"Les {n} héritiers recevant chacun cette même part, la succession acquitte "
            f"{eur(total)} de droits et prélèvements au total.",
        )
    return Presentation(
        kpis=kpis,
        lecture=tuple(lecture),
        hypotheses=tuple(
            h
            for h in (
                "La part de l'héritier est celle indiquée : le diagnostic succession "
                "calcule la dévolution et la réserve à partir du foyer.",
                (
                    "L'exonération du frère ou de la sœur cohabitant (art. 796-0 ter) "
                    "est une qualification à vérifier : elle n'est pas appliquée ici."
                    if r.lien == "frere_soeur"
                    else None
                ),
                (
                    "Le petit-enfant hors représentation n'a que l'abattement de "
                    "1 594 € (art. 788 IV) ; les 31 865 € de l'article 790 B ne valent "
                    "que pour une donation."
                    if r.lien == "petit_enfant"
                    else None
                ),
            )
            if h
        ),
        avertissements=r.avertissements,
        tableau=_tableau_succession(r),
    )


def _tableau_succession(r: ResultatSuccession) -> Tableau:
    """Du montant reçu au net transmis : la part successorale au barème, puis l'assurance-vie à son
    propre régime. Une ligne sans montant ne s'affiche pas.

    CE QUI EST REÇU S'ADDITIONNE AU NET : part, capitaux des primes d'avant 70 ans et primes
    d'après 70 ans EN ENTIER, moins les droits et prélèvements, font le net transmis.
    """
    lignes = [("Part reçue dans la succession", eur(r.part_taxable))]
    if r.primes_apres_70 > 0:
        lignes.append(("Capitaux d'assurance-vie (primes après 70 ans)", eur(r.primes_apres_70)))
    if r.exonere:
        if r.capitaux_avant_70 > 0:
            lignes.append(("Capitaux d'assurance-vie (primes avant 70 ans)", eur(r.capitaux_avant_70)))
        lignes += [
            ("Droits et prélèvements (exonération totale)", eur(0)),
            ("Net transmis", eur(r.net_transmis)),
        ]
    else:
        if r.primes_apres_70_reintegrees > 0:
            # La part des primes d'après 70 ans au-delà de l'abattement du 757 B : elle
            # rejoint la part successorale dans l'assiette, juste sous la ligne d'où elle
            # vient.
            lignes.append(
                (
                    "dont la part au-delà de l'abattement, ajoutée à l'assiette (757 B)",
                    eur(r.primes_apres_70_reintegrees),
                )
            )
        lignes += [
            ("Abattement personnel", eur(-r.abattement_applique)),
            ("Base taxable au barème", eur(r.base_succession)),
            ("Droits de succession", eur(r.droits_succession)),
        ]
        if r.capitaux_avant_70 > 0:
            lignes += [
                ("Capitaux d'assurance-vie (primes avant 70 ans)", eur(r.capitaux_avant_70)),
                ("Prélèvement de l'article 990 I", eur(r.prelevement_990i)),
            ]
        lignes += [
            ("Total des droits et prélèvements", eur(r.total)),
            ("Net transmis", eur(r.net_transmis)),
            ("Ponction globale", pct_fr(r.taux_global_pct)),
        ]
    return Tableau(
        titre="Du montant reçu au net transmis",
        colonnes=("Étape", "Montant"),
        lignes=tuple(lignes),
    )


def presenter_ifi(r: ResultatIfi) -> Presentation:
    """Le diagnostic IFI : l'actif par catégorie et sa règle, le passif et ses limites, la
    liquidation pas à pas (barème, décote, dons, plafonnement)."""
    annee = f" {r.millesime}" if r.millesime else ""
    lignes: list[str] = []
    if r.compose:
        lignes.append(
            f"Au 1er janvier{annee}, l'actif immobilier déclaré est de {eur(r.actif_brut)}"
            + (f", dont {eur(r.exonerations)} d'abattements et d'exonérations"
               if r.exonerations > 0 else "")
            + f" ; {eur(r.dettes)} de passif déduit"
            + (f", dont {eur(r.ifi_theorique_deduit)} d'IFI théorique"
               if r.ifi_theorique_deduit > 0 else "")
            + f" : le patrimoine net taxable est de {eur(r.patrimoine_net_taxable)}."
        )
    if not r.imposable:
        lignes.append(
            f"Avec {eur(r.patrimoine_net_taxable)} de patrimoine immobilier net taxable, le "
            "seuil d'imposition de 1 300 000 € n'est pas dépassé : pas d'IFI."
        )
    else:
        lignes.append(
            f"Pour {eur(r.patrimoine_net_taxable)} de patrimoine net taxable, l'IFI à payer "
            f"ressort à {eur(r.impot_du)}, soit {pct_fr(r.taux_moyen_pct)} du patrimoine ; "
            f"l'euro suivant est taxé à {pct_fr(r.taux_marginal_pct)}."
        )
        lignes.append(
            "Le barème s'applique dès 800 000 € une fois le seuil de 1 300 000 € franchi : "
            "les tranches basses comptent aussi."
        )
        if r.decote > 0:
            lignes.append(
                f"La décote des patrimoines entre 1,3 et 1,4 MEUR réduit l'impôt de "
                f"{eur(r.decote)}."
            )
        if r.reduction_dons > 0:
            lignes.append(
                f"Les dons de {eur(r.dons)} ouvrent une réduction de "
                f"{eur(r.reduction_dons)} (75 % des dons, 50 000 € au plus)."
            )
        if r.plafonnement > 0:
            lignes.append(
                f"Le plafonnement joue : l'IFI ({eur(r.impot_avant_plafonnement)}) et les "
                "impôts de l'année précédente dépassent 75 % des revenus, l'IFI est réduit "
                f"de {eur(r.plafonnement)}."
            )
        elif r.plafonnement_calcule:
            lignes.append(
                "Le plafonnement ne joue pas : l'IFI et les impôts de l'année précédente "
                "restent sous 75 % des revenus."
            )

    kpis = [
        Kpi("IFI à payer", eur(r.impot_du), sens=BAS),
        Kpi("Patrimoine net taxable", eur(r.patrimoine_net_taxable)),
        Kpi("Taux marginal", pct_fr(r.taux_marginal_pct)),
        Kpi("Taux moyen", pct_fr(r.taux_moyen_pct)),
    ]
    if r.decote > 0:
        kpis.append(Kpi("Décote", eur(r.decote)))
    if r.reduction_dons > 0:
        kpis.append(Kpi("Réduction pour dons", eur(r.reduction_dons)))
    if r.plafonnement_calcule and r.imposable:
        kpis.append(Kpi("Plafonnement", eur(r.plafonnement)))

    tableaux: list[Tableau] = []
    if r.compose:
        tableaux.append(Tableau(
            titre="Vos actifs immobiliers",
            colonnes=("Actif", "Valeur déclarée", "Abattement ou exonération",
                      "Valeur taxable", "Règle"),
            lignes=tuple(
                (a.libelle, eur(a.valeur), eur(-a.exoneration) if a.exoneration else eur(0),
                 eur(a.taxable), a.regle)
                for a in r.actif
            ) + (("Actif imposable", eur(r.actif_brut), eur(-r.exonerations) if r.exonerations
                  else eur(0), eur(r.actif_imposable), ""),),
        ))
        if r.passif:
            tableaux.append(Tableau(
                titre="Votre passif",
                colonnes=("Dette", "Montant", "Déduit", "Règle"),
                lignes=tuple(
                    (d.libelle, eur(d.montant) if d.montant else "", eur(d.deduit), d.regle)
                    for d in r.passif
                ) + (("Passif déduit", "", eur(r.dettes), ""),),
            ))
    etapes: list[tuple[str, str]] = []
    if r.compose:
        etapes += [("Actif imposable", eur(r.actif_imposable)), ("Passif déduit", eur(-r.dettes))]
    etapes.append(("Patrimoine net taxable", eur(r.patrimoine_net_taxable)))
    if r.imposable:
        etapes.append(("IFI au barème", eur(r.impot_avant_decote)))
        if r.decote > 0:
            etapes.append(("Décote", eur(-r.decote)))
        if r.reduction_dons > 0:
            etapes.append(("Réduction pour dons", eur(-r.reduction_dons)))
        if r.plafonnement > 0:
            etapes.append(("Plafonnement", eur(-r.plafonnement)))
        if r.imputation_etrangere > 0:
            etapes.append(("Impôts acquittés hors de France", eur(-r.imputation_etrangere)))
    etapes.append(("IFI à payer", eur(r.impot_du)))
    tableaux.append(Tableau(
        titre="Du patrimoine à l'IFI à payer", colonnes=("Étape", "Montant"),
        lignes=tuple(etapes),
    ))

    hypotheses = [
        (
            "Chaque bien est rangé dans sa catégorie au vu du dossier : qualifier un bien "
            "professionnel, une résidence principale ou un engagement de gestion forestière "
            "relève du droit, le calcul applique la règle de la catégorie."
            if r.compose
            else "L'assiette est déclarée nette : biens imposables, dettes déductibles, "
            "exonérations et abattement de 30 % sur la résidence principale sont l'affaire "
            "du déclarant."
        ),
        (
            "Les dettes déclarées sont celles qui existent au 1er janvier et se rattachent "
            "à des biens imposables ; celles d'un bien imposable en partie se déduisent "
            "dans la même proportion. Un prêt entre membres du foyer ne se déduit jamais."
            if r.compose
            else "Le passif, IFI théorique compris, est dans le net déclaré."
        ),
        (
            "Plafonnement calculé sur les revenus et les impôts déclarés de l'année "
            "précédente (revenus mondiaux, exonérés compris)."
            if r.plafonnement_calcule
            else "Le plafonnement (75 % des revenus) n'est calculé que si les revenus de "
            "l'année précédente sont déclarés, et pour un redevable domicilié en France."
        ),
        "Aucune règle propre aux départements d'outre-mer : l'IFI s'y calcule comme en "
        "métropole (BOI-PAT-IFI-10 § 30).",
    ]
    if not r.resident:
        hypotheses.append(
            "Redevable non résident : seuls les biens et droits immobiliers situés en France "
            "entrent dans l'assiette."
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(lignes),
        hypotheses=tuple(hypotheses),
        tableau=tableaux[0],
        tableaux=tuple(tableaux[1:]),
        avertissements=tuple(r.avertissements),
    )


@_pfu_nomme_une_fois
def presenter_foncier(r: ResultatFoncier) -> Presentation:
    if r.regime_conseille == "reel_seul":
        premiere = (
            f"Avec {eur(r.loyers_annuels)} de loyers, le micro-foncier n'existe "
            "pas (plafond de 15 000 €) : le réel s'impose, "
            f"{eur(r.imposition_reel)} d'impôt et de prélèvements sociaux."
        )
    else:
        gagnant = "au réel" if r.regime_conseille == "reel" else "au micro-foncier"
        premiere = (
            f"L'avantage est {gagnant} : {eur(r.imposition_micro)} d'imposition "
            f"au micro contre {eur(r.imposition_reel)} au réel, soit "
            f"{eur(r.economie)} d'écart par an."
        )
    lecture = [premiere]
    if r.deficit_foncier > 0:
        lecture.append(
            f"Les charges dépassent les loyers : {eur(r.deficit_foncier)} de "
            "déficit foncier (imputable à hauteur de 10 700 € sur le revenu "
            "global, hors intérêts d'emprunt, le solde reportable dix ans)."
        )
    lecture.append(
        "Le réel gagne dès que les charges réelles dépassent durablement le "
        "forfait de 30 % du micro."
    )
    return Presentation(
        kpis=(
            Kpi("Au micro-foncier", eur(r.imposition_micro) if r.imposition_micro is not None else "-", sens=BAS),
            Kpi("Au réel", eur(r.imposition_reel), sens=BAS),
            Kpi("Écart annuel", eur(r.economie) if r.imposition_micro is not None else "-"),
        ),
        lecture=tuple(lecture),
        hypotheses=(
            "Location nue. L'option pour le réel engage trois ans.",
            "L'imputation du déficit foncier n'est pas ventilée ici : elle "
            "dépend du reste du foyer.",
            "Impôt à la TMI déclarée : un revenu foncier peut faire changer de "
            "tranche.",
            *_hypothese_refaction(r.refaction_outre_mer_pct, r.refaction_ecartee),
        ),
        tableau=_tableau_deux_regimes(
            "Les deux régimes sur l'année",
            "Micro-foncier",
            r.micro_possible,
            [
                ("Loyers de l'année", r.loyers_annuels, r.loyers_annuels),
                (
                    f"Abattement forfaitaire de {pct_fr(ABATTEMENT_MICRO_PCT)}",
                    None if r.assiette_micro is None else -(r.loyers_annuels - r.assiette_micro),
                    None,
                ),
                ("Charges réelles", None, -r.charges_reelles),
                ("Revenu foncier imposable", r.assiette_micro, r.assiette_reel),
                ("Déficit foncier", None, r.deficit_foncier if r.deficit_foncier > 0 else None),
                (
                    f"Impôt et prélèvements sociaux ({pct_fr(r.taux_ps_pct)})",
                    r.imposition_micro,
                    r.imposition_reel,
                ),
            ],
        ),
        graphiques=_micro_contre_reel(
            "Micro-foncier", r.imposition_micro, r.imposition_reel, r.economie, r.regime_conseille
        ),
    )


def _tableau_deux_regimes(titre: str, nom_micro: str, micro_possible: bool, lignes) -> Tableau:
    """Le micro et le réel ligne à ligne. Une case sans objet s'écrit « - » ; une ligne vide des deux
    côtés ne s'affiche pas. Sans micro possible, sa colonne tombe.
    """
    def case(v):
        return "-" if v is None else eur(v)

    retenues = [
        (libelle, micro, reel)
        for libelle, micro, reel in lignes
        if (micro is not None and micro_possible) or reel is not None
    ]
    if not micro_possible:
        return Tableau(
            titre=titre,
            colonnes=("Ligne", "Réel"),
            lignes=tuple((libelle, case(reel)) for libelle, _, reel in retenues),
        )
    return Tableau(
        titre=titre,
        colonnes=("Ligne", nom_micro, "Réel"),
        lignes=tuple((libelle, case(micro), case(reel)) for libelle, micro, reel in retenues),
    )


def _micro_contre_reel(
    nom_micro: str, micro: float | None, reel: float, economie: float, conseille: str
) -> tuple[Graphique, ...]:
    """Les deux régimes côte à côte, sur l'imposition de l'année. Sans micro possible, il
    n'y a rien à comparer : la tuile du réel suffit."""
    if micro is None or conseille == "reel_seul":
        return ()
    if economie == 0:
        lecture = "Les deux régimes prélèvent le même montant."
    else:
        # « micro-BIC » garde son sigle : seule l'initiale passe en minuscule.
        gagnant = "du réel" if conseille == "reel" else f"du {nom_micro[0].lower()}{nom_micro[1:]}"
        lecture = f"Écart de {eur(economie)} par an, en faveur {gagnant}."
    return (
        _colonnes_comparees(
            "L'imposition de l'année, régime par régime",
            (nom_micro, "Réel"),
            (micro, reel),
            lecture=lecture,
        ),
    )


@_pfu_nomme_une_fois
def presenter_lmnp(r: ResultatLmnp) -> Presentation:
    if r.regime_conseille == "reel_seul":
        premiere = (
            f"Avec {eur(r.recettes_annuelles)} de recettes, le micro-BIC "
            f"n'existe pas (plafond de {eur(r.plafond_micro)}) : le réel "
            f"s'impose, {eur(r.imposition_reel)} d'imposition."
        )
    else:
        gagnant = "au réel" if r.regime_conseille == "reel" else "au micro-BIC"
        premiere = (
            f"L'avantage est {gagnant} : {eur(r.imposition_micro)} d'imposition "
            f"au micro-BIC contre {eur(r.imposition_reel)} au réel, soit "
            f"{eur(r.economie)} d'écart par an."
        )
    lecture = [premiere]
    if r.amortissement_impute > 0:
        lecture.append(
            f"L'amortissement déclaré efface {eur(r.amortissement_impute)} de "
            "résultat imposable"
            + (
                f" ; {eur(r.amortissement_reportable)} ne peuvent pas créer de "
                "déficit et se reportent (art. 39 C)."
                if r.amortissement_reportable > 0 and not r.plafond_2027 and r.stock_impute == 0
                else " : c'est lui qui fait la force du réel en meublé."
            )
        )
    if r.amortissement_ecarte > 0:
        lecture.append(
            f"Depuis 2027, l'amortissement du logement est limité à 2,5 % de sa valeur et à "
            f"{eur(10_000)} par an et par foyer : {eur(r.amortissement_ecarte)} ne sont pas admis."
        )
    if r.amortissement_perdu > 0:
        lecture.append(
            f"{eur(r.amortissement_perdu)} d'amortissement dépassent le résultat de l'année. Depuis 2027, "
            "ils ne se reportent plus : ils sont perdus."
        )
    if r.stock_impute > 0:
        lecture.append(
            f"{eur(r.stock_impute)} d'amortissements d'avant sont déduits en plus"
            + (
                "."
                if r.amortissement_reportable <= 0
                else f" ; il en reste {eur(r.amortissement_reportable)}"
                + (", à utiliser avant la fin de 2036." if r.plafond_2027 else " à reporter.")
            )
        )
    return Presentation(
        kpis=(
            Kpi("Au micro-BIC", eur(r.imposition_micro) if r.imposition_micro is not None else "-", sens=BAS),
            Kpi("Au réel", eur(r.imposition_reel), sens=BAS),
            Kpi("Écart annuel", eur(r.economie) if r.imposition_micro is not None else "-"),
        ),
        lecture=tuple(lecture),
        hypotheses=(
            "Meublé de longue durée : le meublé de tourisme, remanié en 2024, "
            "a ses propres seuils et n'est pas couvert ici.",
            "L'annuité d'amortissement est déclarée (liasse ou "
            "expert-comptable) : le plan par composants n'est pas calculé.",
            *(
                (
                    "Limite de 2027 (loi n° 2026-1330, art. 17) : ce logement est supposé être le seul "
                    "meublé du foyer, car les 10 000 € valent pour tout le foyer."
                    + " Location commencée avant octobre 2026 : un passage de la loi laisse penser qu'elle pourrait "
                    "échapper à la limite, sans le dire clairement. À vérifier quand l'administration l'aura commentée."
                    + (
                        ""
                        if r.taux_controle
                        else " La limite de 2,5 % n'est pas vérifiée : il manque la valeur du logement hors terrain."
                    ),
                )
                if r.plafond_2027 and r.amortissement_declare > 0
                else ()
            ),
            "La plus-value de cession du LMNP réintègre les amortissements "
            "depuis 2025 : l'avantage annuel du réel se rejoue en partie à la "
            "revente.",
            # LE STATUT PROFESSIONNEL : au-delà de 23 000 EUR de recettes, la location est
            # professionnelle si elles dépassent les autres revenus d'activité du foyer (art. 155,
            # IV) ; les cotisations sociales et le sort du déficit changent.
            *(
                (
                    f"Recettes au-delà de {eur(SEUIL_RECETTES_LMP)} : si elles dépassent "
                    "aussi les autres revenus d'activité du foyer, la location est "
                    "professionnelle (art. 155, IV du CGI) : cotisations sociales au lieu "
                    "des prélèvements sociaux, déficit imputable sur le revenu global. Le "
                    "calcul suppose le statut non professionnel.",
                )
                if r.recettes_annuelles > SEUIL_RECETTES_LMP
                else ()
            ),
            *_hypothese_refaction(r.refaction_outre_mer_pct, r.refaction_ecartee),
        ),
        tableau=_tableau_deux_regimes(
            "Les deux régimes sur l'année",
            "Micro-BIC",
            r.micro_possible,
            [
                ("Recettes de l'année", r.recettes_annuelles, r.recettes_annuelles),
                (
                    f"Abattement forfaitaire de {pct_fr(ABATTEMENT_MICRO_BIC_PCT)}",
                    None
                    if r.assiette_micro is None
                    else -(r.recettes_annuelles - r.assiette_micro),
                    None,
                ),
                ("Charges réelles", None, -r.charges_reelles),
                (
                    "Amortissement imputé",
                    None,
                    -r.amortissement_impute if r.amortissement_declare > 0 else None,
                ),
                (
                    "Amortissements d'avant déduits",
                    None,
                    -r.stock_impute if r.stock_impute > 0 else None,
                ),
                ("Résultat imposable", r.assiette_micro, r.assiette_reel),
                (
                    "Amortissement reporté (art. 39 C)",
                    None,
                    r.amortissement_reportable if r.amortissement_reportable > 0 else None,
                ),
                (
                    f"Impôt et prélèvements sociaux ({pct_fr(r.taux_ps_pct)})",
                    r.imposition_micro,
                    r.imposition_reel,
                ),
            ],
        ),
        graphiques=_micro_contre_reel(
            "Micro-BIC", r.imposition_micro, r.imposition_reel, r.economie, r.regime_conseille
        ),
    )


def presenter_demembrement(r: ResultatDemembrement) -> Presentation:
    mode_texte = (
        "selon l'âge de l'usufruitier (barème viager)"
        if r.mode == "viager"
        else "à 23 % par décennie entamée (usufruit à durée fixe)"
    )
    lecture = [
        (
            f"Sur {eur(r.valeur_pleine_propriete)} en pleine propriété, "
            f"l'usufruit vaut {eur(r.usufruit)} ({pct_fr(r.usufruit_pct)}) et "
            f"la nue-propriété {eur(r.nue_propriete)} "
            f"({pct_fr(r.nue_propriete_pct)}), {mode_texte}."
        ),
        (
            "Au décès de l'usufruitier, l'usufruit rejoint la nue-propriété "
            "sans droits ni formalité fiscale."
            if r.mode == "viager"
            # Un usufruit à durée fixe s'éteint à son terme, ou au décès de l'usufruitier s'il
            # survient avant (art. 617 du Code civil).
            else "Au terme fixé, ou au décès de l'usufruitier s'il survient avant, "
            "l'usufruit rejoint la nue-propriété sans droits ni formalité fiscale."
        ),
    ]
    if r.plafonne_au_viager:
        lecture.append(
            "La valeur temporaire dépassait celle de l'usufruit viager du même "
            "usufruitier : elle est plafonnée au viager."
        )
    return Presentation(
        kpis=(
            Kpi("Usufruit", eur(r.usufruit)),
            Kpi("Nue-propriété", eur(r.nue_propriete)),
            Kpi("Part de l'usufruit", pct_fr(r.usufruit_pct)),
        ),
        lecture=tuple(lecture),
        hypotheses=(
            "Barème fiscal de l'article 669 : la valorisation économique d'un "
            "usufruit (flux actualisés, quasi-usufruit) est un travail "
            "d'ingénierie, non traité ici.",
            "Usufruit à durée fixe : toute période de dix ans entamée compte "
            "entière (« sans fraction ») ; sans l'âge de l'usufruitier, rien "
            "ne plafonne au viager. Usufruitier "
            "personne morale (borné à 30 ans, art. 619) : hors périmètre.",
        ),
        tableau=Tableau(
            titre="La valeur fiscale de chaque droit",
            colonnes=("Droit", "Part de la pleine propriété", "Valeur"),
            lignes=(
                ("Pleine propriété", pct_fr(100.0), eur(r.valeur_pleine_propriete)),
                ("Usufruit", pct_fr(r.usufruit_pct), eur(r.usufruit)),
                ("Nue-propriété", pct_fr(r.nue_propriete_pct), eur(r.nue_propriete)),
            ),
        ),
    )


def presenter_droit_partage(r: ResultatDroitPartage) -> Presentation:
    nature_texte = (
        "consécutif à un divorce ou à une rupture de PACS"
        if r.nature == "divorce_pacs"
        else "autre partage : succession, indivision"
    )
    return Presentation(
        kpis=(
            Kpi("Droit de partage", eur(r.droit), sens=BAS),
            Kpi("Taux", pct_fr(r.taux_pct)),
            Kpi("Actif net partagé", eur(r.actif_net_partage)),
        ),
        lecture=(
            (
                f"Sur {eur(r.actif_net_partage)} d'actif net partagé "
                f"({nature_texte}), le droit de partage est de {eur(r.droit)} "
                f"({pct_fr(r.taux_pct)})."
            ),
            (
                "Le taux de 1,10 % des divorces et ruptures de PACS vaut "
                "depuis 2022 ; les autres partages restent à 2,50 %."
            ),
        ),
        hypotheses=(
            "L'actif net partagé est déclaré : la liquidation du régime "
            "matrimonial et les soultes sont l'affaire du notaire.",
            "Un partage verbal sans acte n'y est pas soumis : le droit naît "
            "de l'acte.",
        ),
        tableau=Tableau(
            titre="Le calcul du droit",
            colonnes=("Étape", "Montant"),
            lignes=(
                ("Actif net partagé", eur(r.actif_net_partage)),
                ("Taux du droit de partage", pct_fr(r.taux_pct)),
                ("Droit de partage", eur(r.droit)),
            ),
        ),
    )


def presenter_donation(r: ResultatDonation, *, donataires_meme_part: int | None = None) -> Presentation:
    lecture = [
        (
            f"Sur {eur(r.montant)} donnés, l'assiette taxable après abattement "
            f"est de {eur(r.base_taxable)} : {eur(r.droits)} de droits, soit "
            f"{pct_fr(r.taux_moyen_pct)} du montant donné."
        ),
        (
            (
                # Le donataire reçoit la nue-propriété aujourd'hui, la pleine propriété au décès
                # de l'usufruitier.
                f"Le donataire reçoit aujourd'hui la nue-propriété, {eur(r.assiette)} ; la "
                f"pleine propriété, {eur(r.montant)}, lui revient sans droits au décès de "
                f"l'usufruitier, soit {eur(r.net_transmis)} nets des droits de la donation. Donner "
                if r.nue_propriete_pct is not None
                else f"Le donataire reçoit {eur(r.net_transmis)} nets. Donner "
            )
            + f"{eur(100_000)} de plus coûterait {eur(r.droits_pour_cent_mille_de_plus)} "
            "de droits supplémentaires."
        ),
    ]
    libelle_net = (
        "Net transmis au décès de l'usufruitier" if r.nue_propriete_pct is not None else "Net transmis"
    )
    if r.don_familial_exonere > 0:
        lecture.append(
            f"Le don familial de sommes d'argent exonère {eur(r.don_familial_exonere)} "
            "avant tout abattement (art. 790 G)."
        )
    if r.taux_unique_pct is not None and r.part_taux_unique > 0:
        lecture[0] = (
            f"Sur {eur(r.montant)} donnés, {eur(r.part_taux_unique)} sont taxés au taux unique de "
            f"{pct_fr(r.taux_unique_pct)}"
            + (f" et {eur(r.base_taxable)} au barème" if r.base_taxable > 0 else "")
            + f" : {eur(r.droits)} de droits, soit {pct_fr(r.taux_moyen_pct)} du montant donné."
        )
        if r.versement_minimal:
            lecture.append(
                f"Le taux de {pct_fr(r.taux_unique_pct)} suppose un versement d'au moins "
                f"{eur(r.versement_minimal)} à une association d'aide aux personnes, sans réduction d'impôt."
            )
        if r.droits_regime_ordinaire is not None:
            lecture.append(
                f"Avec l'abattement et le barème habituels, le même don coûterait "
                f"{eur(r.droits_regime_ordinaire)}"
                + (
                    f" et utiliserait {eur(r.abattement_regime_ordinaire)} d'abattement pour quinze ans. "
                    "Au taux unique, l'abattement reste disponible pour une autre donation."
                    if r.abattement_regime_ordinaire > r.abattement_applique
                    else "."
                )
            )
    if r.present_d_usage:
        lecture = [
            f"Présent d'usage de {eur(r.montant)} : aucun droit, et il n'est pas rappelé "
            "dans les quinze ans, tant qu'il reste proportionné à la fortune et aux revenus "
            "du donateur.",
        ]
    if r.don_logement_exonere > 0:
        lecture.append(
            f"Le don pour le logement exonère {eur(r.don_logement_exonere)} de plus, s'il "
            "finance dans les six mois l'achat d'un logement neuf ou une rénovation "
            "énergétique (art. 790 A bis, dons consentis jusqu'au 31 décembre 2026)."
        )
    if r.nature == "donation_partage":
        lecture.append(
            "En donation-partage, les valeurs sont figées au jour de l'acte pour le partage "
            "de la succession, et la donation n'est pas rapportée : même droit fiscal "
            "qu'une donation simple."
        )
    if r.nue_propriete_pct is not None:
        lecture.append(
            f"La donation en nue-propriété réduit l'assiette à "
            f"{pct_fr(r.nue_propriete_pct)} de la valeur (barème de l'art. 669 "
            "selon l'âge du donateur) ; au décès, l'usufruit rejoint la "
            "nue-propriété sans droits."
        )
    kpis = (
        Kpi("Droits de donation", eur(r.droits), sens=BAS),
        Kpi(libelle_net, eur(r.net_transmis), sens=HAUT),
        Kpi("Abattement appliqué", eur(r.abattement_applique)),
    )
    n = donataires_meme_part
    if n is not None and n >= 2:
        total = round(r.droits * n, 2)
        kpis = (
            Kpi(f"Droits des {n} donataires", eur(total), sens=BAS),
            Kpi("Droits par donataire", eur(r.droits), sens=BAS),
            Kpi(f"{libelle_net} par donataire", eur(r.net_transmis), sens=HAUT),
            kpis[2],
        )
        lecture.append(
            f"Les {n} donataires recevant chacun {eur(r.montant)}, soit "
            f"{eur(round(r.montant * n, 2))} donnés, la donation acquitte {eur(total)} de "
            "droits au total."
        )
    return Presentation(
        kpis=kpis,
        lecture=tuple(lecture),
        hypotheses=(
            "L'abattement déjà consommé sur quinze ans est celui indiqué (art. 784) : "
            "le rappel fiscal n'est pas reconstitué ici.",
            "Frais d'acte et émoluments non compris.",
            "Les droits portent sur la donation telle que décrite ; son effet sur la "
            "succession se mesure sur les deux décès.",
        ),
        avertissements=r.avertissements,
        tableau=Tableau(
            titre="Du montant donné aux droits",
            colonnes=("Étape", "Montant"),
            lignes=tuple(
                ligne
                for ligne in (
                    ("Montant donné", eur(r.montant)),
                    (
                        (
                            f"Valeur de la nue-propriété ({pct_fr(r.nue_propriete_pct)}, art. 669)",
                            eur(r.assiette),
                        )
                        if r.nue_propriete_pct is not None
                        else None
                    ),
                    (
                        ("Don familial de sommes d'argent exonéré (790 G)", eur(-r.don_familial_exonere))
                        if r.don_familial_exonere > 0
                        else None
                    ),
                    (
                        ("Don pour le logement exonéré (790 A bis)", eur(-r.don_logement_exonere))
                        if r.don_logement_exonere > 0
                        else None
                    ),
                    (
                        (f"Part taxée au taux unique de {pct_fr(r.taux_unique_pct)}", eur(r.part_taux_unique))
                        if r.part_taux_unique > 0
                        else None
                    ),
                    ("Abattement personnel", eur(-r.abattement_applique)),
                    ("Base taxable au barème", eur(r.base_taxable)),
                    ("Droits de donation", eur(r.droits)),
                    ("Taux moyen sur le montant donné", pct_fr(r.taux_moyen_pct)),
                    (libelle_net, eur(r.net_transmis)),
                )
                if ligne is not None
            ),
        ),
    )
