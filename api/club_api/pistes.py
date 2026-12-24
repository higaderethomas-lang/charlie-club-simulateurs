"""Les pistes à étudier pour un client : ce que sa fiche laisse voir, chiffres à l'appui.

Une piste n'est pas un conseil. Chacune part d'une règle publique, dit ce qu'elle suppose et ce
qu'il faut demander au client. Son chiffre sort du calculateur qu'elle ouvre : l'écran et la piste ne
peuvent pas se contredire. Une donnée qui manque ne se devine pas : la piste ne se montre pas.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date

from pydantic import BaseModel, Field

from calculateurs_charlie.boite_a_outils.montants import eur
from calculateurs_charlie.calcul import calculer
from calculateurs_charlie.fiscalite.bareme_usufruit import part_nue_propriete_pct
from calculateurs_charlie.fiscalite.droits_donation import abattement_du_lien
from calculateurs_charlie.fiscalite.droits_succession import ABATTEMENT_757B_GLOBAL, ABATTEMENT_990I
from calculateurs_charlie.fiscalite.per_deduction import AGE_FIN_DEDUCTION
from calculateurs_charlie.fiscalite.prelevements_sociaux import taux_prelevements_sociaux

from .catalogue import Scalaire
from .fiche_v1 import FicheV1, preremplissage
from .foyer import Foyer, anniversaire, lire_foyer

# Les repères du métier, qui ne sont pas des règles de droit.
MOIS_DE_PRECAUTION = 6
AGE_DONATION = 50
AGE_BILAN_RETRAITE = 50
# Un palier ou un anniversaire se signale jusqu'à trois ans avant.
ANS_AVANT_UNE_ECHEANCE = 3
# En dessous, le sujet ne mérite pas une ligne.
ENJEU_MINIMAL = 300

AGE_ASSURANCE_VIE = 70
_PALIERS_USUFRUIT = (51, 61, 71, 81, 91)
_SEUIL_IFI = 1_300_000


class Piste(BaseModel):
    """Un sujet à étudier avec le client, et le calcul qui le chiffre."""

    cle: str
    theme: str = Field(description="Impôts, Transmission, Protection, Retraite ou Épargne.")
    titre: str
    chiffre: str = Field(description="Le chiffre qui résume l'enjeu. Vide s'il n'y en a pas.")
    legende: str = Field(description="Ce que le chiffre mesure.")
    constat: str = Field(description="Ce que la fiche montre, en une ou deux phrases.")
    suppose: list[str] = Field(description="Ce que le chiffre suppose.")
    questions: list[str] = Field(description="Ce qu'il faut demander au client.")
    echeance: date | None = Field(default=None, description="La date à ne pas manquer.")
    calculateur: str
    kpi: str = Field(default="", description="Le chiffre clé du calculateur qui porte la piste. Vide : le premier.")
    objet: int | None = Field(default=None, description="Le rang de la personne dans le préremplissage.")
    ajouts: dict[str, Scalaire] = Field(
        default_factory=dict, description="Les réponses que la piste ajoute à celles de la fiche.")
    parametres: dict[str, Scalaire] = Field(description="Toutes les réponses, celles de la fiche comprises.")
    lancable: bool = Field(description="Vrai si le calcul aboutit sans rien ajouter.")
    enjeu: float = Field(description="Le montant qui sert à classer, en euros. Zéro : sans montant.")


def pistes(fiche: FicheV1, *, jour: date) -> list[Piste]:
    """Les pistes de ce client : les échéances d'abord, puis du plus gros enjeu au plus petit."""
    recherche = _Recherche(fiche, jour)
    trouvees = [p for chercher in _RECHERCHES for p in chercher(recherche)]
    return sorted(trouvees, key=lambda p: (p.echeance is None, p.echeance or jour, -p.enjeu))


class _Recherche:
    """La fiche, son préremplissage, et de quoi lancer un calcul avec."""

    def __init__(self, fiche: FicheV1, jour: date):
        self.jour = jour
        self.foyer: Foyer = lire_foyer(fiche)
        self._reprises = preremplissage(fiche, jour=jour)

    def personnes(self, cle: str) -> list[tuple[int | None, str, dict]]:
        """(rang, libellé, valeurs) de chaque personne, ou une seule entrée sans rang."""
        entree = self._reprises.get(cle) or {"valeurs": {}, "objets": []}
        communes = _valeurs(entree["valeurs"])
        return [
            (rang, o["libelle"], {**communes, **_valeurs(o["valeurs"])})
            for rang, o in enumerate(entree["objets"])
        ] or [(None, "", communes)]

    def reprises(self, cle: str) -> dict:
        return self.personnes(cle)[0][2]

    def calculer(self, cle: str, parametres: dict) -> dict | None:
        """Le résultat, ou None si le calculateur refuse."""
        sortie = calculer(cle, parametres, jour=self.jour)
        return None if "refus" in sortie else sortie

    def piste(self, cle: str, calculateur: str, *, objet: int | None = None,
              ajouts: dict | None = None, enjeu: float = 0.0, **textes) -> Piste:
        parametres = {**self.personnes(calculateur)[objet or 0][2], **(ajouts or {})}
        return Piste(
            cle=cle, calculateur=calculateur, objet=objet, ajouts=ajouts or {}, parametres=parametres,
            lancable=self.calculer(calculateur, parametres) is not None, enjeu=round(enjeu, 2), **textes)


def _valeurs(groupe: dict) -> dict:
    return {champ: v["valeur"] for champ, v in groupe.items() if v["valeur"] is not None}


def _kpi(sortie: dict | None, libelle: str) -> str | None:
    """Un chiffre clé du calculateur, écrit comme à l'écran."""
    return next((k["valeur"] for k in (sortie or {}).get("kpis", ()) if k["libelle"] == libelle), None)


def _euros(texte: str | None) -> float:
    """« au plus 5 281 € » vaut 5281. Zéro sans montant."""
    lu = re.search(r"\d[\d\s\u202f\u00a0]*", texte or "")
    return float(re.sub(r"\D", "", lu.group())) if lu else 0.0


def _majuscule(texte: str) -> str:
    return texte[:1].upper() + texte[1:]


# --- Impôts


def _per(r: _Recherche) -> Iterator[Piste]:
    trouvees = []
    for rang, libelle, valeurs in r.personnes("per_deduction"):
        age = valeurs.get("age_souscripteur")
        if age is None or age >= AGE_FIN_DEDUCTION or not valeurs.get("revenus_professionnels"):
            continue
        essai = r.calculer("per_deduction", {**valeurs, "versement": 1000})
        versement = _euros(_kpi(essai, "Plafond disponible")) // 100 * 100
        if versement <= 0:
            continue
        sortie = r.calculer("per_deduction", {**valeurs, "versement": versement})
        economie = _euros(_kpi(sortie, "Économie d'impôt"))
        if economie >= ENJEU_MINIMAL:
            trouvees.append((economie, rang, libelle, versement))
    if not trouvees:
        return
    economie, rang, libelle, versement = max(trouvees, key=lambda t: t[0])
    qui = f" ({libelle})" if libelle else ""
    autre = next((t for t in trouvees if t[1] != rang), None)
    yield r.piste(
        "per", "per_deduction", objet=rang, ajouts={"versement": versement}, enjeu=economie,
        theme="Impôts", titre="Utiliser le plafond d'épargne retraite",
        chiffre=eur(economie), legende="d'impôt en moins, au plus",
        constat=f"Le plafond de l'année permet de verser {eur(versement)} sur un PER{qui}. L'impôt finance "
                f"{round(100 * economie / versement)} % de ce versement."
                + (f" L'autre plafond du foyer ({autre[2]}) est de {eur(autre[3])}." if autre else ""),
        suppose=["Aucun versement déjà fait cette année, ni plafond reporté des années passées.",
                 "La somme reste bloquée jusqu'à la retraite, sauf cas de déblocage, et la sortie est imposée."],
        questions=["Quel est le plafond d'épargne retraite imprimé sur votre dernier avis d'impôt ?",
                   "Avez-vous déjà versé sur un PER ou un PER d'entreprise cette année ?"])


def _revenus_fonciers(r: _Recherche) -> Iterator[Piste]:
    foncier, valeurs = r.foyer.montant("revenu_foncier_net"), r.reprises("impot_revenu")
    imposable = valeurs.get("revenu_imposable")
    taux = taux_prelevements_sociaux(valeurs.get("annee_revenus"), "revenus_fonciers")
    if foncier <= 0 or not imposable or taux is None or imposable < foncier:
        return
    avec, sans = (
        _euros(_kpi(r.calculer("impot_revenu", {**valeurs, "revenu_imposable": base}), "Impôt au barème"))
        for base in (imposable, imposable - foncier))
    cout = avec - sans + foncier * taux / 100
    if cout < ENJEU_MINIMAL:
        return
    yield r.piste(
        "foncier", "revenus_fonciers", enjeu=cout, theme="Impôts",
        titre="Alléger l'impôt sur les loyers", chiffre=eur(cout),
        legende="d'impôt et de prélèvements par an sur les loyers",
        constat=f"Les {eur(foncier)} de revenus fonciers nets sont imposés avec les autres revenus. Le choix "
                "entre micro et réel, des travaux ou la location meublée peuvent changer ce montant.",
        suppose=[f"Prélèvements sociaux de {str(taux).replace('.', ',')} %, sans compter la part de CSG déductible."],
        questions=["Quels sont vos loyers et vos charges, bien par bien ?",
                   "Déclarez-vous au micro-foncier ou au réel ?", "Des travaux sont-ils prévus ?"])


def _option_bareme(r: _Recherche) -> Iterator[Piste]:
    montant, valeurs = r.foyer.montant("revenu_capitaux_mobiliers"), r.reprises("flat_tax_vs_bareme")
    if montant <= 0:
        return
    # Les intérêts n'ont pas l'abattement de 40 % des dividendes : le cas le moins favorable au barème.
    ajouts = {"montant": montant, "nature": "interets"}
    sortie = r.calculer("flat_tax_vs_bareme", {**valeurs, **ajouts})
    pfu, bareme = _euros(_kpi(sortie, "Prélèvement forfaitaire unique (PFU)")), _euros(_kpi(sortie, "Option barème"))
    if sortie is None or pfu - bareme < 50:
        return
    yield r.piste(
        "option_bareme", "flat_tax_vs_bareme", ajouts=ajouts, enjeu=pfu - bareme, theme="Impôts",
        titre="Choisir le barème pour les placements", kpi="Écart", chiffre=eur(pfu - bareme),
        legende="d'impôt en moins sur l'année",
        constat=f"Sur {eur(montant)} de revenus de placements, l'option pour le barème coûte moins cher que "
                "le prélèvement forfaitaire unique.",
        suppose=["Tous ces revenus sont des intérêts. L'écart est au moins aussi grand pour des dividendes.",
                 "L'option vaut pour tous les revenus de placements et les plus-values de l'année."],
        questions=["L'option pour le barème (case 2OP) est-elle déjà cochée ?"])


def _ifi(r: _Recherche) -> Iterator[Piste]:
    immobilier = r.foyer.montant("patrimoine_immobilier")
    if immobilier <= _SEUIL_IFI:
        return
    yield r.piste(
        "ifi", "ifi", theme="Impôts", titre="Vérifier l'impôt sur la fortune immobilière",
        chiffre=eur(immobilier), legende="d'immobilier, avant abattement et dettes",
        constat=f"L'IFI concerne un patrimoine immobilier net de plus de {eur(_SEUIL_IFI)} au 1er janvier. "
                "La résidence principale compte pour 70 % de sa valeur et une partie des dettes se retire.",
        suppose=["Le total de la fiche ne sépare pas la résidence principale des autres biens."],
        questions=["Quelle est la valeur de votre résidence principale, et celle de chaque autre bien ?",
                   "Détenez-vous des SCPI, ou de l'immobilier dans une assurance-vie ?"])


# --- Transmission


def _droits_estimes(r: _Recherche) -> tuple[float, dict, float] | None:
    """(droits du foyer, réponses du calculateur, part de chaque enfant par parent), ou None."""
    f = r.foyer
    if not f.enfants or f.patrimoine_net <= 0 or not f.connait("situation_familiale"):
        return None
    parents = len(f.personnes)
    part = round(f.patrimoine_net / parents / f.enfants, 2)
    ajouts = {"part_taxable": part, "lien": "enfant", "heritiers_meme_part": f.enfants}
    sortie = r.calculer("succession", ajouts)
    droits = _droits(sortie)
    return None if sortie is None else (droits * parents, ajouts, part)


def _droits(sortie: dict | None) -> float:
    """Les droits de tous les héritiers : le premier chiffre du calculateur."""
    return _euros(sortie["kpis"][0]["valeur"]) if sortie else 0.0


def _succession(r: _Recherche) -> Iterator[Piste]:
    estimes = _droits_estimes(r)
    if estimes is None or estimes[0] < ENJEU_MINIMAL:
        return
    droits, ajouts, part = estimes
    couple = r.foyer.couple
    enfant = "chaque enfant" if r.foyer.enfants > 1 else "l'enfant"
    yield r.piste(
        "succession", "succession", ajouts=ajouts, enjeu=droits, theme="Transmission",
        titre="Anticiper les droits de succession", chiffre=eur(droits),
        legende="de droits, ordre de grandeur",
        constat=f"Avec {eur(r.foyer.patrimoine_net)} de patrimoine net, {enfant} recevrait environ {eur(part)}"
                + (" de chacun des deux parents." if couple else ".")
                + (f" Les droits seraient de {eur(droits / 2)} au décès de chacun." if couple else ""),
        suppose=[*(["Chacun possède la moitié du patrimoine, et tout revient aux enfants."] if couple else []),
                 "Aucune donation depuis quinze ans.",
                 "Aucune assurance-vie : elle suit ses propres règles et réduirait ce montant."],
        questions=["Avez-vous déjà donné à vos enfants, et quand ?",
                   "Quelle part de votre épargne est en assurance-vie, et avec quelle clause bénéficiaire ?",
                   *(["Qui possède quoi dans le couple ?", "Existe-t-il un testament ou une donation entre époux ?"]
                     if couple else ["Existe-t-il un testament ?"])])


def _donation(r: _Recherche) -> Iterator[Piste]:
    estimes, f = _droits_estimes(r), r.foyer
    ages = [p.age(r.jour) for p in f.personnes]
    if estimes is None or max((a for a in ages if a is not None), default=0) < AGE_DONATION:
        return
    droits, reponses, part = estimes
    abattement = abattement_du_lien("enfant", r.jour.year) or abattement_du_lien("enfant")
    if not abattement or part <= abattement:
        return
    donne = min(abattement, part - abattement)
    apres = r.calculer("succession", {**reponses, "part_taxable": part - donne})
    gain = droits - _droits(apres) * len(f.personnes)
    if apres is None or gain < ENJEU_MINIMAL:
        return
    yield r.piste(
        "donation", "donation", enjeu=gain,
        ajouts={"montant": abattement, "lien": "enfant", "donataires_meme_part": f.enfants},
        theme="Transmission", titre="Donner de son vivant, sans droits", chiffre=eur(gain),
        legende="de droits en moins à terme",
        constat=f"Chaque parent peut donner {eur(abattement)} à chaque enfant sans droits, et recommencer tous "
                f"les quinze ans. Une première donation de {eur(donne)} par enfant"
                + (" et par parent" if f.couple else "") + " allégerait la succession d'autant.",
        suppose=["Le donateur vit encore quinze ans.", "Aucune donation depuis quinze ans.",
                 "Le même partage du patrimoine que pour les droits de succession."],
        questions=["De quel capital avez-vous besoin pour vivre sereinement ?",
                   "Vos enfants ont-ils un projet que vous aimeriez aider ?"])


def _palier_usufruit(r: _Recherche) -> Iterator[Piste]:
    estimes, f = _droits_estimes(r), r.foyer
    if estimes is None or estimes[0] < ENJEU_MINIMAL or f.montant("patrimoine_immobilier") <= 0:
        return
    for p in f.personnes:
        age = p.age(r.jour)
        palier = next((a for a in _PALIERS_USUFRUIT if age is not None and age < a), None)
        if palier is None or palier < AGE_DONATION or palier - age > ANS_AVANT_UNE_ECHEANCE:
            continue
        avant, apres = part_nue_propriete_pct(palier - 1), part_nue_propriete_pct(palier)
        yield r.piste(
            f"usufruit_{palier}_{'client' if p is f.client else 'conjoint'}", "demembrement",
            ajouts={"valeur_pleine_propriete": f.montant("patrimoine_immobilier"), "age_usufruitier": age},
            enjeu=0, theme="Transmission", titre=f"Donner la nue-propriété avant {palier} ans",
            chiffre=f"{avant:.0f} % puis {apres:.0f} %", legende="de la valeur du bien, taxés à la donation",
            constat=f"{_majuscule(p.nom)} a {age} ans. Une nue-propriété donnée avant {palier} ans compte pour "
                    f"{avant:.0f} % de la valeur du bien, puis pour {apres:.0f} %. Le donateur garde l'usage "
                    "ou les loyers.",
            suppose=["Le donateur garde l'usufruit jusqu'à son décès.",
                     "Le calcul prend tout l'immobilier de la fiche, à limiter au bien concerné."],
            questions=["Quels biens souhaitez-vous garder dans la famille ?"],
            echeance=anniversaire(p.naissance, palier))


def _avant_70_ans(r: _Recherche) -> Iterator[Piste]:
    for p in r.foyer.personnes:
        age = p.age(r.jour)
        if age is None or not AGE_ASSURANCE_VIE - ANS_AVANT_UNE_ECHEANCE <= age < AGE_ASSURANCE_VIE:
            continue
        yield r.piste(
            f"avant_70_{'client' if p is r.foyer.client else 'conjoint'}", "diagnostic_succession",
            theme="Transmission", titre="Verser sur l'assurance-vie avant 70 ans",
            chiffre=eur(ABATTEMENT_990I), legende="par bénéficiaire sans prélèvement au décès",
            constat=f"{_majuscule(p.nom)} a {age} ans. Les versements faits avant 70 ans profitent de cet "
                    f"abattement par bénéficiaire. Après, il n'est plus que de {eur(ABATTEMENT_757B_GLOBAL)} pour tous les "
                    "bénéficiaires, gains exonérés. Les versements sur un PER ne se déduisent plus non plus.",
            suppose=["Le bénéficiaire n'est ni le conjoint ni le partenaire de Pacs, déjà exonérés."],
            questions=["Quels contrats d'assurance-vie avez-vous, ouverts à quelle date ?",
                       "Qui sont les bénéficiaires désignés ?"],
            echeance=anniversaire(p.naissance, AGE_ASSURANCE_VIE))


def _entreprise(r: _Recherche) -> Iterator[Piste]:
    valeur = r.foyer.montant("patrimoine_professionnel")
    if valeur <= 0:
        return
    yield r.piste(
        "entreprise", "cession_titres", theme="Transmission",
        titre="Préparer la suite de l'entreprise", chiffre=eur(valeur), legende="de patrimoine professionnel",
        constat="Vendre, donner puis vendre, ou transmettre aux enfants : la fiscalité change du tout au tout, "
                "et les engagements à prendre se préparent des années à l'avance.",
        suppose=[],
        questions=["À quel âge pensez-vous passer la main, et à qui ?",
                   "Comment la valeur de l'entreprise a-t-elle été estimée ?"])


# --- Protection


def _prevoyance(r: _Recherche) -> Iterator[Piste]:
    for rang, libelle, valeurs in r.personnes("diagnostic_prevoyance"):
        sortie = r.calculer("diagnostic_prevoyance", valeurs)
        conjoint = bool(rang)
        qui = "le conjoint" if conjoint else r.foyer.client.nom
        liberal = valeurs.get("statut") == "profession_liberale" and not valeurs.get("caisse_liberale")
        arret = _kpi(sortie, "Arrêt de travail : manque par mois au 4e mois")
        deces = _kpi(sortie, "Décès : capital à couvrir")
        suffixe = "conjoint" if conjoint else "client"
        if _euros(arret) * 12 >= ENJEU_MINIMAL:
            yield r.piste(
                f"arret_{suffixe}", "diagnostic_prevoyance", objet=rang, enjeu=_euros(arret) * 12,
                theme="Protection", titre=f"Maintenir le revenu en cas d'arrêt : {qui}",
                kpi="Arrêt de travail : manque par mois au 4e mois", chiffre=arret, legende="de moins par mois, au quatrième mois d'arrêt",
                constat="Le régime obligatoire ne remplace qu'une partie du revenu d'activité. Le reste dépend "
                        "de l'employeur et des contrats souscrits.",
                suppose=["Aucun contrat de prévoyance : la fiche n'en décrit pas.",
                         *(["Aucune indemnité de la caisse de la profession, à préciser dans le calcul."] if liberal else [])],
                questions=[f"{_majuscule(qui)} : quel contrat de prévoyance, par l'employeur ou à titre personnel ?",
                           *(["De quelle caisse de retraite et de prévoyance dépendez-vous ?"] if liberal else [])])
        if _euros(deces) >= 10_000:
            yield r.piste(
                f"deces_{suffixe}", "diagnostic_prevoyance", objet=rang, enjeu=_euros(deces),
                theme="Protection", titre=f"Protéger la famille en cas de décès : {qui}",
                kpi="Décès : capital à couvrir", chiffre=deces.replace(" à couvrir", ""), legende="de capital à couvrir",
                constat="C'est l'ordre de grandeur du capital qui maintiendrait le niveau de vie de la famille.",
                suppose=["Aucun capital décès ni assurance d'emprunt en plus du régime obligatoire."],
                questions=[f"{_majuscule(qui)} : quels capitaux décès sont prévus, et pour qui ?",
                           "Vos crédits sont-ils assurés, et pour quelle part de chacun ?"])


def _partenaire(r: _Recherche) -> Iterator[Piste]:
    situation = r.foyer.situation
    if situation not in ("Union libre", "Pacsé(e)"):
        return
    libre = situation == "Union libre"
    droits = _droits(r.calculer("succession", {"part_taxable": 100_000, "lien": "autre"})) if libre else 0
    yield r.piste(
        "partenaire", "diagnostic_succession", theme="Protection", titre="Protéger le partenaire",
        chiffre=eur(droits) if libre else "Aucune part",
        legende="de droits sur 100 000 € légués" if libre else "d'héritage sans testament",
        constat="En union libre, le partenaire n'hérite de rien sans testament, et un legs est lourdement taxé."
        if libre else "Le partenaire de Pacs n'hérite de rien sans testament. Avec un testament, il ne paie "
                      "aucun droit de succession.",
        suppose=[],
        questions=["Avez-vous rédigé un testament ?", "Le logement appartient-il aux deux ?"])


# --- Retraite et épargne


def _bilan_retraite(r: _Recherche) -> Iterator[Piste]:
    p = r.foyer.client
    age = p.age(r.jour)
    if age is None or age < AGE_BILAN_RETRAITE or not p.active:
        return
    depart = _kpi(r.calculer("diagnostic_retraite", r.reprises("diagnostic_retraite")), "Départ retenu")
    if not depart:
        return
    yield r.piste(
        "retraite", "diagnostic_retraite", theme="Retraite", titre="Faire le point sur la retraite",
        chiffre=depart.split(",")[0], legende="date de départ sans relevé de carrière",
        constat=f"{p.nom} a {age} ans. Avec le relevé de carrière, le diagnostic donne la date du taux plein, le "
                "montant de la pension et l'intérêt d'un rachat de trimestres.",
        suppose=["Sans les trimestres acquis, l'âge retenu est celui du taux plein automatique."],
        questions=["Pouvez-vous télécharger votre relevé de carrière sur info-retraite.fr ?",
                   "À quel âge aimeriez-vous vous arrêter, et avec quel revenu ?"])


def _precaution(r: _Recherche) -> Iterator[Piste]:
    f, revenu = r.foyer, r.reprises("credit").get("revenus_mensuels")
    if not revenu or not f.connait("patrimoine_liquidites"):
        return
    liquide = f.montant("patrimoine_liquidites")
    surplus = (liquide - MOIS_DE_PRECAUTION * revenu) // 1000 * 1000
    mois = liquide / revenu
    if surplus >= 5000:
        yield r.piste(
            "surplus", "comparaison_enveloppes", ajouts={"capital_initial": surplus}, enjeu=0, theme="Épargne",
            titre="Faire travailler l'argent des livrets", chiffre=eur(surplus),
            legende=f"au-delà de {MOIS_DE_PRECAUTION} mois de revenus",
            constat=f"Livrets et comptes représentent {mois:.0f} mois de revenus. Au-delà d'une réserve de "
                    "précaution, l'argent peut viser un placement plus long.",
            suppose=[f"Une réserve de {MOIS_DE_PRECAUTION} mois de revenus : un repère courant, à adapter."],
            questions=["Une grosse dépense est-elle prévue dans les trois ans ?"])
    elif mois < 3:
        yield r.piste(
            "reserve", "epargne", theme="Épargne", ajouts={"capital_initial": liquide} if liquide > 0 else {},
            titre="Reconstituer une réserve de précaution",
            chiffre=eur(3 * revenu - liquide), legende="pour atteindre trois mois de revenus",
            constat=f"Les livrets et comptes couvrent {f'{mois:.1f}'.replace('.', ',')} mois de revenus. Un "
                    "placement bloqué vient après cette réserve.",
            suppose=["Une réserve de trois mois de revenus au moins : un repère courant, à adapter."],
            questions=["Combien mettez-vous de côté chaque mois ?"])


_RECHERCHES = (
    _per, _revenus_fonciers, _option_bareme, _ifi, _succession, _donation, _palier_usufruit, _avant_70_ans,
    _entreprise, _prevoyance, _partenaire, _bilan_retraite, _precaution,
)
