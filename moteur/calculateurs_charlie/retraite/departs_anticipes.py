"""LES HYPOTHÈSES DE LIQUIDATION : incapacité permanente, compte professionnel de prévention (C2P) et
inaptitude au travail.

LES RÈGLES ET LEURS TEXTES sont dans `parametres` (bloc « Incapacité permanente, C2P, inaptitude
») :
- incapacité permanente (art. L351-1-4 CSS ;
  https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000053281659) : 20 % et plus, départ à
  60 ans au taux plein ; de 10 % à 19 %, deux ans avant l'âge légal au taux plein, après 17 ans
  d'exposition et sur avis d'une commission (https://www.lassuranceretraite.fr/
  portail-info/home/actif/je-souhaite-partir-plus-tot/retraite-incapacite-permanente.html) ;
- inaptitude au travail (art. L351-7, L351-8 et L351-1-5 CSS) : taux plein à 62 ans, quelle que
  soit la durée (https://www.lassuranceretraite.fr/portail-info/portail-info/home/actif/
  vie-personnelle-retraite/handicap-invalidite.html) ;
- C2P (art. L4163-7 du code du travail, art. L351-6-1 CSS) : 10 points pour un trimestre de
  majoration, 8 au plus, l'âge légal abaissé d'autant ; les 20 premiers points (10 pour les nés de
  1960 à 1962, aucun avant 1960) réservés à la formation
  (https://www.carsat-bretagne.fr/home/Actif/votre-sante-au-travail/
  le-compte-professionnel-de-prevention-c2p.html) ;
- retraite anticipée des travailleurs handicapés (art. L351-1-3, L351-1-5 et D351-1-5 CSS ;
  https://www.lassuranceretraite.fr/portail-info/home/actif/je-souhaite-partir-plus-tot/
  travailleur-handicape-retraite.html) : de 55 à 59 ans au taux plein selon les trimestres cotisés
  en situation de handicap (tableau de `parametres.RATH_TABLE`), et à défaut le taux plein à 62
  ans dès 50 % d'incapacité ;
- taux plein automatique à 67 ans (art. L351-8 1° CSS), inchangé par la loi n° 2023-270 et par la
  LFSS pour 2026 (loi n° 2025-1403, art. 105, qui suspend la montée de l'âge légal).

CE QUI N'EST PAS TRANCHÉ ICI, ET SE DIT. Le droit n'est sûr que pour le régime général : le C2P et
la retraite pour incapacité permanente (accident du travail, maladie professionnelle) sont des
droits de salarié ; l'inaptitude vaut au régime général et aux régimes alignés (artisans,
commerçants). Pour une profession libérale (CNAVPL) ou un fonctionnaire (son invalidité a ses
règles propres), la saisie n'ouvre aucun départ et la phrase renvoie à la caisse. Le 10 % à 19 %
dépend d'une commission : le départ se chiffre, la condition se dit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from calculateurs_charlie.horloge import aujourd_hui
from calculateurs_charlie.retraite import parametres as P
from calculateurs_charlie.retraite.dates import age_en_mots, mois_entre, premier_depart
_SALARIE = ("salarie",)
_ALIGNES = ("salarie", "independant")


@dataclass(frozen=True)
class DepartAnticipe:
    motif: str  # un de MOTIFS
    libelle: str  # le nom du scénario à l'écran
    age: tuple[int, int]
    date_depart: date
    # Au taux plein de droit (incapacité, inaptitude) : ni décote, ni minoration
    # complémentaire, à ce départ comme à tout départ plus tardif.
    taux_plein: bool
    phrase: str


@dataclass(frozen=True)
class HypothesesLiquidation:
    departs: tuple[DepartAnticipe, ...] = field(default=())
    # Les trimestres de majoration du C2P, ajoutés à la durée tous régimes et à celle du
    # régime général (jamais aux trimestres cotisés).
    trimestres_c2p: int = 0
    # Le premier départ au taux plein de droit (incapacité, inaptitude), ou None.
    taux_plein_des: date | None = None
    # Ce que le calcul retient ou écarte, en phrases, avec la source.
    hypotheses: tuple[str, ...] = field(default=())
    # LA RETRAITE ANTICIPÉE DES TRAVAILLEURS HANDICAPÉS : son premier départ et les trimestres
    # cotisés en situation de handicap saisis au jour du calcul.
    rath_des: date | None = None
    trimestres_handicap: float | None = None
    jour: date | None = None

    @property
    def date_la_plus_tot(self) -> date | None:
        return min((d.date_depart for d in self.departs), default=None)

    def trimestres_handicap_au(self, depart: date, avant: date) -> int | None:
        """Les trimestres cotisés en situation de handicap d'un départ en RATH (de son
        premier départ jusqu'à `avant`, l'âge légal, exclu), en continuant de cotiser d'ici
        là comme au calcul du départ ; None hors RATH (la majoration ne vaut que pour elle)."""
        if self.rath_des is None or self.trimestres_handicap is None or not self.rath_des <= depart < avant:
            return None
        return _cotises_au(self.trimestres_handicap, self.jour or depart, depart)


def _age_moins(age: tuple[int, int], mois: int) -> tuple[int, int]:
    total = age[0] * 12 + age[1] - mois
    return divmod(total, 12)


def points_c2p_reserves(naissance: date) -> int:
    """Les premiers points du C2P réservés à la formation, selon l'année de naissance."""
    if naissance.year < 1960:
        return 0
    if naissance.year <= 1962:
        return P.C2P_POINTS_RESERVES_NES_1960_1962
    return P.C2P_POINTS_RESERVES_FORMATION


def trimestres_c2p(points: float | None, naissance: date) -> int:
    """Les trimestres de majoration de durée que les points du C2P financent : les points
    au-delà de ceux réservés à la formation, par dizaine, huit trimestres au plus."""
    if not points or points <= 0:
        return 0
    utiles = int(points) - points_c2p_reserves(naissance)
    return max(0, min(P.C2P_TRIMESTRES_MAX, utiles // P.C2P_POINTS_PAR_TRIMESTRE))


def hypotheses_de_liquidation(
    *,
    naissance: date,
    age_legal: tuple[int, int],
    statut: str | None,
    taux_incapacite_pct: float | None = None,
    points_c2p: float | None = None,
    inaptitude_reconnue: bool | None = None,
    handicap_50_pct: bool | None = None,
    trimestres_cotises_handicap: float | None = None,
    jour: date | None = None,
) -> HypothesesLiquidation:
    """Les départs anticipés que les trois saisies ouvrent pour cet assuré, les trimestres
    du C2P, la date du premier taux plein de droit, et les phrases qui le disent. Rien de
    saisi : aucun départ, et l'hypothèse l'écrit."""
    departs: list[DepartAnticipe] = []
    hypotheses: list[str] = []
    statut = statut or "salarie"
    rien = (
        taux_incapacite_pct is None and not points_c2p and inaptitude_reconnue is None
        and handicap_50_pct is None
    )
    if rien:
        return HypothesesLiquidation(hypotheses=(
            "Ni incapacité permanente, ni points du compte professionnel de prévention, ni "
            "inaptitude au travail saisis : aucun départ anticipé à ce titre, taux plein "
            f"automatique à {age_en_mots(*P.AGE_TAUX_PLEIN_AUTOMATIQUE)} "
            f"({P.SOURCE_TAUX_PLEIN_AUTOMATIQUE}).",
        ))

    # L'incapacité permanente (accident du travail, maladie professionnelle).
    if taux_incapacite_pct is not None and taux_incapacite_pct > 0:
        taux = taux_incapacite_pct
        if statut not in _SALARIE:
            hypotheses.append(
                f"Incapacité permanente de {_pct(taux)} : la retraite anticipée à ce titre est "
                "un droit du régime général des salariés ; non retenue pour ce statut, à "
                "voir avec la caisse."
            )
        elif taux >= P.INCAPACITE_TAUX_PLEIN_PCT:
            age = P.INCAPACITE_AGE
            departs.append(DepartAnticipe(
                "incapacite", "Incapacité permanente", age, premier_depart(naissance, *age), True,
                f"Incapacité permanente de {_pct(taux)} (accident du travail ou maladie "
                f"professionnelle) : départ possible dès {age_en_mots(*age)}, au taux plein "
                f"quelle que soit la durée ({P.SOURCE_INCAPACITE}).",
            ))
        elif taux >= P.INCAPACITE_TAUX_REDUIT_PCT:
            age = _age_moins(age_legal, P.INCAPACITE_ANTICIPATION_REDUITE_MOIS)
            departs.append(DepartAnticipe(
                "incapacite", "Incapacité permanente", age, premier_depart(naissance, *age), True,
                f"Incapacité permanente de {_pct(taux)} : départ deux ans avant l'âge légal, "
                f"à {age_en_mots(*age)}, au taux plein, sous deux conditions que la caisse "
                f"vérifie : {P.INCAPACITE_EXPOSITION_ANNEES} ans d'exposition à des facteurs "
                "de risques professionnels et l'avis favorable de sa commission "
                f"({P.SOURCE_INCAPACITE}).",
            ))
        else:
            hypotheses.append(
                f"Incapacité permanente de {_pct(taux)} : sous "
                f"{_pct(P.INCAPACITE_TAUX_REDUIT_PCT)}, elle n'ouvre pas de départ anticipé "
                f"({P.SOURCE_INCAPACITE})."
            )

    # L'inaptitude au travail.
    if inaptitude_reconnue:
        if statut not in _ALIGNES:
            hypotheses.append(
                "Inaptitude au travail : le taux plein à 62 ans est calculé pour le régime "
                "général et les régimes alignés ; non retenu pour ce statut, à voir avec la "
                "caisse."
            )
        else:
            age = P.INAPTITUDE_AGE
            departs.append(DepartAnticipe(
                "inaptitude", "Inaptitude au travail", age, premier_depart(naissance, *age), True,
                f"Inaptitude au travail reconnue : taux plein dès {age_en_mots(*age)}, quelle "
                f"que soit la durée ({P.SOURCE_INAPTITUDE}).",
            ))
    elif inaptitude_reconnue is False:
        hypotheses.append("Inaptitude au travail : non reconnue, aucun taux plein à ce titre.")

    # Le handicap d'au moins 50 % (RATH, puis le taux plein à 62 ans).
    if handicap_50_pct:
        if statut not in _ALIGNES:
            hypotheses.append(
                "Handicap d'au moins 50 % : la retraite anticipée des travailleurs handicapés est "
                "calculée pour le régime général et les régimes alignés ; non retenue pour ce "
                "statut, à voir avec la caisse."
            )
        else:
            departs.extend(_departs_handicap(naissance, trimestres_cotises_handicap, jour or aujourd_hui()))
    elif handicap_50_pct is False:
        hypotheses.append("Handicap d'au moins 50 % : non reconnu, aucun départ anticipé à ce titre.")

    # Le compte professionnel de prévention.
    n_c2p = 0
    if points_c2p and points_c2p > 0:
        reserves = points_c2p_reserves(naissance)
        if statut not in _SALARIE:
            hypotheses.append(
                f"Compte professionnel de prévention ({_nombre(points_c2p)} points) : un droit "
                "des salariés ; non retenu pour ce statut."
            )
        else:
            n_c2p = trimestres_c2p(points_c2p, naissance)
            if n_c2p == 0:
                hypotheses.append(
                    f"Compte professionnel de prévention : {_nombre(points_c2p)} points, dont "
                    f"les {reserves} premiers sont réservés à la formation ; il en faut "
                    f"{P.C2P_POINTS_PAR_TRIMESTRE} de plus pour un trimestre ({P.SOURCE_C2P})."
                )
            else:
                age = _age_moins(age_legal, 3 * n_c2p)
                departs.append(DepartAnticipe(
                    "c2p", "Compte professionnel de prévention", age, premier_depart(naissance, *age), False,
                    f"Compte professionnel de prévention : {_nombre(points_c2p)} points, les "
                    f"{reserves} premiers réservés à la formation, le reste tout entier affecté "
                    f"à la retraite : {n_c2p} trimestre{'s' if n_c2p > 1 else ''} de majoration "
                    f"(10 points chacun, {P.C2P_TRIMESTRES_MAX} au plus), comptés dans la durée "
                    f"et qui avancent l'âge légal à {age_en_mots(*age)} ; la décote se calcule "
                    f"sur la durée ainsi majorée ({P.SOURCE_C2P}).",
                ))

    if taux_incapacite_pct is None and statut in _SALARIE:
        hypotheses.append("Incapacité permanente : non saisie, aucun départ anticipé à ce titre.")
    if not points_c2p and statut in _SALARIE:
        hypotheses.append(
            "Compte professionnel de prévention : aucun point saisi, aucune majoration de durée."
        )
    departs.sort(key=lambda d: d.date_depart)
    hypotheses = [d.phrase for d in departs] + hypotheses
    plein = [d.date_depart for d in departs if d.taux_plein]
    rath = [d.date_depart for d in departs if d.motif == "handicap" and d.libelle == "Travailleur handicapé"]
    return HypothesesLiquidation(
        departs=tuple(departs), trimestres_c2p=n_c2p,
        taux_plein_des=min(plein) if plein else None, hypotheses=tuple(hypotheses),
        rath_des=min(rath) if rath else None,
        trimestres_handicap=trimestres_cotises_handicap if rath else None,
        jour=jour or aujourd_hui(),
    )


def conditions_rath(naissance: date) -> tuple[tuple[int, int], ...]:
    """(âge, trimestres cotisés exigés) de la génération, du plus tôt au plus tard."""
    return next(lignes for borne, lignes in P.RATH_TABLE if naissance < borne)


def _departs_handicap(naissance: date, cotises: float | None, jour: date) -> list[DepartAnticipe]:
    """Le premier âge de la RATH que les trimestres cotisés en situation de handicap
    atteignent, en continuant de cotiser d'ici là (quatre trimestres par an au plus) ; et
    toujours le taux plein à 62 ans."""
    departs: list[DepartAnticipe] = []
    age62 = P.HANDICAP_AGE_TAUX_PLEIN
    if cotises is not None and cotises >= 0:
        for age, exiges in conditions_rath(naissance):
            depart = premier_depart(naissance, age)
            if depart < jour:
                continue
            au_depart = _cotises_au(cotises, jour, depart)
            if au_depart >= exiges:
                departs.append(DepartAnticipe(
                    "handicap", "Travailleur handicapé", (age, 0), depart, True,
                    f"Retraite anticipée des travailleurs handicapés : {exiges} trimestres "
                    f"cotisés en situation de handicap exigés à {age_en_mots(age, 0)} pour la "
                    f"génération ; {int(cotises)} aujourd'hui, {au_depart} au départ en "
                    "continuant de cotiser ; départ au taux plein, la pension de base majorée "
                    "du tiers de la part de ces trimestres dans la durée du régime (comptés "
                    "tout entiers au régime général), sans dépasser celle d'une durée complète "
                    f"({P.SOURCE_RATH}).",
                ))
                break
    departs.append(DepartAnticipe(
        "handicap", "Handicap d'au moins 50 %", age62, premier_depart(naissance, *age62), True,
        f"Handicap d'au moins {_pct(P.HANDICAP_TAUX_PCT)} : taux plein dès "
        f"{age_en_mots(*age62)}, quelle que soit la durée"
        + ("" if departs else " ; trimestres cotisés en situation de handicap non saisis ou "
           "insuffisants pour un départ de 55 à 59 ans")
        + f" ({P.SOURCE_RATH}).",
    ))
    return departs


def facteur_derive(pct: float | None, jour: date, depart: date) -> float:
    """LA DÉRIVE DES RÉGIMES : une hypothèse saisie, la perte de rendement des régimes chaque année
    d'ici le départ (valeur du point et revalorisations en deçà de ce que le calcul retient au
    barème du jour). La pension d'un départ dans n mois est multipliée par (1 - pct / 100)
    puissance n / 12 ; 1.0 sans dérive ou pour un départ déjà là. Ce n'est pas une prévision ;
    défaut 0.
    """
    if pct is None or not 0 < pct < 100:
        return 1.0
    mois = max(0, mois_entre(jour, depart))
    return (1 - pct / 100) ** (mois / 12)


def phrase_derive(pct: float) -> str:
    return (
        f"Dérive des régimes de {f'{round(pct, 2):g}'.replace('.', ',')} % par an retenue : chaque "
        "pension est réduite d'autant chaque année d'ici le départ."
    )


def _cotises_au(cotises: float, jour: date, depart: date) -> int:
    mois = (depart.year - jour.year) * 12 + depart.month - jour.month
    return int(cotises) + max(0, mois) // 3


def _pct(x: float) -> str:
    return (f"{x:.0f}" if float(x).is_integer() else f"{x:.1f}".replace(".", ",")) + " %"


def _nombre(x: float) -> str:
    return f"{int(x)}" if float(x).is_integer() else f"{x}".replace(".", ",")
