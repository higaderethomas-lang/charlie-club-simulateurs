"""Préparer un rendez-vous : ce qui manque à la fiche, ce qu'il faut demander, les documents à apporter."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field

from .champs_v1 import CHAMPS_V1
from .fiche_v1 import FicheV1
from .foyer import Foyer, lire_foyer
from .pistes import Piste, pistes


class QuestionsDuTheme(BaseModel):
    theme: str
    questions: list[str]


class DocumentADemander(BaseModel):
    nom: str
    pourquoi: str


class Preparation(BaseModel):
    """De quoi mener le rendez-vous."""

    connus: int = Field(description="Les informations confirmées sur la fiche.")
    attendus: int = Field(description="Celles qui concernent ce client, connues ou non.")
    a_valider: list[str] = Field(description="Les valeurs lues par l'IA et pas encore validées.")
    questions: list[QuestionsDuTheme]
    documents: list[DocumentADemander]
    pistes: list[Piste]


_QUESTIONS = {
    "date_naissance": "Quelle est votre date de naissance ?",
    "situation_familiale": "Quelle est votre situation familiale ?",
    "regime_matrimonial": "Avez-vous signé un contrat de mariage, et lequel ?",
    "conjoint_date_naissance": "Quelle est la date de naissance de votre conjoint ?",
    "nombre_enfants": "Combien d'enfants avez-vous, y compris d'une autre union ?",
    "enfants_a_charge": "Combien d'enfants sont encore à votre charge ?",
    "code_postal": "Où habitez-vous ?",
    "revenu_imposable": "Quel est le revenu net imposable de votre foyer ?",
    "nombre_parts": "Combien de parts votre avis d'impôt indique-t-il ?",
    "statut_professionnel": "Quelle est votre situation professionnelle ?",
    "conjoint_statut_professionnel": "Quelle est la situation professionnelle de votre conjoint ?",
    "patrimoine_financier": "Combien avez-vous d'épargne au total, livrets et contrats compris ?",
    "patrimoine_liquidites": "Combien avez-vous sur vos livrets et vos comptes ?",
    "patrimoine_immobilier": "Quelle est la valeur de vos biens immobiliers ?",
    "dettes": "Quels crédits remboursez-vous, et jusqu'à quand ?",
    "profil_risque": "Comment réagiriez-vous à une baisse de 20 % de vos placements ?",
    "horizon_placement_ans": "Dans combien de temps aurez-vous besoin de cet argent ?",
}
_DU_COUPLE = frozenset({"conjoint_date_naissance", "conjoint_statut_professionnel"})
_REVENUS = ("revenu_salaires", "revenu_independant", "revenu_pensions")
_THEME_DU_PROJET = "Projets"
_PROJETS = [
    "Quels sont vos trois projets les plus importants dans les dix prochaines années ?",
    "Quelle serait votre plus grande inquiétude si rien ne changeait ?",
]


def _attendus(f: Foyer) -> list[str]:
    """Les informations qui concernent ce client : pas de conjoint pour un célibataire."""
    return [
        cle for cle in _QUESTIONS
        if (cle not in _DU_COUPLE or f.couple)
        and (cle != "regime_matrimonial" or f.situation in ("Marié(e)", "Pacsé(e)"))
    ]


def _documents(f: Foyer, vues: list[Piste]) -> list[DocumentADemander]:
    cles, statuts = {p.cle for p in vues}, {p.statut for p in f.personnes}
    actif = any(p.active for p in f.personnes)
    voulus = [
        (True, "Dernier avis d'impôt", "Revenus, parts, plafond d'épargne retraite"),
        (f.situation == "Marié(e)", "Contrat de mariage, s'il existe", "Qui possède quoi, et ce que reçoit le conjoint"),
        (bool(f.enfants), "Actes de donation", "Abattements déjà utilisés depuis quinze ans"),
        (True, "Relevés d'assurance-vie, de PER et de comptes-titres", "Montants, dates d'ouverture, bénéficiaires"),
        (f.montant("patrimoine_immobilier") > 0, "Titres de propriété et dernières estimations",
         "Valeur et répartition entre les propriétaires"),
        (f.montant("dettes") > 0, "Tableaux de remboursement des crédits et contrats d'assurance de prêt",
         "Taux, durée restante, part assurée de chacun"),
        ("foncier" in cles, "Dernière déclaration de revenus fonciers (2044)", "Loyers, charges et déficits à reporter"),
        (actif, "Relevé de carrière", "Trimestres et points acquis : info-retraite.fr le donne"),
        (actif, "Contrats de prévoyance et de mutuelle", "Ce qui complète le régime obligatoire"),
        (bool(statuts & {"Chef d'entreprise", "Travailleur non salarié (TNS)", "Profession libérale"})
         or f.montant("patrimoine_professionnel") > 0,
         "Deux derniers bilans et statuts de la société", "Rémunération, dividendes, valeur de l'entreprise"),
    ]
    return [DocumentADemander(nom=nom, pourquoi=pourquoi) for utile, nom, pourquoi in voulus if utile]


def preparer(fiche: FicheV1, *, jour: date) -> Preparation:
    foyer = lire_foyer(fiche)
    # Une piste écartée ou faite n'a plus de question à poser. Les pistes retenues passent devant.
    ouvertes = [p for p in pistes(fiche, jour=jour) if p.etat in ("a_etudier", "retenue")]
    vues = sorted(ouvertes, key=lambda p: p.etat != "retenue")
    attendus = _attendus(foyer)
    connus = [cle for cle in attendus if foyer.connait(cle)]
    themes: dict[str, list[str]] = {_THEME_DU_PROJET: list(_PROJETS)}

    def demander(theme: str, question: str) -> None:
        if question not in themes.setdefault(theme, []):
            themes[theme].append(question)

    for cle in attendus:
        if cle not in connus:
            demander("Compléter la fiche", _QUESTIONS[cle])
    if not foyer.connait("revenu_imposable") and not any(foyer.connait(cle) for cle in _REVENUS):
        demander("Compléter la fiche", "Quels sont vos revenus, et ceux de votre conjoint ?" if foyer.couple
                 else "Quels sont vos revenus ?")
    for piste in vues:
        for question in piste.questions:
            demander(piste.theme, question)
    return Preparation(
        connus=len(connus), attendus=len(attendus),
        a_valider=[CHAMPS_V1[cle].libelle for cle, v in fiche.champs.items()
                   if cle in CHAMPS_V1 and v.statut == "proposee" and v.valeur not in (None, "")],
        questions=[QuestionsDuTheme(theme=t, questions=q) for t, q in themes.items()],
        documents=_documents(foyer, vues), pistes=vues)
