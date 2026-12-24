"""Assurance-vie au décès : QUEL régime fiscal s'applique à un contrat, d'après les faits déclarés.
Aucun montant n'est calculé ici.

LA LIMITE : ce module dit QUEL texte s'applique, jamais COMBIEN un bénéficiaire paiera. Les droits
d'un bénéficiaire désigné dépendent de la clause, de sa part et de son lien avec l'assuré ; le
calcul de succession les chiffre sur des parts déclarées (`droits_succession`). Quand un fait
manque pour trancher, le module le nomme (`a_completer`) au lieu de supposer.

LES RÈGLES, vérifiées à la source :
- BOFiP BOI-TCAS-AUT-60-20230330, § 70, § 80 et tableau récapitulatif (art. 990 I du CGI) :
  contrat souscrit avant le 20 novembre 1991, primes versées depuis le 13 octobre 1998 au
  prélèvement quel que soit l'âge de l'assuré, primes antérieures hors taxation ; contrat souscrit
  depuis le 20 novembre 1991, primes versées avant 70 ans au prélèvement (hors taxation avant le
  13 octobre 1998), primes versées après 70 ans aux droits de succession au-delà de 30 500 € (art.
  757 B) ;
- BOFiP BOI-ENR-DMTG-10-10-20-20-20160701 (art. 757 B) : l'âge de l'assuré au versement de la
  prime est le critère, quel que soit son âge à la souscription. Le cas du PER (régime selon l'âge
  AU DÉCÈS) n'entre pas ici : seule l'assurance-vie passe par ce module.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from calculateurs_charlie.texte.formats_fr import date_fr
from calculateurs_charlie.texte.normalisation import parser_date_fr

SOUSCRIPTION_PIVOT = date(1991, 11, 20)
PRIMES_PIVOT = date(1998, 10, 13)
AGE_PIVOT = 70

ART_990I = "990 I"
ART_757B = "757 B"

_ANNEE_MOIS = re.compile(r"^(\d{4})-(\d{1,2})$")
_ANNEE = re.compile(r"^(\d{4})$")


@dataclass(frozen=True)
class RegimeAuDeces:
    # Les articles qui s'appliquent aux primes de ce contrat (`ART_990I`, `ART_757B`),
    # vides quand les faits ne permettent pas de trancher.
    articles: tuple[str, ...]
    # Le constat, en une phrase, ou "" quand rien n'est établi.
    constat: str
    # Ce qui manque pour le dire (ou pour le dire entièrement), ou "".
    a_completer: str
    # DES PRIMES ONT PU ÊTRE VERSÉES APRÈS 70 ANS sans que les faits le datent. L'appelant chiffre les deux lectures.
    primes_apres_70_possibles: bool = False


def _intervalle(valeur) -> tuple[date, date] | None:
    """La date lue, en intervalle : une date exacte vaut (j, j), « 2012-03 » vaut le mois
    entier, « 2012 » l'année. Ce qui ne se lit pas vaut None : on ne devine pas."""
    if isinstance(valeur, date):
        return valeur, valeur
    texte = str(valeur or "").strip()
    if not texte:
        return None
    iso = parser_date_fr(texte[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", texte) else texte)
    if iso:
        jour = date.fromisoformat(iso)
        return jour, jour
    m = _ANNEE_MOIS.match(texte)
    if m and 1 <= int(m.group(2)) <= 12:
        an, mois = int(m.group(1)), int(m.group(2))
        fin = date(an + (mois == 12), mois % 12 + 1, 1).toordinal() - 1
        return date(an, mois, 1), date.fromordinal(fin)
    m = _ANNEE.match(texte)
    if m:
        an = int(m.group(1))
        return date(an, 1, 1), date(an, 12, 31)
    return None


def _anniversaire(naissance: date, ans: int) -> date:
    """Le jour des `ans` ans. Né un 29 février : le 1er mars des années communes."""
    try:
        return naissance.replace(year=naissance.year + ans)
    except ValueError:
        return date(naissance.year + ans, 3, 1)


def _avant(a: tuple[date, date] | None, b: tuple[date, date] | None) -> bool | None:
    """`a` tombe-t-il avant `b` ? None quand l'un manque ou que les deux se chevauchent."""
    if a is None or b is None:
        return None
    if a[1] < b[0]:
        return True
    if a[0] >= b[1]:
        return False
    return None


def _manques(*libelles: str) -> str:
    return ", ".join(x for x in libelles if x)


def regime_au_deces(
    *,
    date_ouverture,
    naissance_assure,
    date_dernier_versement=None,
    versements_programmes: bool = False,
    jour: date,
) -> RegimeAuDeces:
    """Le régime fiscal au décès d'un contrat d'assurance-vie, d'après les faits déclarés.

    `naissance_assure` : la date de naissance de l'ASSURÉ (l'appelant dit qui il retient).
    `date_dernier_versement` : la date du dernier versement lue au relevé, s'il la porte.
    `versements_programmes` : un versement programmé est en cours au relevé. `jour` : la date du
    calcul (l'âge de l'assuré aujourd'hui borne les versements passés).
    """
    ouverture = _intervalle(date_ouverture)
    a_completer_ouverture = "" if ouverture else "date d'ouverture du contrat"

    # Contrat souscrit avant le 20 novembre 1991 : l'âge de l'assuré ne compte pas.
    if _avant(ouverture, (SOUSCRIPTION_PIVOT, SOUSCRIPTION_PIVOT)) is True:
        return RegimeAuDeces(
            articles=(ART_990I,),
            constat=(
                "Contrat ouvert avant le 20 novembre 1991 : les primes versées depuis le "
                "13 octobre 1998 relèvent de l'article 990 I quel que soit l'âge de "
                "l'assuré, celles versées avant cette date sont hors taxation."
            ),
            a_completer="",
        )

    naissance = _intervalle(naissance_assure)
    if naissance is None:
        return RegimeAuDeces((), "", _manques("date de naissance de l'assuré", a_completer_ouverture))
    seuil = (_anniversaire(naissance[0], AGE_PIVOT), _anniversaire(naissance[1], AGE_PIVOT))
    aujourd_hui = (jour, jour)
    seuil_lu = date_fr(seuil[0].isoformat()) if seuil[0] == seuil[1] else None
    # « avant le 3 mars 2020 (70 ans de l'assuré) » quand la date est exacte, « avant les
    # 70 ans de l'assuré » sinon.
    avant_70 = f"avant le {seuil_lu} (70 ans de l'assuré)" if seuil_lu else "avant les 70 ans de l'assuré"
    depuis_70 = f"depuis le {seuil_lu}" if seuil_lu else "après les 70 ans de l'assuré"

    # Un contrat ouvert avant le 13 octobre 1998 porte des primes hors taxation : celles
    # versées avant cette date ET avant les 70 ans de l'assuré (tableau du BOFiP). La
    # phrase s'accroche aux primes d'avant 70 ans, jamais à toutes.
    ouvert_avant_1998 = _avant(ouverture, (PRIMES_PIVOT, PRIMES_PIVOT))
    hors_taxation = (
        ", sauf celles versées avant le 13 octobre 1998, hors taxation"
        if ouvert_avant_1998 is True
        else ""
    )

    moins_de_70 = _avant(aujourd_hui, seuil)
    if moins_de_70 is None:
        # L'assuré a ses 70 ans dans l'intervalle de sa date de naissance partielle.
        return RegimeAuDeces((), "", _manques("date de naissance exacte de l'assuré", a_completer_ouverture))
    if moins_de_70:
        return RegimeAuDeces(
            articles=(ART_990I,),
            constat=(
                f"Primes versées avant les 70 ans de l'assuré : article 990 I{hors_taxation}."
            ),
            a_completer=a_completer_ouverture,
        )

    # L'assuré a 70 ans ou plus aujourd'hui. Avant, l'article 757 B ne s'applique jamais ;
    # après, il s'applique aux primes d'après 70 ans.
    if ouverture is not None and _avant(ouverture, (SOUSCRIPTION_PIVOT, SOUSCRIPTION_PIVOT)) is None:
        return RegimeAuDeces((), "", "date d'ouverture exacte du contrat")
    ouvert_avant_70 = _avant(ouverture, seuil)
    if ouvert_avant_70 is False:
        return RegimeAuDeces(
            articles=(ART_757B,),
            constat="Contrat ouvert après les 70 ans de l'assuré : les primes relèvent de l'article 757 B.",
            a_completer="",
        )
    if ouvert_avant_70 is None:
        return RegimeAuDeces(
            (),
            "",
            _manques(a_completer_ouverture or "date d'ouverture exacte du contrat", "dates des versements"),
        )

    dernier = _intervalle(date_dernier_versement)
    dernier_avant_70 = _avant(dernier, seuil)
    if dernier_avant_70 is True and not versements_programmes:
        return RegimeAuDeces(
            articles=(ART_990I,),
            constat=f"Primes versées {avant_70} : article 990 I{hors_taxation}.",
            a_completer="",
        )
    if dernier_avant_70 is False or versements_programmes:
        return RegimeAuDeces(
            articles=(ART_990I, ART_757B),
            constat=(
                f"Primes versées {avant_70} : article 990 I{hors_taxation} ; primes versées "
                f"{depuis_70} : article 757 B."
            ),
            a_completer=f"montant des primes versées {depuis_70}",
            primes_apres_70_possibles=True,
        )
    return RegimeAuDeces(
        articles=(ART_990I,),
        constat=(
            f"Primes versées {avant_70} : article 990 I{hors_taxation} ; un versement "
            f"postérieur relèverait de l'article 757 B."
        ),
        a_completer=f"versements effectués {depuis_70}, s'il y en a",
        primes_apres_70_possibles=True,
    )


# --- La ventilation des capitaux par période de primes ---------------------------------
#
# LES RÈGLES (BOI-TCAS-AUT-60, tableau récapitulatif, relu le 2026-10-16 ; mêmes sources que
# `regime_au_deces`) :
# - contrat souscrit avant le 20 novembre 1991 : primes versées avant le 13 octobre 1998 hors
#   taxation, primes versées depuis au prélèvement de l'art. 990 I, quel que soit l'âge de
#   l'assuré ;
# - contrat souscrit depuis : primes versées avant le 13 octobre 1998 (avant 70 ans) hors
#   taxation, primes versées depuis avant 70 ans à l'art. 990 I, primes versées après 70 ans à
#   l'art. 757 B pour leur montant (les produits sont exonérés). LA RÉPARTITION DU CAPITAL ENTRE
#   PÉRIODES se fait au prorata des primes. C'est une estimation, dite comme telle :
#   l'administration fait déterminer par l'assureur la part de la valeur de rachat afférente à
#   chaque période (§ 270 et suivants, « méthode globale » par coefficients sur la provision
#   mathématique), donnée que seul l'assureur détient.


def primes_par_periode(avoir, naissance_assure) -> tuple[float | None, float | None, float | None]:
    """LES PRIMES DE CHAQUE PÉRIODE D'UN CONTRAT (avant le 13/10/1998, depuis et avant les 70 ans
    de l'assuré, après) : celles que la fiche porte, sinon le calcul de ses versements datés un
    à un. Un versement sans date, ou postérieur au 13/10/1998 sans la naissance de l'assuré, ne
    se range dans aucune période : rien ne se calcule alors (aucune période devinée), les trois
    restent celles de la fiche."""
    posees = (
        getattr(avoir, "primes_avant_13_10_1998", None),
        getattr(avoir, "primes_avant_70_ans", None),
        getattr(avoir, "primes_apres_70_ans", None),
    )
    versements = [v for v in getattr(avoir, "versements_dates", None) or [] if (v.montant or 0) > 0]
    if any(x is not None for x in posees) or not versements:
        return posees
    naissance = _intervalle(naissance_assure)
    septante = _anniversaire(naissance[1], AGE_PIVOT) if naissance is not None else None
    sommes = [0.0, 0.0, 0.0]
    for v in versements:
        quand = _intervalle(v.date)
        if quand is None or quand[0] != quand[1]:
            return posees
        if quand[0] < PRIMES_PIVOT:
            sommes[0] += float(v.montant)
        elif septante is None:
            return posees
        else:
            sommes[1 if quand[0] < septante else 2] += float(v.montant)
    return sommes[0], sommes[1], sommes[2]


@dataclass(frozen=True)
class Ventilation:
    """Le capital d'un contrat, réparti entre les régimes au décès."""

    # Capitaux des primes hors taxation (ni prélèvement, ni droits).
    capitaux_exoneres: float
    # Capitaux des primes soumises au prélèvement de l'art. 990 I.
    capitaux_990i: float
    # Capitaux des primes versées après 70 ans, et la part qui entre dans les droits de
    # succession (les primes, plafonnées au capital qui leur revient ; art. 757 B).
    capitaux_757b: float
    primes_757b: float
    # Les primes de chaque période, en phrases (« 300 000 € versés avant le 13 octobre
    # 1998 : hors taxation »), dans l'ordre des périodes.
    periodes: tuple[str, ...]


def _euros(v: float) -> str:
    from calculateurs_charlie.texte.formats_fr import euro

    return euro(v)


def ventiler_capitaux(
    *,
    valeur: float | None,
    date_ouverture,
    primes_avant_1998: float | None = None,
    primes_avant_70: float | None = None,
    primes_apres_70: float | None = None,
    naissance_assure=None,
) -> Ventilation | None:
    """La ventilation du capital d'un contrat selon les primes de chaque période, ou None
    quand la fiche ne porte aucune prime par période ou pas de valeur (le régime se lit
    alors par `regime_au_deces`, et le contrat entier sous son article)."""
    p98 = max(0.0, float(primes_avant_1998 or 0.0))
    p70 = max(0.0, float(primes_avant_70 or 0.0))
    p_apres = max(0.0, float(primes_apres_70 or 0.0))
    total = p98 + p70 + p_apres
    if total <= 0 or valeur is None or valeur <= 0:
        return None
    ouverture = _intervalle(date_ouverture)
    ancien = _avant(ouverture, (SOUSCRIPTION_PIVOT, SOUSCRIPTION_PIVOT)) is True
    # Sur un contrat récent, une prime d'avant le 13 octobre 1998 versée après 70 ans relève
    # de l'art. 757 B (assuré né avant le 13 octobre 1928) : elle est comptée comme telle.
    naissance = _intervalle(naissance_assure)
    septante_avant_1998 = (
        naissance is not None and _anniversaire(naissance[1], AGE_PIVOT) <= PRIMES_PIVOT
    )
    exo_primes = p98 if (ancien or not septante_avant_1998) else 0.0
    p757 = 0.0 if ancien else p_apres + (p98 - exo_primes)
    p990 = p70 + (p_apres if ancien else 0.0)
    part = float(valeur) / total
    periodes = []
    if p98:
        periodes.append(
            f"{_euros(p98)} versés avant le 13 octobre 1998 : "
            + ("hors taxation" if exo_primes else "article 757 B (versés après 70 ans)")
        )
    if p70:
        periodes.append(f"{_euros(p70)} versés depuis le 13 octobre 1998 avant 70 ans : article 990 I")
    if p_apres:
        periodes.append(
            f"{_euros(p_apres)} versés après 70 ans : "
            + ("article 990 I (contrat souscrit avant le 20 novembre 1991)" if ancien else "article 757 B")
        )
    cap_757 = part * p757
    return Ventilation(
        capitaux_exoneres=round(part * exo_primes, 2),
        capitaux_990i=round(part * p990, 2),
        capitaux_757b=round(cap_757, 2),
        primes_757b=round(min(p757, cap_757), 2),
        periodes=tuple(periodes),
    )
