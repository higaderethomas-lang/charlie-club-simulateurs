"""L'immobilier : l'impôt sur les loyers, la revente, les crédits et leur assurance."""

from __future__ import annotations

from datetime import date

from calculateurs_charlie.boite_a_outils.amortissement import mensualite_annuite
from calculateurs_charlie.boite_a_outils.taux_usure import (
    IMMO_FIXE_10_20,
    IMMO_FIXE_20_PLUS,
    IMMO_FIXE_MOINS_10,
    seuil_usure,
)
from calculateurs_charlie.fiscalite.epargne_reglementee import livret_en_vigueur
from calculateurs_charlie.fiscalite.lmnp import amortissement_admis
from calculateurs_charlie.fiscalite.lmnp_amortissement import COMPOSANTS, PART_TERRAIN_PCT
from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements, taux_prelevements_sociaux
from calculateurs_charlie.fiscalite.revenus_fonciers import PLAFOND_DEFICIT_GLOBAL

from ..elements import MEUBLEE, NUE, PRINCIPALE, SECONDAIRE, Element
from .socle import (
    ANS_AVANT_UNE_ECHEANCE, ENJEU_MINIMAL, MOIS_DE_PRECAUTION, Effets, Manque, Non, Recherche, Solution, anniversaire,
    eur, euros, kpi, pct, regle,
)

THEME = "Immobilier"
_BIENS = "Quels biens possédez-vous : valeur, date et prix d'achat, loyers et charges ?"
_CREDITS = "Quels crédits remboursez-vous : capital restant, taux, mensualité et date de fin ?"
# La part du prix amortie la première année d'une location meublée au réel.
AMORTISSEMENT_PCT = (1 - PART_TERRAIN_PCT / 100) * sum(part / duree for _, part, duree in COMPOSANTS)


def _meuble_au_reel(r: Recherche, biens: list[Element]) -> tuple[dict, float, str]:
    """(réponses du calculateur, amortissement admis, ce qui est supposé) pour ces biens loués meublés."""
    prix, annee = sum(b.montant("prix_achat") or b.total for b in biens), _annee_de_vente(r)
    amorti, valeur = round(prix * AMORTISSEMENT_PCT / 100), round(prix * (1 - PART_TERRAIN_PCT / 100))
    admis = amortissement_admis(amorti, annee, base=valeur)
    suppose = f"Amortissement estimé à {eur(admis)} par an, à confirmer par un comptable."
    if admis < amorti:
        suppose += " C'est la limite fixée depuis 2027 : 2,5 % de la valeur hors terrain et 10 000 € par an pour tout le foyer."
    return {"amortissement_declare": amorti, "valeur_hors_terrain": valeur, "annee_revenus": annee}, admis, suppose


def _loues(r: Recherche, *usages: str) -> list[Element]:
    """Les biens loués dont on connaît les loyers."""
    if not r.biens():
        if r.foyer.montant("patrimoine_immobilier") <= 0 and r.foyer.montant("revenu_foncier_net") <= 0:
            raise Non("Le foyer n'a pas d'immobilier.")
        raise Manque("bien", _BIENS)
    loues = r.biens(*usages)
    if not loues:
        raise Non("Aucun bien n'est loué de cette façon.")
    connus = [b for b in loues if b.montant("loyers") > 0]
    if not connus:
        raise Manque("bien", "Quels loyers et quelles charges pour chaque bien loué ?")
    return connus


def _tranche(r: Recherche) -> str:
    if not r.foyer.connait("tmi") and r.tranche == 0:
        raise Manque("tmi", "Quelle est votre tranche marginale d'imposition ?")
    return str(r.tranche)


@regle("foncier", THEME, "Alléger l'impôt sur les loyers", pour="impots revenus", facilite=2,
       principe="Les revenus fonciers supportent le barème de l'impôt et les prélèvements sociaux.",
       source="articles 28 à 33 du code général des impôts")
def _foncier(r: Recherche):
    foncier, valeurs = r.foyer.montant("revenu_foncier_net"), r.reprises("impot_revenu")
    if foncier <= 0:
        raise Non("La fiche ne montre pas de revenus fonciers.")
    imposable = r.declaration()["revenu_imposable"]
    taux = taux_prelevements_sociaux(valeurs.get("annee_revenus"), "revenus_fonciers")
    if taux is None or imposable < foncier:
        raise Non("Les revenus fonciers dépassent le revenu imposable : l'avis est à revoir.")
    avec, sans = (
        euros(kpi(r.calculer("impot_revenu", {**valeurs, "revenu_imposable": base}), "Impôt au barème"))
        for base in (imposable, imposable - foncier))
    cout = avec - sans + foncier * taux / 100
    if cout < ENJEU_MINIMAL:
        raise Non("Les loyers sont peu imposés.")
    yield r.piste(
        "revenus_fonciers", enjeu=cout, mesure="capital", legende="d'impôt et de prélèvements par an sur les loyers",
        constat=f"Les {eur(foncier)} de revenus fonciers nets sont imposés avec les autres revenus. Le choix "
                "entre micro et réel, des travaux ou la location meublée peuvent changer ce montant.",
        suppose=[f"Prélèvements sociaux de {pct(taux)}, sans compter la part de CSG déductible."],
        questions=[None if r.biens(NUE) else "Quels sont vos loyers et vos charges, bien par bien ?",
                   "Déclarez-vous au micro-foncier ou au réel ?", "Des travaux sont-ils prévus ?"])


@regle("regime_foncier", THEME, "Choisir le bon régime pour la location nue", pour="impots revenus", facilite=3,
       principe="Jusqu'à 15 000 € de loyers, on choisit entre un abattement de 30 % et la déduction des charges réelles.",
       source="article 32 du code général des impôts")
def _regime_foncier(r: Recherche):
    biens = _loues(r, NUE)
    if any(b.lire("charges") is None for b in biens):
        raise Manque("bien", "Quelles charges payez-vous pour chaque bien loué, intérêts du crédit compris ?")
    loyers, charges = sum(b.montant("loyers") for b in biens), sum(b.montant("charges") for b in biens)
    ajouts = {"loyers_annuels": loyers, "charges_reelles": charges, "tmi_pct": _tranche(r)}
    sortie = r.calculer("revenus_fonciers", {**r.reprises("revenus_fonciers"), **ajouts})
    ecart = euros(kpi(sortie, "Écart annuel"))
    if ecart < 100:
        raise Non("Un seul régime est possible, ou les deux donnent presque le même impôt.")
    micro, reel = euros(kpi(sortie, "Au micro-foncier")), euros(kpi(sortie, "Au réel"))
    mieux = "réel" if reel < micro else "micro-foncier"
    yield r.piste(
        "revenus_fonciers", ajouts=ajouts, enjeu=ecart, kpi="Écart annuel", legende="d'impôt en moins par an",
        titre=f"Louer en nu : préférer le {mieux}",
        constat=f"Pour {eur(loyers)} de loyers et {eur(charges)} de charges, l'impôt est de {eur(micro)} au micro-foncier et "
                f"de {eur(reel)} au réel.",
        suppose=["Le foyer n'est pas déjà dans le régime le plus favorable.", "Le réel engage pour trois ans."],
        questions=["Quel régime avez-vous déclaré l'an dernier ?"],
        solutions=[Solution(nom=f"Passer au {mieux}", gain=ecart, delai="Prochaine déclaration", niveau=1,
                            attention="Le choix du réel vaut trois ans." if mieux == "réel" else "Un déficit en cours de report se perd.",
                            effets=Effets(impot_an=ecart))])


@regle("deficit_foncier", THEME, "Profiter des travaux pour effacer l'impôt sur les loyers", pour="impots",
       facilite=2, mesure="une_fois",
       principe="Au réel, les travaux d'entretien se déduisent des loyers, puis du revenu global jusqu'à 10 700 € par an.",
       source="article 156, I, 3° du code général des impôts")
def _deficit_foncier(r: Recherche):
    biens = _loues(r, NUE)
    travaux = sum(b.montant("travaux") for b in biens)
    if travaux <= 0:
        raise Non("Aucuns travaux ne sont prévus dans un bien loué nu.")
    loyers, charges = sum(b.montant("loyers") for b in biens), sum(b.montant("charges") for b in biens)
    taux = (taux_prelevements_sociaux(r.declaration()["annee_revenus"], "revenus_fonciers") or 0) / 100
    net = max(0.0, loyers - charges)
    efface = min(travaux, net)
    global_ = min(travaux - efface, PLAFOND_DEFICIT_GLOBAL)
    gain = r.economie(efface + global_) + efface * taux
    if gain < ENJEU_MINIMAL:
        raise Non("Les travaux prévus ne réduiraient presque pas l'impôt.")
    reste = travaux - efface - global_
    yield r.piste(
        "revenus_fonciers", ajouts={"loyers_annuels": loyers, "charges_reelles": charges + travaux, "tmi_pct": _tranche(r)},
        enjeu=gain, legende="d'impôt en moins l'année des travaux",
        constat=f"{eur(travaux)} de travaux effacent {eur(efface)} de loyers imposables"
                + (f", puis {eur(global_)} du revenu global." if global_ else ".")
                + (f" Il reste {eur(reste)} à reporter sur les loyers des dix années suivantes." if reste > 0 else ""),
        suppose=["Entretien, réparation ou amélioration, pas de construction ni d'agrandissement.",
                 "Le déficit ne vient pas des intérêts d'emprunt.", "Le bien reste loué trois ans."],
        questions=["Avez-vous des devis ?", "Les travaux améliorent-ils la performance énergétique ?"],
        solutions=[Solution(nom="Faire les travaux et déclarer au réel", gain=gain, mobilise=travaux, bloque="Oui, dans le bien",
                            risque="Moyen", reversible=False, delai="Payer avant le 31 décembre", niveau=2,
                            attention="Le gain ne rembourse qu'une partie des travaux.", effets=Effets(gain_unique=gain))])


@regle("meuble", THEME, "Comparer avec la location meublée", pour="impots revenus", facilite=1,
       principe="En meublé, l'amortissement du bien réduit le loyer imposable au régime réel, dans une limite annuelle depuis 2027.",
       source="articles 39 C et 50-0 du code général des impôts ; loi n° 2026-1330 de finances pour 2027, article 17", annee=2027)
def _meuble(r: Recherche):
    tranche = _tranche(r)
    # Un bien à la fois : celui qui y gagne le plus.
    essais = []
    for b in _loues(r, NUE):
        if b.lire("charges") is None:
            continue
        loyers, charges = b.montant("loyers"), b.montant("charges")
        reponses, _, suppose = _meuble_au_reel(r, [b])
        nu = r.calculer("revenus_fonciers", {**r.reprises("revenus_fonciers"), "loyers_annuels": loyers,
                                             "charges_reelles": charges, "tmi_pct": tranche})
        ajouts = {"recettes_annuelles": loyers, "charges_reelles": charges, "tmi_pct": tranche, **reponses}
        meuble = r.calculer("lmnp", {**r.reprises("lmnp"), **ajouts})
        if nu is None or meuble is None:
            continue
        micro = euros(kpi(nu, "Au micro-foncier"))
        cout_nu = min(x for x in (micro or 1e12, euros(kpi(nu, "Au réel"))))
        micro_bic, reel = euros(kpi(meuble, "Au micro-BIC")), euros(kpi(meuble, "Au réel"))
        essais.append((cout_nu - min(reel, micro_bic or 1e12), b, ajouts, cout_nu, micro_bic, reel, suppose))
    if not essais:
        raise Manque("bien", "Quelles charges payez-vous pour chaque bien loué, intérêts du crédit compris ?")
    gain, bien, ajouts, cout_nu, micro_bic, reel, suppose = max(essais, key=lambda e: e[0])
    if gain < ENJEU_MINIMAL:
        raise Non("Louer en meublé ne réduirait presque pas l'impôt.")
    yield r.piste(
        "lmnp", ajouts=ajouts, enjeu=gain, legende="d'impôt en moins par an, à loyer égal",
        constat=f"{bien.nom} : {eur(cout_nu)} d'impôt et de prélèvements par an en location nue, {eur(reel)} en meublé au réel.",
        suppose=["Même loyer et mêmes charges.", suppose,
                 "Le mobilier et les frais de comptable ne sont pas comptés."],
        questions=["Le règlement de copropriété et la commune autorisent-ils le meublé ?", "Le bail en cours se termine quand ?"],
        solutions=[
            Solution(nom="Meublé au forfait (micro-BIC)", gain=max(0, cout_nu - micro_bic), delai="À la fin du bail", niveau=1,
                     attention="Aucune comptabilité, mais aucune charge déduite.", risque="Moyen",
                     effets=Effets(impot_an=max(0, cout_nu - micro_bic))),
            Solution(nom="Meublé au réel", gain=max(0, cout_nu - reel), delai="À la fin du bail", risque="Moyen", niveau=2,
                     attention="Les amortissements déduits augmentent la plus-value imposable à la revente.",
                     effets=Effets(impot_an=max(0, cout_nu - reel)))])


@regle("regime_meuble", THEME, "Choisir le bon régime pour la location meublée", pour="impots revenus", facilite=2,
       principe="En meublé, on choisit entre un abattement forfaitaire et le réel, avec amortissement du bien.",
       source="article 50-0 du code général des impôts ; loi n° 2026-1330 de finances pour 2027, article 17", annee=2027)
def _regime_meuble(r: Recherche):
    biens = _loues(r, MEUBLEE)
    if any(b.lire("charges") is None for b in biens):
        raise Manque("bien", "Quelles charges payez-vous pour chaque bien loué, intérêts du crédit compris ?")
    reponses, _, suppose = _meuble_au_reel(r, biens)
    ajouts = {"recettes_annuelles": sum(b.montant("loyers") for b in biens),
              "charges_reelles": sum(b.montant("charges") for b in biens), "tmi_pct": _tranche(r), **reponses}
    sortie = r.calculer("lmnp", {**r.reprises("lmnp"), **ajouts})
    micro, reel, ecart = (euros(kpi(sortie, c)) for c in ("Au micro-BIC", "Au réel", "Écart annuel"))
    if ecart < 100:
        raise Non("Un seul régime est possible, ou les deux donnent presque le même impôt.")
    mieux = "réel" if reel < micro else "micro-BIC"
    yield r.piste(
        "lmnp", ajouts=ajouts, enjeu=ecart, kpi="Écart annuel", legende="d'impôt en moins par an",
        titre=f"Louer en meublé : préférer le {mieux}",
        constat=f"L'impôt est de {eur(micro)} au micro-BIC et de {eur(reel)} au réel.",
        suppose=[suppose,
                 "Le foyer n'est pas déjà dans le régime le plus favorable."],
        questions=["Quel régime avez-vous déclaré l'an dernier ?", "S'agit-il d'une location de courte durée ?"],
        solutions=[Solution(nom=f"Passer au {mieux}", gain=ecart, delai="Option à prendre avec la déclaration", niveau=1,
                            attention="Les amortissements déduits augmentent la plus-value à la revente." if mieux == "réel" else "",
                            effets=Effets(impot_an=ecart))])


def _annee_de_vente(r: Recherche) -> int:
    """L'année en cours, ou la dernière dont les taux sont chargés."""
    return min(r.jour.year, max(millesimes_prelevements()))


@regle("vendre_ou_garder", THEME, "Vendre ou garder ce bien", pour="revenus epargner", facilite=1, mesure="aucune",
       principe="Un bien loué se juge sur ce qu'il laisse après charges et impôt, rapporté à sa valeur.",
       source="article 150 U du code général des impôts")
def _vendre_ou_garder(r: Recherche):
    livret = livret_en_vigueur("livret_a", r.jour)
    tranche = int(_tranche(r))
    taux = (tranche + (taux_prelevements_sociaux(max(2025, r.jour.year - 1), "revenus_fonciers") or 17.2)) / 100
    trouve = False
    for rang, b in enumerate(_loues(r, NUE, MEUBLEE)):
        if b.total <= 0 or b.lire("charges") is None:
            continue
        brut = b.montant("loyers") - b.montant("charges")
        net = brut - max(0, brut) * taux
        rendement = 100 * net / b.total
        if livret is None or rendement >= livret.taux_pct:
            continue
        trouve = True
        ans, prix = r.ans(b, "achat"), b.montant("prix_achat")
        vente = {"prix_vente": b.total, "prix_achat": prix, "duree_detention_ans": ans, "forfait_frais_acquisition": True,
                 "annee_cession": _annee_de_vente(r)}
        sortie = r.calculer("plus_value_immobiliere", vente) if ans is not None and prix else None
        impot = euros(kpi(sortie, "Imposition totale"))
        yield r.piste(
            "plus_value_immobiliere", cle=f"vendre_{b.id[:8]}" if rang else "vendre_ou_garder",
            ajouts={k: v for k, v in vente.items() if v}, titre=f"Vendre ou garder : {b.nom}", chiffre=pct(rendement),
            legende="de rendement net par an, après charges et impôt",
            constat=f"Ce bien de {eur(b.total)} laisse {eur(net)} par an. Le Livret A rapporte {pct(livret.taux_pct)} net."
                    + (f" La vente coûterait {eur(impot)} d'impôt sur la plus-value." if sortie else ""),
            suppose=["La hausse possible du bien et l'effet du crédit ne sont pas comptés."],
            questions=["Tenez-vous à garder ce bien dans la famille ?", "Le loyer est-il au prix du marché ?",
                       "Quelle est la classe énergétique du logement ?"])
    if not trouve:
        raise Non("Chaque bien loué rapporte plus que le Livret A, après charges et impôt.")


@regle("plus_value_patience", THEME, "Attendre pour vendre", pour="impots", facilite=3, mesure="une_fois",
       principe="La plus-value est exonérée d'impôt après 22 ans, et de prélèvements sociaux après 30 ans.",
       source="article 150 VC du code général des impôts")
def _plus_value_patience(r: Recherche):
    biens = [b for b in r.biens() if b.lire("usage") not in (PRINCIPALE, None) and b.jour("achat") and b.montant("prix_achat")]
    if not biens:
        if r.biens(SECONDAIRE, NUE, MEUBLEE):
            raise Manque("bien", "À quelle date et à quel prix avez-vous acheté chaque bien ?")
        raise Non("Aucun bien hors résidence principale n'est décrit.")
    trouve = False
    for b in biens:
        ans = r.ans(b, "achat")
        seuil = next((s for s in (22, 30) if 0 < s - ans <= ANS_AVANT_UNE_ECHEANCE), None)
        if seuil is None or b.total <= b.montant("prix_achat"):
            continue
        vente = {"prix_vente": b.total, "prix_achat": b.montant("prix_achat"), "forfait_frais_acquisition": True,
                 "annee_cession": _annee_de_vente(r)}
        avant, apres = (euros(kpi(r.calculer("plus_value_immobiliere", {**vente, "duree_detention_ans": a}), "Imposition totale"))
                        for a in (ans, seuil))
        if avant - apres < ENJEU_MINIMAL:
            continue
        trouve = True
        yield r.piste(
            "plus_value_immobiliere", cle=f"plus_value_{seuil}_{b.id[:8]}", ajouts={**vente, "duree_detention_ans": ans},
            enjeu=avant - apres, titre=f"Attendre les {seuil} ans avant de vendre : {b.nom}",
            legende="d'impôt en moins en attendant", echeance=anniversaire(b.jour("achat"), seuil),
            constat=f"Acheté il y a {ans} ans, ce bien paierait {eur(avant)} à la vente aujourd'hui et {eur(apres)} après {seuil} ans.",
            suppose=["Le même prix de vente et les taux d'aujourd'hui, avec le forfait de 7,5 % de frais d'achat.",
                     "Des travaux, ou leur forfait de 15 % après cinq ans, réduiraient encore l'impôt."],
            questions=["Une vente est-elle envisagée ?"])
    if not trouve:
        raise Non("Aucun bien n'approche des 22 ou 30 ans de détention.")


@regle("societe_is", THEME, "Loger un prochain investissement dans une société", pour="impots epargner", facilite=1,
       principe="Une société civile à l'impôt sur les sociétés amortit le bien et paie 15 % puis 25 % sur son résultat.",
       source="articles 206, 3 et 219 du code général des impôts")
def _societe_is(r: Recherche):
    tranche = int(_tranche(r))
    if tranche < 41:
        raise Non("La tranche du foyer est trop basse pour que la société soit intéressante.")
    biens = _loues(r, NUE)
    loyers, charges = sum(b.montant("loyers") for b in biens), sum(b.montant("charges") for b in biens)
    amorti = round(sum((b.montant("prix_achat") or b.total) for b in biens) * AMORTISSEMENT_PCT / 100)
    ajouts = {"loyers_annuels": loyers, "charges": charges, "amortissement": amorti, "tmi_pct": str(tranche),
              "part_distribuee_pct": 0, "annee": _annee_de_vente(r)}
    sortie = r.calculer("societe_civile", ajouts)
    ecart = euros(kpi(sortie, "Net à l'impôt sur les sociétés")) - euros(kpi(sortie, "Net à l'impôt sur le revenu"))
    if ecart < 1000:
        raise Non("L'écart avec l'impôt sur les sociétés est trop faible.")
    yield r.piste(
        "societe_civile", ajouts=ajouts, enjeu=ecart, mesure="aucune", chiffre=eur(ecart),
        legende="d'écart par an, tant que l'argent reste dans la société",
        constat="Avec les loyers actuels, une société à l'impôt sur les sociétés garderait plus chaque année. Sortir l'argent, "
                "ou vendre le bien, coûte ensuite plus cher.",
        suppose=["Aucun loyer n'est distribué.", "Un nouvel achat : apporter un bien déjà détenu peut déclencher des impôts."],
        questions=["Avez-vous besoin des loyers pour vivre ?", "Pensez-vous acheter un autre bien ?"])


# --- Les crédits


def _credits(r: Recherche) -> list[Element]:
    credits = r.elements("credit")
    if not credits:
        if r.foyer.montant("dettes") <= 0:
            raise Non("Le foyer n'a pas de crédit.")
        raise Manque("credit", _CREDITS)
    return credits


def _mois_restants(r: Recherche, c: Element) -> int | None:
    fin = c.jour("fin")
    return None if fin is None else max(0, (fin.year - r.jour.year) * 12 + fin.month - r.jour.month)


@regle("renegocier", THEME, "Renégocier le crédit", pour="revenus epargner", facilite=2, mesure="une_fois",
       principe="L'indemnité de remboursement anticipé est limitée à six mois d'intérêts et à 3 % du capital restant dû.",
       source="article L313-47 du code de la consommation ; article R313-25 du même code")
def _renegocier(r: Recherche):
    credits = _credits(r)
    trouve = incomplet = False
    for c in credits:
        if c.lire("objet") == "Consommation":
            continue
        mois, taux, capital = _mois_restants(r, c), c.montant("taux"), c.total
        if mois is None or not taux:
            incomplet = True
            continue
        if capital < 50_000 or mois < 60:
            continue
        categorie = IMMO_FIXE_MOINS_10 if mois < 120 else IMMO_FIXE_10_20 if mois < 240 else IMMO_FIXE_20_PLUS
        marche = seuil_usure(categorie, r.jour)
        if marche is None or taux <= marche.taux_effectif_moyen_pct:
            continue

        def total(t: float) -> float:
            return mensualite_annuite(capital, t, mois) * mois
        indemnite = min(capital * taux / 100 / 2, capital * 0.03)
        gain = total(taux) - total(marche.taux_effectif_moyen_pct) - indemnite
        if gain < 1000:
            continue
        trouve = True
        yield r.piste(
            "credit", cle=f"renegocier_{c.id[:8]}", enjeu=gain, titre=f"Renégocier : {c.nom}",
            ajouts={"mode": "mensualite", "capital": capital, "taux_annuel_pct": marche.taux_effectif_moyen_pct,
                    "duree_ans": max(1, round(mois / 12))},
            legende="d'économie, une fois l'indemnité payée",
            constat=f"Ce crédit est à {pct(taux)}. Le taux moyen du marché est de {pct(marche.taux_effectif_moyen_pct)} pour cette durée.",
            suppose=[f"Indemnité de {eur(indemnite)}, le maximum légal. Les frais de garantie et de dossier ne sont pas comptés.",
                     f"Le taux moyen est un taux tous frais compris : {marche.reference.split(',')[0]}."],
            questions=["Votre contrat prévoit-il une indemnité, et laquelle ?", "Votre banque a-t-elle déjà refusé une baisse ?"],
            solutions=[
                Solution(nom="Demander une baisse à sa banque", gain=gain + indemnite, niveau=1, delai="Un mois",
                         attention="La banque n'est pas obligée d'accepter.", effets=Effets(revenu_an=(gain + indemnite) / (mois / 12), pendant=max(1, round(mois / 12)))),
                Solution(nom="Faire racheter le crédit", gain=gain, mobilise=indemnite, niveau=2, delai="Deux à trois mois",
                         attention="Il faut ajouter la nouvelle garantie et les frais de dossier.",
                         effets=Effets(revenu_an=gain / (mois / 12), pendant=max(1, round(mois / 12))))])
    if not trouve:
        if incomplet:
            raise Manque("credit", _CREDITS)
        raise Non("Les crédits sont déjà sous le taux du marché, ou bientôt finis.")


@regle("assurance_pret", THEME, "Mettre l'assurance du prêt en concurrence", pour="revenus epargner", facilite=3, mesure="aucune",
       principe="L'assurance d'un prêt immobilier se change à tout moment, sans frais, à garanties équivalentes.",
       source="article L113-12-2 du code des assurances")
def _assurance_pret(r: Recherche):
    credits = [c for c in _credits(r) if c.lire("objet") != "Consommation"]
    if not credits:
        raise Non("Le foyer n'a pas de prêt immobilier.")
    connus = [(c, _mois_restants(r, c)) for c in credits if c.montant("assurance") > 0]
    if not connus or any(m is None for _, m in connus):
        raise Manque("credit", "Combien coûte l'assurance de chaque prêt par mois, et jusqu'à quand ?")
    reste = sum(c.montant("assurance") * m for c, m in connus)
    if reste < 2000:
        raise Non("Il reste trop peu d'assurance à payer.")
    yield r.piste(
        chiffre=eur(reste), legende="d'assurance encore à payer",
        constat="Un contrat individuel peut coûter moins cher que celui de la banque. Un devis suffit pour comparer.",
        suppose=["Une cotisation constante jusqu'à la fin du prêt."],
        questions=["L'assurance vient-elle de la banque ?", "Fumez-vous, et avez-vous eu un problème de santé depuis l'emprunt ?"])


@regle("rembourser_ou_placer", THEME, "Rembourser le crédit avec l'épargne qui dort", pour="revenus epargner", facilite=2,
       principe="Un remboursement anticipé rapporte le taux du crédit, sans impôt ni risque.",
       source="article L313-47 du code de la consommation")
def _rembourser_ou_placer(r: Recherche):
    credits = [c for c in _credits(r) if c.montant("taux") > 0]
    if not credits:
        raise Manque("credit", _CREDITS)
    revenu, livret = r.reprises("credit").get("revenus_mensuels"), livret_en_vigueur("livret_a", r.jour)
    if not revenu or livret is None or not r.foyer.connait("patrimoine_liquidites"):
        raise Manque("patrimoine_liquidites", "Combien avez-vous sur vos livrets et vos comptes ?")
    surplus = r.foyer.montant("patrimoine_liquidites") - MOIS_DE_PRECAUTION * revenu
    c = max(credits, key=lambda x: x.montant("taux"))
    taux, montant = c.montant("taux"), min(surplus, c.total) // 1000 * 1000
    gain = montant * (taux - livret.taux_pct) / 100
    if montant < 5000 or taux < livret.taux_pct + 1 or gain < 100:
        raise Non("L'épargne disponible ou l'écart de taux ne suffit pas.")
    yield r.piste(
        "tableau_amortissement", enjeu=gain, legende="gagnés la première année",
        constat=f"{c.nom} coûte {pct(taux)}. L'épargne des livrets rapporte {pct(livret.taux_pct)}. Rembourser {eur(montant)} "
                f"laisse {MOIS_DE_PRECAUTION} mois de revenus en réserve.",
        suppose=[f"Une indemnité peut s'appliquer : au plus {eur(min(montant * taux / 200, montant * 0.03))}."],
        questions=["Votre contrat prévoit-il une indemnité ?", "Un autre projet va-t-il demander un emprunt ?"],
        solutions=[Solution(nom=f"Rembourser {eur(montant)}", gain=gain, mobilise=montant, bloque="Oui, dans le bien",
                            reversible=False, niveau=2, delai="Un mois", effets=Effets(revenu_an=gain, pendant=max(1, (_mois_restants(r, c) or 120) // 12)),
                            attention="L'argent remboursé ne revient pas : garder la réserve.")])


@regle("fin_de_credit", THEME, "Préparer la fin du crédit", pour="epargner retraite", facilite=2, mesure="aucune",
       principe="Une mensualité qui s'arrête peut devenir une épargne sans changer le train de vie.",
       source="article L313-25 du code de la consommation")
def _fin_de_credit(r: Recherche):
    proches = [(c, m) for c in _credits(r) if (m := _mois_restants(r, c)) is not None and 0 < m <= 36 and c.montant("mensualite") > 0]
    if not proches:
        raise Non("Aucun crédit ne se termine dans les trois ans.")
    c, _ = min(proches, key=lambda x: x[1])
    yield r.piste(
        "epargne", ajouts={"versement_mensuel": c.montant("mensualite")}, chiffre=eur(c.montant("mensualite")),
        legende="libérés chaque mois", echeance=c.jour("fin"),
        constat=f"{c.nom} se termine bientôt. Décider à l'avance où ira cette somme évite qu'elle se perde dans les dépenses.",
        questions=["Que souhaitez-vous faire de cette somme chaque mois ?"])


@regle("concentration", THEME, "Équilibrer la part de l'immobilier", pour="revenus epargner", facilite=1, mesure="aucune",
       principe="Un patrimoine presque tout en immobilier est difficile à vendre par petits morceaux en cas de besoin.",
       source="article L533-13 du code monétaire et financier")
def _concentration(r: Recherche):
    f = r.foyer
    brut = sum(f.montant(c) for c in ("patrimoine_immobilier", "patrimoine_financier", "patrimoine_professionnel"))
    if not f.connait("patrimoine_immobilier", "patrimoine_financier") or brut < 200_000:
        raise Non("Le patrimoine n'est pas assez décrit, ou trop petit pour ce sujet.")
    part = 100 * f.montant("patrimoine_immobilier") / brut
    if part < 80:
        raise Non(f"L'immobilier pèse {part:.0f} % du patrimoine : la part reste mesurée.")
    yield r.piste(
        "projection_patrimoine", chiffre=f"{part:.0f} %", legende="du patrimoine en immobilier",
        constat="Presque tout le patrimoine est dans la pierre. Un imprévu ou une succession peut obliger à vendre vite.",
        suppose=["Le repère de 80 % est une habitude du métier, pas une règle."],
        questions=["Comment paieriez-vous une grosse dépense ou des droits de succession ?"])
