"""Protéger : le revenu, la famille, et les volontés écrites."""

from __future__ import annotations

from ..elements import CONJOINT, PRINCIPALE
from .socle import ENJEU_MINIMAL, Manque, Non, Recherche, Solution, eur, euros, kpi, majuscule, regle
from .transmission import droits

THEME = "Protection"
AGE_MANDAT = 60
_ARRET = "Arrêt de travail : manque par mois au 4e mois"
_DECES = "Décès : capital à couvrir"


def _diagnostics(r: Recherche):
    """(rang, qui, réponses avec les contrats, ajouts, sortie) pour chaque membre du foyer."""
    vus = False
    for rang, _, valeurs in r.personnes("diagnostic_prevoyance"):
        conjoint = bool(rang)
        contrats = [p for p in r.elements("prevoyance") if (p.lire("qui") == CONJOINT) == conjoint]
        ajouts = {}
        for champ, cle in (("capital_deces_contrats", "capital_deces"), ("ij_contrats_jour", "ij"),
                           ("rente_invalidite_contrats", "rente_invalidite")):
            if total := sum(p.montant(cle) for p in contrats):
                ajouts[champ] = total
        franchises = [int(p.montant("franchise")) for p in contrats if p.lire("franchise") is not None and p.montant("ij")]
        if franchises:
            ajouts["franchise_contrats_jours"] = max(franchises)
        quotite = "quotite_conjoint" if conjoint else "quotite_client"
        credits = [c for c in r.elements("credit") if c.lire(quotite) is not None]
        if credits:
            ajouts["capital_restant_du"] = sum(c.total for c in credits)
            ajouts["capital_assure_deces"] = sum(c.total * c.montant(quotite) / 100 for c in credits)
        sortie = r.calculer("diagnostic_prevoyance", {**valeurs, **ajouts})
        if sortie is None:
            continue
        vus = True
        yield rang, ("le conjoint" if conjoint else r.foyer.client.nom), valeurs, ajouts, sortie
    if not vus:
        if not r.foyer.connait("statut_professionnel"):
            raise Manque("statut_professionnel", "Quelle est votre situation professionnelle ?")
        raise Non("Le diagnostic de prévoyance ne s'applique pas à ce foyer.")


def _suffixe(rang) -> str:
    return "conjoint" if rang else "client"


@regle("arret", THEME, "Maintenir le revenu en cas d'arrêt", pour="proteger", facilite=2, mesure="capital", importance=3,
       principe="L'assurance maladie ne remplace qu'une partie du revenu pendant un arrêt de travail.",
       source="articles L323-1 et R323-4 du code de la sécurité sociale")
def _arret(r: Recherche):
    trouve = False
    for rang, qui, valeurs, ajouts, sortie in _diagnostics(r):
        manque = kpi(sortie, _ARRET)
        liberal = valeurs.get("statut") == "profession_liberale" and not valeurs.get("caisse_liberale")
        if euros(manque) * 12 < ENJEU_MINIMAL:
            continue
        trouve = True
        yield r.piste(
            "diagnostic_prevoyance", cle=f"arret_{_suffixe(rang)}", objet=rang, ajouts=ajouts, enjeu=euros(manque) * 12,
            titre=f"Maintenir le revenu en cas d'arrêt : {qui}", kpi=_ARRET, chiffre=manque,
            legende="de moins par mois, au quatrième mois d'arrêt",
            constat="Le régime obligatoire ne remplace qu'une partie du revenu d'activité. Le reste dépend "
                    "de l'employeur et des contrats souscrits.",
            suppose=["Les contrats décrits dans la fiche sont comptés." if ajouts.get("ij_contrats_jour") else
                     "Aucun contrat de prévoyance : la fiche n'en décrit pas.",
                     "Aucune indemnité de la caisse de la profession, à préciser dans le calcul." if liberal else None],
            questions=[f"{majuscule(qui)} : quel contrat de prévoyance, par l'employeur ou à titre personnel ?",
                       "De quelle caisse de retraite et de prévoyance dépendez-vous ?" if liberal else None],
            solutions=[
                Solution(nom="Vérifier le contrat de l'employeur", niveau=1, delai="Une semaine",
                         attention="La convention collective peut déjà couvrir ce manque."),
                Solution(nom="Souscrire un contrat individuel", niveau=2, delai="Un mois", bloque="Cotisation non récupérée",
                         attention="Le questionnaire de santé et la franchise font le prix.")])
    if not trouve:
        raise Non("Le revenu est maintenu, ou personne ne travaille.")


@regle("invalidite", THEME, "Prévoir l'invalidité", pour="proteger", facilite=2, mesure="capital", importance=3,
       principe="En invalidité, la pension de base est plafonnée et souvent loin du revenu d'activité.",
       source="articles L341-4 et R341-4 du code de la sécurité sociale")
def _invalidite(r: Recherche):
    trouve = False
    for rang, qui, _, ajouts, sortie in _diagnostics(r):
        voulu, recu = euros(kpi(sortie, "Revenu net à maintenir par mois")), kpi(sortie, "Invalidité totale : revenu net par mois")
        manque = voulu - euros(recu)
        if recu is None or voulu <= 0 or manque / voulu < 0.2 or manque * 12 < ENJEU_MINIMAL:
            continue
        trouve = True
        yield r.piste(
            "diagnostic_prevoyance", cle=f"invalidite_{_suffixe(rang)}", objet=rang, ajouts=ajouts, enjeu=manque * 12,
            titre=f"Prévoir l'invalidité : {qui}", kpi="Invalidité totale : revenu net par mois", chiffre=eur(manque),
            legende="de moins par mois en invalidité totale",
            constat=f"Le revenu à maintenir est de {eur(voulu)} par mois. Il resterait {recu}.",
            suppose=["Les contrats décrits dans la fiche sont comptés." if ajouts.get("rente_invalidite_contrats") else
                     "Aucune rente d'invalidité : la fiche n'en décrit pas."],
            questions=[f"{majuscule(qui)} : votre contrat prévoit-il une rente d'invalidité, et à partir de quel taux ?"])
    if not trouve:
        raise Non("L'invalidité ne creuse pas le revenu, ou personne ne travaille.")


@regle("deces", THEME, "Protéger la famille en cas de décès", pour="proteger", facilite=2, mesure="capital", importance=3,
       principe="Le capital décès du régime obligatoire est faible face aux années de revenu à remplacer.",
       source="articles L361-1 et D361-1 du code de la sécurité sociale")
def _deces(r: Recherche):
    trouve = False
    for rang, qui, _, ajouts, sortie in _diagnostics(r):
        capital = kpi(sortie, _DECES)
        if euros(capital) < 10_000:
            continue
        trouve = True
        yield r.piste(
            "diagnostic_prevoyance", cle=f"deces_{_suffixe(rang)}", objet=rang, ajouts=ajouts, enjeu=euros(capital),
            titre=f"Protéger la famille en cas de décès : {qui}", kpi=_DECES, chiffre=capital.replace(" à couvrir", ""),
            legende="de capital à couvrir",
            constat="C'est l'ordre de grandeur du capital qui maintiendrait le niveau de vie de la famille.",
            suppose=["Les contrats décrits dans la fiche sont comptés." if ajouts else
                     "Aucun capital décès ni assurance d'emprunt en plus du régime obligatoire."],
            questions=[f"{majuscule(qui)} : quels capitaux décès sont prévus, et pour qui ?",
                       None if "capital_assure_deces" in ajouts else "Vos crédits sont-ils assurés, et pour quelle part de chacun ?"],
            solutions=[
                Solution(nom="Une assurance décès jusqu'à la fin des études", niveau=1, delai="Un mois", bloque="Cotisation non récupérée",
                         attention="Le capital peut baisser avec les années, comme le besoin."),
                Solution(nom="Un capital et une rente pour les enfants", niveau=2, delai="Un mois", bloque="Cotisation non récupérée",
                         attention="La rente éducation paie les études sans dépendre d'un placement.")])
    if not trouve:
        raise Non("La famille garderait son niveau de vie, ou personne n'en dépend.")


@regle("quotites", THEME, "Vérifier la part assurée de chaque emprunteur", pour="proteger", facilite=3, mesure="aucune", importance=3,
       principe="Au décès d'un emprunteur, l'assurance ne rembourse que sa part assurée du prêt.",
       source="article L313-28 du code de la consommation")
def _quotites(r: Recherche):
    if not r.foyer.couple:
        raise Non("Le client n'emprunte pas en couple.")
    credits = [c for c in r.elements("credit") if c.lire("objet") == PRINCIPALE]
    if not credits:
        if r.foyer.montant("dettes") > 0 and not r.elements("credit"):
            raise Manque("credit", "Quels crédits remboursez-vous, et quelle part chacun assure-t-il ?")
        raise Non("Le couple ne rembourse pas de crédit pour son logement.")
    if any(c.lire("quotite_client") is None or c.lire("quotite_conjoint") is None for c in credits):
        raise Manque("credit", "Quelle part du prêt est assurée sur chacun de vous ?")
    reste = {cle: sum(c.total * (1 - c.montant(cle) / 100) for c in credits) for cle in ("quotite_client", "quotite_conjoint")}
    pire = max(reste, key=reste.get)
    if reste[pire] < 20_000:
        raise Non("Chacun est assuré pour presque tout le prêt.")
    qui = r.foyer.client.nom if pire == "quotite_client" else "le conjoint"
    yield r.piste(
        chiffre=eur(reste[pire]), legende="resteraient à rembourser par le survivant",
        constat=f"Si {qui} décède, l'assurance ne solderait pas tout le prêt du logement.",
        questions=["Le survivant pourrait-il payer la mensualité avec son seul revenu ?"])


@regle("testament", THEME, "Écrire un testament", pour="proteger transmettre", facilite=3, mesure="aucune", importance=3,
       principe="Sans testament, le partenaire de Pacs ou de vie n'hérite de rien, et la loi choisit seule.",
       source="articles 731 et 969 du code civil")
def _testament(r: Recherche):
    f = r.foyer
    non_maries = f.situation in ("Union libre", "Pacsé(e)")
    recompose = bool(f.montant("enfants_autre_union"))
    seul_sans_enfant = not f.couple and f.enfants == 0 and f.patrimoine_net > 50_000
    if not (non_maries or recompose or seul_sans_enfant):
        raise Non("La loi protège déjà la famille dans cette situation, sauf souhait particulier.")
    if r.exiger("testament", "Avez-vous rédigé un testament ?") is True:
        raise Non("Un testament existe. Vérifiez seulement qu'il est à jour.")
    yield r.piste(
        "diagnostic_succession", chiffre="Aucun testament", legende="sur la fiche",
        constat="Le partenaire n'hérite de rien sans testament." if non_maries else
                "Avec des enfants de plusieurs unions, un testament évite l'indivision et les conflits." if recompose else
                "Sans enfant ni conjoint, la loi désigne les parents, puis les frères et sœurs, puis des cousins, avec des droits élevés.",
        questions=["À qui voulez-vous laisser quoi ?", "Qui doit pouvoir rester dans le logement ?"],
        solutions=[Solution(nom="Un testament écrit à la main", niveau=1, delai="Un jour", attention="Entièrement manuscrit, daté et signé."),
                   Solution(nom="Un testament chez le notaire", niveau=2, delai="Deux semaines", attention="Plus sûr, et difficile à contester.")])


@regle("donation_epoux", THEME, "Signer une donation entre époux", pour="proteger", facilite=3, mesure="aucune", importance=3,
       principe="La donation entre époux donne plus de choix au survivant que la loi seule.",
       source="articles 757 et 1094-1 du code civil")
def _donation_epoux(r: Recherche):
    f = r.foyer
    if f.situation != "Marié(e)" or not f.enfants:
        raise Non("Le client n'est pas marié avec des enfants.")
    if r.exiger("donation_entre_epoux", "Avez-vous signé une donation entre époux ?") is True:
        raise Non("La donation entre époux est déjà signée.")
    recompose = bool(f.montant("enfants_autre_union"))
    yield r.piste(
        "diagnostic_succession", chiffre="Un quart" if recompose else "Un quart ou l'usufruit", legende="de la succession, sans rien signer",
        constat="Avec un enfant d'une autre union, le survivant ne reçoit qu'un quart en pleine propriété : il peut perdre l'usage du logement. "
                "La donation entre époux lui rend le choix de l'usufruit." if recompose else
                "Sans acte, le survivant choisit entre un quart en propriété et la totalité en usufruit. La donation entre époux ajoute "
                "d'autres partages, à choisir au moment du décès.",
        questions=["De quoi le survivant aurait-il besoin pour garder son niveau de vie ?"],
        solutions=[Solution(nom="Signer la donation chez le notaire", niveau=1, delai="Deux semaines",
                            attention="Elle s'annule à tout moment, sauf si elle est dans le contrat de mariage.")])


@regle("partenaire", THEME, "Protéger le partenaire", pour="proteger", facilite=2, mesure="aucune", importance=3,
       principe="Hors mariage, le partenaire n'est pas héritier. En union libre, un legs est taxé à 60 %.",
       source="article 777 du code général des impôts ; articles 731 et 515-6 du code civil")
def _partenaire(r: Recherche):
    situation = r.foyer.situation
    if situation not in ("Union libre", "Pacsé(e)"):
        raise Non("Le client n'est ni pacsé ni en union libre.")
    libre = situation == "Union libre"
    montant = droits(r.calculer("succession", {"part_taxable": 100_000, "lien": "autre"})) if libre else 0
    yield r.piste(
        "diagnostic_succession", chiffre=eur(montant) if libre else "Aucune part",
        legende="de droits sur 100 000 € légués" if libre else "d'héritage sans testament",
        constat="En union libre, le partenaire n'hérite de rien sans testament, et un legs est lourdement taxé."
        if libre else "Le partenaire de Pacs n'hérite de rien sans testament. Avec un testament, il ne paie aucun droit de succession.",
        questions=["Le logement appartient-il aux deux ?", "Avez-vous désigné votre partenaire dans vos assurances-vie ?"],
        solutions=[Solution(nom="Le désigner dans une assurance-vie", niveau=1, delai="Une semaine",
                            attention="152 500 € sans prélèvement, même en union libre, pour les versements d'avant 70 ans."),
                   Solution(nom="Se pacser, avec un testament" if libre else "Se marier", niveau=2, delai="Un à trois mois",
                            attention="Aucun droit de succession entre partenaires de Pacs ou époux.")])


@regle("mandat_protection", THEME, "Signer un mandat de protection future", pour="proteger", facilite=2, mesure="aucune",
       principe="On peut choisir à l'avance qui s'occupera de ses affaires en cas de perte de capacité.",
       source="article 477 du code civil")
def _mandat(r: Recherche):
    age = r.foyer.client.age(r.jour)
    if age is None:
        raise Manque("date_naissance", "Quelle est votre date de naissance ?")
    dirige = r.foyer.montant("patrimoine_professionnel") > 0
    if age < AGE_MANDAT and not dirige:
        raise Non(f"Le client a moins de {AGE_MANDAT} ans et ne dirige pas d'entreprise.")
    if r.exiger("mandat_protection", "Avez-vous signé un mandat de protection future ?") is True:
        raise Non("Le mandat est déjà signé.")
    yield r.piste(
        chiffre="Aucun mandat", legende="sur la fiche",
        constat="Sans mandat, un juge désigne la personne qui gère, et chaque grande décision passe par lui."
                + (" Une entreprise peut rester bloquée pendant ce temps." if dirige else ""),
        questions=["À qui feriez-vous confiance pour gérer vos affaires ?"])


@regle("famille_recomposee", THEME, "Équilibrer la famille recomposée", pour="transmettre proteger", facilite=1, mesure="aucune", importance=3,
       principe="L'enfant du conjoint n'est pas héritier. Un legs en sa faveur est taxé à 60 %.",
       source="articles 777 et 786 du code général des impôts")
def _famille_recomposee(r: Recherche):
    if not r.foyer.couple or not r.foyer.enfants:
        raise Non("Le client n'a pas de famille recomposée.")
    if not r.exiger("enfants_autre_union", "Avez-vous, l'un ou l'autre, des enfants d'une autre union ?"):
        raise Non("Tous les enfants sont ceux du couple.")
    yield r.piste(
        "diagnostic_succession", ajouts={}, chiffre=str(n := int(r.foyer.montant("enfants_autre_union"))),
        legende=f"enfant{'s' if n > 1 else ''} d'une autre union",
        constat="L'ordre des décès change ce que chaque enfant reçoit. Les biens passés au conjoint vont ensuite à ses seuls enfants.",
        questions=["Voulez-vous que tous les enfants reçoivent la même chose ?", "Une adoption simple a-t-elle été envisagée ?"],
        solutions=[Solution(nom="Répartir avec les clauses d'assurance-vie", niveau=1, delai="Un mois",
                            attention="Un beau-fils ou une belle-fille y a droit à 152 500 € sans prélèvement."),
                   Solution(nom="Adopter l'enfant du conjoint", niveau=3, delai="Six mois à un an", reversible=False,
                            attention="L'adoption simple n'ouvre le barème des enfants que sous conditions.")])


@regle("reversion", THEME, "Savoir qui aurait une pension de réversion", pour="proteger retraite", facilite=2, mesure="aucune",
       principe="La pension de réversion est réservée au conjoint marié ou à l'ancien conjoint.",
       source="article L353-1 du code de la sécurité sociale")
def _reversion(r: Recherche):
    if r.foyer.situation not in ("Union libre", "Pacsé(e)"):
        raise Non("Le client n'est ni pacsé ni en union libre.")
    pension = sum(p.pension for p in r.foyer.personnes)
    age = max((a for p in r.foyer.personnes if (a := p.age(r.jour)) is not None), default=0)
    if age < 50:
        raise Non("Le sujet devient concret à partir de 50 ans.")
    yield r.piste(
        chiffre="0 €", legende="de réversion hors mariage",
        constat="Au décès de l'un, l'autre ne toucherait rien de sa retraite, quelle que soit la durée de la vie commune."
                + (f" Le foyer vit avec {eur(pension)} de pensions par an." if pension else ""),
        questions=["Le mariage a-t-il été envisagé pour cette raison ?"])
