"""L'épargne : la réserve, les enveloppes, et les revenus qu'elle peut donner."""

from __future__ import annotations

from datetime import date

from calculateurs_charlie.fiscalite.assurance_vie_rachat import ABATTEMENT_COUPLE, ABATTEMENT_SEUL, SEUIL_PRIMES
from calculateurs_charlie.fiscalite.epargne_reglementee import livret_en_vigueur

from ..elements import COMPTE, EPARGNE_SALARIALE, LEP, LIQUIDES, PEA, PER, TITRES, VIE
from ..foyer import RETRAITE
from .socle import (
    ANS_AVANT_UNE_ECHEANCE, MOIS_DE_PRECAUTION, Effets, Manque, Non, Recherche, Solution, anniversaire, eur, euros,
    kpi, majuscule, pct, regle,
)

THEME = "Épargne et revenus"
_CONTRATS = "Quels contrats et livrets avez-vous : type, valeur, date d'ouverture et versements ?"
PLAFOND_PEA = 150_000
GARANTIE_DES_DEPOTS = 100_000
_PEL_ENCADRE = date(2011, 3, 1)
# Plafonds de revenu fiscal de référence du LEP en métropole pour 2026 : une part, puis chaque demi-part.
LEP_PREMIERE_PART, LEP_DEMI_PART = 23_028, 6_149


def _reserve(r: Recherche) -> tuple[float, float]:
    """(liquidités, revenu mensuel)."""
    revenu = r.reprises("credit").get("revenus_mensuels")
    if not revenu:
        raise Manque("revenu_salaires", "Quels sont les revenus du foyer ?")
    if not r.foyer.connait("patrimoine_liquidites"):
        raise Manque("patrimoine_liquidites", "Combien avez-vous sur vos livrets et vos comptes ?")
    return r.foyer.montant("patrimoine_liquidites"), revenu


@regle("surplus", THEME, "Faire travailler l'argent des livrets", pour="epargner revenus", facilite=3, mesure="aucune",
       principe="Au-delà d'une réserve de précaution, l'épargne sans projet proche peut viser plus long.",
       source="article L533-13 du code monétaire et financier")
def _surplus(r: Recherche):
    liquide, revenu = _reserve(r)
    surplus = (liquide - MOIS_DE_PRECAUTION * revenu) // 1000 * 1000
    if surplus < 5000:
        raise Non(f"Les livrets ne dépassent pas {MOIS_DE_PRECAUTION} mois de revenus.")
    livret = livret_en_vigueur("livret_a", r.jour)
    # Un écart de rendement est une hypothèse, pas une promesse : un point de plus, puis deux.
    tiers = max(1000, surplus / 3 // 1000 * 1000)

    def placer(nom: str, montant: float, points: float, niveau: int, risque: str, bloque: str) -> Solution:
        return Solution(nom=f"{nom}, {eur(montant)}", gain=montant * points / 100, mobilise=montant, risque=risque, bloque=bloque,
                        delai="Quelques jours", niveau=niveau, effets=Effets(revenu_an=montant * points / 100),
                        attention=f"Suppose {pct(points)} de plus par an que le livret : une hypothèse, jamais garantie.")
    yield r.piste(
        "comparaison_enveloppes", ajouts={"capital_initial": surplus}, chiffre=eur(surplus),
        legende=f"au-delà de {MOIS_DE_PRECAUTION} mois de revenus",
        constat=f"Livrets et comptes représentent {liquide / revenu:.0f} mois de revenus. Au-delà d'une réserve de "
                "précaution, l'argent peut viser un placement plus long."
                + (f" Le Livret A rapporte {pct(livret.taux_pct)}." if livret else ""),
        suppose=[f"Une réserve de {MOIS_DE_PRECAUTION} mois de revenus : un repère courant, à adapter."],
        questions=["Une grosse dépense est-elle prévue dans les trois ans ?"],
        solutions=[
            placer("Un fonds en euros", tiers, 0.5, 1, "Faible", "Non, sous quelques semaines"),
            placer("Un mélange de fonds en euros et d'unités de compte", tiers * 2, 1.5, 2, "Moyen", "Huit ans conseillés"),
            placer("Un placement en actions sur quinze ans", surplus, 2.5, 3, "Élevé", "Huit à quinze ans conseillés")])


@regle("reserve", THEME, "Reconstituer une réserve de précaution", pour="proteger epargner", facilite=3, mesure="aucune", importance=3,
       principe="Trois à six mois de revenus restent disponibles avant tout placement bloqué.",
       source="article L533-13 du code monétaire et financier")
def _reserve_courte(r: Recherche):
    liquide, revenu = _reserve(r)
    if liquide / revenu >= 3:
        raise Non("La réserve couvre au moins trois mois de revenus.")
    yield r.piste(
        "epargne", ajouts={"capital_initial": liquide} if liquide > 0 else {}, chiffre=eur(3 * revenu - liquide),
        legende="pour atteindre trois mois de revenus",
        constat=f"Les livrets et comptes couvrent {f'{liquide / revenu:.1f}'.replace('.', ',')} mois de revenus. Un "
                "placement bloqué vient après cette réserve.",
        suppose=["Une réserve de trois mois de revenus au moins : un repère courant, à adapter."],
        questions=["Combien mettez-vous de côté chaque mois ?"])


def _age_en_ans(r: Recherche, types: tuple[str, ...]):
    """(contrat, années) des contrats de ces types, datés."""
    contrats = r.contrats(*types)
    if not r.contrats():
        raise Manque("contrat", _CONTRATS)
    if not contrats:
        raise Non(f"Aucun contrat de ce type : {', '.join(types)}.")
    dates = [(c, a) for c in contrats if (a := r.ans(c, "ouverture")) is not None]
    if not dates:
        raise Manque("contrat", "Quand chaque contrat a-t-il été ouvert ?")
    return dates


@regle("av_abattement", THEME, "Utiliser l'abattement annuel de l'assurance-vie", pour="impots epargner", facilite=3,
       principe="Après huit ans, 4 600 € de gains retirés par an (9 200 € pour un couple) échappent à l'impôt.",
       source="article 125-0 A du code général des impôts")
def _av_abattement(r: Recherche):
    vieux = [c for c, a in _age_en_ans(r, (VIE,)) if a >= 8]
    if not vieux:
        raise Non("Aucune assurance-vie n'a encore huit ans.")
    if any(c.lire("versements") is None for c in vieux):
        raise Manque("contrat", "Combien avez-vous versé en tout sur chaque assurance-vie ?")
    c = max(vieux, key=lambda x: x.total - x.montant("versements"))
    gains = c.total - c.montant("versements")
    abattement = ABATTEMENT_COUPLE if r.foyer.commun else ABATTEMENT_SEUL
    purge = min(gains, abattement)
    taux = 7.5 if sum(x.montant("versements") for x in r.contrats(VIE)) <= SEUIL_PRIMES else 12.8
    gain = purge * taux / 100
    if gain < 100:
        raise Non("Les gains des contrats de plus de huit ans sont trop faibles.")
    rachat = purge / gains * c.total
    ouvert = c.jour("ouverture")
    yield r.piste(
        "rachat_assurance_vie", enjeu=gain, legende="d'impôt futur effacé cette année", echeance=date(r.jour.year, 12, 31),
        ajouts={"valeur_contrat": c.total, "primes_versees": c.montant("versements"), "duree_contrat": "plus_de_8_ans",
                "primes_apres_septembre_2017": "oui" if ouvert >= date(2017, 9, 27) else "non", "couple": r.foyer.commun,
                "mode": "optimise_abattement"},
        constat=f"Le contrat « {c.nom} » porte {eur(gains)} de gains. Retirer environ {eur(rachat)} puis les reverser efface l'impôt sur "
                f"{eur(purge)} de gains. L'abattement non utilisé est perdu au 1er janvier.",
        suppose=[f"Gains imposés à {pct(taux)}. Les prélèvements sociaux restent dus.",
                 "L'économie se touche plus tard, le jour où le client retire l'argent pour de bon.",
                 "Aucun autre retrait cette année."],
        questions=["Avez-vous déjà fait un retrait cette année ?", "Le contrat a-t-il des frais sur versement ?"],
        solutions=[Solution(nom="Retirer sous l'abattement, puis reverser", gain=gain, delai="Avant le 31 décembre", niveau=1,
                            attention="Après 70 ans, un reversement perd l'abattement de 152 500 € par bénéficiaire.",
                            effets=Effets(gain_unique=gain))])


@regle("av_huit_ans", THEME, "Attendre les huit ans de l'assurance-vie", pour="impots", facilite=3, mesure="aucune",
       principe="Un retrait après huit ans profite d'un abattement et d'un taux réduit.",
       source="article 125-0 A du code général des impôts")
def _av_huit_ans(r: Recherche):
    proches = [c for c, a in _age_en_ans(r, (VIE,)) if 0 < 8 - a <= ANS_AVANT_UNE_ECHEANCE]
    if not proches:
        raise Non("Aucune assurance-vie n'approche de ses huit ans.")
    c = min(proches, key=lambda x: anniversaire(x.jour("ouverture"), 8))
    yield r.piste(
        "rachat_assurance_vie", chiffre="8 ans", legende="d'ancienneté à attendre avant un retrait",
        echeance=anniversaire(c.jour("ouverture"), 8),
        constat=f"{c.nom} ({eur(c.total)}) aura bientôt huit ans. Un retrait après cette date coûte moins d'impôt.",
        questions=["Avez-vous besoin de cet argent avant cette date ?"])


@regle("prendre_date", THEME, "Prendre date sur les bonnes enveloppes", pour="epargner impots", facilite=3, mesure="aucune",
       principe="L'avantage fiscal dépend de la date d'ouverture : huit ans pour l'assurance-vie, cinq ans pour le PEA.",
       source="article 125-0 A du code général des impôts ; article 157, 5° bis du même code")
def _prendre_date(r: Recherche):
    if not r.contrats():
        raise Manque("contrat", _CONTRATS)
    absents = [t for t in (VIE, PEA) if not r.contrats(t)]
    if not absents:
        raise Non("Le foyer a déjà une assurance-vie et un PEA.")
    noms = " et ".join("une assurance-vie" if t == VIE else "un PEA" for t in absents)
    sans = " ni ".join("d'assurance-vie" if t == VIE else "de PEA" for t in absents)
    yield r.piste(
        "comparaison_enveloppes", chiffre="8 ans" if VIE in absents else "5 ans", legende="avant l'avantage fiscal complet",
        constat=f"La fiche ne montre pas {sans}. "
                "Ouvrir avec une petite somme suffit à lancer le compteur.",
        suppose=["La fiche décrit tous les contrats du foyer."],
        questions=["Avez-vous un autre contrat dont nous n'avons pas parlé ?"],
        solutions=[Solution(nom=f"Ouvrir {noms} avec un petit versement", delai="Une semaine", niveau=1,
                            attention="Un seul PEA par personne. Un transfert garde sa date d'ouverture.")])


@regle("pea_cinq_ans", THEME, "Attendre les cinq ans du PEA", pour="impots epargner", facilite=3, mesure="aucune",
       principe="Après cinq ans, les gains du PEA ne paient plus d'impôt sur le revenu, seulement les prélèvements sociaux.",
       source="article 157, 5° bis du code général des impôts")
def _pea_cinq_ans(r: Recherche):
    proches = [c for c, a in _age_en_ans(r, (PEA,)) if a < 5]
    if not proches:
        raise Non("Le PEA a déjà cinq ans.")
    c = min(proches, key=lambda x: x.jour("ouverture"))
    yield r.piste(
        chiffre="5 ans", legende="d'ancienneté à attendre avant un retrait", echeance=anniversaire(c.jour("ouverture"), 5),
        constat=f"{c.nom} ({eur(c.total)}) n'a pas cinq ans. Un retrait avant cette date le ferme et rend les gains imposables.",
        questions=["Avez-vous besoin de cet argent avant cette date ?"])


@regle("titres_vers_pea", THEME, "Préférer le PEA au compte-titres pour les actions", pour="impots epargner", facilite=2, mesure="aucune",
       principe="Le PEA accepte 150 000 € de versements par personne et exonère les gains après cinq ans.",
       source="article L221-30 du code monétaire et financier")
def _titres_vers_pea(r: Recherche):
    if not r.contrats():
        raise Manque("contrat", _CONTRATS)
    titres = sum(c.total for c in r.contrats(TITRES))
    if titres < 5000:
        raise Non("Le foyer n'a pas de compte-titres important.")
    verses = sum(c.montant("versements") or c.total for c in r.contrats(PEA))
    place = PLAFOND_PEA * len(r.foyer.personnes) - verses
    if place < 5000:
        raise Non("Le plafond de versements du PEA est presque atteint.")
    yield r.piste(
        "comparaison_enveloppes", chiffre=eur(min(titres, place)), legende="peuvent rejoindre un PEA",
        constat=f"Le compte-titres vaut {eur(titres)}. Il reste {eur(place)} de versements possibles sur PEA. Sur les gains futurs, "
                "l'impôt de 12,8 % disparaît après cinq ans.",
        suppose=["Les titres se vendent d'abord : la plus-value passée est imposée à ce moment.",
                 "Seules les actions européennes et certains fonds entrent dans un PEA."],
        questions=["Quelle plus-value porte votre compte-titres ?", "Avez-vous des moins-values à reporter ?"])


@regle("lep", THEME, "Ouvrir un livret d'épargne populaire", pour="epargner", facilite=3,
       principe="Sous un plafond de revenu fiscal de référence, le LEP rapporte plus que le Livret A, sans impôt.",
       source="articles L221-13 et R221-34 du code monétaire et financier")
def _lep(r: Recherche):
    rfr = r.exiger("revenu_fiscal_reference", "Quel est le revenu fiscal de référence du dernier avis d'impôt ?")
    parts = r.exiger("nombre_parts", "Combien de parts votre avis d'impôt indique-t-il ?")
    plafond = LEP_PREMIERE_PART + LEP_DEMI_PART * (parts - 1) * 2
    if rfr > plafond:
        raise Non(f"Le revenu fiscal de référence dépasse le plafond de {eur(plafond)}.")
    if not r.contrats():
        raise Manque("contrat", _CONTRATS)
    if r.contrats(LEP):
        raise Non("Le foyer a déjà un LEP.")
    lep, livret = livret_en_vigueur("lep", r.jour), livret_en_vigueur("livret_a", r.jour)
    if lep is None or livret is None:
        raise Non("Les taux des livrets ne sont pas chargés pour cette date.")
    montant = min(lep.plafond * (2 if r.foyer.commun else 1), sum(c.total for c in r.contrats(*LIQUIDES)))
    gain = montant * (lep.taux_pct - livret.taux_pct) / 100
    if gain < 30:
        raise Non("L'épargne disponible est trop faible.")
    yield r.piste(
        enjeu=gain, legende="d'intérêts en plus par an",
        constat=f"Avec {eur(rfr)} de revenu fiscal de référence, le foyer a droit au LEP : {pct(lep.taux_pct)} au lieu de "
                f"{pct(livret.taux_pct)}.",
        suppose=["Le plafond de revenu est celui de 2026, en métropole."],
        questions=["Votre banque vous l'a-t-elle déjà proposé ?"],
        solutions=[Solution(nom=f"Placer {eur(montant)} sur un LEP", gain=gain, delai="Une semaine", niveau=1,
                            effets=Effets(revenu_an=gain))])


@regle("pel_quinze_ans", THEME, "Décider du plan épargne logement avant ses quinze ans", pour="epargner", facilite=3, mesure="aucune",
       principe="Un PEL ouvert depuis mars 2011 se ferme à quinze ans et devient un livret ordinaire.",
       source="article R315-28 du code de la construction et de l'habitation")
def _pel_quinze_ans(r: Recherche):
    proches = [c for c, a in _age_en_ans(r, ("PEL ou CEL",))
               if c.jour("ouverture") >= _PEL_ENCADRE and 15 - a <= ANS_AVANT_UNE_ECHEANCE and a < 15]
    if not proches:
        raise Non("Aucun PEL ouvert depuis mars 2011 n'approche de ses quinze ans.")
    c = min(proches, key=lambda x: x.jour("ouverture"))
    yield r.piste(
        chiffre=eur(c.total), legende="à replacer", echeance=anniversaire(c.jour("ouverture"), 15),
        constat=f"{c.nom} se fermera automatiquement à ses quinze ans, et le taux tombera à celui choisi par la banque.",
        questions=["S'agit-il d'un PEL, et à quel taux ?", "Avez-vous un projet immobilier ?"])


@regle("garantie_depots", THEME, "Répartir l'argent entre plusieurs banques", pour="proteger", facilite=3, mesure="aucune",
       principe="Les dépôts sont garantis à hauteur de 100 000 € par personne et par banque. L'État garantit à part les livrets A, LDDS et LEP.",
       source="article L312-4 du code monétaire et financier")
def _garantie_depots(r: Recherche):
    if not r.contrats():
        raise Manque("contrat", _CONTRATS)
    gros = [c for c in r.contrats(COMPTE) if c.total > GARANTIE_DES_DEPOTS]
    if not gros:
        raise Non("Aucun compte décrit ne dépasse 100 000 €.")
    c = max(gros, key=lambda x: x.total)
    yield r.piste(
        chiffre=eur(c.total - GARANTIE_DES_DEPOTS), legende="au-delà de la garantie",
        constat=f"{c.nom} dépasse la garantie de {eur(GARANTIE_DES_DEPOTS)} par personne et par banque.",
        suppose=["Le compte n'a qu'un titulaire. Un compte joint double la garantie."],
        questions=["Le compte est-il joint ?", "Cette somme attend-elle un projet précis ?"])


@regle("epargne_salariale", THEME, "Prendre tout l'abondement de l'employeur", pour="epargner retraite", facilite=3, mesure="aucune",
       principe="L'employeur peut compléter les versements du salarié sur un plan d'épargne d'entreprise ou de retraite.",
       source="articles L3332-11 et L3334-8 du code du travail")
def _epargne_salariale(r: Recherche):
    if not any(p.statut == "Salarié(e)" for p in r.foyer.personnes):
        raise Non("Personne n'est salarié du privé.")
    a_un_plan = bool(r.contrats(EPARGNE_SALARIALE))
    yield r.piste(
        chiffre="À demander", legende="l'abondement de l'employeur",
        constat=("Le foyer a de l'épargne salariale. " if a_un_plan else "")
                + "Un abondement non demandé est perdu : c'est le premier versement à faire, avant tout autre placement.",
        questions=["Votre entreprise a-t-elle un plan d'épargne ?", "Combien ajoute-t-elle pour 100 € versés, et jusqu'à quel montant ?"])


@regle("revenus_complementaires", THEME, "Tirer un revenu régulier de l'épargne", pour="revenus retraite", facilite=2,
       principe="Un capital peut se transformer en revenus : retraits réguliers, revenus distribués ou rente à vie.",
       source="article 125-0 A du code général des impôts ; article 158, 6 du même code", mesure="aucune")
def _revenus_complementaires(r: Recherche):
    f = r.foyer
    if "revenus" not in r.fiche.objectifs and f.client.statut != RETRAITE:
        raise Non("Le client n'a pas demandé plus de revenus, et il n'est pas retraité.")
    age = f.client.age(r.jour)
    if age is None:
        raise Manque("date_naissance", "Quelle est votre date de naissance ?")
    if not f.connait("patrimoine_financier"):
        raise Manque("patrimoine_financier", "Combien avez-vous d'épargne au total ?")
    capital = (f.montant("patrimoine_financier") - f.montant("patrimoine_liquidites")) // 1000 * 1000
    if capital < 20_000:
        raise Non("L'épargne hors livrets est trop faible pour donner un revenu.")
    depart = max(age, 60)
    ajouts = {"capital": capital, "age_depart": depart, "age_cible": max(92, depart + 5), "taux_rendement_pct": 2}
    sortie = r.calculer("rente_retraite", ajouts)
    mois = euros(kpi(sortie, "Rente brute par mois"))
    if not mois:
        raise Non("Le calcul de revenu n'aboutit pas avec ces valeurs.")
    prudent = capital * 0.02
    yield r.piste(
        "rente_retraite", ajouts=ajouts, chiffre=eur(mois), legende=f"par mois, de {depart} à {ajouts['age_cible']} ans",
        constat=f"{eur(capital)} d'épargne hors livrets peuvent servir un revenu. En ne prenant que les gains, il serait de "
                f"{eur(prudent / 12)} par mois, sans toucher au capital.",
        suppose=["Un rendement de 2 % par an, net de frais : une hypothèse.", "Avant impôt.",
                 *([f"Le revenu commence à {depart} ans."] if depart > age else [])],
        questions=["De quel revenu auriez-vous besoin en plus chaque mois ?", "Souhaitez-vous laisser ce capital à vos proches ?"],
        solutions=[
            Solution(nom="Ne retirer que les gains", gain=prudent, niveau=1, delai="Un mois",
                     attention="Le revenu varie avec les marchés.", risque="Moyen"),
            Solution(nom="Retirer un peu de capital chaque mois", gain=mois * 12, niveau=2, delai="Un mois", risque="Moyen",
                     attention=f"Le capital est épuisé à {ajouts['age_cible']} ans."),
            Solution(nom="Une rente à vie", niveau=3, delai="Deux mois", reversible=False, bloque="Oui, définitivement",
                     attention="Le revenu dure toute la vie, mais le capital n'est plus transmis. Demander un devis à l'assureur.")])


@regle("bloque_sans_reserve", "Pièges", "De l'argent bloqué, mais pas de réserve", pour="proteger", facilite=3, mesure="aucune", importance=3,
       principe="Un placement bloqué suppose une réserve disponible à côté.", source="article L533-13 du code monétaire et financier")
def _bloque_sans_reserve(r: Recherche):
    if not r.contrats():
        raise Manque("contrat", _CONTRATS)
    bloque = sum(c.total for c in r.contrats(PER, EPARGNE_SALARIALE))
    liquide, revenu = _reserve(r)
    if bloque < 5000 or liquide >= 3 * revenu:
        raise Non("Rien n'est bloqué, ou la réserve suffit.")
    yield r.piste(
        chiffre=eur(bloque), legende="d'épargne bloquée",
        constat=f"{eur(bloque)} sont bloqués, et la réserve ne couvre que {f'{liquide / revenu:.1f}'.replace('.', ',')} mois de revenus.",
        questions=["Des versements automatiques partent-ils encore vers ces placements ?"])


@regle("vieux_contrat", "Pièges", "Ne pas fermer une vieille assurance-vie", pour="transmettre impots", facilite=3, mesure="aucune", importance=3,
       principe="Les contrats ouverts avant le 20 novembre 1991 et leurs versements d'avant le 13 octobre 1998 gardent un régime favorable.",
       source="article 757 B du code général des impôts ; article 990 I du même code")
def _vieux_contrat(r: Recherche):
    vieux = [c for c, _ in _age_en_ans(r, (VIE,)) if c.jour("ouverture") < date(1998, 10, 13)]
    if not vieux:
        raise Non("Aucune assurance-vie n'a été ouverte avant le 13 octobre 1998.")
    c = min(vieux, key=lambda x: x.jour("ouverture"))
    yield r.piste(
        chiffre=str(c.jour("ouverture").year), legende="année d'ouverture du contrat",
        constat=f"{majuscule(c.nom)} ({eur(c.total)}) a un régime fiscal ancien au décès. Le fermer, ou le remplacer par un "
                "contrat neuf, ferait perdre cet avantage.",
        questions=["Quels versements ont été faits avant le 13 octobre 1998 ?"])
