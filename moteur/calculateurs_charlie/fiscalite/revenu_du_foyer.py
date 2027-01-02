"""Le revenu annuel du foyer et le taux d'endettement.

Ce module ne lit que `fiche.revenus` (les catégories et l'agrégat de l'avis) d'une `FicheClient`.
"""

from __future__ import annotations

from datetime import date

REVENUS_COMPOSANTS = [
    "salaires_personne_1", "salaires_personne_2", "pensions_retraites",
    "revenus_fonciers", "revenus_capitaux_mobiliers", "bic_bnc_ba",
]

# Le libellé de chaque source, affiché à côté du montant.
LIBELLE_SOURCE_DU_REVENU = {
    "avis": "revenu brut global de l'avis d'imposition",
    "postes": "somme des revenus détaillés",
    "avis_et_postes": "revenu brut global de l'avis d'imposition et revenus hors barème",
}

# Tous les revenus du foyer, c'est-à-dire ce que le foyer PERÇOIT, catégorie par catégorie :
# revenus d'activité, pensions, revenus professionnels, fonciers, revenus de capitaux mobiliers,
# plus-values, pensions alimentaires reçues. Ce n'est ni le revenu net imposable (après
# abattements et charges déductibles), ni le revenu brut global de l'avis, qui ne résume que les
# revenus soumis au barème : les intérêts, dividendes et plus-values imposés au prélèvement
# forfaitaire n'y entrent pas (ils figurent au revenu fiscal de référence). LES REVENUS EXONÉRÉS
# ENTRENT AUSSI : prestations sociales et autres revenus non imposables, que le foyer perçoit ;
# hors barème, le brut global de l'avis ne les compte jamais. (champ de `fiche.revenus`, libellé
# de la ligne)
CATEGORIES_DU_FOYER = (
    ("salaires_personne_1", "Salaires"),
    ("salaires_personne_2", "Salaires (conjoint)"),
    ("pensions_retraites", "Pensions et retraites"),
    ("bic_bnc_ba", "Revenus professionnels (BIC / BNC / BA)"),
    ("revenus_fonciers", "Revenus fonciers"),
    ("revenus_capitaux_mobiliers", "Revenus de capitaux mobiliers"),
    ("plus_values", "Plus-values"),
    ("pensions_alimentaires_percues", "Pensions alimentaires perçues"),
    ("prestations_sociales", "Prestations sociales"),
    ("revenus_non_imposables", "Autres revenus non imposables"),
)
# Ce que le revenu brut global de l'avis résume : les revenus imposés au barème, après
# l'abattement de 10 % des salaires et pensions. Les revenus de capitaux mobiliers en sont tenus
# dehors (prélèvement forfaitaire par défaut depuis 2018), SAUF option pour le barème (case 2OP,
# `revenus.option_bareme_rcm`) : ils entrent alors dans le brut global, et se rangent avec les
# revenus au barème (`_au_bareme`), jamais comptés deux fois. PENSIONS ALIMENTAIRES PERÇUES :
# imposées au barème comme des pensions (CGI art. 79, et art. 156, II, 2° pour leur déduction chez
# celui qui les verse), avec l'abattement de 10 % des pensions (art. 158, 5, a). Le brut global
# les contient : rangées hors barème, elles se compteraient deux fois.
AU_BAREME = (
    "salaires_personne_1", "salaires_personne_2", "pensions_retraites", "bic_bnc_ba",
    "revenus_fonciers", "pensions_alimentaires_percues",
)
# L'OPTION POUR LE BARÈME EST GLOBALE (CGI art. 200 A, 2) : elle porte sur TOUS les revenus et
# gains de l'année entrant dans le champ du prélèvement forfaitaire, plus-values de cession de
# valeurs mobilières comprises (art. 150-0 A). Sous la case 2OP, les plus-values sont donc dans
# le brut global, comme les revenus de capitaux mobiliers.
SOUS_OPTION_BAREME = ("revenus_capitaux_mobiliers", "plus_values")
LIBELLE_REVENU_BRUT_GLOBAL = "Revenus au barème, revenu brut global de l'avis d'imposition"


def _au_bareme(fiche) -> tuple[str, ...]:
    """Les catégories que le revenu brut global de l'avis comprend, pour CE foyer."""
    champ = getattr(fiche.revenus, "option_bareme_rcm", None)
    if getattr(champ, "valeur", None) is True:
        return (*AU_BAREME, *SOUS_OPTION_BAREME)
    return AU_BAREME


def _valeur(fiche, nom: str):
    champ = getattr(fiche.revenus, nom, None)
    valeur = getattr(champ, "valeur", None)
    return None if valeur is None else float(valeur)


# Les salaires et les pensions se déclarent BRUTS et entrent dans le revenu brut global après
# l'abattement de 10 % : la somme des catégoriels dépasse donc normalement le RBG d'environ
# 11 %. La marge à 30 % laisse passer les cas ordinaires (arrondis, frais réels, une part de
# revenus non abattus) et attrape ce qui compte : un montant entier de trop.
MARGE_CATEGORIELS = 1.30

# Sous ce montant, l'écart relatif n'est pas significatif.
PLANCHER_ECART = 1000.0


# La somme des catégories comparée au revenu brut global (RBG). Selon l'art. 156 du CGI, le RBG
# est la somme des catégoriels nets moins les déficits imputables ; la somme ne le dépasse donc
# que par l'abattement normal des salaires et pensions et par les déficits et charges qui
# s'imputent avant le RBG (déficit foncier, pensions alimentaires versées). Au-delà, une catégorie
# est fausse (deux déclarants additionnés, un avis compté deux fois) : le RBG est retenu.
def _plafond_du_bareme(fiche, rbg: float) -> float:
    deficit = abs(_valeur(fiche, "deficit_foncier") or 0.0)
    charges = abs(_valeur(fiche, "pensions_alimentaires_versees") or 0.0)
    return (rbg + deficit + charges) * MARGE_CATEGORIELS + PLANCHER_ECART


LIBELLE_DIVIDENDES_SOCIETES = "Dividendes des sociétés du foyer"


def _dividendes_des_societes(fiche) -> float | None:
    """Les dividendes annuels que les sociétés détenues en direct versent au foyer."""
    if not getattr(fiche, "societes", None):
        return None
    from calculateurs_charlie.schema_detention import revenus_et_creances_du_foyer

    try:
        lignes = revenus_et_creances_du_foyer(fiche)
    except Exception:  # noqa: BLE001- une société mal décrite ne casse pas le revenu
        return None
    total = sum(float(l["dividendes_annuels"]) for l in lignes if l.get("dividendes_annuels"))
    return total or None


def revenus_du_foyer(fiche) -> dict:
    """TOUS LES REVENUS DU FOYER, ligne par ligne : {total, lignes, source}.

    Chaque ligne dit sa catégorie, son montant et le champ de la fiche qui la porte (lu sur
    l'avis, une pièce ou une saisie) ; le total est la somme des lignes. Aucune catégorie n'est
    comptée deux fois :
      - les catégories au barème (salaires, pensions, revenus professionnels, fonciers) se
        prennent telles que la fiche les porte, SAUF quand le revenu brut global de l'avis les
        dépasse : la fiche n'en a alors qu'une partie (un salaire du foyer manque), et c'est
        l'agrégat de l'avis qui tient la ligne des revenus au barème, à leur place ;
      - les catégories hors barème (revenus de capitaux mobiliers, plus-values) s'ajoutent
        toujours : le brut global ne les compte pas. Sous l'option pour le barème (case 2OP,
        globale), revenus de capitaux mobiliers et plus-values passent du côté du barème : le brut
        global les comprend. Les pensions alimentaires perçues sont toujours au barème (CGI art.
        79) ;
      - la somme des catégories au barème ne dépasse JAMAIS le revenu brut global au-delà de ce
        que l'abattement normal et les déficits lus expliquent : au-delà, c'est une catégorie mal
        lue, pas un revenu qui manque, et c'est l'agrégat de l'avis qui tient la ligne, comme
        quand une catégorie manque. `source` : « postes » (les catégories seules), « avis » (le
        brut global seul), « avis_et_postes » (le brut global et des catégories hors barème), None
        si rien n'est connu - un inconnu n'est pas un zéro. `exceptionnels` : les gains d'une
        cession, hors du total (`_sans_les_revenus_exceptionnels`).
    """
    au_bareme = _au_bareme(fiche)
    bareme = [(n, l, _valeur(fiche, n)) for n, l in CATEGORIES_DU_FOYER if n in au_bareme]
    hors = [(n, l, _valeur(fiche, n)) for n, l in CATEGORIES_DU_FOYER if n not in au_bareme]
    bareme = [(n, l, v) for n, l, v in bareme if v is not None]
    hors = [(n, l, v) for n, l, v in hors if v is not None]
    # LES DIVIDENDES DES SOCIÉTÉS DU FOYER. Ce que les sociétés détenues en direct versent, lu
    # aux statuts et aux comptes (`schema_detention`), entre SEULEMENT quand l'avis ne porte pas
    # de revenus de capitaux mobiliers : il les contiendrait déjà, et jamais un dividende ne se
    # compte deux fois. Les comptes courants d'associés sont des créances, pas des revenus : ils
    # n'entrent pas.
    if _valeur(fiche, "revenus_capitaux_mobiliers") is None:
        dividendes = _dividendes_des_societes(fiche)
        if dividendes:
            hors.append(("dividendes_societes", LIBELLE_DIVIDENDES_SOCIETES, dividendes))
    rbg = _valeur(fiche, "revenu_brut_global")
    # LE BRUT GLOBAL COMPREND LES IMPOSABLES : sous l'option, les capitaux mobiliers se
    # comparent à lui par leurs imposables quand l'avis les imprime ; la ligne du foyer, elle,
    # dit les déclarés, ce que le foyer a perçu.
    imposables = _valeur(fiche, "revenus_capitaux_mobiliers_imposables")
    somme_bareme = sum(
        imposables if n == "revenus_capitaux_mobiliers" and imposables is not None else v
        for n, _, v in bareme
    )
    # DEUX CONCUBINS, DEUX AVIS (CGI art. 6) : le brut global lu ici n'est que celui du
    # déclarant de CETTE fiche, pendant que les postes au barème portent aussi le salaire du
    # concubin, rattaché par personne. Le plafond ne compare alors pas la même chose : il ne
    # joue que sur un foyer fiscal unique, où le brut global résume déjà TOUTES les catégories
    # au barème ensemble.
    somme_impossible = (
        rbg is not None and bareme and not _en_union_libre(fiche)
        and somme_bareme > _plafond_du_bareme(fiche, rbg)
    )
    if rbg is not None and (not bareme or rbg > somme_bareme + 1 or somme_impossible):
        lignes = [{"cle": "revenu_brut_global", "libelle": LIBELLE_REVENU_BRUT_GLOBAL, "montant": rbg}]
        source = "avis_et_postes" if hors else "avis"
    else:
        lignes = [{"cle": n, "libelle": l, "montant": v} for n, l, v in bareme]
        source = "postes" if (bareme or hors) else None
    lignes += [{"cle": n, "libelle": l, "montant": v} for n, l, v in hors]
    lignes, exceptionnels = _sans_les_revenus_exceptionnels(lignes)
    if source == "avis_et_postes" and all(l["cle"] == "revenu_brut_global" for l in lignes):
        source = "avis"
    if source is None or not lignes:
        return {"total": None, "lignes": [], "source": None, "exceptionnels": exceptionnels}
    return {
        "total": sum(l["montant"] for l in lignes), "lignes": lignes, "source": source,
        "exceptionnels": exceptionnels,
    }


# Les catégories qu'une CESSION peut faire exploser une année : un gain de cession, pas un
# revenu qui revient.
CATEGORIES_EXCEPTIONNELLES = ("plus_values",)
LIBELLE_REVENU_EXCEPTIONNEL = "Revenu exceptionnel de l'année (cession), hors revenus annuels"


def _sans_les_revenus_exceptionnels(lignes: list[dict]) -> tuple[list[dict], list[dict]]:
    """UN REVENU EXCEPTIONNEL N'EST JAMAIS UN REVENU ANNUEL.

    Les plus-values restent un revenu du foyer quand elles sont l'ordinaire d'un portefeuille.
    Elles deviennent un revenu EXCEPTIONNEL quand elles dépassent, à elles seules, tous les
    autres revenus de l'année : c'est une cession, pas un revenu qui revient. Elles sortent
    alors du total et se rendent à part (`exceptionnels`), avec leur montant : rien ne se perd,
    une surface peut les dire « hors revenus annuels ». Quand le brut global de l'avis les
    contient (option pour le barème), elles ne sont pas une ligne à part : rien ne s'en retire."""
    autres = sum(l["montant"] for l in lignes if l["cle"] not in CATEGORIES_EXCEPTIONNELLES)
    exceptionnels = [
        {**l, "libelle_exceptionnel": LIBELLE_REVENU_EXCEPTIONNEL}
        for l in lignes
        if l["cle"] in CATEGORIES_EXCEPTIONNELLES and l["montant"] > 0 and l["montant"] > autres
    ]
    if not exceptionnels:
        return lignes, []
    retirees = {l["cle"] for l in exceptionnels}
    return [l for l in lignes if l["cle"] not in retirees], exceptionnels


def revenu_annuel_foyer(fiche) -> tuple[float | None, list[str]]:
    """Le revenu annuel du foyer, et les postes de ventilation encore inconnus.

    Piège : prendre le maximum de la somme des postes et de l'agrégat serait faux, car le revenu
    brut global est net de l'abattement de 10 % sur les salaires et la somme des salaires déclarés
    le dépasse. `manquants` dit quels postes sont inconnus, même quand l'agrégat est connu. Un
    total dont rien n'est connu est None, pas 0.
    """
    manquants = [f"revenus.{nom}" for nom in REVENUS_COMPOSANTS if _valeur(fiche, nom) is None]
    return revenus_du_foyer(fiche)["total"], manquants


def revenus_exhaustifs(fiche, jour: date | None = None, avis_du_concubin=None) -> bool:
    """Le revenu du foyer est-il complet, ou seulement une borne basse ?

    `revenus_du_foyer` additionne ce que la fiche porte. Ce total n'est complet que si l'avis
    d'imposition de l'année de référence d'un résident est connu
    (`avis_de_reference.avis_de_l_annee_de_reference`).

    Des concubins font deux foyers fiscaux (CGI art. 6) : il faut les deux avis de l'année, et que
    le revenu du concubin soit compté dans le total (`_le_concubin_est_compte`). Son avis se passe
    par `avis_du_concubin` ou se joint à la fiche (`FicheClient.avec_l_avis_du_concubin`). Sans
    lui, ou si la situation est inconnue : borne basse.
    """
    from calculateurs_charlie.horloge import aujourd_hui
    from calculateurs_charlie.fiscalite.avis_de_reference import avis_de_l_annee_de_reference

    if revenus_du_foyer(fiche)["total"] is None:
        return False
    jour = jour or aujourd_hui()
    if not avis_de_l_annee_de_reference(fiche.revenus, jour, _residences_fiscales(fiche)):
        return False
    if _un_poste_au_bareme_manque(fiche) or _des_revenus_etrangers_hors_du_total(fiche):
        return False
    if not _en_union_libre(fiche):
        return True
    if avis_du_concubin is None:
        avis_du_concubin = getattr(fiche, "avis_du_concubin", None)
    return (
        avis_du_concubin is not None
        and avis_de_l_annee_de_reference(avis_du_concubin, jour)
        and not _meme_avis(fiche.revenus, avis_du_concubin)
        and _le_concubin_est_compte(fiche, avis_du_concubin)
    )


# Les arrondis à l'euro de chaque ligne de l'avis, et de chaque déduction.
_TOLERANCE_ARRONDIS = 10.0


def _brut_global_des_postes(fiche) -> float | None:
    """Ce que serait le revenu brut global de l'avis si les postes au barème de la fiche
    étaient TOUS les revenus au barème du foyer : chaque poste, moins la déduction la plus
    petite que la loi lui accorde. None sans poste au barème.

    - salaires : la déduction forfaitaire de 10 %, minimum et maximum par membre du foyer
      (CGI art. 83, 3° ; `frais_professionnels`, millésime de l'avis) ; les frais réels ne
      se choisissent que plus élevés, ils ne font que baisser le brut global ;
    - pensions, retraites et pensions alimentaires perçues : l'abattement de 10 %,
      plafonné par foyer (art. 158, 5, a ; `rente_viagere.abattement_pension`), à 1 000 EUR
      pour les retraites depuis les revenus 2026 ; le
      plancher par pensionné est laissé de côté (le partage entre pensionnés n'est pas
      connu), ce qui ne peut que hausser cette borne ;
    - revenus professionnels, fonciers et, sous l'option 2OP, capitaux mobiliers et
      plus-values : pris pleins (abattements micro, de 40 % sur les dividendes, pour durée
      de détention, déficits : tous font baisser le brut global, jamais monter).
    Millésime non chargé : 10 % sans plafond (une déduction plus forte que la loi, donc une
    borne plus basse : au pire un revenu dit « au moins », jamais un faux complet)."""
    from calculateurs_charlie.fiscalite.frais_professionnels import deduire_frais_professionnels
    from calculateurs_charlie.fiscalite.rente_viagere import (
        abattement_pension,
        plafond_toutes_pensions,
    )

    au_bareme = _au_bareme(fiche)
    postes = {n: _valeur(fiche, n) for n in au_bareme}
    postes = {n: v for n, v in postes.items() if v is not None}
    if not postes:
        return None
    annee = _valeur(fiche, "annee_reference")
    annee = int(annee) if annee is not None else None
    total = 0.0
    for nom, montant in postes.items():
        if nom.startswith("salaires_personne_"):
            deduction = deduire_frais_professionnels(revenu=montant, annee_revenus=annee)
            total += deduction.revenu_net if deduction is not None else montant * 0.9
        elif nom not in ("pensions_retraites", "pensions_alimentaires_percues"):
            total += montant
    pensions = sum(postes.get(n) or 0.0 for n in ("pensions_retraites", "pensions_alimentaires_percues"))
    if pensions > 0:
        bornes = abattement_pension(annee)
        abattement = pensions * 0.10
        if bornes is not None:
            retraites = min((postes.get("pensions_retraites") or 0.0) * 0.10, bornes[0])
            autres = (postes.get("pensions_alimentaires_percues") or 0.0) * 0.10
            abattement = min(retraites + autres, plafond_toutes_pensions(annee))
        total += pensions - abattement
    return total


def _un_poste_au_bareme_manque(fiche) -> bool:
    """Le brut global de l'avis dépasse-t-il ce que les postes au barème de la fiche donneraient,
    abattements déduits ? Un poste manque alors à la fiche.

    Le brut global est net des abattements, les postes sont bruts : la comparaison se fait après
    déduction. Quand le brut global dépasse les postes bruts, il tient la ligne des revenus au
    barème (`revenus_du_foyer`) ; quand il les égale, les postes ont été lus nets de l'abattement.
    Dans ces deux cas, rien ne manque.
    """
    rbg = _valeur(fiche, "revenu_brut_global")
    if rbg is None:
        return False
    somme = sum(_valeur(fiche, n) or 0.0 for n in _au_bareme(fiche))
    if rbg > somme + 1 or rbg >= somme - _TOLERANCE_ARRONDIS:
        return False
    attendu = _brut_global_des_postes(fiche)
    return attendu is not None and rbg > attendu + _tolerance_de_l_abattement(rbg)


# UN ÉCART D'ARRONDI N'EST PAS UN REVENU QUI MANQUE. L'avis arrondit chaque ligne et chaque
# déduction à l'euro, et le plafond de la déduction bouge d'un millésime à l'autre (14 426 EUR
# pour les revenus 2024, 14 555 EUR pour 2025 : 129 EUR par salaire plafonné, quand l'avis et la
# fiche ne le lisent pas au même millésime). Sous le millième du brut global, l'écart est de cet
# ordre ; un revenu du foyer absent de la fiche se voit bien au-dessus.
_PART_TOLEREE_DU_BRUT_GLOBAL = 0.001


def _tolerance_de_l_abattement(rbg: float) -> float:
    return max(_TOLERANCE_ARRONDIS, rbg * _PART_TOLEREE_DU_BRUT_GLOBAL)


def _des_revenus_etrangers_hors_du_total(fiche) -> bool:
    """L'avis porte-t-il des revenus de source étrangère ? Le total ne sait pas les compter.

    La rubrique « revenus de source étrangère » de l'avis mêle deux choses que la fiche ne
    distingue pas : des revenus EXONÉRÉS en France, retenus pour le seul taux effectif (case
    8TI, CGI art. 197 C), qui ne sont dans aucune catégorie ni dans le brut global ; et des
    revenus imposables ouvrant droit à un crédit d'impôt (case 8TK), déjà déclarés dans leur
    catégorie."""
    montant = _valeur(fiche, "revenus_etrangers")
    return montant is not None and montant > 0


def _residences_fiscales(fiche):
    """La résidence fiscale que quelqu'un a donnée (`valeur_declaree`), ou None."""
    from calculateurs_charlie.schemas.commun import valeur_declaree

    return valeur_declaree(getattr(getattr(fiche, "lcbft", None), "residences_fiscales", None))


def _meme_avis(a, b) -> bool:
    """Deux lectures du MÊME avis : même référence, ou même année et même revenu fiscal de
    référence. L'avis d'un concubin repris sur la fiche du foyer n'est pas un second avis."""
    def v(revenus, nom):
        return getattr(getattr(revenus, nom, None), "valeur", None)

    ref_a, ref_b = v(a, "reference_avis"), v(b, "reference_avis")
    if ref_a and ref_b:
        return str(ref_a).strip() == str(ref_b).strip()
    rfr_a, rfr_b = v(a, "revenu_fiscal_reference"), v(b, "revenu_fiscal_reference")
    return (
        rfr_a is not None and rfr_b is not None and v(a, "annee_reference") == v(b, "annee_reference")
        and abs(float(rfr_a) - float(rfr_b)) <= 1
    )


def _le_concubin_est_compte(fiche, avis_du_concubin) -> bool:
    """Ce que l'avis du concubin établit est-il COMPTÉ dans le total de la fiche ?

    Sa fiche le porte en personne 1 ; la fiche lue, en personne 2. Seul un salaire se retrouve à
    coup sûr : celui de la personne 2, au même montant. Une catégorie du foyer (pensions,
    fonciers, capitaux mobiliers, revenus professionnels, plus-values) ne se départage pas : la
    fiche du foyer la complète sans additionner deux foyers fiscaux, le total ne peut pas la
    contenir pour les deux ; un avis du concubin dont la fiche n'a que l'agrégat (le brut global
    au-delà de ses postes) ne dit pas ses catégories. Dans ces cas, le revenu reste une borne
    basse : jamais un faux complet."""
    from types import SimpleNamespace

    detail = revenus_du_foyer(SimpleNamespace(revenus=avis_du_concubin))
    if detail["total"] is None:
        return False
    salaire_ici = _valeur(fiche, "salaires_personne_2")
    for ligne in detail["lignes"]:
        if ligne["cle"] == "salaires_personne_2":
            continue  # la personne 2 de sa fiche est la personne 1 de celle-ci
        if ligne["cle"] != "salaires_personne_1" or not ligne["montant"]:
            if ligne["montant"]:
                return False
            continue
        if salaire_ici is None or abs(salaire_ici - float(ligne["montant"])) > 1:
            return False
    return True


def _en_union_libre(fiche) -> bool:
    """Deux personnes en union libre : deux foyers fiscaux (CGI art. 6)."""
    from calculateurs_charlie.texte.vocabulaires import famille

    if getattr(fiche, "personne_2", None) is None:
        return False
    situation = getattr(getattr(getattr(fiche, "situation_familiale", None), "situation_matrimoniale", None), "valeur", None)
    return isinstance(situation, str) and famille("situation_matrimoniale", situation) == "union_libre"


def source_du_revenu_annuel(fiche) -> str | None:
    """D'où vient `revenu_annuel_foyer` : « avis » (le revenu brut global), « postes » (la somme des
    composants), ou None quand rien n'est connu.

    Le revenu brut global retient les salaires et pensions après l'abattement de 10 % : il n'est
    pas la somme des postes.
    """
    return revenus_du_foyer(fiche)["source"]


def taux_d_endettement_pct(
    echeances_annuelles: float | None, revenu_annuel: float | None
) -> float | None:
    """Le taux d'endettement, en pour cent, non arrondi : les échéances de crédit de l'année,
    assurance comprise, rapportées au revenu annuel du foyer.

    C'est l'assiette du repère du Haut Conseil de stabilité financière (taux d'effort assurance
    comprise, sur des revenus avant impôt). None sans échéance connue, ou sans revenu positif.
    """
    if echeances_annuelles is None or revenu_annuel is None or revenu_annuel <= 0:
        return None
    return float(echeances_annuelles) / float(revenu_annuel) * 100.0


def _date_iso(valeur) -> date | None:
    """Une date complète AAAA-MM-JJ de la fiche ; une date partielle ne tranche rien."""
    if not isinstance(valeur, str) or len(valeur.strip()) < 10:
        return None
    try:
        return date.fromisoformat(valeur.strip()[:10])
    except ValueError:
        return None


def credit_en_cours(credit, jour: date) -> bool:
    """Le crédit est-il en cours ? Ni terminé, ni à confirmer (`statut` « a_confirmer »). Une date de
    fin absente ou partielle ne dit pas qu'il est terminé.
    """
    if getattr(credit, "statut", None) == "a_confirmer":
        return False
    fin = _date_iso(getattr(credit, "date_fin", None))
    return fin is None or fin >= jour


def credits_en_cours(passif, jour: date) -> list:
    """Les crédits en cours de la fiche."""
    return [c for c in passif or [] if credit_en_cours(c, jour)]
