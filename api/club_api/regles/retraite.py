"""La retraite : la date, le montant, et la façon de compléter."""

from __future__ import annotations

from ..elements import PER
from .socle import AGE_BILAN_RETRAITE, Effets, Manque, Non, Recherche, Solution, eur, euros, kpi, regle

THEME = "Retraite"
_RELEVE = "Pouvez-vous télécharger votre relevé de carrière sur info-retraite.fr ?"
# Un taux de remplacement voulu : un repère du métier.
PART_DU_REVENU = 0.7


def _actif(r: Recherche, age_minimal: int) -> tuple[int, object]:
    p = r.foyer.client
    age = p.age(r.jour)
    if age is None:
        raise Manque("date_naissance", "Quelle est votre date de naissance ?")
    if not p.active:
        raise Non("Le client est déjà retraité, ou ne travaille pas.")
    if age < age_minimal:
        raise Non(f"Le client a moins de {age_minimal} ans.")
    return age, p


@regle("retraite", THEME, "Faire le point sur la retraite", pour="retraite", facilite=2, mesure="aucune",
       principe="L'âge du départ et la décote dépendent de l'année de naissance et des trimestres acquis.",
       source="articles L161-17-2 et L351-1 du code de la sécurité sociale")
def _bilan_retraite(r: Recherche):
    age, p = _actif(r, AGE_BILAN_RETRAITE)
    depart = kpi(r.calculer("diagnostic_retraite", r.reprises("diagnostic_retraite")), "Départ retenu")
    if not depart:
        raise Non("Le diagnostic retraite n'aboutit pas avec ces valeurs.")
    yield r.piste(
        "diagnostic_retraite", chiffre=depart.split(",")[0], legende="date de départ sans relevé de carrière",
        constat=f"{p.nom} a {age} ans. Avec le relevé de carrière, le diagnostic donne la date du taux plein, le "
                "montant de la pension et l'intérêt d'un rachat de trimestres.",
        suppose=["Sans les trimestres acquis, l'âge retenu est celui du taux plein automatique."],
        questions=[_RELEVE, "À quel âge aimeriez-vous vous arrêter, et avec quel revenu ?"])


@regle("revenu_retraite", THEME, "Combler la baisse de revenu à la retraite", pour="retraite revenus", facilite=2, mesure="aucune", importance=3,
       principe="La pension remplace rarement tout le revenu d'activité. L'écart se prépare des années avant.",
       source="articles L161-17 et L351-1 du code de la sécurité sociale")
def _revenu_retraite(r: Recherche):
    age, p = _actif(r, 35)
    if p.activite <= 0:
        raise Manque("revenu_salaires", "Quels sont vos revenus d'activité ?")
    pension = r.exiger("pension_estimee", "Quelle pension info-retraite.fr annonce-t-il à l'âge prévu ?")
    voulu = p.activite / 12 * PART_DU_REVENU
    manque = voulu - pension
    if manque < 100:
        raise Non("La pension estimée couvre 70 % du revenu actuel.")
    ans = max(1, 65 - age)
    capital = round(manque * 12 * 20 / 1000) * 1000
    ajouts = {"inconnue": "versement", "objectif_capital": capital, "duree_ans": ans, "taux_annuel_pct": 2}
    effort = euros(kpi(r.calculer("epargne", ajouts), "Versement mensuel nécessaire"))
    disponible = r.foyer.montant("epargne_mensuelle")
    yield r.piste(
        "epargne", ajouts=ajouts, kpi="Versement mensuel nécessaire", chiffre=eur(manque), legende="à trouver chaque mois à la retraite",
        constat=f"Garder 70 % du revenu actuel demande {eur(voulu)} par mois. La pension estimée est de {eur(pension)}."
                + (f" En partant de zéro, il faudrait épargner {eur(effort)} par mois pendant {ans} ans." if effort else ""),
        suppose=["Un départ à 65 ans, vingt ans de complément et un rendement de 2 % : des hypothèses.",
                 "L'épargne déjà constituée n'est pas comptée."],
        questions=["De quel revenu aurez-vous vraiment besoin ?", None if disponible else "Combien pouvez-vous épargner par mois ?",
                   "Votre logement sera-t-il payé ?"])


@regle("rachat_trimestres", THEME, "Étudier un rachat de trimestres", pour="retraite impots", facilite=2, mesure="aucune",
       principe="On peut racheter jusqu'à douze trimestres d'études ou d'années incomplètes, et déduire le coût du revenu.",
       source="article L351-14-1 du code de la sécurité sociale ; article 83, 1° du code général des impôts")
def _rachat(r: Recherche):
    age, p = _actif(r, 45)
    if age > 66:
        raise Non("Le rachat n'est plus possible après 66 ans.")
    valeurs = r.reprises("rachat_trimestres")
    ajouts = {"trimestres_rachetes": 4, "option_rachat": "taux_seul", "revenu_moyen": p.activite}
    sortie = r.calculer("rachat_trimestres", {**valeurs, **ajouts})
    cout, net = kpi(sortie, "Coût du rachat"), kpi(sortie, "Coût net d'impôt")
    if not cout:
        raise Non("Le coût du rachat ne se calcule pas pour ce statut ou avec ces valeurs.")
    yield r.piste(
        "rachat_trimestres", ajouts=ajouts, chiffre=net or cout, legende="pour quatre trimestres, impôt déduit" if net else "pour quatre trimestres",
        constat=f"Le prix monte avec l'âge et le revenu : {cout} aujourd'hui pour quatre trimestres. Il n'est utile que s'il manque des trimestres.",
        suppose=["Un rachat pour réduire la décote seulement, sans ajouter à la durée."],
        questions=[_RELEVE, "Avez-vous fait des études supérieures, et combien d'années ?"])


@regle("retraite_progressive", THEME, "Passer par la retraite progressive", pour="retraite revenus", facilite=2, mesure="aucune",
       principe="Dès 60 ans et avec 150 trimestres, on peut travailler à temps partiel et toucher une part de sa retraite.",
       source="article L161-22-1-5 du code de la sécurité sociale")
def _progressive(r: Recherche):
    age, p = _actif(r, 57)
    yield r.piste(
        "diagnostic_retraite", chiffre="60 ans", legende="âge minimal, avec 150 trimestres",
        constat=f"{p.nom} a {age} ans. Travailler entre 40 % et 80 % d'un temps plein permet de toucher le reste en pension, tout en "
                "continuant à acquérir des droits.",
        suppose=["Les 150 trimestres sont acquis : le relevé de carrière le dira."],
        questions=[_RELEVE, "Votre employeur accepterait-il un temps partiel ?", "Aimeriez-vous lever le pied avant de vous arrêter ?"])


@regle("cumul", THEME, "Vérifier les nouvelles règles du cumul emploi et retraite", pour="retraite revenus", facilite=2, mesure="aucune",
       principe="Pour une première pension prise à partir de 2027, le cumul sans limite n'est ouvert qu'à partir de 67 ans.",
       source="article L161-22 du code de la sécurité sociale", annee=2027)
def _cumul(r: Recherche):
    age, p = _actif(r, 60)
    yield r.piste(
        "diagnostic_retraite", chiffre="67 ans", legende="pour cumuler sans limite",
        constat="Avant 67 ans, la pension est réduite quand le revenu d'activité dépasse un seuil. Avant l'âge légal, elle l'est dès le premier euro.",
        suppose=["La première pension est prise à partir du 1er janvier 2027."],
        questions=["Pensez-vous garder une activité après votre départ ?", "Quel revenu en attendez-vous ?"])


@regle("sortie_per", THEME, "Choisir comment sortir du PER", pour="retraite impots", facilite=2, mesure="une_fois",
       principe="Les versements déduits sont imposés à la sortie. Étaler le capital évite de monter de tranche.",
       source="article 158, 5, b quinquies du code général des impôts")
def _sortie_per(r: Recherche):
    contrats = r.contrats(PER)
    if not contrats:
        if r.contrats():
            raise Non("Le foyer n'a pas de PER.")
        raise Manque("contrat", "Quels contrats et livrets avez-vous : type, valeur, date d'ouverture et versements ?")
    age = r.foyer.client.age(r.jour)
    if age is None or age < 55:
        raise Non("La sortie du PER est encore loin.")
    if any(c.lire("versements") is None for c in contrats):
        raise Manque("contrat", "Combien avez-vous versé en tout sur chaque PER ?")
    d = r.declaration()
    ajouts = {"valeur_per": sum(c.total for c in contrats), "versements_deduits": min(sum(c.montant("versements") for c in contrats),
              sum(c.total for c in contrats)), "cas": "retraite"}
    commun = {**r.reprises("per_sortie"), "revenu_imposable": d["revenu_imposable"], "situation": d["situation"],
              "nombre_parts": d["nombre_parts"], "annee_revenus": d["annee_revenus"], **ajouts}
    impots = {n: euros(kpi(r.calculer("per_sortie", {**commun, **({"fractionnement_ans": n} if n > 1 else {})}), "Imposition du capital"))
              for n in (1, 5, 10)}
    if not impots[1]:
        raise Non("La sortie du PER ne se calcule pas avec ces valeurs.")
    mieux = min(impots, key=impots.get)
    ecart = max(impots.values()) - impots[mieux]
    if ecart < 1:
        raise Non("Sortir en une fois ou en plusieurs années coûte le même impôt, avec le revenu de la fiche.")
    yield r.piste(
        "per_sortie", ajouts={**ajouts, **({"fractionnement_ans": mieux} if mieux > 1 else {})}, enjeu=ecart,
        kpi="Imposition du capital", legende="d'impôt d'écart entre les façons de sortir",
        constat=f"Sortir {eur(ajouts['valeur_per'])} en une fois coûterait {eur(impots[1])} d'impôt, {eur(impots[5])} en cinq ans "
                f"et {eur(impots[10])} en dix ans.",
        suppose=["Le revenu imposable reste celui de la fiche. Il baisse souvent à la retraite.", "Tous les versements ont été déduits."],
        questions=["Avez-vous besoin de cet argent d'un coup ?", "Préférez-vous un revenu à vie ?"],
        solutions=[Solution(nom="En une fois" if n == 1 else f"En {n} ans", gain=max(impots.values()) - v, delai="À la retraite",
                            niveau=1 if n > 1 else 3, reversible=n > 1, effets=Effets(),
                            attention="Le système du quotient est à demander sur la déclaration." if n == 1 else
                            "Le reste continue d'être placé.") for n, v in impots.items()])
