"""Transmettre : les donations, l'assurance-vie, le mariage et les paliers d'âge."""

from __future__ import annotations

from calculateurs_charlie.fiscalite.bareme_usufruit import part_nue_propriete_pct
from calculateurs_charlie.fiscalite.donations_consenties import DELAI_RAPPEL_ANS
from calculateurs_charlie.fiscalite.droits_donation import (
    DON_FAMILIAL_ARGENT, FIN_DONS_2027, abattement_du_lien, age_max_don_familial, dons_de_2027, plafond_don_familial,
)
from calculateurs_charlie.fiscalite.droits_succession import ABATTEMENT_757B_GLOBAL, ABATTEMENT_990I

from ..elements import VIE
from ..foyer import Personne
from .socle import (
    AGE_DONATION, ANS_AVANT_UNE_ECHEANCE, CONJOINT, ENJEU_MINIMAL, LES_DEUX, Effets, Manque, Non, Recherche, Solution,
    anniversaire, eur, euros, majuscule, regle,
)

THEME = "Transmission"
AGE_MAX_DON_FAMILIAL = age_max_don_familial(None)
AGE_ASSURANCE_VIE = 70
_PALIERS_USUFRUIT = (51, 61, 71, 81, 91)
_CLAUSE = "Que disent les clauses bénéficiaires de vos assurances-vie ?"


def droits(sortie: dict | None) -> float:
    """Les droits de tous les héritiers : le premier chiffre du calculateur."""
    return euros(sortie["kpis"][0]["valeur"]) if sortie else 0.0


def droits_estimes(r: Recherche, *, donne: float = 0.0, en_assurance_vie: float = 0.0) -> tuple[float, dict, float]:
    """(droits du foyer, réponses du calculateur, part de chaque enfant par parent).

    `donne` et `en_assurance_vie` : ce qu'un plan sort du patrimoine, pour tout le foyer.
    """
    f = r.foyer
    if f.enfants is None:
        raise Manque("nombre_enfants", "Combien d'enfants avez-vous, y compris d'une autre union ?")
    if not f.enfants:
        raise Non("Le client n'a pas d'enfant.")
    if not f.connait("situation_familiale"):
        raise Manque("situation_familiale", "Quelle est votre situation familiale ?")
    if f.patrimoine_net <= 0:
        raise Manque("patrimoine_immobilier", "Quelle est la valeur de vos biens et de votre épargne ?")
    parents = len(f.personnes)
    vie = min(sum(c.total for c in r.contrats(VIE)), max(0.0, f.montant("patrimoine_financier"))) + en_assurance_vie
    part = round(max(0.0, f.patrimoine_net - donne - vie) / parents / f.enfants, 2)
    ajouts = {"part_taxable": part, "lien": "enfant", "heritiers_meme_part": f.enfants,
              **({"capitaux_avant_70": round(vie / parents / f.enfants, 2)} if vie > 0 else {})}
    sortie = r.calculer("succession", ajouts)
    if sortie is None:
        raise Non("Les droits ne se calculent pas avec ces valeurs.")
    return droits(sortie) * parents, ajouts, part


def _donne_depuis_15_ans(r: Recherche, p: Personne) -> tuple[float, float]:
    """(abattement, don d'argent) déjà utilisés par ce parent envers chaque enfant."""
    abattement = argent = 0.0
    for d in r.elements("donation"):
        ans = r.ans(d, "date")
        if ans is None or ans >= DELAI_RAPPEL_ANS:
            continue
        qui = d.lire("qui")
        part = 0.5 if qui == LES_DEUX and r.foyer.couple else 1.0 if (qui == CONJOINT) == (p is not r.foyer.client) else 0.0
        abattement += part * max(0.0, d.montant("montant") - d.montant("don_argent"))
        argent += part * d.montant("don_argent")
    return abattement, argent


def _nom(r: Recherche, p: Personne) -> str:
    return "client" if p is r.foyer.client else "conjoint"


@regle("succession", THEME, "Anticiper les droits de succession", pour="transmettre", facilite=1, mesure="a_terme",
       principe="Chaque enfant reçoit 100 000 € par parent sans droits. Au-delà, le barème va de 5 % à 45 %.",
       source="articles 777 et 779 du code général des impôts")
def _succession(r: Recherche):
    total, ajouts, part = droits_estimes(r)
    if total < ENJEU_MINIMAL:
        raise Non("Les abattements couvrent la part de chaque enfant.")
    couple, vie = r.foyer.couple, "capitaux_avant_70" in ajouts
    enfant = "chaque enfant" if r.foyer.enfants > 1 else "l'enfant"
    yield r.piste(
        "succession", ajouts=ajouts, enjeu=total, legende="de droits, ordre de grandeur",
        constat=f"Avec {eur(r.foyer.patrimoine_net)} de patrimoine net, {enfant} recevrait environ {eur(part)}"
                + (" de chacun des deux parents" if couple else "") + (", hors assurance-vie." if vie else ".")
                + (f" Les droits seraient de {eur(total / 2)} au décès de chacun." if couple else ""),
        suppose=["Chacun possède la moitié du patrimoine, et tout revient aux enfants." if couple else None,
                 None if r.elements("donation") else "Aucune donation depuis quinze ans.",
                 "Les assurances-vie ont été alimentées avant 70 ans et reviennent aux enfants." if vie else
                 "Aucune assurance-vie : elle suit ses propres règles et réduirait ce montant."],
        questions=[None if r.elements("donation") else "Avez-vous déjà donné à vos enfants, et quand ?",
                   None if vie else "Quelle part de votre épargne est en assurance-vie, et avec quelle clause bénéficiaire ?",
                   "Qui possède quoi dans le couple ?" if couple else None])


@regle("donation", THEME, "Donner de son vivant, sans droits", pour="transmettre", facilite=1, mesure="a_terme",
       principe="Chaque parent peut donner 100 000 € à chaque enfant sans droits, et recommencer tous les quinze ans.",
       source="articles 779 et 784 du code général des impôts")
def _donation(r: Recherche):
    f = r.foyer
    total, reponses, part = droits_estimes(r)
    ages = [p.age(r.jour) for p in f.personnes]
    if all(a is None for a in ages):
        raise Manque("date_naissance", "Quelle est votre date de naissance ?")
    if max(a for a in ages if a is not None) < AGE_DONATION:
        raise Non(f"Personne n'a encore {AGE_DONATION} ans : garder l'argent passe d'abord.")
    abattement = abattement_du_lien("enfant", r.jour.year) or abattement_du_lien("enfant")
    if part <= abattement:
        raise Non("Les abattements couvrent déjà la part de chaque enfant.")
    # Ce que chaque parent peut encore donner, sans descendre sous ce que la succession exonère déjà.
    possibles = [max(0.0, min(abattement - _donne_depuis_15_ans(r, p)[0], part - abattement)) for p in f.personnes]
    if max(possibles) < 5000:
        raise Non("L'abattement est déjà utilisé : il se reconstitue quinze ans après la donation.")

    def effet(fraction: float) -> tuple[float, float]:
        """(droits en moins, capital donné) si chaque parent donne cette fraction."""
        apres = sum(droits(r.calculer("succession", {**reponses, "part_taxable": round(part - d * fraction, 2)})) for d in possibles)
        return total - apres, sum(possibles) * fraction * f.enfants
    gain, _ = effet(1)
    if gain < ENJEU_MINIMAL:
        raise Non("Une donation n'allégerait presque pas les droits.")
    donne = max(possibles)

    def donner(nom: str, fraction: float, niveau: int, attention: str) -> Solution:
        g, capital = effet(fraction)
        return Solution(nom=nom.format(eur(capital)), gain=g, mobilise=capital, bloque="Oui, donné définitivement", reversible=False,
                        delai="Un à deux mois, chez le notaire", niveau=niveau, attention=attention, risque="Moyen",
                        effets=Effets(donne=capital))
    yield r.piste(
        "donation", enjeu=gain, legende="de droits en moins à terme",
        ajouts={"montant": abattement, "lien": "enfant", "donataires_meme_part": f.enfants},
        constat=f"Chaque parent peut donner {eur(abattement)} à chaque enfant sans droits, et recommencer tous "
                f"les quinze ans. Une première donation de {eur(donne)} par enfant"
                + (" et par parent" if f.couple else "") + " allégerait la succession d'autant.",
        suppose=["Le donateur vit encore quinze ans.",
                 "Les donations de la fiche sont complètes." if r.elements("donation") else "Aucune donation depuis quinze ans.",
                 "Le même partage du patrimoine que pour les droits de succession."],
        questions=["De quel capital avez-vous besoin pour vivre sereinement ?",
                   "Vos enfants ont-ils un projet que vous aimeriez aider ?"],
        solutions=[
            donner("Donner un tiers, {} en tout", 1 / 3, 2, "Une clause de retour protège si l'enfant décède avant."),
            donner("Donner tout l'abattement, {} en tout", 1, 3, "Vérifier d'abord le budget de toute la retraite.")])


@regle("donation_15_ans", THEME, "Donner de nouveau après quinze ans", pour="transmettre", facilite=1, mesure="aucune",
       principe="Une donation de plus de quinze ans ne compte plus : l'abattement est de nouveau entier.",
       source="article 784 du code général des impôts")
def _donation_15_ans(r: Recherche):
    if not r.foyer.enfants:
        raise Non("Le client n'a pas d'enfant.")
    if not r.elements("donation"):
        raise Manque("donation", "Avez-vous déjà donné à vos enfants, quand et combien ?")
    datees = [d for d in r.elements("donation") if d.jour("date") and d.montant("montant")]
    if not datees:
        raise Manque("donation", "À quelle date chaque donation a-t-elle été faite ?")
    proches = [d for d in datees if (d_ := anniversaire(d.jour("date"), DELAI_RAPPEL_ANS)) > r.jour
               and (d_ - r.jour).days <= 366 * ANS_AVANT_UNE_ECHEANCE]
    if not proches:
        raise Non("Aucune donation n'atteint ses quinze ans dans les trois prochaines années.")
    d = min(proches, key=lambda x: x.jour("date"))
    yield r.piste(
        "donation", ajouts={"lien": "enfant"}, chiffre=eur(d.montant("montant")), legende="d'abattement retrouvé par enfant",
        echeance=anniversaire(d.jour("date"), DELAI_RAPPEL_ANS),
        constat=f"La donation de {d.jour('date').year} sort du calcul à cette date. Une nouvelle donation sera alors sans droits "
                "dans la même limite.",
        questions=["Souhaitez-vous donner de nouveau ?"])


@regle("don_familial", THEME, "Ajouter un don d'argent exonéré", pour="transmettre", facilite=3, mesure="a_terme",
       principe="Un don d'argent à un enfant majeur est exonéré en plus de l'abattement : jusqu'à 70 000 € en 2027, sans limite "
                "d'âge. Les autres années, 31 865 € et avant 80 ans.",
       source="article 790 G du code général des impôts ; loi n° 2026-1330 de finances pour 2027, article 9", annee=2027)
def _don_familial(r: Recherche):
    total, reponses, part = droits_estimes(r)
    if total < ENJEU_MINIMAL:
        raise Non("Les abattements couvrent déjà la succession.")
    if len(r.naissances) < r.foyer.enfants and r.foyer.a_charge >= r.foyer.enfants:
        raise Manque("enfant_1_date_naissance", "Quelles sont les dates de naissance de vos enfants ?")
    mineurs = sum(a < 18 for a, _ in r.naissances)
    majeurs = r.foyer.enfants - mineurs
    if majeurs <= 0:
        raise Non("Aucun enfant n'est majeur.")
    plafond, age_max = plafond_don_familial(r.jour), age_max_don_familial(r.jour)
    restes = {p: plafond - _donne_depuis_15_ans(r, p)[1] for p in r.foyer.personnes
              if (a := p.age(r.jour)) is not None and a >= AGE_DONATION and (age_max is None or a < age_max)}
    donateurs = [p for p, reste in restes.items() if reste > 0]
    if not donateurs:
        raise Non("Personne n'a l'âge de faire ce don, ou il est déjà utilisé.")
    # Le même montant pour chacun. Si l'épargne ne suffit pas au plafond de 2027, celui des autres années.
    don, disponible = min(restes[p] for p in donateurs), r.foyer.montant("patrimoine_financier")
    if disponible < don * majeurs * len(donateurs):
        don = min(don, DON_FAMILIAL_ARGENT)
    capital = don * majeurs * len(donateurs)
    apres = droits(r.calculer("succession", {**reponses, "part_taxable": max(0, part - don)}))
    gain = (total / len(r.foyer.personnes) - apres) * len(donateurs) * majeurs / r.foyer.enfants
    if gain < ENJEU_MINIMAL or disponible < capital:
        raise Non("L'épargne disponible ou le gain ne suffit pas.")
    # Ce que 2027 permet en plus s'arrête avec l'année ; la règle de toujours, aux 80 ans du donateur.
    exception = dons_de_2027(r.jour) and don > DON_FAMILIAL_ARGENT
    limite = min(FIN_DONS_2027 if exception or p.age(r.jour) >= AGE_MAX_DON_FAMILIAL
                 else anniversaire(p.naissance, AGE_MAX_DON_FAMILIAL) for p in donateurs)
    yield r.piste(
        "donation", enjeu=gain, legende="de droits en moins à terme",
        ajouts={"montant": don, "lien": "enfant", "don_familial_argent": True, "donataires_meme_part": majeurs},
        echeance=limite if (limite - r.jour).days <= 366 * ANS_AVANT_UNE_ECHEANCE else None,
        constat=f"{eur(don)} par enfant majeur et par parent peuvent être donnés sans droits. Une déclaration en ligne "
                "suffit, sans notaire."
                + (" Cette limite plus haute ne vaut que pour les dons de 2027." if exception else ""),
        suppose=["Le donateur vit encore quinze ans, ou le don n'est pas repris dans la succession.", "Le don est en argent."],
        questions=["Avez-vous déjà fait un don de ce type ?"],
        solutions=[Solution(nom=f"Donner {eur(capital)} en tout", gain=gain, mobilise=capital, bloque="Oui, donné définitivement",
                            reversible=False, delai="Déclaration dans le mois du don", niveau=2, effets=Effets(donne=capital),
                            attention="Vérifier d'abord la réserve et le budget de la retraite.")])


@regle("petits_enfants", THEME, "Donner aussi aux petits-enfants", pour="transmettre", facilite=2, mesure="aucune",
       principe="Chaque grand-parent peut donner 31 865 € à chaque petit-enfant sans droits, tous les quinze ans.",
       source="article 790 B du code général des impôts")
def _petits_enfants(r: Recherche):
    age = r.foyer.client.age(r.jour)
    if not r.foyer.enfants or age is None or age < AGE_DONATION:
        raise Non("Le client n'a pas d'enfant, ou il est trop jeune pour ce sujet.")
    nombre = int(r.exiger("petits_enfants", "Avez-vous des petits-enfants ?"))
    if not nombre:
        raise Non("Le client n'a pas de petits-enfants.")
    if droits_estimes(r)[0] < ENJEU_MINIMAL:
        raise Non("Les abattements couvrent déjà la succession.")
    par_donateur = abattement_du_lien("petit_enfant")
    yield r.piste(
        "donation", ajouts={"montant": par_donateur, "lien": "petit_enfant", "donataires_meme_part": nombre},
        chiffre=eur(par_donateur * nombre * len(r.foyer.personnes)), legende="donnés sans droits, en sautant une génération",
        constat=f"Avec {nombre} petit{'s' if nombre > 1 else ''}-enfant{'s' if nombre > 1 else ''}, cet abattement s'ajoute à celui des "
                "enfants. Le don d'argent exonéré est aussi possible s'ils sont majeurs.",
        questions=["Vos enfants sont-ils d'accord pour que vous aidiez directement leurs enfants ?"])


@regle("usufruit", THEME, "Donner la nue-propriété avant un palier d'âge", pour="transmettre", facilite=1, mesure="aucune",
       principe="La nue-propriété se taxe sur une part du bien qui monte avec l'âge du donateur, de dix ans en dix ans.",
       source="article 669 du code général des impôts")
def _palier_usufruit(r: Recherche):
    f = r.foyer
    if droits_estimes(r)[0] < ENJEU_MINIMAL or f.montant("patrimoine_immobilier") <= 0:
        raise Non("Il n'y a pas de droits à prévoir, ou pas d'immobilier à donner.")
    trouve = False
    for p in f.personnes:
        age = p.age(r.jour)
        palier = next((a for a in _PALIERS_USUFRUIT if age is not None and age < a), None)
        if palier is None or palier < AGE_DONATION or palier - age > ANS_AVANT_UNE_ECHEANCE:
            continue
        trouve = True
        avant, apres = part_nue_propriete_pct(palier - 1), part_nue_propriete_pct(palier)
        yield r.piste(
            "demembrement", cle=f"usufruit_{palier}_{_nom(r, p)}", titre=f"Donner la nue-propriété avant {palier} ans",
            ajouts={"valeur_pleine_propriete": f.montant("patrimoine_immobilier"), "age_usufruitier": age},
            chiffre=f"{avant:.0f} % puis {apres:.0f} %", legende="de la valeur du bien, taxés à la donation",
            constat=f"{majuscule(p.nom)} a {age} ans. Une nue-propriété donnée avant {palier} ans compte pour "
                    f"{avant:.0f} % de la valeur du bien, puis pour {apres:.0f} %. Le donateur garde l'usage ou les loyers.",
            suppose=["Le donateur garde l'usufruit jusqu'à son décès.",
                     "Le calcul prend tout l'immobilier de la fiche, à limiter au bien concerné."],
            questions=["Quels biens souhaitez-vous garder dans la famille ?"], echeance=anniversaire(p.naissance, palier))
    if not trouve:
        raise Non("Personne n'approche d'un changement de palier.")


@regle("avant_70", THEME, "Verser sur l'assurance-vie avant 70 ans", pour="transmettre", facilite=3, mesure="aucune", importance=3,
       principe="Les versements d'avant 70 ans profitent de 152 500 € par bénéficiaire, contre 30 500 € pour tous après.",
       source="articles 990 I et 757 B du code général des impôts")
def _avant_70_ans(r: Recherche):
    trouve = False
    for p in r.foyer.personnes:
        age = p.age(r.jour)
        if age is None or not AGE_ASSURANCE_VIE - ANS_AVANT_UNE_ECHEANCE <= age < AGE_ASSURANCE_VIE:
            continue
        trouve = True
        yield r.piste(
            "diagnostic_succession", cle=f"avant_70_{_nom(r, p)}", chiffre=eur(ABATTEMENT_990I),
            legende="par bénéficiaire sans prélèvement au décès",
            constat=f"{majuscule(p.nom)} a {age} ans. Les versements faits avant 70 ans profitent de cet "
                    f"abattement par bénéficiaire. Après, il n'est plus que de {eur(ABATTEMENT_757B_GLOBAL)} pour tous les "
                    "bénéficiaires, gains exonérés. Les versements sur un PER ne se déduisent plus non plus.",
            suppose=["Le bénéficiaire n'est ni le conjoint ni le partenaire de Pacs, déjà exonérés."],
            questions=[None if r.contrats(VIE) else "Quels contrats d'assurance-vie avez-vous, ouverts à quelle date ?",
                       "Qui sont les bénéficiaires désignés ?"],
            echeance=anniversaire(p.naissance, AGE_ASSURANCE_VIE))
    if not trouve:
        raise Non("Personne n'a entre 67 et 70 ans.")


@regle("av_transmission", THEME, "Loger une part de l'épargne en assurance-vie", pour="transmettre", facilite=3, mesure="a_terme",
       principe="Au décès, l'assurance-vie alimentée avant 70 ans verse 152 500 € par bénéficiaire sans prélèvement.",
       source="article 990 I du code général des impôts")
def _av_transmission(r: Recherche):
    f = r.foyer
    total, _, part = droits_estimes(r)
    abattement = abattement_du_lien("enfant")
    if part <= abattement:
        raise Non("Les abattements couvrent déjà la part de chaque enfant.")
    if not r.contrats():
        raise Manque("contrat", "Quelle part de votre épargne est en assurance-vie, et avec quelle clause bénéficiaire ?")
    jeunes = [p for p in f.personnes if (a := p.age(r.jour)) is not None and AGE_DONATION <= a < AGE_ASSURANCE_VIE]
    if not jeunes:
        raise Non("Personne n'a entre 50 et 70 ans.")
    vie = sum(c.total for c in r.contrats(VIE))
    libre = max(0.0, f.montant("patrimoine_financier") - vie - f.montant("patrimoine_liquidites") * 0.5)
    place = max(0.0, ABATTEMENT_990I * f.enfants * len(jeunes) - vie)
    montant = min(libre, place, (part - abattement) * f.enfants * len(f.personnes)) // 1000 * 1000
    if montant < 10_000:
        raise Non("Il reste trop peu d'épargne à placer ainsi, ou l'abattement est déjà utilisé.")

    def effet(m: float) -> float:
        return total - droits_estimes(r, en_assurance_vie=m)[0]
    gain = effet(montant)
    if gain < ENJEU_MINIMAL:
        raise Non("Le gain serait trop faible.")
    moitie = montant / 2 // 1000 * 1000
    yield r.piste(
        "succession", enjeu=gain, legende="de droits en moins à terme",
        ajouts=droits_estimes(r, en_assurance_vie=montant)[1],
        constat=f"{eur(montant)} d'épargne hors assurance-vie pourraient y être logés avant 70 ans. L'argent reste disponible.",
        suppose=["Les bénéficiaires sont les enfants, à parts égales.",
                 "La moitié des livrets reste en réserve."],
        questions=["Un contrat existant peut-il recevoir ce versement ?", "Vos placements actuels ont-ils une plus-value à vendre ?"],
        solutions=[
            Solution(nom=f"Placer {eur(moitie)}", gain=effet(moitie), mobilise=moitie, risque="Faible", niveau=1, delai="Un mois",
                     effets=Effets(hors_succession=moitie), attention="Des versements très élevés par rapport aux moyens peuvent être contestés."),
            Solution(nom=f"Placer {eur(montant)}", gain=gain, mobilise=montant, risque="Moyen", niveau=2, delai="Un mois",
                     effets=Effets(hors_succession=montant), attention="Des versements très élevés par rapport aux moyens peuvent être contestés.")])


@regle("clause", THEME, "Relire la clause bénéficiaire", pour="transmettre proteger", facilite=3, mesure="aucune", importance=3,
       principe="L'assurance-vie va au bénéficiaire désigné, hors succession. Une clause ancienne peut viser la mauvaise personne.",
       source="articles L132-8 et L132-12 du code des assurances")
def _clause(r: Recherche):
    contrats = r.contrats(VIE)
    if not contrats:
        if r.contrats():
            raise Non("Le foyer n'a pas d'assurance-vie.")
        raise Manque("contrat", _CLAUSE)
    a_voir = [c for c in contrats if c.lire("clause") in (None, "À vérifier")]
    divorce = r.foyer.situation in ("Divorcé(e)", "Séparé(e)", "Veuf(ve)")
    if divorce:
        a_voir = [c for c in contrats if c.lire("clause") in (None, "À vérifier", "Conjoint, puis enfants")]
    demembrer = not a_voir and r.foyer.situation == "Marié(e)" and bool(r.foyer.enfants) and sum(c.total for c in contrats) >= 300_000 \
        and all(c.lire("clause") == "Conjoint, puis enfants" for c in contrats)
    if not a_voir and not demembrer:
        raise Non("Les clauses sont connues et ne posent pas de question.")
    montant = sum(c.total for c in (a_voir or contrats))
    yield r.piste(
        chiffre=eur(montant), legende="à verser au bon bénéficiaire",
        titre="Étudier une clause démembrée" if demembrer else "",
        constat="Tout irait au conjoint, puis les enfants paieraient des droits au second décès. Une clause démembrée donne l'usage au "
                "conjoint et garantit la part des enfants." if demembrer else
                f"La clause de {len(a_voir)} contrat{'s' if len(a_voir) > 1 else ''} est à relire"
                + (" : la situation familiale a changé." if divorce else "."),
        questions=[_CLAUSE, "Un bénéficiaire est-il décédé, ou votre situation a-t-elle changé depuis l'ouverture ?"])


@regle("regime_matrimonial", THEME, "Adapter le contrat de mariage", pour="proteger transmettre", facilite=1, mesure="aucune",
       principe="Un couple marié peut changer de régime ou ajouter une clause au profit du survivant.",
       source="articles 1397 et 1515 du code civil")
def _regime_matrimonial(r: Recherche):
    f = r.foyer
    if f.situation != "Marié(e)":
        raise Non("Le client n'est pas marié.")
    regime = r.exiger("regime_matrimonial", "Avez-vous signé un contrat de mariage, et lequel ?")
    age = f.client.age(r.jour) or 0
    separes = str(regime).startswith("Séparation de biens")
    entrepreneur = f.client.statut in ("Chef d'entreprise", "Travailleur non salarié (TNS)", "Profession libérale")
    if separes and age >= 55:
        constat = ("En séparation de biens, le conjoint le moins fortuné n'a droit à rien sur les biens de l'autre au divorce, et le survivant "
                   "dépend de la succession. Une société d'acquêts limitée au logement peut le protéger.")
    elif regime == "Communauté réduite aux acquêts" and entrepreneur and f.montant("patrimoine_professionnel") > 0:
        constat = "En communauté, l'entreprise créée pendant le mariage est commune et ses risques touchent les biens du couple."
    elif regime == "Communauté réduite aux acquêts" and age >= 60 and not f.lues.get("enfants_autre_union"):
        constat = ("Une clause de préciput laisse le survivant prélever le logement ou une épargne avant tout partage, sans droits. "
                   "Le notaire l'ajoute au contrat.")
    else:
        raise Non("Le régime actuel ne pose pas de question évidente.")
    yield r.piste("diagnostic_succession", chiffre=str(regime).split(" réduite")[0], legende="régime actuel du couple", constat=constat,
                  questions=["Qui possède quoi dans le couple ?", "Que doit garder le survivant pour vivre comme aujourd'hui ?"])
