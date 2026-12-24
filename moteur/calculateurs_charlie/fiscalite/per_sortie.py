"""PER : la sortie, en capital, en rente ou les deux, et les déblocages anticipés.

Le calculateur de la déduction (`per_deduction`) dit ce qu'un versement fait
gagner à l'entrée ; celui-ci dit ce que la sortie en reprend, sur le foyer refait par le moteur
`impot_revenu` (jamais « TMI x montant ») :

- SORTIE EN CAPITAL (art. 158, 5 b quinquies du CGI pour la part versements, art. 200 A
  pour la part gains) : la part qui correspond aux versements DÉDUITS s'ajoute au revenu
  imposable au barème, sans l'abattement de 10 % des pensions, avec le système du
  quotient ouvert (art. 163-0 A ; BOI-RSA-PENS-30-10-20, § 100), retenu s'il coûte moins ;
  les versements qui ont dépassé le plafond sont traités comme déduits faute d'option
  (même BOFiP, § 110) ; la part qui correspond aux
  versements non déduits n'est pas imposée ; les GAINS sont imposés au prélèvement
  forfaitaire de 12,8 % (ou au barème sur option globale) et supportent les prélèvements
  sociaux. Le capital peut se prendre en une ou plusieurs fois (art. L224-5 du code
  monétaire et financier) : le fractionnement étale la part au barème sur plusieurs
  années, et l'impôt se refait année par année ;
- SORTIE EN RENTE VIAGÈRE : rente à titre GRATUIT pour la part issue des versements
  déduits (imposée comme une pension, abattement de 10 % plafonné, prélèvements sociaux
  sur la fraction de l'art. 158, 6 selon l'âge), rente à titre ONÉREUX pour la part issue
  des versements non déduits (fraction de l'art. 158, 6) : les deux régimes vivent dans
  `rente_viagere.imposer_rente` ; ici l'impôt se refait sur le foyer. Le montant de la
  rente est une DONNÉE de l'assureur (taux de conversion saisi), jamais un prix ;
- MIXTE : une part du capital en capital, le reste converti en rente ;
- DÉBLOCAGES ANTICIPÉS (art. L224-4 du code monétaire et financier, version du
  14/06/2026) : l'acquisition de la résidence principale (6°) et le titulaire mineur (7°)
  suivent la fiscalité de la sortie en capital ; les accidents de la vie (1° à 5° : décès
  du conjoint ou du partenaire de Pacs, invalidité, affection grave d'un enfant à charge,
  surendettement, expiration des droits au chômage, liquidation judiciaire) sont exonérés
  d'impôt sur le revenu (art. 81, 4° bis a du CGI), les gains ne supportant que les
  prélèvements sociaux (art. L136-7, II, 7° bis du code de la sécurité sociale) ;
- AU DÉCÈS : un PER assurantiel suit l'assurance-vie selon l'âge de l'assuré AU DÉCÈS
  (avant 70 ans : art. 990 I ; après : art. 757 B) ; un PER bancaire (compte-titres) entre
  dans la succession. Le régime se dit ; les droits se chiffrent au calculateur de la
  succession, sur les parts déclarées.

LÉGISLATION CONSTANTE : le barème de l'année de revenus saisie vaut pour l'année de la
sortie. C'est une hypothèse, dite, pas une prévision de la loi.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
from calculateurs_charlie.fiscalite.prelevements_sociaux import (
    millesimes_prelevements,
    taux_prelevements_sociaux,
)
from calculateurs_charlie.fiscalite.rente_viagere import abattement_pension, fraction_imposable_rvto
from calculateurs_charlie.texte.formats_fr import arrondi_half_up, euro_precis

TAUX_PFU_IR_PCT = 12.8
QUOTIENT = 4  # art. 163-0 A du CGI
CAS_SORTIE = ("retraite", "residence_principale", "accident_de_la_vie")
ENVELOPPES_PER = ("assurance", "compte_titres")
# L'ASSIETTE SOCIALE DES GAINS D'UN PER : des produits de placement (art. L136-7 du code
# de la sécurité sociale), qui ne figurent pas parmi les dérogations maintenues à 9,2 % de
# CSG par la LFSS 2026 (assurance-vie, PEL, CEL, PEP, revenus fonciers, plus-values
# immobilières, art. L136-8, IV du code de la sécurité sociale) : 18,6 % depuis 2026, PER
# assurantiel comme PER bancaire (BOI-ANNX-000513-20260810). Vérifié le 2026-10-08.
ASSIETTE_PS_GAINS = "placement"
SOURCE_SORTIE_CAPITAL = "art. 158, 5 b quinquies et 200 A du CGI ; art. L224-5 du code monétaire et financier"
SOURCE_DEBLOCAGES = (
    "art. L224-4 du code monétaire et financier ; art. 81, 4° bis a du CGI ; art. L136-7, II, "
    "7° bis du code de la sécurité sociale"
)


@dataclass(frozen=True)
class AnneeCapital:
    annee: int
    capital_brut: float
    part_versements_deduits: float
    part_gains: float
    impot_bareme: float
    impot_gains: float
    prelevements_sociaux: float
    net: float


@dataclass(frozen=True)
class SortieCapital:
    capital: float
    part_versements_deduits: float
    part_versements_non_deduits: float
    part_gains: float
    fractionnement_ans: int
    annees: tuple[AnneeCapital, ...]
    impot_bareme: float
    impot_gains: float
    prelevements_sociaux: float
    imposition: float
    net: float
    # LE SYSTÈME DU QUOTIENT (art. 163-0 A du CGI ; BOI-RSA-PENS-30-10-20, § 100) : la part
    # versements déduits d'un capital pris en une fois est un revenu exceptionnel ; le
    # quotient de 4 est retenu quand il coûte moins que l'ajout direct au barème.
    impot_bareme_sans_quotient: float = 0.0
    quotient_retenu: bool = False


@dataclass(frozen=True)
class SortieRente:
    capital_converti: float
    taux_conversion_pct: float
    rente_annuelle_brute: float
    part_titre_gratuit: float  # rente issue des versements déduits
    part_titre_onereux: float  # rente issue des versements non déduits
    abattement_pension: float
    base_impot: float
    fraction_rvto_pct: float
    base_prelevements_sociaux: float
    impot_revenu: float
    taux_ps_pct: float
    prelevements_sociaux: float
    rente_annuelle_nette: float
    rente_mensuelle_nette: float


@dataclass(frozen=True)
class ResultatPerSortie:
    cas: str
    capital: float
    versements_deduits: float
    versements_non_deduits: float
    gains: float
    annee_revenus: int
    taux_ps_pct: float
    revenu_imposable_hors_per: float
    impot_sans_per: float
    capital_total: SortieCapital | None
    rente: SortieRente | None
    mixte_part_capital_pct: float | None
    mixte_capital: SortieCapital | None
    mixte_rente: SortieRente | None
    enveloppe: str
    age_au_deces_regime: str  # la phrase du régime au décès
    # La projection jusqu'à la sortie, quand elle est demandée.
    projection: tuple[tuple[int, float, float], ...] = ()  # (année, valeur, versé cumulé)


def projeter_per(
    *,
    valeur_actuelle: float,
    versements_cumules: float,
    versement_annuel: float,
    duree_ans: int,
    rendement_pct: float,
    frais_gestion_pct: float = 0.0,
) -> tuple[float, float, tuple[tuple[int, float, float], ...]]:
    """(valeur au terme, versements au terme, lignes) : versement en début d'année,
    rendement net des frais de gestion, capitalisation annuelle."""
    valeur = valeur_actuelle
    verse = versements_cumules
    lignes = []
    facteur = (1.0 + rendement_pct / 100.0) * (1.0 - frais_gestion_pct / 100.0)
    for annee in range(1, duree_ans + 1):
        valeur = (valeur + versement_annuel) * facteur
        verse += versement_annuel
        lignes.append((annee, round(valeur, 2), round(verse, 2)))
    return valeur, verse, tuple(lignes)


def _impot(revenu: float, parts, annee, situation, domicile) -> float | None:
    r = calculer_impot_revenu(
        revenu_imposable=max(0.0, revenu), nombre_parts=parts, annee_revenus=annee,
        situation=situation, domicile=domicile,
    )
    return None if r is None else r.impot_du


def _sortie_capital(
    *,
    capital: float,
    deduits: float,
    non_deduits: float,
    gains: float,
    fractionnement_ans: int,
    cas: str,
    revenu: float,
    parts,
    annee: int,
    situation: str,
    domicile,
    impot_sans: float,
    taux_ps: float,
) -> SortieCapital | None:
    """Le capital pris en `fractionnement_ans` fois égales (les gains au prorata)."""
    n = max(1, fractionnement_ans)
    quotient = False
    sans_quotient = 0.0
    annees = []
    tot_bareme = tot_gains = tot_ps = 0.0
    for i in range(1, n + 1):
        brut = capital / n
        part_deduits = deduits / n
        part_gains = gains / n
        sans_quotient = 0.0
        if cas == "accident_de_la_vie":
            impot_bareme = 0.0
            impot_gains = 0.0
        else:
            avec = _impot(revenu + part_deduits, parts, annee, situation, domicile)
            if avec is None:
                return None
            impot_bareme = sans_quotient = avec - impot_sans
            # Le quotient, pour un capital pris en une fois seulement : chaque fraction d'un
            # capital fractionné suit de moins de trois ans un versement de même nature
            # (BOI-RSA-PENS-30-10-20, § 160).
            if n == 1 and part_deduits > 0:
                quart = _impot(revenu + part_deduits / QUOTIENT, parts, annee, situation, domicile)
                if quart is not None:
                    par_quotient = QUOTIENT * (quart - impot_sans)
                    if par_quotient < impot_bareme:
                        impot_bareme = par_quotient
                        quotient = True
            impot_gains = part_gains * TAUX_PFU_IR_PCT / 100.0
        ps = part_gains * taux_ps / 100.0
        tot_bareme += impot_bareme
        tot_gains += impot_gains
        tot_ps += ps
        annees.append(
            AnneeCapital(
                annee=i,
                capital_brut=round(brut, 2),
                part_versements_deduits=round(part_deduits, 2),
                part_gains=round(part_gains, 2),
                impot_bareme=float(arrondi_half_up(impot_bareme, 0)),
                impot_gains=float(arrondi_half_up(impot_gains, 0)),
                prelevements_sociaux=float(arrondi_half_up(ps, 0)),
                net=float(arrondi_half_up(brut - impot_bareme - impot_gains - ps, 0)),
            )
        )
    imposition = tot_bareme + tot_gains + tot_ps
    return SortieCapital(
        capital=round(capital, 2),
        part_versements_deduits=round(deduits, 2),
        part_versements_non_deduits=round(non_deduits, 2),
        part_gains=round(gains, 2),
        fractionnement_ans=n,
        annees=tuple(annees),
        impot_bareme=float(arrondi_half_up(tot_bareme, 0)),
        impot_gains=float(arrondi_half_up(tot_gains, 0)),
        prelevements_sociaux=float(arrondi_half_up(tot_ps, 0)),
        imposition=float(arrondi_half_up(imposition, 0)),
        net=float(arrondi_half_up(capital - imposition, 0)),
        impot_bareme_sans_quotient=float(arrondi_half_up(sans_quotient if n == 1 else tot_bareme, 0)),
        quotient_retenu=quotient,
    )


def _sortie_rente(
    *,
    capital: float,
    deduits: float,
    non_deduits: float,
    taux_conversion_pct: float,
    age: int,
    revenu: float,
    parts,
    annee: int,
    situation: str,
    domicile,
    impot_sans: float,
    annee_ps: int,
) -> SortieRente | None:
    """La rente d'un capital converti : la part issue des versements déduits au régime
    des pensions, le reste à titre onéreux (art. 158, 6), sur le foyer refait."""
    fraction = fraction_imposable_rvto(age)
    abat = abattement_pension(annee)
    if fraction is None or abat is None:
        return None
    plafond, plancher = abat
    rente = capital * taux_conversion_pct / 100.0
    # La part de la rente issue des versements déduits suit leur part dans les VERSEMENTS, gains
    # compris : la rente de ce compartiment est une pension en entier (art. 158, 5 b quinquies
    # du CGI) ; seule la rente des versements NON déduits est à titre onéreux (même article,
    # renvoi au 6).
    verses = deduits + non_deduits
    part_deduits = deduits / verses if verses > 0 else 0.0
    gratuit = rente * part_deduits
    onereux = rente - gratuit
    abattement = 0.0
    if gratuit > 0:
        abattement = min(max(gratuit * 0.10, plancher), plafond, gratuit)
    base = gratuit - abattement + onereux * fraction / 100.0
    avec = _impot(revenu + base, parts, annee, situation, domicile)
    # Les prélèvements sociaux d'une rente : sur la fraction de l'art. 158, 6 de toute la
    # rente, au taux des produits de placement pour la part pension (art. L136-7, I, 4° du
    # code de la sécurité sociale, prélevés à la source) et des revenus du patrimoine pour
    # la part onéreuse (L136-6, I, b), comme `rente_viagere.imposer_rente`.
    taux_gratuit = taux_prelevements_sociaux(annee_ps, "placement")
    taux_onereux = taux_prelevements_sociaux(annee_ps, "patrimoine")
    if avec is None or taux_gratuit is None or taux_onereux is None:
        return None
    impot = avec - impot_sans
    base_ps = rente * fraction / 100.0
    ps = (gratuit * taux_gratuit + onereux * taux_onereux) * fraction / 100.0 / 100.0
    taux_ps = ps / base_ps * 100.0 if base_ps > 0 else taux_gratuit
    nette = rente - impot - ps
    return SortieRente(
        capital_converti=round(capital, 2),
        taux_conversion_pct=taux_conversion_pct,
        rente_annuelle_brute=float(arrondi_half_up(rente, 0)),
        part_titre_gratuit=float(arrondi_half_up(gratuit, 0)),
        part_titre_onereux=float(arrondi_half_up(onereux, 0)),
        abattement_pension=float(arrondi_half_up(abattement, 0)),
        base_impot=float(arrondi_half_up(base, 0)),
        fraction_rvto_pct=fraction,
        base_prelevements_sociaux=float(arrondi_half_up(base_ps, 0)),
        impot_revenu=float(arrondi_half_up(impot, 0)),
        taux_ps_pct=float(arrondi_half_up(taux_ps, 2)),
        prelevements_sociaux=float(arrondi_half_up(ps, 0)),
        rente_annuelle_nette=float(arrondi_half_up(nette, 0)),
        rente_mensuelle_nette=float(arrondi_half_up(nette / 12.0, 0)),
    )


def regime_au_deces(enveloppe: str, age_au_deces: int | None) -> str:
    """La phrase du régime au décès (aucun montant : les droits se chiffrent sur les parts
    déclarées, au calculateur de la succession)."""
    if enveloppe == "compte_titres":
        return (
            "PER bancaire (compte-titres) : au décès, l'épargne entre dans la succession et "
            "supporte les droits de succession selon le lien avec chaque héritier."
        )
    if age_au_deces is None:
        return (
            "PER assurantiel : au décès, le régime suit l'âge de l'assuré au décès. Avant "
            f"70 ans, prélèvement de l'art. 990 I (abattement de {euro_precis(152_500)} par bénéficiaire) ; "
            f"à partir de 70 ans, droits de succession au-delà de {euro_precis(30_500)} (art. 757 B). Le "
            "conjoint et le partenaire de Pacs sont exonérés."
        )
    if age_au_deces < 70:
        return (
            f"PER assurantiel, décès à {age_au_deces} ans (avant 70 ans) : prélèvement de "
            f"l'art. 990 I du CGI après un abattement de {euro_precis(152_500)} par bénéficiaire ; le "
            "conjoint et le partenaire de Pacs sont exonérés."
        )
    return (
        # LE PER EST TAXÉ SUR SON MONTANT ENTIER, gains compris (art. 757 B, I, al. 2 du CGI),
        # à la différence d'un contrat d'assurance-vie, dont les gains sont exonérés.
        f"PER assurantiel, décès à {age_au_deces} ans (70 ans ou plus) : droits de succession "
        "sur le montant total du contrat, versements et gains, au-delà d'un abattement global "
        f"de {euro_precis(30_500)} (art. 757 B du CGI) ; le conjoint et le partenaire de Pacs sont exonérés."
    )


def simuler_sortie_per(
    *,
    capital: float | None,
    versements_deduits: float | None,
    versements_non_deduits: float | None = None,
    revenu_imposable: float | None,
    nombre_parts: float | None,
    situation: str | None,
    annee_revenus: int | None,
    domicile: str | None = None,
    cas: str | None = None,
    fractionnement_ans: int | None = None,
    taux_conversion_pct: float | None = None,
    age_liquidation: int | None = None,
    part_capital_mixte_pct: float | None = None,
    enveloppe: str | None = None,
    age_au_deces: int | None = None,
    projection: tuple[tuple[int, float, float], ...] = (),
) -> ResultatPerSortie | None:
    """La sortie du PER en capital, en rente et en mixte, ou None.

    `capital` : la valeur du PER à la sortie ; `versements_deduits` et
    `versements_non_deduits` : les versements cumulés de chaque sorte (défaut zéro pour
    les non déduits). Les gains sont la différence, jamais négatifs. `revenu_imposable` :
    celui du foyer l'année de la sortie, HORS PER. La rente se chiffre quand le taux de
    conversion de l'assureur et l'âge à la liquidation sont saisis ; le mixte quand la part
    prise en capital l'est aussi.
    """
    cas = cas or "retraite"
    enveloppe = enveloppe or "assurance"
    if cas not in CAS_SORTIE or enveloppe not in ENVELOPPES_PER:
        return None
    if capital is None or capital <= 0 or versements_deduits is None or versements_deduits < 0:
        return None
    non_deduits = versements_non_deduits or 0.0
    if non_deduits < 0:
        return None
    if revenu_imposable is None or revenu_imposable < 0 or annee_revenus is None or situation is None:
        return None
    if fractionnement_ans is not None and not 1 <= fractionnement_ans <= 30:
        return None
    if part_capital_mixte_pct is not None and not 0 <= part_capital_mixte_pct <= 100:
        return None
    if taux_conversion_pct is not None and taux_conversion_pct <= 0:
        return None
    # Des versements supérieurs au capital : une moins-value. Elle se constate (les
    # gains sont nuls) ; la part au barème reste la part des versements déduits dans le
    # capital, au prorata.
    verses = versements_deduits + non_deduits
    gains = max(0.0, capital - verses)
    if verses > capital and verses > 0:
        deduits = capital * versements_deduits / verses
        non_ded = capital - deduits
    else:
        deduits = versements_deduits
        non_ded = non_deduits
    # LES PRÉLÈVEMENTS SOCIAUX DE LA SORTIE : la sortie est à venir, ses gains supportent les
    # taux DÉJÀ VOTÉS les plus récents, pas ceux de l'année de revenus du barème (2025 :
    # 17,2 % ; 18,6 % depuis le 1er janvier 2026, art. 12 de la LFSS pour 2026). Législation
    # constante = la dernière loi connue.
    annee_ps = max(millesimes_prelevements(), default=annee_revenus)
    taux_ps = taux_prelevements_sociaux(annee_ps, ASSIETTE_PS_GAINS)
    impot_sans = _impot(revenu_imposable, nombre_parts, annee_revenus, situation, domicile)
    if taux_ps is None or impot_sans is None:
        return None
    commun = dict(
        revenu=revenu_imposable, parts=nombre_parts, annee=annee_revenus,
        situation=situation, domicile=domicile, impot_sans=impot_sans,
    )
    commun_rente = dict(commun, annee_ps=annee_ps)
    total = _sortie_capital(
        capital=capital, deduits=deduits, non_deduits=non_ded, gains=gains,
        fractionnement_ans=fractionnement_ans or 1, cas=cas, taux_ps=taux_ps, **commun,
    )
    if total is None:
        return None

    rente = mixte_c = mixte_r = None
    if cas == "retraite" and taux_conversion_pct is not None and age_liquidation is not None:
        rente = _sortie_rente(
            capital=capital, deduits=deduits, non_deduits=non_ded,
            taux_conversion_pct=taux_conversion_pct, age=age_liquidation, **commun_rente,
        )
        if part_capital_mixte_pct is not None and 0 < part_capital_mixte_pct < 100:
            k = part_capital_mixte_pct / 100.0
            mixte_c = _sortie_capital(
                capital=capital * k, deduits=deduits * k, non_deduits=non_ded * k,
                gains=gains * k, fractionnement_ans=fractionnement_ans or 1, cas=cas,
                taux_ps=taux_ps, **commun,
            )
            # La rente du mixte : l'impôt se refait sur le foyer qui perçoit aussi la part
            # au barème du capital l'année où il le prend ; on la chiffre une année pleine
            # SANS le capital (les années suivantes), et c'est dit.
            mixte_r = _sortie_rente(
                capital=capital * (1 - k), deduits=deduits,
                non_deduits=non_ded, taux_conversion_pct=taux_conversion_pct, age=age_liquidation,
                **commun_rente,
            )

    return ResultatPerSortie(
        cas=cas,
        capital=round(capital, 2),
        versements_deduits=round(deduits, 2),
        versements_non_deduits=round(non_ded, 2),
        gains=round(gains, 2),
        annee_revenus=annee_revenus,
        taux_ps_pct=taux_ps,
        revenu_imposable_hors_per=revenu_imposable,
        impot_sans_per=impot_sans,
        capital_total=total,
        rente=rente,
        mixte_part_capital_pct=part_capital_mixte_pct if mixte_c is not None else None,
        mixte_capital=mixte_c,
        mixte_rente=mixte_r,
        enveloppe=enveloppe,
        age_au_deces_regime=regime_au_deces(enveloppe, age_au_deces),
        projection=projection,
    )
