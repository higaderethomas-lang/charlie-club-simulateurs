"""Les pièges : ce qui, dans la fiche, fausserait les autres pistes."""

from __future__ import annotations

from ..champs_v1 import CHAMPS_V1
from ..elements import totaux
from .socle import Manque, Non, Recherche, eur, regle

THEME = "Pièges"
_TEXTE = "article L533-13 du code monétaire et financier"


@regle("total_different", THEME, "Le total ne correspond pas au détail", pour="epargner", facilite=3, mesure="aucune", importance=1,
       principe="Le total écrit dans la fiche sert aux calculs. Le détail doit donner la même somme.", source=_TEXTE)
def _total_different(r: Recherche):
    if not r.fiche.elements:
        raise Manque("contrat", "Quels contrats et livrets avez-vous : type, valeur, date d'ouverture et versements ?")
    ecarts = []
    for cle, somme in totaux(r.fiche.elements).items():
        ecrit = r.foyer.montant(cle)
        if r.foyer.connait(cle) and abs(ecrit - somme) > max(1000, 0.05 * max(ecrit, somme)):
            ecarts.append((abs(ecrit - somme), CHAMPS_V1[cle].libelle, ecrit, somme))
    if not ecarts:
        raise Non("Les totaux de la fiche correspondent au détail.")
    ecart, nom, ecrit, somme = max(ecarts)
    yield r.piste(
        chiffre=eur(ecart), legende="d'écart entre le total et le détail",
        constat=f"{nom} : {eur(ecrit)} sur la fiche, {eur(somme)} en additionnant le détail. Videz le total pour utiliser la somme du détail.",
        questions=["Un bien, un contrat ou un crédit manque-t-il dans le détail ?"])


@regle("liquidites_trop_hautes", THEME, "Les livrets dépassent l'épargne totale", pour="epargner", facilite=3, mesure="aucune", importance=1,
       principe="Les livrets et comptes font partie de l'épargne totale.", source=_TEXTE)
def _liquidites(r: Recherche):
    if not r.foyer.connait("patrimoine_liquidites", "patrimoine_financier"):
        raise Non("L'un des deux montants n'est pas rempli.")
    ecart = r.foyer.montant("patrimoine_liquidites") - r.foyer.montant("patrimoine_financier")
    if ecart <= 0:
        raise Non("Les livrets sont bien compris dans l'épargne totale.")
    yield r.piste(
        chiffre=eur(ecart), legende="de trop", constat="Les livrets et comptes dépassent l'épargne totale, qui doit les comprendre.",
        questions=["L'épargne totale compte-t-elle les livrets ?"])


@regle("parts_etranges", THEME, "Les parts ne vont pas avec la famille", pour="impots", facilite=3, mesure="aucune", importance=1,
       principe="Un couple qui déclare ensemble a deux parts, plus une demi-part pour chacun des deux premiers enfants, puis une part.",
       source="article 194 du code général des impôts")
def _parts(r: Recherche):
    if not r.foyer.connait("nombre_parts", "enfants_a_charge", "situation_familiale"):
        raise Non("Les parts, les enfants à charge ou la situation ne sont pas remplis.")
    n = r.foyer.a_charge
    minimum = (2 if r.foyer.commun else 1) + 0.5 * min(n, 2) + max(0, n - 2)
    parts = r.foyer.montant("nombre_parts")
    if parts >= minimum:
        raise Non("Les parts correspondent à la famille.")
    yield r.piste(
        chiffre=f"{parts:g}".replace(".", ",") + " parts", legende=f"au lieu de {f'{minimum:g}'.replace('.', ',')} attendues",
        constat="L'avis compte moins de parts que la famille n'en donne. Un enfant est peut-être en garde partagée, ou l'avis est plus ancien.",
        questions=["La garde des enfants est-elle partagée ?", "La famille a-t-elle changé depuis cet avis ?"])
