"""Ce que la fiche dit de la carrière d'une personne, pour le préremplissage de la retraite.

Le relevé de carrière est-il connu, quel revenu brut d'activité retenir, quelles périodes ont été
déclarées. Rien n'est inventé : une donnée absente ou en conflit rend None.
"""

from __future__ import annotations

from datetime import date

from calculateurs_charlie.boite_a_outils.preremplissage import (
    _EnConflit,
    _date,
    _imposition_commune,
    _lire,
    _situation_pro,
    _statut_canonique,
)
from calculateurs_charlie.schemas.fiche_client import FicheClient


# --- La retraite sans relevé : la carrière déclarée ---

_REGIME_DECLARE = {
    "salarie": "salarie", "independant": "independant",
    "profession_liberale": "profession_liberale", "fonctionnaire": "fonctionnaire",
}


def _regime_de_libelle(libelle: str | None) -> str | None:
    """Le régime d'une activité antérieure : le code du schéma, ou le libellé (« Salarié du privé »,
    « Artisan ou commerçant », « Profession libérale », « Fonctionnaire »).
    """
    from calculateurs_charlie.texte.normalisation import sans_diacritiques

    bas = sans_diacritiques((libelle or "").strip().lower()).lower()
    if bas in _REGIME_DECLARE:
        return bas
    for code, motifs in (
        ("fonctionnaire", ("fonction",)),
        ("profession_liberale", ("liberal",)),
        ("independant", ("artisan", "commer", "independant", "tns")),
        ("salarie", ("salari",)),
    ):
        if any(m in bas for m in motifs):
            return code
    return None


def releve_present(sp) -> bool:
    """Un relevé de carrière est connu : trimestres, points ou carrière annuelle."""
    if sp is None:
        return False
    return bool(
        sp.trimestres_acquis is not None or sp.points_agirc_arrco is not None
        or sp.points_rci is not None or sp.points_cnavpl is not None
        or sp.points_section is not None or sp.carriere_annuelle
    )


def revenu_brut_d_activite(fiche: FicheClient, rang: int, regime: str | None = None) -> tuple[float, str] | None:
    """Le revenu brut annuel d'activité d'aujourd'hui d'une personne, et sa pièce, quel que soit son
    statut : traitement indiciaire d'un fonctionnaire, salaire brut du bulletin, rémunération
    contractuelle, revenu de l'indépendant ou du libéral (bilan, rémunération du dirigeant). None
    : rien de tel à la fiche.
    """
    from calculateurs_charlie.boite_a_outils.preremplissage import _revenu_du_dirigeant

    sp = _situation_pro(fiche, rang)
    if sp is None:
        return None
    if regime == "fonctionnaire" and sp.traitement_indiciaire_annuel:
        return float(sp.traitement_indiciaire_annuel), "traitement indiciaire déclaré"
    if sp.salaire_brut_mensuel and sp.salaire_brut_mensuel > 0 and regime in (None, "salarie"):
        return round(float(sp.salaire_brut_mensuel) * 12, 2), "salaire brut du bulletin sur douze mois"
    if sp.salaire_brut_annuel_contractuel and regime in (None, "salarie"):
        return float(sp.salaire_brut_annuel_contractuel), "rémunération brute annuelle"
    pro = _revenu_du_dirigeant(sp)
    if pro is not None and regime in (None, "independant", "profession_liberale"):
        return float(pro[0]), pro[1]
    if sp.benefice_imposable_annuel and sp.benefice_imposable_annuel > 0 and regime in (None, "independant", "profession_liberale"):
        return float(sp.benefice_imposable_annuel), "bénéfice imposable (bilan)"
    if regime is None and sp.traitement_indiciaire_annuel:
        return float(sp.traitement_indiciaire_annuel), "traitement indiciaire déclaré"
    # LES BÉNÉFICES DE L'AVIS : les BIC-BNC du foyer sont ceux de la personne quand elle en est
    # la seule professionnelle.
    if regime in (None, "independant", "profession_liberale"):
        benefices = _benefices_de_la_seule_professionnelle(fiche, rang)
        if benefices is not None:
            return benefices, "bénéfices de l'avis d'imposition (BIC, BNC)"
    return None


def _benefices_de_la_seule_professionnelle(fiche: FicheClient, rang: int) -> float | None:
    from calculateurs_charlie.boite_a_outils.preremplissage import _STATUTS_PROFESSIONNELS

    if rang == 2 and not _imposition_commune(fiche):
        return None
    statuts = [_statut_canonique(_situation_pro(fiche, r)) for r in (1, 2)]
    if [r for r, x in zip((1, 2), statuts) if x in _STATUTS_PROFESSIONNELS] != [rang]:
        return None
    try:
        benefices = _lire(fiche.revenus.bic_bnc_ba)
    except _EnConflit:
        return None
    if isinstance(benefices, (int, float)) and not isinstance(benefices, bool) and benefices > 0:
        return float(benefices)
    return None


def _date_ou_none(valeur) -> date | None:
    try:
        return _date(valeur)
    except Exception:  # noqa: BLE001- une date mal saisie ne fait pas une période
        return None


def _periodes_declarees(fiche, rang, sp, regime, section, debut_deduit: date | None = None) -> list:
    from calculateurs_charlie.retraite.projection_carriere import Periode

    periodes = []
    for ligne in sp.carriere_anterieure or []:
        debut, fin = _date_ou_none(ligne.debut), _date_ou_none(ligne.fin)
        code = _regime_de_libelle(ligne.statut)
        if code is None or debut is None or (fin is not None and fin <= debut):
            continue
        periodes.append(Periode(
            code, debut, fin, ligne.revenu_debut, ligne.revenu_fin,
            section=(ligne.section or "").strip().lower() or None,
        ))
    debut = _date_ou_none(sp.date_debut_activite) or debut_deduit
    if debut is not None and regime is not None:
        actuel = revenu_brut_d_activite(fiche, rang, regime)
        periodes.append(Periode(
            regime, debut, None, sp.revenu_debut_activite,
            None if actuel is None else actuel[0],
            section=section if regime == "profession_liberale" else None,
            # « Active » ou « Sédentaire ».
            categorie=(
                ("active" if (sp.categorie_fonction_publique or "").strip().lower().startswith("activ") else "sedentaire")
                if regime == "fonctionnaire" else None
            ),
        ))
    return periodes


def _mere(fiche: FicheClient, rang: int) -> bool:
    personne = fiche.personne_1 if rang == 1 else fiche.personne_2
    try:
        civilite = _lire(personne.civilite) if personne is not None else None
    except _EnConflit:
        civilite = None
    return isinstance(civilite, str) and civilite.strip().lower().startswith(("mme", "madame", "mlle", "mademoiselle"))
