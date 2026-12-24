"""Le même effort d'épargne dans chaque enveloppe : livret, PEA, compte-titres, assurance-vie, PER.
Ce qui reste net au terme, et ce que le PER rend à l'entrée.

Ce module compose des moteurs qui existent ; il ne porte aucun taux d'impôt en propre :
- la croissance : `boite_a_outils.epargne` (versement en début de mois, taux équivalent, frais de
  gestion au douzième), et `boite_a_outils.assurance_vie` pour le contrat ;
- les livrets : leur taux RÉGLEMENTÉ en vigueur (`fiscalite.epargne_reglementee`), supposé
  maintenu sur la durée (hypothèse dite), intérêts exonérés d'impôt et de prélèvements sociaux ;
  leur plafond de versements se signale, il ne se tait pas ;
- le PEA : après cinq ans, gains exonérés d'impôt sur le revenu, prélèvements sociaux seuls (art.
  157, 5° bis du CGI) ; avant, prélèvement forfaitaire de 12,8 % en plus ;
- le compte-titres : gains au prélèvement forfaitaire de 12,8 % et aux prélèvements sociaux des
  revenus du patrimoine, à la sortie ;
- l'assurance-vie : le rachat total au terme, par le moteur du rachat (abattement après huit ans,
  7,5 % sous 150 000 EUR de primes, prélèvements sociaux de l'assurance-vie) ;
- le PER : chaque versement DÉDUIT fait gagner la tranche marginale d'aujourd'hui (un ordre de
  grandeur, le calculateur de la déduction refait l'impôt exact), la sortie en capital impose les
  versements déduits et les gains comme le compte-titres (prélèvement de 12,8 % et prélèvements
  sociaux des placements).

LE PLAFOND DU PER : l'économie n'est jamais « total versé x tranche » sans plafond :
- chaque année ne déduit que dans la limite du plafond (art. 163 quatervicies) : le disponible
  saisi (celui de l'avis, supposé le même chaque année), sinon le plafond des revenus
  professionnels saisis, par LA fonction du calculateur PER (`per_deduction.plafond_deduction`,
  salaires déclarés nets de la déduction de 10 %), sinon le plancher légal de 10 % du PASS de
  l'année précédente (`per_deduction.PASS`), la seule borne vraie sans les revenus ; le reste est
  un versement non déduit, qui ne déduit rien et sort sans impôt sur le revenu.
- foyer de la sortie saisi (revenu imposable hors PER, parts) : la sortie en capital se refait par
  `per_sortie.simuler_sortie_per` (barème, système du quotient, gains) ; sinon la part déduite est
  imposée à la tranche de sortie, hypothèse dite.

LES PLAFONDS DE VERSEMENTS. Chaque enveloppe plafonnée ne reçoit que ce que la loi lui permet :
- le Livret A : un versement ne porte pas le solde au-delà de 22 950 EUR (art. R221-2 du code
  monétaire et financier ; les intérêts capitalisés, eux, peuvent le dépasser) ; le solde déjà sur
  le livret, saisi, réduit la place ; un livret déjà plein sort du tableau ;
- le PEA : 150 000 EUR de versements (art. L221-30 du code monétaire et financier) ; les
  versements déjà faits, saisis, réduisent la place. Le versement mensuel s'arrête quand la place
  est prise ; l'excédent reste hors de l'enveloppe, et se dit. Une enveloppe qui ne reçoit pas
  tout l'effort NE SE CLASSE PAS : elle n'est jamais « le plus net », son net ne porte pas sur le
  même effort.

LÉGISLATION CONSTANTE, RENDEMENTS EN HYPOTHÈSE : rien ici n'est une prévision.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.boite_a_outils.assurance_vie import projeter_assurance_vie
from calculateurs_charlie.boite_a_outils.epargne import projeter_epargne
from calculateurs_charlie.boite_a_outils.montants import eur, pct_fr
from calculateurs_charlie.fiscalite.epargne_reglementee import livret_en_vigueur
from calculateurs_charlie.fiscalite.impot_revenu import millesimes_impot
from calculateurs_charlie.fiscalite.per_deduction import PASS, plafond_deduction
from calculateurs_charlie.fiscalite.per_sortie import ASSIETTE_PS_GAINS, TAUX_PFU_IR_PCT, simuler_sortie_per
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux

PLAFOND_PEA = 150_000.0  # art. L221-30 du code monétaire et financier
DUREE_PEA_ANS = 5


def _placer_sous_plafond(
    capital_initial: float, versement_mensuel: float, taux_annuel_pct: float, duree_ans: int,
    place: float,
) -> tuple[float, float]:
    """(capital au terme, montant placé) quand l'enveloppe ne reçoit que `place` : même
    convention que `epargne` (versement en début de mois, taux mensuel équivalent, sans
    frais), le versement s'arrêtant quand la place est prise."""
    i = (1.0 + taux_annuel_pct / 100.0) ** (1.0 / 12.0) - 1.0
    verse = min(capital_initial, place)
    capital = verse
    for _ in range(12 * duree_ans):
        v = min(versement_mensuel, max(0.0, place - verse))
        verse += v
        capital = (capital + v) * (1.0 + i)
    return capital, verse


@dataclass(frozen=True)
class LigneEnveloppe:
    cle: str
    libelle: str
    verse: float
    capital_terme: float
    gains: float
    fiscalite_sortie: float
    net_terme: float
    economie_entree: float
    net_avec_economie: float
    net_reel: float | None
    taux_pct: float | None  # le taux réglementé d'un livret, sinon None
    note: str  # ce que la ligne suppose, en une phrase
    # L'effort que le plafond légal laisse hors de l'enveloppe : non nul, la ligne ne se classe
    # pas.
    hors_plafond: float = 0.0


@dataclass(frozen=True)
class ResultatEnveloppes:
    capital_initial: float
    versement_mensuel: float
    duree_ans: int
    rendement_pct: float
    annee: int
    total_verse: float
    lignes: tuple[LigneEnveloppe, ...]
    meilleure: str
    avertissements: tuple[str, ...]
    inflation_pct: float | None
    tmi_pct: float | None
    tmi_retraite_pct: float | None
    # Le plafond de déduction du PER retenu par an, celui du calculateur PER.
    plafond_per_annuel: float | None = None


def comparer_enveloppes(
    *,
    capital_initial: float | None,
    versement_mensuel: float | None,
    duree_ans: int | None,
    rendement_pct: float | None,
    annee: int | None,
    jour_livrets=None,
    rendement_fonds_euros_pct: float | None = None,
    frais_gestion_pct: float | None = None,
    tmi_pct: float | None = None,
    tmi_retraite_pct: float | None = None,
    couple: bool = False,
    inflation_pct: float | None = None,
    plafond_per: float | None = None,
    revenu_imposable_sortie: float | None = None,
    nombre_parts_sortie: float | None = None,
    solde_livret_a: float | None = None,
    verse_pea: float | None = None,
    statut_per: str | None = None,
    revenus_professionnels: float | None = None,
) -> ResultatEnveloppes | None:
    """La comparaison, ou None si l'essentiel manque. `jour_livrets` : la date à laquelle lire les
    taux réglementés ; `annee` : la législation. `plafond_per` : le disponible de déduction d'une
    année (vide : le plancher légal) ; `revenu_imposable_sortie` et `nombre_parts_sortie` : le
    foyer l'année de la sortie, hors PER (vide : la sortie à la tranche de sortie).
    `solde_livret_a` et `verse_pea` : ce qui est déjà sur le Livret A et déjà versé sur le PEA
    (vide : rien). `statut_per` (« salarie » par défaut, « tns ») et `revenus_professionnels` :
    ceux du calculateur PER, qui chiffrent le plafond quand le disponible n'est pas saisi.
    """
    capital_initial = capital_initial or 0.0
    versement_mensuel = versement_mensuel or 0.0
    if duree_ans is None or duree_ans <= 0 or rendement_pct is None or annee is None:
        return None
    if capital_initial < 0 or versement_mensuel < 0 or (capital_initial == 0 and versement_mensuel == 0):
        return None
    if inflation_pct is not None and inflation_pct <= -100:
        return None
    if (solde_livret_a or 0) < 0 or (verse_pea or 0) < 0:
        return None
    fg = frais_gestion_pct or 0.0
    if not 0 <= fg < 100:
        return None
    ps_placement = taux_prelevements_sociaux(annee, ASSIETTE_PS_GAINS)
    ps_patrimoine = taux_prelevements_sociaux(annee, "patrimoine")
    if ps_placement is None or ps_patrimoine is None:
        return None
    total_verse = capital_initial + versement_mensuel * 12 * duree_ans
    deflateur = (1.0 + inflation_pct / 100.0) ** duree_ans if inflation_pct is not None else None
    avertissements: list[str] = []
    lignes: list[LigneEnveloppe] = []
    plafond_retenu: float | None = None

    def ajouter(cle, libelle, capital, fisc, economie=0.0, taux=None, note="", verse=None):
        net = capital - fisc
        verse = total_verse if verse is None else verse
        lignes.append(
            LigneEnveloppe(
                cle=cle, libelle=libelle, verse=round(verse, 2),
                capital_terme=round(capital, 2), gains=round(capital - verse, 2),
                fiscalite_sortie=round(fisc, 2), net_terme=round(net, 2),
                economie_entree=round(economie, 2), net_avec_economie=round(net + economie, 2),
                net_reel=round((net + economie) / deflateur, 2) if deflateur else None,
                taux_pct=taux, note=note, hors_plafond=round(max(0.0, total_verse - verse), 2),
            )
        )

    # Le Livret A, au taux en vigueur (le LDDS a le même taux ; le LEP, sous conditions
    # de ressources, ne se compare pas d'office).
    for cle in ("livret_a",):
        livret = livret_en_vigueur(cle, jour_livrets)
        if livret is None:
            continue
        deja = solde_livret_a or 0.0
        place = max(0.0, livret.plafond - deja)
        deja_mot = f", {eur(deja)} déjà sur le livret" if deja > 0 else ""
        if place <= 0.005:
            avertissements.append(
                f"{livret.libelle} : déjà au plafond de {eur(livret.plafond)}{deja_mot} ; "
                "rien ne s'y place, il sort de la comparaison."
            )
            continue
        if total_verse > place + 0.005:
            capital, verse = _placer_sous_plafond(
                capital_initial, versement_mensuel, livret.taux_pct, duree_ans, place
            )
            avertissements.append(
                f"{livret.libelle} : {eur(verse)} placés au plus (plafond de "
                f"{eur(livret.plafond)}{deja_mot}) ; {eur(total_verse - verse)} restent hors "
                "du livret, il ne se classe pas."
            )
        else:
            r = projeter_epargne(
                capital_initial=capital_initial, versement_mensuel=versement_mensuel,
                taux_annuel_pct=livret.taux_pct, duree_ans=duree_ans,
            )
            if r is None:
                return None
            capital, verse = r.capital_final, total_verse
        ajouter(
            cle, livret.libelle, capital, 0.0, taux=livret.taux_pct, verse=verse,
            note=f"Taux réglementé de {pct_fr(livret.taux_pct)} en vigueur depuis le "
            f"{livret.depuis.strftime('%d/%m/%Y')}, supposé maintenu (le LDDS a le même) ; "
            "intérêts exonérés d'impôt et de prélèvements sociaux.",
        )

    marche = projeter_epargne(
        capital_initial=capital_initial, versement_mensuel=versement_mensuel,
        taux_annuel_pct=rendement_pct, duree_ans=duree_ans,
    )
    if marche is None:
        return None
    gains = max(0.0, marche.capital_final - total_verse)
    # Le PEA, dans son plafond de versements.
    place_pea = max(0.0, PLAFOND_PEA - (verse_pea or 0.0))
    capital_pea, verse_au_pea = marche.capital_final, total_verse
    deja_mot = f", {eur(verse_pea)} déjà versés" if verse_pea else ""
    if place_pea <= 0.005:
        verse_au_pea = 0.0
        avertissements.append(
            f"PEA : déjà au plafond de {eur(PLAFOND_PEA)}{deja_mot} ; rien ne s'y verse, il "
            "sort de la comparaison."
        )
    elif total_verse > place_pea + 0.005:
        capital_pea, verse_au_pea = _placer_sous_plafond(
            capital_initial, versement_mensuel, rendement_pct, duree_ans, place_pea
        )
        avertissements.append(
            f"PEA : {eur(verse_au_pea)} versés au plus (plafond de {eur(PLAFOND_PEA)}"
            f"{deja_mot}) ; {eur(total_verse - verse_au_pea)} restent hors du PEA, il ne se "
            "classe pas."
        )
    gains_pea = max(0.0, capital_pea - verse_au_pea)
    if duree_ans >= DUREE_PEA_ANS:
        fisc_pea = gains_pea * ps_placement / 100.0
        note_pea = "Plus de cinq ans : gains exonérés d'impôt, prélèvements sociaux seuls."
    else:
        fisc_pea = gains_pea * (TAUX_PFU_IR_PCT + ps_placement) / 100.0
        note_pea = "Moins de cinq ans : prélèvement de 12,8 % et prélèvements sociaux."
    if verse_au_pea > 0.005:
        ajouter("pea", "PEA", capital_pea, fisc_pea, note=note_pea, verse=verse_au_pea)
    # Le compte-titres.
    ajouter(
        "compte_titres", "Compte-titres", marche.capital_final,
        gains * (TAUX_PFU_IR_PCT + ps_patrimoine) / 100.0,
        note="Gains au prélèvement de 12,8 % et aux prélèvements sociaux, à la sortie.",
    )
    # L'assurance-vie, par le moteur du contrat et du rachat.
    en_euros = rendement_fonds_euros_pct is not None
    av = projeter_assurance_vie(
        valeur_initiale=capital_initial, duree_ans=duree_ans, annee_depart=annee,
        rendement_fonds_euros_pct=rendement_fonds_euros_pct if en_euros else None,
        rendement_unites_compte_pct=None if en_euros else rendement_pct,
        part_unites_compte_pct=0.0 if en_euros else 100.0,
        versement_mensuel=versement_mensuel,
        frais_gestion_fonds_euros_pct=fg if en_euros else None,
        frais_gestion_unites_compte_pct=None if en_euros else fg,
        couple=couple,
    )
    if av is None:
        return None
    fisc_av = av.rachat_total.imposition_retenue if av.rachat_total is not None else 0.0
    ps_fil = av.total_prelevements_fil_de_l_eau
    ajouter(
        "assurance_vie", "Assurance-vie", av.valeur_finale, fisc_av,
        note=("Fonds en euros" if en_euros else "Unités de compte")
        + (", frais de gestion déduits" if fg else "")
        + (f", {eur(ps_fil)} de prélèvements sociaux déjà prélevés au fil de l'eau" if ps_fil > 0 else "")
        + " ; rachat total au terme"
        + (", abattement après huit ans." if duree_ans >= 8 else ", avant huit ans."),
    )
    # Le PER.
    per = projeter_epargne(
        capital_initial=capital_initial, versement_mensuel=versement_mensuel,
        taux_annuel_pct=rendement_pct, duree_ans=duree_ans, frais_gestion_pct=fg,
    )
    if per is None:
        return None
    gains_per = max(0.0, per.capital_final - total_verse)
    tmi_sortie = tmi_retraite_pct if tmi_retraite_pct is not None else tmi_pct
    if tmi_pct is not None and tmi_sortie is not None:
        # Le plafond d'une année (voir l'en-tête) : la première porte le capital de départ.
        statut = statut_per or "salarie"
        calcule = None
        if revenus_professionnels is not None:
            # La fonction du calculateur PER, avec ses options : les salaires d'un salarié sont
            # des salaires DÉCLARÉS, la déduction de 10 % en moins.
            calcule = plafond_deduction(
                statut=statut,
                revenus_professionnels=revenus_professionnels,
                annee_revenus=annee,
                avant_frais_professionnels=statut == "salarie",
            )
        if plafond_per is not None and plafond_per >= 0:
            plafond, origine = plafond_per, "le disponible de l'avis"
        elif calcule is not None:
            plafond = calcule
            origine = (
                "10 % des salaires de l'année précédente, nets de la déduction de 10 %"
                if statut == "salarie"
                else "10 % du bénéfice et 15 % de sa part entre 1 et 8 PASS"
            )
        else:
            pass_ref = PASS.get(annee - 1, PASS[max(PASS)])
            plafond = 0.10 * pass_ref
            origine = "le plancher légal de 10 % du PASS"
        plafond_retenu = round(plafond, 2)
        annuel = versement_mensuel * 12
        deduits = min(capital_initial + annuel, plafond) + (duree_ans - 1) * min(annuel, plafond)
        non_deduits = max(0.0, total_verse - deduits)
        economie = deduits * tmi_pct / 100.0
        if non_deduits > 0.005:
            avertissements.append(
                f"PER : {eur(non_deduits)} de versements dépassent le plafond de déduction "
                f"de {eur(plafond)} par an ({origine}) ; ils ne déduisent rien et sortent "
                "sans impôt sur le revenu."
            )
        sortie = None
        if revenu_imposable_sortie is not None and revenu_imposable_sortie >= 0:
            parts = nombre_parts_sortie if nombre_parts_sortie and nombre_parts_sortie > 0 else (2.0 if couple else 1.0)
            # Le barème de l'année, sinon le plus récent chargé (législation constante).
            millesimes = millesimes_impot()
            bareme = annee if annee in millesimes else (max(millesimes) if millesimes else annee)
            sortie = simuler_sortie_per(
                capital=per.capital_final, versements_deduits=deduits,
                versements_non_deduits=non_deduits, revenu_imposable=revenu_imposable_sortie,
                nombre_parts=parts, situation="couple" if couple else "celibataire",
                annee_revenus=bareme,
            )
            if sortie is None or sortie.capital_total is None:
                avertissements.append(
                    "PER : la sortie ne se refait pas sur le foyer saisi ; elle est chiffrée "
                    "à la tranche de sortie."
                )
        if sortie is not None and sortie.capital_total is not None:
            fisc_per = sortie.capital_total.imposition
            note_sortie = (
                f"sortie en capital refaite sur le foyer ({eur(revenu_imposable_sortie)} de "
                f"revenu imposable hors PER, {f'{parts:g}'.replace('.', ',')} part(s), "
                f"barème {bareme}), système du quotient compris"
            )
        else:
            # Une moins-value réduit la part déduite au prorata (comme `per_sortie`).
            part_deduite = deduits if per.capital_final >= total_verse else (
                per.capital_final * deduits / total_verse if total_verse else 0.0
            )
            fisc_per = (
                part_deduite * tmi_sortie / 100.0
                + gains_per * (TAUX_PFU_IR_PCT + ps_placement) / 100.0
            )
            note_sortie = (
                f"versements déduits imposés à {pct_fr(tmi_sortie)} à la sortie en capital "
                "(à la tranche, sans le système du quotient)"
            )
        ajouter(
            "per", "PER (versements déduits)", per.capital_final, fisc_per, economie=economie,
            note=f"{eur(deduits)} déduits sur {eur(total_verse)} versés (plafond de "
            f"{eur(plafond)} par an, {origine}), économie à {pct_fr(tmi_pct)} à l'entrée ; "
            f"{note_sortie} ; gains au prélèvement de 12,8 % et aux prélèvements sociaux.",
        )
    else:
        avertissements.append(
            "PER : la tranche marginale manque ; sans elle, ni l'économie d'entrée ni "
            "l'impôt de sortie ne se chiffrent."
        )

    # Seules les enveloppes qui reçoivent tout l'effort se classent (voir l'en-tête) ; le
    # compte-titres et l'assurance-vie, sans plafond, sont toujours du nombre.
    meilleure = max((l for l in lignes if l.hors_plafond <= 0.005), key=lambda l: l.net_avec_economie)
    return ResultatEnveloppes(
        capital_initial=round(capital_initial, 2),
        versement_mensuel=round(versement_mensuel, 2),
        duree_ans=duree_ans,
        rendement_pct=rendement_pct,
        annee=annee,
        total_verse=round(total_verse, 2),
        lignes=tuple(lignes),
        meilleure=meilleure.cle,
        avertissements=tuple(avertissements),
        inflation_pct=inflation_pct,
        tmi_pct=tmi_pct,
        tmi_retraite_pct=tmi_retraite_pct,
        plafond_per_annuel=plafond_retenu,
    )
