"""Payer le juste impôt : ce que l'avis laisse voir."""

from __future__ import annotations

from datetime import date

from calculateurs_charlie.fiscalite.bareme_ir import tranche_marginale
from calculateurs_charlie.fiscalite.diagnostic_ir import _PENSION_ENFANT_MAJEUR
from calculateurs_charlie.fiscalite.frais_professionnels import deduire_frais_professionnels
from calculateurs_charlie.fiscalite.hauts_revenus import calculer_cdhr, calculer_cehr
from calculateurs_charlie.fiscalite.impot_revenu import calculer_impot_revenu
from calculateurs_charlie.fiscalite.per_deduction import AGE_FIN_DEDUCTION
from calculateurs_charlie.fiscalite.quotient_familial import Composition

from ..elements import PRINCIPALE, SCPI
from .socle import ENJEU_MINIMAL, Effets, Manque, Non, Recherche, Solution, eur, euros, kpi, pct, regle

THEME = "Impôts"
PLAFOND_DES_NICHES = 10_000
_SEUIL_IFI = 1_300_000


def _fin_d_annee(r: Recherche) -> date:
    return date(r.jour.year, 12, 31)


def _plafonds_per(r: Recherche) -> list[tuple[float, int | None, str, dict]]:
    """(versement possible, rang, libellé, réponses) pour chaque membre du foyer."""
    trouves = []
    for rang, libelle, valeurs in r.personnes("per_deduction"):
        age = valeurs.get("age_souscripteur")
        avis = r.foyer.lues.get("plafond_per_conjoint" if rang else "plafond_per")
        if age is None or age >= AGE_FIN_DEDUCTION or not (avis or valeurs.get("revenus_professionnels")):
            continue
        if avis:
            valeurs = {**valeurs, "plafond_avis": avis}
        essai = r.calculer("per_deduction", {**valeurs, "versement": 1000})
        versement = euros(kpi(essai, "Plafond disponible")) // 100 * 100
        if versement > 0:
            trouves.append((versement, rang, libelle, valeurs))
    return trouves


@regle("per", THEME, "Utiliser le plafond d'épargne retraite", pour="impots retraite", facilite=3, mesure="une_fois",
       principe="Un versement sur un PER se retire du revenu imposable, dans la limite du plafond de chacun.",
       source="article 163 quatervicies du code général des impôts")
def _per(r: Recherche):
    trouvees = []
    for versement, rang, libelle, valeurs in _plafonds_per(r):
        sortie = r.calculer("per_deduction", {**valeurs, "versement": versement})
        economie = euros(kpi(sortie, "Économie d'impôt"))
        if economie >= ENJEU_MINIMAL:
            trouvees.append((economie, rang, libelle, versement, valeurs))
    if not trouvees:
        raise Non("Aucun plafond libre, ou une économie d'impôt trop faible.")
    economie, rang, libelle, versement, valeurs = max(trouvees, key=lambda t: t[0])
    qui = f" ({libelle})" if libelle else ""
    autre = next((t for t in trouvees if t[1] != rang), None)
    avis = valeurs.get("plafond_avis")
    sur = "imprimé sur l'avis" if avis else "de l'année"

    def verser(nom: str, montant: float, niveau: int) -> Solution:
        gain = euros(kpi(r.calculer("per_deduction", {**valeurs, "versement": montant}), "Économie d'impôt"))
        return Solution(
            nom=nom.format(eur(montant)), gain=gain, mobilise=montant, bloque="Jusqu'à la retraite, sauf déblocage prévu",
            risque="Moyen", reversible=False, delai="Avant le 31 décembre", niveau=niveau,
            attention="La sortie est imposée : l'intérêt dépend de la tranche à la retraite.",
            effets=Effets(deduction=montant))
    tiers = max(500, versement / 3 // 100 * 100)
    paliers = [("Verser un tiers du plafond, {}", tiers, 1), ("Verser les deux tiers, {}", tiers * 2, 2),
               ("Verser tout le plafond, {}", versement, 3)] if versement >= 1500 else [
               ("Verser tout le plafond, {}", versement, 1)]
    yield r.piste(
        "per_deduction", objet=rang, ajouts={"versement": versement, **({"plafond_avis": avis} if avis else {})},
        enjeu=economie, echeance=_fin_d_annee(r), legende="d'impôt en moins, au plus",
        constat=f"Le plafond {sur} permet de verser {eur(versement)} sur un "
                f"PER{qui}. L'impôt finance {round(100 * economie / versement)} % de ce versement."
                + (f" L'autre plafond du foyer ({autre[2]}) est de {eur(autre[3])}." if autre else ""),
        suppose=["Aucun versement déjà fait cette année." if avis else
                 "Aucun versement déjà fait cette année, ni plafond reporté des années passées.",
                 "La somme reste bloquée jusqu'à la retraite, sauf cas de déblocage, et la sortie est imposée."],
        questions=[None if avis else "Quel est le plafond d'épargne retraite imprimé sur votre dernier avis d'impôt ?",
                   "Avez-vous déjà versé sur un PER ou un PER d'entreprise cette année ?"],
        solutions=[verser(*p) for p in paliers])


@regle("per_reports", THEME, "Retrouver les plafonds de retraite des années passées", pour="impots retraite", facilite=3,
       principe="Le plafond non utilisé d'une année se reporte. L'avis d'impôt donne le total disponible.",
       source="article 163 quatervicies du code général des impôts", mesure="une_fois")
def _per_reports(r: Recherche):
    plafonds = _plafonds_per(r)
    if not plafonds:
        raise Non("Aucun revenu d'activité avant 70 ans n'ouvre de plafond.")
    if not r.foyer.connait("plafond_per") or (r.foyer.commun and not r.foyer.connait("plafond_per_conjoint")):
        raise Manque("plafond_per" if not r.foyer.connait("plafond_per") else "plafond_per_conjoint",
                     "Quel « plafond total » d'épargne retraite est imprimé en dernière page de l'avis d'impôt, "
                     "pour chaque déclarant ?")
    total = sum(p[0] for p in plafonds)
    if not r.foyer.commun or len(plafonds) < 2:
        raise Non("Le plafond de l'avis est déjà pris en compte dans la piste sur l'épargne retraite.")
    gain, un_seul = r.economie(total), max(r.economie(p[0]) for p in plafonds)
    if gain - un_seul < ENJEU_MINIMAL:
        raise Non("Utiliser le second plafond du couple n'ajoute presque rien.")
    yield r.piste(
        enjeu=gain - un_seul, titre="Mettre en commun les plafonds de retraite du couple",
        legende="d'impôt en moins avec le second plafond",
        echeance=_fin_d_annee(r),
        constat=f"Les deux plafonds du couple font {eur(total)}. Mariés ou pacsés, l'un peut utiliser le plafond "
                "de l'autre en cochant la case 6QR de la déclaration.",
        suppose=["Les deux plafonds sont versés la même année, si l'épargne disponible le permet."],
        questions=["Avez-vous déjà coché la case 6QR pour mettre vos plafonds en commun ?"])


@regle("frais_reels", THEME, "Déduire les frais réels", pour="impots", facilite=2,
       principe="Un salarié peut déduire ses frais réels à la place de l'abattement de 10 %.",
       source="article 83, 3° du code général des impôts")
def _frais_reels(r: Recherche):
    client = r.foyer.client
    if not client.active or r.foyer.montant("revenu_salaires") <= 0:
        raise Non("Le client n'a pas de salaire.")
    frais = r.exiger("frais_reels", "Combien vous coûtent vos trajets, vos repas et votre matériel de travail sur un an ?")
    annee = r.declaration()["annee_revenus"]
    forfait = deduire_frais_professionnels(revenu=r.foyer.montant("revenu_salaires"), annee_revenus=annee)
    if forfait is None or frais <= forfait.deduction:
        raise Non("L'abattement de 10 % est plus avantageux que les frais réels.")
    gain = r.economie(frais - forfait.deduction)
    if gain < 100:
        raise Non("L'écart avec l'abattement de 10 % ne change presque pas l'impôt.")
    yield r.piste(
        "diagnostic_ir", enjeu=gain, legende="d'impôt en moins par an",
        constat=f"Les frais de {eur(frais)} dépassent l'abattement de 10 %, soit {eur(forfait.deduction)}.",
        suppose=["Chaque frais a un justificatif, et l'employeur n'en a remboursé aucun.",
                 "Le revenu imposable de la fiche est calculé avec l'abattement de 10 %."],
        questions=["Avez-vous gardé les justificatifs de vos frais ?", "Votre employeur en rembourse-t-il une partie ?"],
        solutions=[Solution(nom="Passer aux frais réels", gain=gain, delai="Prochaine déclaration", niveau=1,
                            attention="Les remboursements de l'employeur s'ajoutent alors au revenu.",
                            effets=Effets(charge=frais - forfait.deduction, pendant=r.ans_d_activite))])


@regle("enfant_majeur", THEME, "Rattacher l'enfant majeur, ou lui verser une pension", pour="impots", facilite=3,
       principe="Un enfant de moins de 21 ans, ou de moins de 25 ans s'il étudie, peut rester rattaché. Sinon, "
                "l'aide versée se déduit dans une limite.",
       source="article 6, 3 du code général des impôts ; article 156, II, 2° du code général des impôts")
def _enfant_majeur(r: Recherche):
    if not r.foyer.enfants:
        raise Non("Le foyer n'a pas d'enfant.")
    if not r.naissances:
        raise Manque("enfant_1_date_naissance", "Quelles sont les dates de naissance de vos enfants ?")
    majeurs = [a for a, n in r.naissances if a >= 18 and r.jour.year - n.year <= 25]
    if not majeurs or not r.foyer.a_charge:
        raise Non("Aucun enfant à charge n'a entre 18 et 25 ans.")
    d = r.declaration()
    plafond = _PENSION_ENFANT_MAJEUR.get(d["annee_revenus"]) or max(_PENSION_ENFANT_MAJEUR.values())
    # Le dernier enfant compté est celui qui part : une part entière à partir du troisième.
    perdues = 1.0 if r.foyer.a_charge >= 3 else 0.5
    if d["nombre_parts"] - perdues < (2 if d["situation"] == "couple" else 1):
        raise Non("Les parts de l'avis ne comptent pas cet enfant.")
    rattache = r.impot()
    detache = r.impot(d["revenu_imposable"] - plafond, d["nombre_parts"] - perdues)
    ecart = abs(rattache - detache)
    if ecart < 100:
        raise Non("Les deux choix donnent presque le même impôt.")
    mieux = "le garder rattaché" if rattache < detache else "déclarer une pension"
    yield r.piste(
        "diagnostic_ir", enjeu=ecart, legende="d'écart d'impôt entre les deux choix",
        constat=f"Un enfant de {max(majeurs)} ans est à charge. Cette année, le plus favorable est de {mieux} : "
                f"{eur(rattache)} d'impôt avec le rattachement, {eur(detache)} avec une pension de {eur(plafond)}.",
        suppose=[f"L'aide versée atteint le plafond de {eur(plafond)} par enfant.",
                 "L'impôt de l'enfant, s'il travaille, n'est pas compté."],
        questions=["Votre enfant étudie-t-il encore, et a-t-il des revenus ?", "Combien l'aidez-vous par an ?"],
        solutions=[
            Solution(nom="Garder l'enfant rattaché", gain=max(0, detache - rattache), delai="Prochaine déclaration", niveau=1,
                     attention="Ses revenus s'ajoutent à ceux du foyer."),
            Solution(nom="Déduire une pension", gain=max(0, rattache - detache), delai="Prochaine déclaration", niveau=1,
                     attention="L'enfant déclare la pension, et ses parents perdent sa part.",
                     effets=Effets(impot_an=max(0, rattache - detache), pendant=max(1, 25 - max(majeurs))))])


def _ans_a_charge(r: Recherche) -> int:
    """Les années avant les 21 ans du plus jeune enfant, ou cinq si les dates manquent."""
    return max(1, 21 - min(a for a, _ in r.naissances)) if r.naissances else 5


@regle("parent_isole", THEME, "Vérifier la demi-part du parent isolé", pour="impots", facilite=3,
       principe="Un parent qui vit seul avec un enfant à charge a une demi-part de plus (case T).",
       source="article 194, II du code général des impôts")
def _parent_isole(r: Recherche):
    if r.foyer.couple or not r.foyer.a_charge:
        raise Non("Le client n'élève pas seul un enfant à charge.")
    d = r.declaration()
    enfants = r.foyer.a_charge
    dues = 1 + (0.5 * min(enfants, 2) + max(0, enfants - 2)) + 0.5
    if d["nombre_parts"] >= dues or r.foyer.situation == "Veuf(ve)":
        raise Non("Les parts de l'avis comptent déjà cet avantage.")
    corrige = calculer_impot_revenu(**{**d, "nombre_parts": None}, composition=Composition(
        situation="celibataire", enfants=enfants, parent_isole=True))
    gain = r.impot() - corrige.impot_du if corrige else 0
    if gain < 100:
        raise Non("La demi-part ne changerait presque pas l'impôt.")
    yield r.piste(
        "diagnostic_ir", ajouts={"parent_isole": True}, enjeu=gain, legende="d'impôt en moins par an",
        constat=f"L'avis compte {str(d['nombre_parts']).replace('.', ',')} parts. Avec {enfants} enfant"
                f"{'s' if enfants > 1 else ''} à charge et la case T, il en faudrait {str(dues).replace('.', ',')}.",
        suppose=["Le client vit seul au 1er janvier de l'année des revenus, et l'enfant est à sa charge exclusive."],
        questions=["Viviez-vous seul au 1er janvier ?", "La garde est-elle partagée ?"],
        solutions=[Solution(nom="Cocher la case T, et corriger les trois dernières années", gain=gain,
                            delai="Une réclamation en ligne", niveau=1, effets=Effets(impot_an=gain, pendant=_ans_a_charge(r)))])


@regle("vivant_seul", THEME, "Vérifier la demi-part de celui qui a élevé seul un enfant", pour="impots", facilite=3,
       principe="Une personne qui vit seule et a élevé seule un enfant pendant cinq ans a une demi-part de plus (case L).",
       source="article 195, 1, a du code général des impôts")
def _vivant_seul(r: Recherche):
    if r.foyer.couple or r.foyer.a_charge or not r.foyer.enfants:
        raise Non("Le client ne vit pas seul après avoir élevé un enfant.")
    d = r.declaration()
    if d["nombre_parts"] > 1:
        raise Non("L'avis compte déjà plus d'une part.")
    corrige = calculer_impot_revenu(**{**d, "nombre_parts": None}, composition=Composition(
        situation="celibataire", vivant_seul_enfant_eleve=True))
    gain = r.impot() - corrige.impot_du if corrige else 0
    if gain < 100:
        raise Non("La demi-part ne changerait presque pas l'impôt.")
    yield r.piste(
        "diagnostic_ir", ajouts={"vivant_seul": True}, enjeu=gain, legende="d'impôt en moins par an",
        constat="Le client vit seul et a eu un enfant. L'avis ne compte qu'une part.",
        suppose=["L'enfant a été élevé seul pendant au moins cinq ans, à titre principal."],
        questions=["Avez-vous élevé seul un de vos enfants pendant au moins cinq ans ?"],
        solutions=[Solution(nom="Cocher la case L, et corriger les trois dernières années", gain=gain,
                            delai="Une réclamation en ligne", niveau=1, effets=Effets(impot_an=gain))])


@regle("revenu_exceptionnel", THEME, "Demander le système du quotient", pour="impots", facilite=3, mesure="une_fois",
       principe="L'impôt sur un revenu exceptionnel peut se calculer sur le quart de la somme, puis se multiplier par quatre.",
       source="article 163-0 A du code général des impôts")
def _revenu_exceptionnel(r: Recherche):
    somme = r.foyer.montant("revenu_exceptionnel")
    if somme <= 0:
        raise Non("Aucun revenu exceptionnel n'est annoncé.")
    base = r.declaration()["revenu_imposable"]
    normal = r.impot(base + somme) - r.impot()
    quotient = 4 * (r.impot(base + somme / 4) - r.impot())
    if normal - quotient < 100:
        raise Non("Le système du quotient ne changerait presque rien.")
    if somme <= base:
        raise Non("Le quotient demande un revenu supérieur à la moyenne des trois dernières années, sauf revenu différé.")
    yield r.piste(
        "impot_revenu", ajouts={"revenu_imposable": base + somme}, enjeu=normal - quotient,
        legende="d'impôt en moins avec le quotient",
        constat=f"Les {eur(somme)} attendus paieraient {eur(normal)} d'impôt, ou {eur(quotient)} avec le quotient.",
        suppose=["La somme est imposable, exceptionnelle, et dépasse la moyenne des trois derniers revenus nets."],
        questions=["De quelle somme s'agit-il, et quand sera-t-elle versée ?"],
        solutions=[Solution(nom="Demander le quotient sur la déclaration", gain=normal - quotient, niveau=1,
                            delai="Déclaration de l'année du versement", effets=Effets(gain_unique=normal - quotient))])


@regle("option_bareme", THEME, "Choisir le barème pour les placements", pour="impots", facilite=3,
       principe="Les revenus de placements peuvent être imposés au barème au lieu du prélèvement forfaitaire.",
       source="article 200 A, 2 du code général des impôts")
def _option_bareme(r: Recherche):
    montant, valeurs = r.foyer.montant("revenu_capitaux_mobiliers"), r.reprises("flat_tax_vs_bareme")
    if montant <= 0:
        raise Non("La fiche ne montre pas de revenus de placements.")
    # Les intérêts n'ont pas l'abattement de 40 % des dividendes : le cas le moins favorable au barème.
    ajouts = {"montant": montant, "nature": "interets"}
    sortie = r.calculer("flat_tax_vs_bareme", {**valeurs, **ajouts})
    pfu, bareme = euros(kpi(sortie, "Prélèvement forfaitaire unique (PFU)")), euros(kpi(sortie, "Option barème"))
    if sortie is None:
        r.declaration()
    if pfu - bareme < 50:
        raise Non("Le prélèvement forfaitaire coûte moins cher que le barème.")
    yield r.piste(
        "flat_tax_vs_bareme", ajouts=ajouts, enjeu=pfu - bareme, kpi="Écart", legende="d'impôt en moins sur l'année",
        constat=f"Sur {eur(montant)} de revenus de placements, l'option pour le barème coûte moins cher que "
                "le prélèvement forfaitaire unique.",
        suppose=["Tous ces revenus sont des intérêts. L'écart est au moins aussi grand pour des dividendes.",
                 "L'option vaut pour tous les revenus de placements et les plus-values de l'année."],
        questions=["L'option pour le barème (case 2OP) est-elle déjà cochée ?"],
        solutions=[Solution(nom="Cocher la case 2OP", gain=pfu - bareme, delai="Prochaine déclaration", niveau=1,
                            effets=Effets(impot_an=pfu - bareme))])


@regle("dispense_acompte", THEME, "Éviter l'acompte sur les intérêts et dividendes", pour="impots", facilite=3,
       mesure="aucune", importance=1,
       principe="Sous un seuil de revenu fiscal de référence, on peut demander à ne pas payer l'acompte de 12,8 %, "
                "avant le 30 novembre de l'année d'avant.",
       source="article 242 quater du code général des impôts ; articles 117 quater et 125 A du même code")
def _dispense_acompte(r: Recherche):
    montant = r.foyer.montant("revenu_capitaux_mobiliers")
    if montant <= 0:
        raise Non("La fiche ne montre pas de revenus de placements.")
    rfr = r.exiger("revenu_fiscal_reference", "Quel est le revenu fiscal de référence du dernier avis d'impôt ?")
    seuil = 50_000 if r.foyer.commun else 25_000
    if rfr >= seuil:
        raise Non(f"Le revenu fiscal de référence dépasse {eur(seuil)}.")
    limite = date(r.jour.year, 11, 30)
    yield r.piste(
        chiffre=eur(montant * 0.128), legende="d'acompte évité chaque année",
        echeance=limite if r.jour <= limite else date(r.jour.year + 1, 11, 30),
        constat=f"Avec {eur(rfr)} de revenu fiscal de référence, le foyer peut demander la dispense à sa banque. "
                "L'impôt dû ne change pas : il se paie plus tard.",
        suppose=["Ces revenus sont des intérêts. Le seuil est plus élevé pour les dividendes."],
        questions=["Avez-vous déjà envoyé une demande de dispense à votre banque ?"])


@regle("hauts_revenus", THEME, "Préparer les contributions sur les hauts revenus", pour="impots", facilite=1,
       principe="Au-delà d'un seuil de revenu fiscal de référence, une contribution de 3 % puis 4 % s'ajoute, et une "
                "autre assure un impôt d'au moins 20 %.",
       source="article 223 sexies du code général des impôts ; article 224 du même code")
def _hauts_revenus(r: Recherche):
    rfr, situation = r.foyer.montant("revenu_fiscal_reference"), "couple" if r.foyer.commun else "celibataire"
    if rfr <= (500_000 if r.foyer.commun else 250_000):
        raise Non("Le revenu fiscal de référence est sous le seuil des hauts revenus.")
    d = r.declaration()
    cehr = calculer_cehr(revenu_de_reference=rfr, situation=situation, annee_revenus=d["annee_revenus"])
    if cehr is None:
        raise Non("Le barème de cette année n'est pas chargé.")
    cdhr = calculer_cdhr(revenu_de_reference=rfr, situation=situation, impot_revenu=r.impot(), cehr=cehr.montant,
                         personnes_a_charge=r.foyer.a_charge, annee_revenus=d["annee_revenus"])
    total = cehr.montant + (cdhr.montant if cdhr else 0)
    yield r.piste(
        "diagnostic_ir", enjeu=total, legende="de contributions en plus de l'impôt",
        constat=f"Le revenu fiscal de référence est de {eur(rfr)}. Étaler une cession, un dividende ou une prime sur "
                "deux années peut réduire cette charge.",
        suppose=["Aucun revenu exceptionnel n'est lissé."],
        questions=["Ce niveau de revenu est-il habituel ?", "Une cession ou un dividende important est-il prévu ?"])


@regle("niches", THEME, "Surveiller le plafond des avantages fiscaux", pour="impots", facilite=2,
       principe="La plupart des réductions et crédits d'impôt sont limités à 10 000 € par an et par foyer.",
       source="article 200-0 A du code général des impôts")
def _niches(r: Recherche):
    if r.foyer.montant("impot_net") < 3000 and not r.foyer.connait("avantages_fiscaux"):
        raise Non("L'impôt est trop faible pour buter sur ce plafond.")
    total = r.exiger("avantages_fiscaux", "Quels avantages fiscaux avez-vous cette année : Pinel, emploi à domicile, garde ?")
    perdu = total - PLAFOND_DES_NICHES
    if perdu <= 0:
        raise Non(f"Il reste {eur(-perdu)} sous le plafond de {eur(PLAFOND_DES_NICHES)}.")
    yield r.piste(
        enjeu=perdu, legende="d'avantages perdus chaque année",
        constat=f"Le foyer a {eur(total)} d'avantages plafonnés pour un plafond de {eur(PLAFOND_DES_NICHES)}. Le surplus est "
                "perdu, sauf pour les dispositifs qui ont leur propre plafond. Un PER n'entre pas dans ce plafond.",
        suppose=["Aucun avantage outre-mer ou Sofica, dont le plafond est plus haut."],
        questions=["Certaines dépenses peuvent-elles être décalées à l'an prochain ?"])


@regle("dons", THEME, "Donner à une association et réduire l'impôt", pour="impots transmettre", facilite=3,
       mesure="aucune", importance=1,
       principe="Un don à une association réduit l'impôt de 66 % de la somme, dans la limite de 20 % du revenu imposable.",
       source="article 200 du code général des impôts")
def _dons(r: Recherche):
    d = r.declaration()
    if r.impot() < 5000:
        raise Non("L'impôt est trop faible pour en faire un sujet.")
    yield r.piste(
        chiffre=eur(340), legende="de coût réel pour un don de 1 000 €",
        constat=f"Le foyer peut donner jusqu'à {eur(d['revenu_imposable'] * 0.2)} par an avec cet avantage. Le surplus se "
                "reporte sur cinq ans.",
        suppose=["L'association peut délivrer un reçu fiscal."],
        questions=["Soutenez-vous déjà une association, et gardez-vous les reçus ?"])


@regle("ifi", THEME, "Vérifier l'impôt sur la fortune immobilière", pour="impots", facilite=1,
       principe="L'impôt sur la fortune immobilière est dû au-delà de 1 300 000 € d'immobilier net au 1er janvier.",
       source="articles 964 et 977 du code général des impôts")
def _ifi(r: Recherche):
    immobilier = r.foyer.montant("patrimoine_immobilier")
    if immobilier <= _SEUIL_IFI:
        raise Non(f"L'immobilier du foyer ne dépasse pas {eur(_SEUIL_IFI)}.")
    biens = r.biens()
    commun = {
        "constat": f"L'IFI concerne un patrimoine immobilier net de plus de {eur(_SEUIL_IFI)} au 1er janvier. "
                   "La résidence principale compte pour 70 % de sa valeur et une partie des dettes se retire.",
        "questions": ["Détenez-vous des SCPI, ou de l'immobilier dans une assurance-vie ?"]}
    if not biens:
        yield r.piste("ifi", chiffre=eur(immobilier), mesure="aucune", legende="d'immobilier, avant abattement et dettes",
                      suppose=["Le total de la fiche ne sépare pas la résidence principale des autres biens."],
                      **{**commun, "questions": ["Quelle est la valeur de votre résidence principale, et celle de chaque autre bien ?",
                                                 *commun["questions"]]})
        return
    somme = {"residence_principale": sum(b.total for b in biens if b.lire("usage") == PRINCIPALE),
             "scpi_opci": sum(b.total for b in biens if b.lire("usage") == SCPI),
             "autres_biens": sum(b.total for b in biens if b.lire("usage") not in (PRINCIPALE, SCPI, "Local professionnel"))}
    dettes = sum(c.total for c in r.elements("credit") if c.lire("objet") in (PRINCIPALE, "Investissement locatif"))
    ajouts = {c: v for c, v in {**somme, "dettes": dettes}.items() if v > 0}
    sortie = r.calculer("ifi", ajouts)
    impot = euros(kpi(sortie, "IFI à payer"))
    if impot <= 0:
        raise Non("Après l'abattement et les dettes, l'immobilier net passe sous le seuil.")
    yield r.piste("ifi", ajouts=ajouts, enjeu=impot, legende="d'IFI par an",
                  suppose=["Un local professionnel est exonéré. Les dettes des biens sont entièrement déductibles."], **commun)


@regle("tranche_incoherente", "Pièges", "La tranche et le revenu ne vont pas ensemble", pour="impots", facilite=3,
       mesure="aucune", importance=1, principe="La tranche marginale se calcule sur le revenu imposable divisé par les parts.",
       source="article 197 du code général des impôts")
def _tranche_incoherente(r: Recherche):
    lue = r.exiger("tmi", "Quelle tranche marginale votre avis d'impôt indique-t-il ?")
    d = r.declaration()
    calculee = tranche_marginale(d["revenu_imposable"], d["nombre_parts"], d["annee_revenus"])
    if calculee is None or round(float(calculee)) == int(lue):
        raise Non("La tranche de la fiche correspond au revenu et aux parts.")
    if r.impot() == 0:
        raise Non("Le foyer ne paie pas d'impôt : la tranche ne joue pas.")
    yield r.piste(
        chiffre=f"{lue} % ou {pct(float(calculee))}", legende="la fiche, puis le calcul",
        constat="La tranche de la fiche ne correspond pas au revenu imposable et aux parts. L'une des trois valeurs est à revoir : "
                "tous les gains d'impôt en dépendent.",
        questions=["Le revenu, les parts et la tranche viennent-ils du même avis ?"])
