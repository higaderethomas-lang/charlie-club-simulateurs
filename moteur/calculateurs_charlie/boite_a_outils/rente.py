"""Rente de retraite : ce qu'un capital peut servir, et jusqu'à quel âge.

Il s'agit d'un RETRAIT PROGRAMMÉ, qui épuise un capital à un âge cible, et non d'une rente
viagère. La rente viagère transfère le risque de longévité à l'assureur ; le retrait programmé le
laisse à l'épargnant et se calcule par une formule fermée.

Le prix d'une rente viagère dépend de la table de mortalité de l'assureur, de son taux technique
et de ses frais sur arrérages, qui varient d'un contrat à l'autre : il n'est pas calculé ici. Le
TAUX DE CONVERSION du retrait programmé se compare à celui d'un assureur.

Deux modes :
- `epuisement` : la rente vide le capital à l'âge cible, rien ne reste ;
- `revenu_seul` : la rente ne consomme que le rendement, le capital reste intact.

Le taux de rendement et l'indexation de la rente sont des hypothèses.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.boite_a_outils.montants import ans_fr, eur, pct_fr
from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements
from calculateurs_charlie.fiscalite.rente_viagere import (
    ORIGINES_RENTE,
    ResultatFiscaliteRente,
    imposer_rente,
    millesimes_abattement_pension,
)

MODES_RENTE = ("epuisement", "revenu_seul")

# L'âge cible par défaut.
AGE_CIBLE_DEFAUT = 88

# Survivants pour 100 000 nés vivants, table du MOMENT 2024 (provisoire). Source : INSEE, « La
# situation démographique en 2024 et en séries longues », tableau DEC4 « Survivants par sexe et
# âge », mis en ligne le 2025-05-06. Seuls les âges que l'INSEE publie sont ici : un âge absent ne
# s'interpole pas, la probabilité n'est simplement pas rendue.
#
# LECTURE : un horizon à 88 ans est atteint par environ 41 % des hommes et 58 % des femmes encore
# vivants à 65 ans. Pour une femme, 88 ans EST l'âge moyen de décès (88,4 ans à 65 ans selon le
# tableau DEC5) : l'horizon est donc SOUS la médiane de survie, et le capital s'épuierait avant le
# décès dans la majorité des cas. Et une table du moment sous-estime structurellement une
# génération qui bénéficiera des gains d'espérance de vie à venir (INSEE, blog du 2025-01-14).
# D'où le repère à 95 ans proposé dans la lecture.
_SURVIVANTS_INSEE: dict[int, tuple[int, int]] = {
    # âge -> (hommes, femmes)
    62: (89_075, 94_181),
    65: (86_298, 92_626),
    67: (84_053, 91_455),
    88: (35_179, 54_099),
    95: (9_687, 21_295),
}


def probabilite_de_survie(
    age_depart: int | None, age_cible: int | None
) -> tuple[float, float] | None:
    """La chance d'atteindre l'âge cible sachant vivant au départ, en %.

    Rend (hommes, femmes) ou None quand l'un des deux âges n'est pas publié par l'INSEE : la table
    ne s'interpole pas.
    """
    if age_depart is None or age_cible is None:
        return None
    depart = _SURVIVANTS_INSEE.get(age_depart)
    cible = _SURVIVANTS_INSEE.get(age_cible)
    if depart is None or cible is None or age_cible <= age_depart:
        return None
    return (
        round(cible[0] / depart[0] * 100.0, 1),
        round(cible[1] / depart[1] * 100.0, 1),
    )


@dataclass(frozen=True)
class LigneRente:
    """Une année de service : ce qui est versé, ce qui reste."""

    age: int
    rente_annuelle: float
    rente_mensuelle: float
    capital_debut: float
    rendement: float
    capital_fin: float


@dataclass(frozen=True)
class ResultatRente:
    capital: float
    age_depart: int
    age_cible: int
    duree_ans: int
    taux_rendement_pct: float
    indexation_pct: float
    mode: str
    rente_mensuelle: float
    rente_annuelle: float
    derniere_rente_mensuelle: float
    total_percu: float
    capital_transmis: float
    # Rente annuelle rapportée au capital : le chiffre qui se compare à celui d'un assureur.
    taux_conversion_pct: float
    projection: tuple[LigneRente, ...]
    # None quand l'INSEE ne publie pas l'un des deux âges : jamais interpolé.
    survie_hommes_pct: float | None
    survie_femmes_pct: float | None
    # None tant que l'origine du capital et la tranche marginale ne sont pas déclarées : la
    # fiscalité d'une rente dépend de son ORIGINE, pas de son montant.
    fiscalite: ResultatFiscaliteRente | None
    # Pourquoi la fiscalité n'est pas calculée.
    motif_sans_fiscalite: str | None = None


def _motif_sans_fiscalite(
    origine: str | None, tmi_pct: float | None, annee_versement: int | None
) -> str | None:
    """Ce qui manque au volet fiscal, en mots ; None quand rien ne manque."""
    manque = []
    if origine not in ORIGINES_RENTE:
        manque.append("l'origine du capital")
    if tmi_pct is None:
        manque.append("la tranche marginale du foyer")
    if annee_versement is None:
        manque.append("l'année de versement")
    if manque:
        return "Fiscalité non calculée : renseigner " + ", ".join(manque[:-1]) + (
            " et " if len(manque) > 1 else ""
        ) + manque[-1] + "."
    if origine == "per_versements_deduits" and annee_versement not in millesimes_abattement_pension():
        connues = " ou ".join(str(a) for a in millesimes_abattement_pension())
        return (
            f"Fiscalité non calculée : l'abattement de 10 % des pensions n'est pas encore "
            f"publié pour les revenus {annee_versement}. Saisir l'année {connues} : son "
            "barème vaut pour les années de service (législation constante)."
        )
    return None


def _facteur_annuite(taux_pct: float, indexation_pct: float, annees: int) -> float:
    """Somme des ((1+g)/(1+r))^k : le prix d'un euro de rente indexée sur n ans."""
    r = taux_pct / 100.0
    g = indexation_pct / 100.0
    ratio = (1.0 + g) / (1.0 + r)
    if abs(ratio - 1.0) < 1e-12:
        return float(annees)
    return (1.0 - ratio**annees) / (1.0 - ratio)


def _facteur_mensuel(taux_pct: float) -> float:
    """Somme des douze versements d'une année, actualisés au taux équivalent.

    Convention : rente versée en DÉBUT de mois (terme d'avance), taux mensuel équivalent. Une
    convention différente déplace le résultat de quelques euros.
    """
    if taux_pct == 0.0:
        return 12.0
    tm = (1.0 + taux_pct / 100.0) ** (1.0 / 12.0) - 1.0
    return sum(1.0 / (1.0 + tm) ** j for j in range(12))


def calculer_rente(
    *,
    capital: float | None,
    age_depart: int | None,
    age_cible: int | None = AGE_CIBLE_DEFAUT,
    taux_rendement_pct: float | None,
    indexation_pct: float = 0.0,
    mode: str = "epuisement",
    origine_capital: str | None = None,
    tmi_pct: float | None = None,
    annee_versement: int | None = None,
    refaction_outre_mer: str | None = None,
) -> ResultatRente | None:
    """La rente que ce capital sert jusqu'à l'âge cible, ou None si l'essentiel manque.

    Un âge cible qui n'est pas postérieur à l'âge de départ ne sert aucune rente.

    Le volet FISCAL est optionnel et tout ou rien : sans l'origine du capital, la tranche
    marginale et le millésime, il reste None. Une rente ne se taxe pas d'après son montant mais
    d'après son ORIGINE (capital privé, PER de versements déduits ou non), et supposer l'une des
    trois donnerait un net faux de plusieurs points.
    """
    if capital is None or age_depart is None or taux_rendement_pct is None:
        return None
    if mode not in MODES_RENTE:
        return None
    cible = AGE_CIBLE_DEFAUT if age_cible is None else age_cible
    if capital <= 0 or age_depart < 0 or cible <= age_depart:
        return None
    if indexation_pct < -100.0:
        return None

    duree = cible - age_depart
    survie = probabilite_de_survie(age_depart, cible)

    # La rente est À VENIR : ses prélèvements sociaux sont ceux des taux déjà votés les plus
    # récents (18,6 % sur les produits de placement depuis le 1er janvier 2026, art. 12 de la LFSS
    # pour 2026), pas ceux de l'année du barème saisie. L'impôt garde le barème de l'année saisie
    # (législation constante). Une année au-delà du dernier millésime retient ce dernier.
    annee_ps = None
    if annee_versement is not None:
        annee_ps = max(millesimes_prelevements(), default=annee_versement)

    def _fiscalite(rente_annuelle: float) -> ResultatFiscaliteRente | None:
        return imposer_rente(
            rente_annuelle=rente_annuelle,
            origine=origine_capital,
            age_entree_en_jouissance=age_depart,
            tmi_pct=tmi_pct,
            annee_versement=annee_versement,
            refaction_outre_mer=refaction_outre_mer,
            annee_ps=annee_ps,
        )

    motif = _motif_sans_fiscalite(origine_capital, tmi_pct, annee_versement)
    if motif is None and _fiscalite(1.0) is None:
        # Rien ne manque à la saisie et la fiscalité ne se calcule pas : un barème de l'année
        # saisie n'est pas publié.
        motif = (
            f"Fiscalité non calculée : le barème de l'impôt n'est pas encore publié pour "
            f"les revenus {annee_versement}."
        )

    if mode == "revenu_seul":
        # Le capital ne bouge pas : la rente est son rendement, indexation comprise seulement si
        # le rendement la couvre - sinon elle l'entame, et ce n'est plus le mode demandé.
        # L'indexation est donc ignorée ici.
        rente_annuelle = capital * taux_rendement_pct / 100.0
        rente_mensuelle = rente_annuelle / 12.0
        projection = tuple(
            LigneRente(
                age=age_depart + k,
                rente_annuelle=round(rente_annuelle, 2),
                rente_mensuelle=round(rente_mensuelle, 2),
                capital_debut=round(capital, 2),
                rendement=round(rente_annuelle, 2),
                capital_fin=round(capital, 2),
            )
            for k in range(duree)
        )
        return ResultatRente(
            capital=round(capital, 2),
            age_depart=age_depart,
            age_cible=cible,
            duree_ans=duree,
            taux_rendement_pct=taux_rendement_pct,
            indexation_pct=0.0,
            mode=mode,
            rente_mensuelle=round(rente_mensuelle, 2),
            rente_annuelle=round(rente_annuelle, 2),
            derniere_rente_mensuelle=round(rente_mensuelle, 2),
            total_percu=round(rente_annuelle * duree, 2),
            capital_transmis=round(capital, 2),
            taux_conversion_pct=round(taux_rendement_pct, 2),
            projection=projection,
            survie_hommes_pct=survie[0] if survie else None,
            survie_femmes_pct=survie[1] if survie else None,
            fiscalite=_fiscalite(rente_annuelle),
            motif_sans_fiscalite=motif,
        )

    facteur = _facteur_annuite(taux_rendement_pct, indexation_pct, duree)
    facteur_mois = _facteur_mensuel(taux_rendement_pct)
    if facteur <= 0 or facteur_mois <= 0:
        return None
    rente_mensuelle = capital / (facteur * facteur_mois)

    # Le déroulé sert le TABLEAU, et il vérifie la formule : un solde final qui
    # ne tombe pas à zéro signale une convention incohérente, pas un arrondi.
    tm = (
        0.0
        if taux_rendement_pct == 0.0
        else (1.0 + taux_rendement_pct / 100.0) ** (1.0 / 12.0) - 1.0
    )
    restant = capital
    total = 0.0
    lignes: list[LigneRente] = []
    mensuelle = rente_mensuelle
    derniere = rente_mensuelle
    for k in range(duree):
        debut = restant
        rendement_annee = 0.0
        for _ in range(12):
            versement = min(mensuelle, max(0.0, restant))
            restant -= versement
            total += versement
            gain = restant * tm
            rendement_annee += gain
            restant += gain
            derniere = versement
        lignes.append(
            LigneRente(
                age=age_depart + k,
                rente_annuelle=round(mensuelle * 12.0, 2),
                rente_mensuelle=round(mensuelle, 2),
                capital_debut=round(debut, 2),
                rendement=round(rendement_annee, 2),
                capital_fin=round(max(0.0, restant), 2),
            )
        )
        mensuelle *= 1.0 + indexation_pct / 100.0

    return ResultatRente(
        capital=round(capital, 2),
        age_depart=age_depart,
        age_cible=cible,
        duree_ans=duree,
        taux_rendement_pct=taux_rendement_pct,
        indexation_pct=indexation_pct,
        mode=mode,
        rente_mensuelle=round(rente_mensuelle, 2),
        rente_annuelle=round(rente_mensuelle * 12.0, 2),
        derniere_rente_mensuelle=round(derniere, 2),
        total_percu=round(total, 2),
        capital_transmis=0.0,
        taux_conversion_pct=round(rente_mensuelle * 12.0 / capital * 100.0, 2),
        projection=tuple(lignes),
        survie_hommes_pct=survie[0] if survie else None,
        survie_femmes_pct=survie[1] if survie else None,
        # La rente de la PREMIÈRE année : c'est elle qui porte la fraction
        # imposable, figée à l'entrée en jouissance.
        fiscalite=_fiscalite(rente_mensuelle * 12.0),
        motif_sans_fiscalite=motif,
    )


_LIBELLES_ORIGINE = {
    "capital_prive": "un capital privé",
    "per_versements_non_deduits": "un PER de versements non déduits",
    "per_versements_deduits": "un PER de versements déduits",
}


def _lecture_fiscale(r: ResultatRente) -> list[str]:
    """Le net, et le régime qui l'explique. Vide si l'origine n'est pas déclarée."""
    f = r.fiscalite
    if f is None:
        return []
    origine = _LIBELLES_ORIGINE.get(f.origine, f.origine)
    lignes = [
        (
            f"Servie depuis {origine}, la rente laisse "
            f"{eur(f.rente_mensuelle_nette)} nets par mois : "
            f"{eur(f.impot_revenu)} d'impôt et {eur(f.prelevements_sociaux)} de "
            f"prélèvements sociaux par an, soit "
            f"{pct_fr(f.taux_de_prelevement_pct)} de la rente brute."
        )
    ]
    if f.regime == "titre_onereux":
        lignes.append(
            f"Rente à titre onéreux : seuls {pct_fr(f.fraction_imposable_pct)} de "
            f"la rente sont imposables, fraction figée à "
            f"{f.age_entree_en_jouissance} ans, l'âge d'entrée en jouissance. "
            "Elle ne changera plus, même dans vingt ans."
        )
    else:
        lignes.append(
            f"Rente d'un PER de versements déduits : l'impôt porte sur toute la "
            f"rente après l'abattement de 10 % ({eur(f.abattement_pension)}), "
            f"alors que les prélèvements sociaux ne portent que sur "
            f"{pct_fr(f.fraction_imposable_pct)} "
            f"({eur(f.base_prelevements_sociaux)}). Deux assiettes pour un même "
            "versement : c'est le régime, pas une erreur de calcul."
        )
    return lignes


def _lecture_survie(r: ResultatRente) -> list[str]:
    """Ce que la donnée publique dit de l'âge cible retenu."""
    if r.survie_hommes_pct is None or r.survie_femmes_pct is None:
        return []
    return [
        (
            f"D'après la table des survivants de l'INSEE, un client vivant à "
            f"{r.age_depart} ans atteint {r.age_cible} ans dans "
            f"{pct_fr(r.survie_hommes_pct)} des cas s'il est un homme et "
            f"{pct_fr(r.survie_femmes_pct)} des cas s'il est une femme. "
            + (
                "L'horizon est donc plus court que la durée de vie de plus d'un "
                "client sur deux : un âge cible plus tardif se discute."
                if max(r.survie_hommes_pct, r.survie_femmes_pct) > 50.0
                else "L'horizon couvre la majorité des cas."
            )
        )
    ]


def lecture_rente(r: ResultatRente) -> tuple[str, ...]:
    """Le résultat dit en phrases, y compris ce qui se passe après l'âge cible."""
    if r.mode == "revenu_seul":
        return (
            (
                f"En ne consommant que le rendement, {eur(r.capital)} servent "
                f"{eur(r.rente_mensuelle)} par mois, soit "
                f"{eur(r.rente_annuelle)} par an, sans limite de durée."
            ),
            (
                f"Le capital reste intact : {eur(r.capital_transmis)} sont "
                "transmis au décès, et la rente s'arrête le jour où le rendement "
                "s'arrête."
            ),
            (
                f"Le taux de rendement de {pct_fr(r.taux_rendement_pct)} est une "
                "hypothèse, pas une promesse : une année à zéro, c'est une année "
                "sans rente ou un capital entamé."
            ),
            *_lecture_fiscale(r),
        )

    lignes = [
        (
            f"{eur(r.capital)} servent {eur(r.rente_mensuelle)} par mois de "
            f"{r.age_depart} à {r.age_cible} ans, soit {eur(r.rente_annuelle)} "
            f"la première année sur {ans_fr(float(r.duree_ans))}."
        ),
        (
            f"Le client percevra {eur(r.total_percu)} en tout, et le capital sera "
            f"épuisé à {r.age_cible} ans : au-delà, il ne reste rien, ni rente ni "
            "transmission."
        ),
        (
            f"Rapporté au capital, cela fait {pct_fr(r.taux_conversion_pct)} par "
            "an : c'est le chiffre à mettre en face du taux de conversion d'un "
            "devis de rente viagère, qui, lui, sert jusqu'au décès."
        ),
    ]
    lignes.extend(_lecture_survie(r))
    if r.indexation_pct:
        lignes.append(
            f"La rente est indexée de {pct_fr(r.indexation_pct)} par an : elle "
            f"part de {eur(r.rente_mensuelle)} et finit à "
            f"{eur(r.derniere_rente_mensuelle)} par mois."
        )
    else:
        lignes.append(
            "La rente n'est pas indexée : à 2 % d'inflation, elle aura perdu "
            "environ un tiers de son pouvoir d'achat en vingt ans."
        )
    lignes.extend(_lecture_fiscale(r))
    return tuple(lignes)
