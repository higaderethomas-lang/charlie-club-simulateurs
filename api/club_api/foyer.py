"""Le foyer d'une fiche, lu une fois pour les pistes, la frise et la préparation du rendez-vous.

Seules les valeurs saisies ou validées comptent, comme pour le préremplissage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .champs_v1 import NOMBRE_D_ENFANTS_DATES
from .fiche_v1 import FicheV1, confirmees

COUPLES = ("Marié(e)", "Pacsé(e)", "Union libre")
DECLARATION_COMMUNE = ("Marié(e)", "Pacsé(e)")
RETRAITE = "Retraité(e)"
_SANS_ACTIVITE = (RETRAITE, "Étudiant(e)", "Sans activité professionnelle")


@dataclass(frozen=True)
class Personne:
    nom: str  # « Warren », « son conjoint »
    naissance: date | None
    statut: str | None
    activite: float  # salaires et bénéfices de l'année
    pension: float

    @property
    def retraitee(self) -> bool:
        return self.statut == RETRAITE or (self.pension > 0 and self.activite == 0)

    @property
    def active(self) -> bool:
        return not self.retraitee and self.statut not in _SANS_ACTIVITE and (
            self.activite > 0 or self.statut is not None)

    def age(self, jour: date) -> int | None:
        return None if self.naissance is None else age(self.naissance, jour)


@dataclass(frozen=True)
class Foyer:
    lues: dict[str, object]
    personnes: tuple[Personne, ...]
    situation: str | None
    # Tous les enfants, à charge ou non. None : la fiche ne le dit pas.
    enfants: int | None
    a_charge: int
    naissances_enfants: tuple[date, ...]

    @property
    def client(self) -> Personne:
        return self.personnes[0]

    @property
    def couple(self) -> bool:
        return len(self.personnes) == 2

    @property
    def commun(self) -> bool:
        """Le couple déclare ses revenus ensemble."""
        return self.couple and self.situation in DECLARATION_COMMUNE

    def montant(self, cle: str) -> float:
        return float(self.lues.get(cle) or 0.0)

    def connait(self, *cles: str) -> bool:
        return all(cle in self.lues for cle in cles)

    @property
    def patrimoine_net(self) -> float:
        """Immobilier, financier et professionnel, moins les dettes."""
        return (self.montant("patrimoine_immobilier") + self.montant("patrimoine_financier")
                + self.montant("patrimoine_professionnel") - self.montant("dettes"))


def lire_foyer(fiche: FicheV1) -> Foyer:
    lues = {cle: v.valeur for cle, v in confirmees(fiche).items()}
    situation = lues.get("situation_familiale")
    commun = situation in DECLARATION_COMMUNE

    def jour(cle: str) -> date | None:
        return date.fromisoformat(str(lues[cle])) if cle in lues else None

    def montant(cle: str) -> float:
        return float(lues.get(cle) or 0.0)

    personnes = [Personne(
        fiche.prenom, jour("date_naissance"), lues.get("statut_professionnel"),
        montant("revenu_salaires") + montant("revenu_independant"), montant("revenu_pensions"),
    )]
    if situation in COUPLES:
        # Hors déclaration commune, les revenus du conjoint ne sont pas ceux de cet avis.
        personnes.append(Personne(
            "son conjoint", jour("conjoint_date_naissance"), lues.get("conjoint_statut_professionnel"),
            montant("revenu_salaires_conjoint") if commun else 0.0,
            montant("revenu_pensions_conjoint") if commun else 0.0,
        ))
    dates = [jour(f"enfant_{i}_date_naissance") for i in range(1, NOMBRE_D_ENFANTS_DATES + 1)]
    a_charge = int(lues.get("enfants_a_charge") or 0)
    enfants = lues.get("nombre_enfants", lues.get("enfants_a_charge"))
    return Foyer(
        lues=lues, personnes=tuple(personnes), situation=situation,
        enfants=None if enfants is None else max(int(enfants), a_charge),
        a_charge=a_charge, naissances_enfants=tuple(sorted(d for d in dates if d)),
    )


def anniversaire(naissance: date, ans: int) -> date:
    """Le jour des `ans` ans. Né un 29 février : le 1er mars d'une année ordinaire."""
    try:
        return naissance.replace(year=naissance.year + ans)
    except ValueError:
        return date(naissance.year + ans, 3, 1)


def age(naissance: date, jour: date) -> int:
    ans = jour.year - naissance.year
    return ans if anniversaire(naissance, ans) <= jour else ans - 1
