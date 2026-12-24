"""La présentation de la comparaison des statuts du dirigeant : un tableau, un statut par colonne,
une ligne par chiffre, le plus favorable de chaque ligne mis en avant (`Comparaison`).
"""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.dirigeant import GERANT_MAJORITAIRE, PRESIDENT_SAS
from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.boite_a_outils.rente import AGE_CIBLE_DEFAUT
from calculateurs_charlie.boite_a_outils.presentation import (
    BAS,
    HAUT,
    HYPOTHESES_DU_MOTEUR,
    Comparaison,
    Graphique,
    Kpi,
    LigneComparee,
    Presentation,
    ScenarioCompare,
    Serie,
    _PHRASES_DU_MOTEUR,
    _pfu_nomme_une_fois,
)
from calculateurs_charlie.boite_a_outils.statuts_dirigeant import (
    CAISSES_DU_MOTEUR,
    CAISSES_HORS_MOTEUR,
    EI_IR,
    EI_IS,
    DroitsSociaux,
    ResultatComparaisonStatuts,
    ResultatStatut,
)

_INSECABLE = chr(0xA0)
_FINE = chr(0x202F)

# Le titre du tableau.
TITRE_DES_STATUTS = "Les statuts côte à côte"


def _reglementee(profession: str) -> bool:
    return profession in CAISSES_DU_MOTEUR or profession in CAISSES_HORS_MOTEUR


def _liberale(profession: str) -> bool:
    return profession == "liberale" or _reglementee(profession)


def nom_du_statut(statut: str, profession: str) -> str:
    """Le nom d'une colonne."""
    if statut == EI_IR:
        return "Entreprise individuelle à l'IR (BNC)" if _liberale(profession) else "Entreprise individuelle à l'IR (BIC)"
    if statut == EI_IS:
        return "Entreprise individuelle à l'IS"
    if statut == GERANT_MAJORITAIRE:
        return "Gérant majoritaire de SELARL" if _reglementee(profession) else "Gérant majoritaire de SARL ou d'EURL"
    return "Président de SELAS" if _reglementee(profession) else "Président de SAS ou de SASU"


def _nom_en_phrase(statut: str, profession: str) -> str:
    """Le statut dans une phrase : « le gérant majoritaire de SELARL »."""
    if statut == EI_IR:
        return "l'entreprise individuelle à l'IR"
    if statut == EI_IS:
        return "l'entreprise individuelle à l'IS"
    nom = nom_du_statut(statut, profession)
    return "le " + nom[0].lower() + nom[1:]


def _points(v: float | None) -> str:
    if v is None:
        return "-"
    texte = f"{round(v):,}".replace(",", _FINE)
    return f"{texte}{_INSECABLE}points"


def _trimestres(v: float | None) -> str:
    if v is None:
        return "-"
    n = int(round(v))
    return f"{n}{_INSECABLE}trimestre" + ("s" if n > 1 else "")


def _par(v: float | None, unite: str) -> str:
    return "-" if v is None else f"{eur(v)} par {unite}"


def _meilleur(valeurs: list[float | None], sens: int) -> int | None:
    """L'indice du plus favorable, quand au moins deux valeurs existent et diffèrent."""
    connues = [(i, v) for i, v in enumerate(valeurs) if v is not None]
    if sens == 0 or len(connues) < 2 or len({round(v, 2) for _, v in connues}) < 2:
        return None
    choisir = max if sens == HAUT else min
    return choisir(connues, key=lambda x: x[1])[0]


def _ligne(indicateur: str, valeurs: list[float | None], ecrire, sens: int = 0) -> LigneComparee:
    return LigneComparee(
        indicateur=indicateur,
        valeurs=tuple(ecrire(v) for v in valeurs),
        meilleur=_meilleur(valeurs, sens),
    )


def _droit(statuts: tuple[ResultatStatut, ...], nom: str) -> list[float | None]:
    return [getattr(s.droits or DroitsSociaux(), nom) for s in statuts]


# LES RÈGLES DU MOTEUR PUBLIC QUE CE CALCUL AJOUTE à celles du calculateur « Rémunération ou
# dividendes » (`presentation.HYPOTHESES_DU_MOTEUR`) : la profession libérale réglementée et
# l'entreprise individuelle à l'IR. Une règle absente s'affiche sous son nom.
_HYPOTHESES_EN_PLUS: dict[str, str] = {
    "indépendant . profession libérale . réglementée . PAMC . recettes activité conventionnée": "pamc",
    "indépendant . profession libérale . réglementée . PAMC . dépassements d'honoraire": "pamc",
    "indépendant . profession libérale . réglementée . PAMC . remplaçant": "pamc",
    "indépendant . profession libérale . réglementée . PAMC . assiette participation CPAM . taux dentiste": "pamc",
    "indépendant . profession libérale . réglementée . métier . santé . médecin . secteur": "secteur",
    "indépendant . profession libérale . réglementée . CARMF . en retraite": "cumul",
    "indépendant . profession libérale . réglementée . CNBF . retraite complémentaire . classe": "cnbf",
    "indépendant . profession libérale . réglementée . CAVP . demande reduction": "cavp",
    "indépendant . profession libérale . réglementée . CAVP . directeur non médecin": "cavp",
    "indépendant . profession libérale . CNAVPL . exonération incapacité": "exonerations",
    "indépendant . cotisations et contributions . cotisations . exonérations . âge": "exonerations",
    "indépendant . profession libérale . non réglementée . option régime général": "",
    "indépendant . dividendes . soumis à prélèvements sociaux": "",
    "entreprise . activité . libérale . réglementée": "",
    "entreprise . imposition . IR . type de bénéfices": "",
    "entreprise . imposition . IR . régime micro-fiscal": "",
    "entreprise . charges": "",
    "entreprise . chiffre d'affaires": "",
}
_PHRASES_EN_PLUS = {
    "pamc": (
        "Praticien conventionné : toutes ses recettes sont conventionnées, sans dépassement "
        "d'honoraires ni activité de remplacement (valeurs par défaut du moteur public)."
    ),
    "secteur": "Médecin conventionné en secteur 1 (valeur par défaut du moteur public).",
    "cumul": "Médecin qui ne cumule pas une retraite avec son activité.",
    "cnbf": "Avocat en classe 1 de la retraite complémentaire de la CNBF.",
    "cavp": "Pharmacien sans réduction de cotisation de la CAVP.",
}


def _hypotheses_du_moteur(r: ResultatComparaisonStatuts) -> list[str]:
    couvertes: dict[str, str] = {}
    for statut in (PRESIDENT_SAS, GERANT_MAJORITAIRE):
        couvertes.update(HYPOTHESES_DU_MOTEUR.get(statut, {}))
    couvertes.update(_HYPOTHESES_EN_PLUS)
    if any(s.exoneration_outre_mer for s in r.calcules):
        couvertes = {k: ("exonerations_hors_zone" if v == "exonerations" else v) for k, v in couvertes.items()}
    phrases_connues = {**_PHRASES_DU_MOTEUR, **_PHRASES_EN_PLUS}
    familles: list[str] = []
    inconnues: list[str] = []
    for s in r.calcules:
        for regle in s.hypotheses_moteur:
            if regle not in couvertes:
                if regle not in inconnues:
                    inconnues.append(regle)
            elif couvertes[regle] and couvertes[regle] not in familles:
                familles.append(couvertes[regle])
    phrases = [phrases_connues[f] for f in phrases_connues if f in familles]
    if inconnues:
        phrases.append(
            "Autres paramètres laissés à la valeur par défaut du moteur public : "
            + ", ".join(sorted(inconnues))
            + "."
        )
    return phrases


def _hypotheses(r: ResultatComparaisonStatuts) -> tuple[str, ...]:
    calcules = {s.statut for s in r.calcules}
    lignes = [
        f"Barèmes et règles de cotisations de {r.annee}, même résultat et même foyer pour "
        "chaque statut, chacun à la répartition entre rémunération et dividendes qui lui "
        "laisse le revenu disponible le plus haut (partages balayés de 1 en 1 % du résultat).",
        "Cotisations sociales et droits sociaux calculés par le moteur public de l'URSSAF, "
        "exécuté sur cet ordinateur.",
    ]
    if EI_IR in calcules:
        lignes.append(
            "Entreprise individuelle à l'impôt sur le revenu : tout le résultat est le revenu "
            "de l'entrepreneur, imposé après ses cotisations, sans déduction forfaitaire de "
            f"10{_INSECABLE}%."
        )
    if EI_IS in calcules:
        if r.benefice_net_precedent is not None:
            base = f"du bénéfice net de l'exercice précédent, {eur(r.benefice_net_precedent)}"
        else:
            base = "du bénéfice net de l'exercice, supposé égal à celui de l'exercice précédent,"
        lignes.append(
            "Entreprise individuelle à l'impôt sur les sociétés : sa rémunération est imposée "
            "comme celle d'un gérant majoritaire (CGI, art. 1655 sexies et 62) ; la part du "
            f"dividende au-delà de 10{_INSECABLE}% {base} supporte des cotisations sociales."
        )
    if GERANT_MAJORITAIRE in calcules:
        lignes.append(
            "Gérant majoritaire : travailleur indépendant ; la part du dividende au-delà de "
            f"10{_INSECABLE}% du capital, des primes et des comptes courants qu'il détient "
            "supporte des cotisations sociales."
        )
    if PRESIDENT_SAS in calcules:
        lignes.append(
            "Président : assimilé salarié, régime général et retraite complémentaire "
            "Agirc-Arrco (Code de la sécurité sociale, art. L311-3, 23°, qui vise aussi les "
            "dirigeants de SELAS)."
        )
    if _reglementee(r.profession):
        lignes.append(
            "Société d'exercice libéral : la rémunération retenue est celle des fonctions de "
            "dirigeant, imposée après la déduction forfaitaire de "
            f"10{_INSECABLE}%. La part qui rémunère l'exercice de la profession dans la "
            "société relève des bénéfices non commerciaux depuis l'imposition des revenus de "
            "2024 (BOI-RSA-GER-10-30, § 520) ; celle qui ne s'en distingue pas reste "
            "imposée comme une rémunération de dirigeant (§ 540)."
        )
    if any(s.exoneration_outre_mer for s in r.calcules):
        lignes.append(
            "Entreprise établie dans le département d'outre-mer du domicile du foyer : taux "
            "d'outre-mer du moteur public, puis l'exonération des articles L756-4, L756-5, "
            "D756-4 et D756-6 du Code de la sécurité sociale, chiffrée à partir de ces textes."
        )
    lignes += _hypotheses_du_moteur(r)
    lignes += [
        "Dividende soumis au prélèvement forfaitaire unique, soit "
        f"12,8{_INSECABLE}% d'impôt et {pct_fr(r.taux_ps_pct).replace(' ', _INSECABLE)} de "
        "prélèvements sociaux, et versé après l'approbation des comptes ; l'option pour le "
        "barème n'est pas comparée.",
        "La contribution exceptionnelle sur les hauts revenus et la contribution sociale sur "
        "l'impôt sur les sociétés ne sont pas calculées.",
        "Trimestres, points de retraite et indemnité journalière acquis sur une année, calculés "
        "par le moteur public, le revenu de l'année tenant lieu de revenu des années de "
        "référence.",
        "Capital décès et pension d'invalidité totale des régimes obligatoires seuls, au revenu "
        "que chaque statut cotise ; les contrats de prévoyance collectifs et individuels ne "
        "sont pas comptés.",
    ]
    if r.millesime_prevoyance is not None:
        retenu, annee = r.millesime_prevoyance
        lignes.append(
            f"Capital décès et invalidité au plafond de la sécurité sociale {retenu}, celui de "
            f"{annee} n'est pas encore publié."
        )
    if r.contraintes is not None:
        lignes.append("Meilleur partage retenu sous les contraintes saisies : " + _contraintes_en_mots(r) + ".")
    if any(s.droits is not None and s.droits.pension is not None for s in r.calcules):
        lignes.append(
            "Pension de retraite projetée sans relevé, de la carrière déclarée : la carrière "
            "passée est celle de la situation actuelle, la carrière à venir celle de chaque "
            "statut, au revenu qu'il cotise, jusqu'au départ ; montants en euros d'aujourd'hui, "
            "nets des prélèvements sociaux au taux normal. Une estimation, que le relevé de "
            "carrière remplace."
        )
    if any(s.epargne is not None for s in r.calcules):
        lignes.append(
            "Épargne retraite qui maintient la pension : versement annuel constant jusqu'au "
            f"départ, au rendement de {pct_fr(r.rendement_epargne_pct).replace(' ', _INSECABLE)} "
            "par an saisi, puis rente servie jusqu'à "
            f"{AGE_CIBLE_DEFAUT}{_INSECABLE}ans (hypothèse de ce calcul, retrait programmé et "
            "non rente viagère) ; rente brute comparée à l'écart de pension brute. Coût net de "
            "l'économie d'impôt de l'année, sous le plafond de déduction de l'épargne retraite "
            "(CGI, art. 163 quatervicies) ou des indépendants (art. 154 bis) ; le contrat "
            "Madelin est fermé aux souscriptions depuis le 1er octobre 2020."
        )
    if _liberale(r.profession):
        lignes.append(
            "Profession libérale : les points de retraite complémentaire des caisses de "
            "professions réglementées ne sont pas exposés par le moteur public ; la pension "
            "projetée des caisses que le moteur de retraite ne porte pas (CAVP, CARCDSF, CNBF) "
            "n'est pas calculée."
        )
    return tuple(lignes)


def _contraintes_en_mots(r: ResultatComparaisonStatuts) -> str:
    c = r.contraintes
    morceaux = []
    if c.reserve_minimum:
        morceaux.append(f"au moins {eur(c.reserve_minimum)} gardés en réserve")
    if c.remuneration_minimum:
        morceaux.append(f"une rémunération qui coûte au moins {eur(c.remuneration_minimum)}")
    if c.trimestres_minimum:
        morceaux.append(f"au moins {_trimestres(c.trimestres_minimum)} validés dans l'année")
    if c.pension_minimum_mois:
        morceaux.append(f"une pension projetée d'au moins {eur(c.pension_minimum_mois)} nets par mois")
    return ", ".join(morceaux)


def _nom_actuel(r: ResultatComparaisonStatuts) -> str:
    nom = nom_du_statut(r.actuel.statut, r.profession)
    return "Situation actuelle : " + nom[0].lower() + nom[1:]


def _lecture(r: ResultatComparaisonStatuts, ordre: list[ResultatStatut]) -> list[str]:
    meilleur = ordre[0]
    o = meilleur.optimum
    nom = _nom_en_phrase(meilleur.statut, r.profession)
    if meilleur.statut == EI_IR:
        detail = f", après {eur(o.cotisations)} de cotisations et {eur(o.impot_revenu_remuneration)} d'impôt sur le revenu"
    elif o.cout_remuneration <= 0:
        detail = f", sans rémunération, avec {eur(o.dividendes)} de dividende"
    else:
        detail = (
            f", avec une rémunération qui coûte {eur(o.cout_remuneration)} à l'entreprise"
            + (f" et {eur(o.dividendes)} de dividende" if o.dividendes > 0 else "")
        )
    lecture = [
        f"Sur {eur(r.resultat_avant_remuneration)} de résultat avant rémunération, "
        f"{nom} laisse le plus au dirigeant : {eur(o.revenu_disponible)} de revenu "
        f"disponible{detail}."
    ]
    if r.actuel is not None:
        a = r.actuel
        ecart = o.revenu_disponible - a.optimum.revenu_disponible
        phrase = (
            f"Par rapport à la situation actuelle ({eur(a.optimum.revenu_disponible)}), c'est "
            f"{eur(abs(ecart))} de {'plus' if ecart >= 0 else 'moins'} par an"
        )
        pa = a.droits.pension_nette_mois if a.droits else None
        pm = meilleur.droits.pension_nette_mois if meilleur.droits else None
        if pa is not None and pm is not None:
            phrase += (
                f" ; la pension projetée passe de {eur(pa)} à {eur(pm)} nets par mois, soit "
                f"{eur(pm - pa)}"
            )
        lecture.append(phrase + ".")
    if meilleur.optimum_libre is not None:
        lecture.append(
            f"Sans les contraintes saisies, {nom} laisserait "
            f"{eur(meilleur.optimum_libre.revenu_disponible)} : elles coûtent "
            f"{eur(meilleur.optimum_libre.revenu_disponible - o.revenu_disponible)} par an."
        )
    suivants = [
        f"{_nom_en_phrase(s.statut, r.profession)}, {eur(o.revenu_disponible - s.optimum.revenu_disponible)} de moins"
        for s in ordre[1:]
    ]
    if suivants:
        lecture.append("Viennent ensuite " + " ; ".join(suivants) + ".")
    e = meilleur.epargne
    if e is not None:
        lecture.append(
            f"Pour garder la pension de la situation actuelle, un versement de "
            f"{eur(e.versement_annuel)} par an sur un PER individuel pendant "
            f"{e.annees_de_versement}{_INSECABLE}ans coûte {eur(e.cout_net)} net d'impôt la "
            f"première année"
            + (f", dont {eur(e.part_non_deductible)} au-delà du plafond de déduction" if e.part_non_deductible > 0 else "")
            + "."
        )
    t_meilleur = (meilleur.droits or DroitsSociaux()).trimestres
    plus = [
        s for s in ordre[1:]
        if s.droits is not None and s.droits.trimestres is not None
        and t_meilleur is not None and s.droits.trimestres > t_meilleur
    ]
    if plus:
        lecture.append(
            f"Au meilleur partage, {nom} valide {_trimestres(t_meilleur)} de retraite dans "
            f"l'année, contre {_trimestres(plus[0].droits.trimestres)} pour "
            f"{_nom_en_phrase(plus[0].statut, r.profession)}."
        )
    return lecture


@_pfu_nomme_une_fois
def presenter_statuts_dirigeant(r: ResultatComparaisonStatuts) -> Presentation:
    calcules = r.calcules
    ordre = sorted(calcules, key=lambda s: -s.optimum.revenu_disponible)
    meilleur = ordre[0]
    colonnes = ([r.actuel] if r.actuel is not None else []) + list(calcules)
    noms = tuple(
        _nom_actuel(r) if (r.actuel is not None and i == 0) else nom_du_statut(s.statut, r.profession)
        for i, s in enumerate(colonnes)
    )
    o = [s.optimum for s in colonnes]
    societes = [s.statut != EI_IR for s in colonnes]

    def en_societe(valeurs: list[float]) -> list[float | None]:
        return [v if soc else None for v, soc in zip(valeurs, societes)]

    lignes = [
        _ligne("Revenu disponible du dirigeant", [x.revenu_disponible for x in o], eur, HAUT),
        LigneComparee(
            "Écart avec le meilleur statut",
            tuple(
                "Meilleur" if s is meilleur else eur(s.optimum.revenu_disponible - meilleur.optimum.revenu_disponible)
                for s in colonnes
            ),
        ),
    ]
    if r.actuel is not None:
        lignes.append(LigneComparee(
            "Écart avec la situation actuelle",
            tuple(
                "Référence" if i == 0 else eur(s.optimum.revenu_disponible - r.actuel.optimum.revenu_disponible)
                for i, s in enumerate(colonnes)
            ),
        ))
    lignes += [
        _ligne("Coût de la rémunération pour l'entreprise", [x.cout_remuneration for x in o], eur),
        _ligne("Rémunération nette de cotisations", [x.remuneration_nette for x in o], eur),
        _ligne("Dividende", en_societe([x.dividendes for x in o]), eur),
        _ligne("Cotisations sociales", [x.cotisations for x in o], eur, BAS),
        _ligne("Impôt sur les sociétés", en_societe([x.impot_societes for x in o]), eur, BAS),
        _ligne("Impôt sur le revenu dû à l'activité", [x.impot_revenu_remuneration for x in o], eur, BAS),
        _ligne(
            "Prélèvements sociaux et impôt sur le dividende",
            en_societe([x.prelevements_sociaux_dividendes + x.impot_dividendes for x in o]), eur, BAS,
        ),
    ]
    if any(x.mis_en_reserve > 0 for x in o):
        lignes.append(_ligne("Mis en réserve", en_societe([x.mis_en_reserve for x in o]), eur))
    if any(x.exoneration_outre_mer > 0 for x in o):
        lignes.append(_ligne("Exonération d'outre-mer, déjà déduite", [x.exoneration_outre_mer or None for x in o], eur))
    # La retraite projetée, puis les droits de l'année : une ligne n'apparaît que si au
    # moins un statut la porte.
    pensions = [s.droits.pension_nette_mois if s.droits else None for s in colonnes]
    if any(v is not None for v in pensions):
        lignes.append(_ligne("Pension de retraite projetée, nette", pensions, lambda v: _par(v, "mois"), HAUT))
        if r.actuel is not None and pensions[0] is not None:
            lignes.append(LigneComparee(
                "Écart de pension avec la situation actuelle",
                tuple(
                    "Référence" if i == 0 else ("-" if v is None else _par(v - pensions[0], "mois"))
                    for i, v in enumerate(pensions)
                ),
            ))
    droits = [
        ("Trimestres de retraite validés dans l'année", "trimestres", _trimestres),
        ("Points de retraite de base CNAVPL acquis", "points_cnavpl", _points),
        ("Points de retraite complémentaire RCI acquis", "points_rci", _points),
        ("Points de retraite complémentaire Cipav acquis", "points_cipav", _points),
        ("Points de retraite complémentaire Agirc-Arrco acquis", "points_agirc_arrco", _points),
        ("Indemnité journalière maladie", "indemnite_journaliere", lambda v: _par(v, "jour")),
        ("Pension d'invalidité totale", "invalidite_totale_mois", lambda v: _par(v, "mois")),
        ("Capital décès", "capital_deces", eur),
    ]
    for libelle, attribut, ecrire in droits:
        valeurs = _droit(tuple(colonnes), attribut)
        if any(v is not None for v in valeurs):
            lignes.append(_ligne(libelle, valeurs, ecrire, HAUT))
    epargnes = [s.epargne for s in colonnes]
    if any(e is not None for e in epargnes):
        lignes.append(_ligne(
            "Épargne retraite qui maintient la pension, par an",
            [None if e is None else e.versement_annuel for e in epargnes], eur,
        ))
        lignes.append(_ligne(
            "Coût net d'impôt de ce versement, par an",
            [None if e is None else e.cout_net for e in epargnes], eur,
        ))
        # LA RENTE OBTENUE : le capital constitué au départ et la rente qu'il sert jusqu'à l'âge
        # cible, l'écart de pension brute qu'elle comble.
        lignes.append(_ligne(
            "Capital constitué au départ en retraite",
            [None if e is None else e.capital_au_depart for e in epargnes], eur,
        ))
        lignes.append(_ligne(
            f"Rente servie par ce capital jusqu'à {AGE_CIBLE_DEFAUT}{_INSECABLE}ans, brute par an",
            [None if e is None else e.rente_annuelle for e in epargnes], eur,
        ))

    second = ordre[1] if len(ordre) > 1 else None
    kpis = [
        Kpi("Revenu disponible au meilleur statut", eur(meilleur.optimum.revenu_disponible), sens=HAUT),
        Kpi("Meilleur statut", nom_du_statut(meilleur.statut, r.profession)),
    ]
    if r.actuel is not None:
        kpis.append(Kpi(
            "Écart avec la situation actuelle",
            eur(meilleur.optimum.revenu_disponible - r.actuel.optimum.revenu_disponible),
        ))
    elif second is not None:
        kpis.append(Kpi(
            "Écart avec le statut suivant",
            eur(meilleur.optimum.revenu_disponible - second.optimum.revenu_disponible),
        ))
    if meilleur.statut != EI_IR:
        kpis.append(Kpi("Coût de la rémunération au meilleur partage", eur(meilleur.optimum.cout_remuneration)))

    # Les statuts non calculés, groupés par motif.
    par_motif: dict[str, list[str]] = {}
    for s in r.statuts:
        if s.optimum is None and s.motif:
            par_motif.setdefault(s.motif, []).append(nom_du_statut(s.statut, r.profession))
    refus = [
        f"{', '.join(noms_refuses)} : non calculé{'s' if len(noms_refuses) > 1 else ''}. {motif}"
        for motif, noms_refuses in par_motif.items()
    ]
    if r.motif_actuel:
        refus.append(f"Situation actuelle non chiffrée : {r.motif_actuel}.")
    if r.motif_pension:
        refus.append(f"Pension de retraite non projetée : {r.motif_pension}.")
    if (
        r.rendement_epargne_pct is None and r.actuel is not None
        and any(
            s.droits and s.droits.pension and r.actuel.droits and r.actuel.droits.pension
            and s.droits.pension.brute_annuelle < r.actuel.droits.pension.brute_annuelle
            for s in calcules
        )
    ):
        refus.append(
            "Épargne retraite qui maintient la pension non calculée : le rendement de "
            "l'épargne n'est pas saisi."
        )
    graphiques = ()
    if len(calcules) >= 2:
        graphiques = (
            Graphique(
                titre="Revenu disponible du dirigeant, par statut",
                nature="colonnes",
                abscisses=noms,
                series=(Serie("Revenu disponible", tuple(x.revenu_disponible for x in o)),),
                lecture=(
                    "Chaque statut à sa meilleure répartition ; le plus haut : "
                    f"{eur(meilleur.optimum.revenu_disponible)}."
                ),
            ),
        )
    return Presentation(
        kpis=tuple(kpis),
        lecture=tuple(_lecture(r, ordre)),
        hypotheses=_hypotheses(r),
        avertissements=tuple(refus),
        internes=tuple(refus),
        graphiques=graphiques,
        comparaison=Comparaison(
            scenarios=tuple(ScenarioCompare(n) for n in noms),
            lignes=tuple(lignes),
            titre=TITRE_DES_STATUTS,
        ),
    )
