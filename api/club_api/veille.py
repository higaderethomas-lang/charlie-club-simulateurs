"""Ce qui a changé dans les règles, et les clients que cela concerne.

Une nouveauté s'ajoute ici avec son texte officiel et sa date d'effet. Elle désigne des règles de
`regles/` : un client est concerné quand l'une d'elles lui donne une piste.
"""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class Nouveaute(BaseModel):
    model_config = ConfigDict(frozen=True)

    cle: str
    titre: str
    detail: str
    source: str
    effet: date = Field(description="La date d'effet.")
    regles: tuple[str, ...] = Field(description="Les règles concernées, par leur clé.")


NOUVEAUTES = (
    Nouveaute(
        cle="dons_2027", titre="Donner plus en 2027, avec moins de droits", effet=date(2027, 1, 1),
        detail="Jusqu'au 31 décembre 2027, le don d'argent exonéré monte à 70 000 € par parent et par enfant majeur, sans limite d'âge. "
               "Au-delà des abattements, un don d'argent peut être taxé à 6 %, ou à 5 % si une part va à une association.",
        source="loi n° 2026-1330 de finances pour 2027, article 9", regles=("don_familial", "donation", "succession", "petits_enfants")),
    Nouveaute(
        cle="meuble_2027", titre="L'amortissement en location meublée est plafonné", effet=date(2027, 1, 1),
        detail="Il est limité à 2,5 % de la valeur du logement et à 10 000 € par an pour tout le foyer. Ce qui dépasse est perdu. "
               "Les résidences pour étudiants, seniors ou soins gardent l'ancienne règle.",
        source="loi n° 2026-1330 de finances pour 2027, article 17", regles=("meuble", "regime_meuble")),
    Nouveaute(
        cle="pensions_2027", titre="L'abattement sur les retraites tombe à 1 000 €", effet=date(2027, 1, 1),
        detail="Dès les revenus de 2026, l'abattement de 10 % sur les retraites ne dépasse plus 1 000 € pour tout le foyer.",
        source="loi n° 2026-1330 de finances pour 2027, article 7", regles=("retraite", "revenu_retraite", "sortie_per")),
    Nouveaute(
        cle="impot_2027", titre="Le barème de l'impôt est revalorisé", effet=date(2027, 1, 1),
        detail="Les tranches qui s'appliquent aux revenus de 2026 augmentent. La réduction d'impôt pour les enfants scolarisés disparaît.",
        source="loi n° 2026-1330 de finances pour 2027, articles 2 et 3",
        regles=("per", "per_reports", "foncier", "enfant_majeur", "parent_isole", "vivant_seul", "revenu_exceptionnel", "hauts_revenus")),
    Nouveaute(
        cle="apport_cession_2027", titre="Donner des titres apportés peut mettre fin au report", effet=date(2027, 1, 1),
        detail="Pour un apport fait depuis 2027 : si la société a vendu entre trois et huit ans après l'apport, la donation rend imposable "
               "la part du prix qui n'a pas été réinvestie. L'impôt peut se payer sur dix ans.",
        source="loi n° 2026-1330 de finances pour 2027, article 10", regles=("vente_societe", "donner_avant_vente")),
    Nouveaute(
        cle="cumul_2027", titre="Le cumul emploi et retraite change", effet=date(2027, 1, 1),
        detail="Pour une première pension prise à partir du 1er janvier 2027, le cumul sans limite n'est ouvert qu'à partir de 67 ans.",
        source="article L161-22 du code de la sécurité sociale", regles=("cumul", "retraite_progressive")),
    Nouveaute(
        cle="dutreil_2026", titre="Le pacte Dutreil demande un engagement plus long", effet=date(2026, 2, 21),
        detail="L'engagement individuel passe à six ans, et les biens qui ne servent pas à l'activité sont exclus.",
        source="article 787 B du code général des impôts", regles=("dutreil",)),
    Nouveaute(
        cle="apport_cession_2026", titre="L'apport avant la vente se durcit", effet=date(2026, 2, 21),
        detail="Après une vente dans les trois ans de l'apport, 70 % du prix est à réinvestir, dans un délai de trois ans.",
        source="article 150-0 B ter du code général des impôts", regles=("vente_societe",)),
)
