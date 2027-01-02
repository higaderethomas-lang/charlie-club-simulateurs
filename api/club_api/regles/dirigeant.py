"""Le dirigeant : se payer, faire travailler la trésorerie, vendre ou transmettre."""

from __future__ import annotations

from calculateurs_charlie.boite_a_outils.dirigeant import millesimes_dirigeant

from ..elements import CONJOINT, Element
from .socle import ENJEU_MINIMAL, Effets, Manque, Non, Recherche, Solution, eur, euros, kpi, regle
from .transmission import droits

THEME = "Dirigeant"
# La dernière année dont les cotisations et l'impôt sont tous deux chargés.
ANNEE_DES_COTISATIONS = max(millesimes_dirigeant())
_SOCIETE = "Pouvez-vous décrire votre société : valeur, part détenue, prix payé, trésorerie et résultat ?"
_STATUTS = ("Chef d'entreprise", "Travailleur non salarié (TNS)", "Profession libérale")


def _societes(r: Recherche) -> list[Element]:
    societes = r.elements("societe")
    if not societes:
        if r.foyer.montant("patrimoine_professionnel") <= 0 and r.foyer.client.statut not in _STATUTS:
            raise Non("Le client ne détient pas de société.")
        raise Manque("societe", _SOCIETE)
    return societes


def _principale(r: Recherche, *cles: str) -> Element:
    """La plus grosse société, avec ces champs remplis."""
    s = max(_societes(r), key=lambda x: x.total)
    if any(s.lire(c) is None for c in cles):
        raise Manque("societe", _SOCIETE)
    return s


def _cession(r: Recherche, s: Element, part: float = 1.0, **reste) -> tuple[float, dict]:
    """(impôt sur la vente de cette part des titres, réponses)."""
    d = r.declaration()
    annee = min(2026, max(2025, (s.jour("cession") or r.jour).year))
    ajouts = {"prix_cession": round(s.total * part, 2), "prix_acquisition": round(s.montant("prix_revient") * part, 2),
              "annee_cession": annee, **reste}
    base = {k: v for k, v in d.items() if k != "annee_revenus" and v is not None}
    sortie = r.calculer("cession_titres", {**r.reprises("cession_titres"), **base, **ajouts})
    if sortie is None:
        raise Non("L'impôt sur la vente ne se calcule pas avec ces valeurs.")
    return ajouts["prix_cession"] - euros(kpi(sortie, "Produit net encaissé")), ajouts


@regle("entreprise", THEME, "Préparer la suite de l'entreprise", pour="transmettre retraite", facilite=1, mesure="aucune", importance=3,
       principe="Vendre, donner puis vendre, ou transmettre : chaque voie a ses délais et ses engagements.",
       source="articles 150-0 D ter et 787 B du code général des impôts")
def _entreprise(r: Recherche):
    valeur = r.foyer.montant("patrimoine_professionnel")
    if valeur <= 0:
        raise Non("La fiche ne montre pas de patrimoine professionnel.")
    yield r.piste(
        "cession_titres", chiffre=eur(valeur), legende="de patrimoine professionnel",
        constat="Vendre, donner puis vendre, ou transmettre aux enfants : la fiscalité change du tout au tout, "
                "et les engagements à prendre se préparent des années à l'avance.",
        questions=["À quel âge pensez-vous passer la main, et à qui ?", "Comment la valeur de l'entreprise a-t-elle été estimée ?"])


@regle("remuneration", THEME, "Équilibrer salaire et dividendes", pour="revenus impots", facilite=2,
       principe="Le salaire paie des cotisations et ouvre des droits. Le dividende paie l'impôt des sociétés puis le prélèvement forfaitaire.",
       source="articles 111 bis, 117 quater et 219 du code général des impôts")
def _remuneration(r: Recherche):
    s = _principale(r, "resultat", "remuneration")
    if s.montant("resultat") <= 0:
        raise Non("La société n'a pas de résultat à répartir.")
    if s.lire("activite") in ("Holding", "Immobilière"):
        raise Non("Ce partage se calcule sur la société d'exploitation.")
    if r.foyer.client.statut == "Travailleur non salarié (TNS)":
        raise Manque("statut_professionnel", "Êtes-vous président de SAS ou gérant majoritaire, et quel est le capital de la société ?")
    d = r.declaration()
    ajouts = {"statut": "president_sas", "resultat_avant_remuneration": s.montant("resultat"), "annee": ANNEE_DES_COTISATIONS,
              "cout_remuneration": min(s.montant("remuneration"), s.montant("resultat")), "part_distribuee_pct": 100}
    sortie = r.calculer("remuneration_dirigeant", {**r.reprises("remuneration_dirigeant"), "situation": d["situation"],
                                                   "nombre_parts": d["nombre_parts"], **ajouts})
    actuel, mieux = euros(kpi(sortie, "Revenu disponible du dirigeant")), euros(kpi(sortie, "Revenu disponible au meilleur partage"))
    cout = kpi(sortie, "Coût de la rémunération au meilleur partage")
    if mieux - actuel < 1000:
        raise Non("Le partage actuel est proche du meilleur.")
    yield r.piste(
        "remuneration_dirigeant", ajouts=ajouts, enjeu=mieux - actuel, legende="de revenu disponible en plus par an",
        kpi="Revenu disponible au meilleur partage",
        constat=f"Avec {eur(s.montant('resultat'))} de résultat, le revenu disponible le plus haut correspond à une rémunération qui "
                f"coûte {cout} à la société, contre {eur(ajouts['cout_remuneration'])} aujourd'hui.",
        suppose=["Un président de SAS. Tout le bénéfice est distribué.", f"Cotisations de {ANNEE_DES_COTISATIONS}, et autres revenus du foyer non comptés."],
        questions=["De quel revenu avez-vous besoin chaque mois ?", "Votre retraite et votre prévoyance dépendent-elles de ce salaire ?"],
        solutions=[
            Solution(nom="Faire la moitié du chemin", gain=(mieux - actuel) / 2, niveau=1, delai="Prochain exercice",
                     attention="Garder au moins quatre trimestres de retraite par an.", effets=Effets(revenu_an=(mieux - actuel) / 2, pendant=r.ans_d_activite)),
            Solution(nom="Aller au meilleur partage", gain=mieux - actuel, niveau=3, delai="Prochain exercice", risque="Moyen",
                     attention="Moins de salaire veut dire moins de retraite et moins de prévoyance.",
                     effets=Effets(revenu_an=mieux - actuel, pendant=r.ans_d_activite))])


@regle("tresorerie", THEME, "Faire travailler la trésorerie de la société", pour="epargner", facilite=2, mesure="aucune",
       principe="La trésorerie qui dépasse le besoin de l'activité peut être placée par la société, ou distribuée.",
       source="article 238 septies E du code général des impôts ; article 219 du même code")
def _tresorerie(r: Recherche):
    s = _principale(r, "tresorerie")
    if s.lire("besoin") is None:
        raise Manque("societe", "Quelle trésorerie votre société doit-elle garder pour tourner ?")
    dort = s.montant("tresorerie") - s.montant("besoin")
    if dort < 20_000:
        raise Non("La trésorerie correspond au besoin de l'activité.")
    net = dort * (1 - 0.314)
    yield r.piste(
        chiffre=eur(dort), legende="de trésorerie au-delà du besoin",
        constat=f"{s.nom} garde plus que son besoin. Trop de trésorerie peut aussi compliquer une vente ou un pacte Dutreil.",
        suppose=["Le besoin indiqué couvre les mois difficiles."],
        questions=["Un investissement est-il prévu dans les deux ans ?", "La société peut-elle bloquer une partie de cette somme ?"],
        solutions=[
            Solution(nom="Des comptes à terme", niveau=1, delai="Une semaine", bloque="Un à trois ans, au choix",
                     attention="Répartir les échéances pour garder de la souplesse."),
            Solution(nom="Un contrat de capitalisation au nom de la société", niveau=2, delai="Un mois", risque="Moyen",
                     bloque="Cinq ans conseillés", attention="La société doit pouvoir y souscrire : activité et statuts à vérifier."),
            Solution(nom=f"Tout distribuer : {eur(net)} après prélèvements", niveau=3, delai="Une assemblée", reversible=False,
                     attention="Prélèvement de 31,4 % pour un dividende de 2026. Un gérant majoritaire peut payer des cotisations.")])


@regle("vente_societe", THEME, "Préparer la vente de la société", pour="impots retraite", facilite=1, mesure="une_fois",
       principe="Un dirigeant qui part à la retraite peut retirer 500 000 € de sa plus-value. Un apport à une holding avant la vente reporte l'impôt.",
       source="article 150-0 D ter du code général des impôts ; article 150-0 B ter du même code")
def _vente(r: Recherche):
    s = _principale(r)
    if s.jour("cession") is None:
        raise Manque("societe", "Pensez-vous vendre votre société, et à quelle date ?")
    if s.lire("prix_revient") is None:
        raise Manque("societe", _SOCIETE)
    impot, ajouts = _cession(r, s)
    if impot < 5000:
        raise Non("La plus-value attendue est trop faible.")
    p = r.titulaire(s)
    age = p.age(s.jour("cession"))
    solutions = []
    if age is not None and age >= 60:
        avec, _ = _cession(r, s, dirigeant_retraite=True)
        solutions.append(Solution(
            nom="Vendre en partant à la retraite", gain=impot - avec, niveau=1, delai="Départ dans les deux ans de la vente", risque="Moyen",
            reversible=False, attention="Direction et détention de 25 % à vérifier, sur cinq ans.", effets=Effets(gain_unique=impot - avec)))
    solutions.append(Solution(
        nom="Apporter les titres à une holding avant la vente", gain=impot, niveau=3, delai="À faire avant tout accord de vente",
        risque="Élevé", reversible=False, bloque="70 % à réinvestir dans les trois ans, ou garder les titres trois ans",
        attention="L'impôt est reporté, pas effacé. L'administration regarde si l'opération a un vrai but."))
    yield r.piste(
        "cession_titres", ajouts=ajouts, enjeu=impot, legende="d'impôt et de prélèvements sans préparation",
        echeance=s.jour("cession"),
        constat=f"Vendre {s.nom} {eur(s.total)} avec un prix de départ de {eur(s.montant('prix_revient'))} coûterait {eur(impot)}.",
        suppose=["Barème de 2026. La valeur de la fiche est le prix de vente."],
        questions=["Un acheteur s'est-il déjà manifesté, et par écrit ?", "Que ferez-vous de l'argent de la vente ?"],
        solutions=solutions)


@regle("donner_avant_vente", THEME, "Donner des titres avant de vendre", pour="transmettre impots", facilite=1, mesure="une_fois",
       principe="La donation efface la plus-value des titres donnés : seuls les droits de donation restent dus.",
       source="article 150-0 D, 1 du code général des impôts ; article 779 du même code")
def _donner_avant(r: Recherche):
    s = _principale(r)
    if not r.foyer.enfants:
        raise Non("Le client n'a pas d'enfant.")
    if s.jour("cession") is None or s.lire("prix_revient") is None:
        raise Manque("societe", "Pensez-vous vendre votre société, et à quelle date ?")
    if s.total <= 0:
        raise Manque("societe", _SOCIETE)
    donne = min(100_000 * r.foyer.enfants * len(r.foyer.personnes) if r.foyer.situation == "Marié(e)" else 100_000 * r.foyer.enfants, s.total / 2)
    tout, _ = _cession(r, s)
    reste, ajouts = _cession(r, s, 1 - donne / s.total)
    if tout - reste < ENJEU_MINIMAL:
        raise Non("L'impôt sur la vente est trop faible pour ce montage.")
    yield r.piste(
        "cession_titres", ajouts=ajouts, enjeu=tout - reste, legende="d'impôt sur la vente en moins", echeance=s.jour("cession"),
        constat=f"Donner {eur(donne)} de titres aux enfants avant la vente leur transmet cette somme et efface l'impôt sur cette part.",
        suppose=["Les abattements de donation sont entiers.",
                 "Les titres sont communs : chaque époux en donne la moitié." if r.foyer.situation == "Marié(e)" else None],
        questions=["Vos enfants doivent-ils recevoir cet argent librement, ou avec des conditions ?"],
        solutions=[Solution(nom=f"Donner {eur(donne)} de titres", gain=tout - reste, mobilise=0, bloque="Oui, donné définitivement", niveau=3,
                            reversible=False, risque="Moyen", delai="À signer avant l'accord de vente", effets=Effets(gain_unique=tout - reste, titres_donnes=donne),
                            attention="L'argent de la vente doit rester aux enfants, sinon la donation est fictive.")])


@regle("dutreil", THEME, "Transmettre l'entreprise avec un pacte Dutreil", pour="transmettre", facilite=1, mesure="a_terme",
       principe="Avec des engagements de conservation, 75 % de la valeur de l'entreprise échappe aux droits.",
       source="article 787 B du code général des impôts")
def _dutreil(r: Recherche):
    if not r.foyer.enfants:
        raise Non("Le client n'a pas d'enfant.")
    s = _principale(r)
    if s.lire("activite") is None:
        raise Manque("societe", "Quelle est l'activité de votre société ?")
    if s.lire("activite") == "Immobilière":
        raise Non("Une société immobilière n'ouvre pas droit au pacte Dutreil.")
    part = s.total / r.foyer.enfants
    if part <= 100_000:
        raise Non("L'abattement de chaque enfant couvre déjà la valeur de l'entreprise.")

    def cout(valeur: float) -> float:
        return droits(r.calculer("succession", {"part_taxable": round(valeur, 2), "lien": "enfant", "heritiers_meme_part": r.foyer.enfants}))
    gain = cout(part) - cout(part * 0.25)
    if gain < ENJEU_MINIMAL:
        raise Non("Le gain serait trop faible.")
    yield r.piste(
        "succession", ajouts={"part_taxable": round(part * 0.25, 2), "lien": "enfant", "heritiers_meme_part": r.foyer.enfants},
        enjeu=gain, legende="de droits en moins sur l'entreprise",
        constat=f"Transmettre {eur(s.total)} coûterait {eur(cout(part))} de droits, contre {eur(cout(part * 0.25))} avec le pacte.",
        suppose=["Un seul parent détient les titres, et l'abattement de 100 000 € est entier.",
                 "Tous les biens de la société servent à l'activité : les autres sont exclus depuis 2026.",
                 *(["La holding anime vraiment ses filiales."] if s.lire("activite") == "Holding" else [])],
        questions=["Un enfant veut-il reprendre ?", "Qui dirigera pendant les engagements ?"],
        solutions=[Solution(nom="Signer un pacte, puis donner", gain=gain, niveau=3, reversible=False, risque="Moyen",
                            delai="Deux ans d'engagement collectif, puis six ans individuel", bloque="Titres à conserver huit ans environ",
                            attention="Un engagement rompu fait revenir les droits, avec des intérêts.")])


@regle("homme_cle", THEME, "Assurer l'entreprise contre l'absence du dirigeant", pour="proteger", facilite=2, mesure="aucune",
       principe="Une assurance homme clé verse un capital à la société si le dirigeant ne peut plus travailler.",
       source="article 39 du code général des impôts")
def _homme_cle(r: Recherche):
    s = _principale(r)
    if s.lire("activite") in ("Holding", "Immobilière"):
        raise Non("La société ne dépend pas du travail quotidien d'une personne.")
    if s.lire("salaries") is None:
        raise Manque("societe", "Combien de salariés compte votre société ?")
    qui = "le conjoint" if s.lire("qui") == CONJOINT else "le dirigeant"
    yield r.piste(
        chiffre=str(int(s.montant("salaries"))), legende="salariés dépendent de l'activité",
        constat=f"Si {qui} s'arrête plusieurs mois, l'entreprise doit payer ses charges et peut perdre de la valeur.",
        questions=["Qui peut diriger à votre place demain matin ?", "Vos associés ont-ils prévu le rachat des parts en cas de décès ?"])
