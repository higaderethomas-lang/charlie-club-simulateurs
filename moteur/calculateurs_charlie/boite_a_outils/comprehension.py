"""Lire une phrase sans modèle : lexique fermé et expressions régulières.

Une phrase (« Donation de 250 000 EUR à ma fille, quels droits ? ») désigne un calculateur du
catalogue et remplit ses champs. La lecture est déterministe et reproductible : la sortie ne
dépend que de la phrase.

Deux règles :
- sans vainqueur net au lexique, aucun calculateur n'est choisi : les ex aequo sont rendus dans
  `candidats` ;
- une quantité ambiguë ne se pose pas. « 15 ans » peut être une durée ou un âge : le sens se lit
  aux mots voisins ; sans voisin, le champ reste vide.

Les clés et champs rendus appartiennent aux listes fermées du catalogue.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from calculateurs_charlie.boite_a_outils.catalogue import info_calculateur
from calculateurs_charlie.boite_a_outils.rente import AGE_CIBLE_DEFAUT
from calculateurs_charlie.fiscalite.cession_titres import millesimes_cession
from calculateurs_charlie.fiscalite.impot_revenu import millesimes_impot
from calculateurs_charlie.fiscalite.prelevements_sociaux import millesimes_prelevements
from calculateurs_charlie.horloge import aujourd_hui
from calculateurs_charlie.texte.elision import de as elide_de
from calculateurs_charlie.texte.normalisation import sans_accents


def _normaliser(texte: str) -> str:
    """Minuscules, sans accents, espaces simples : la forme de comparaison."""
    return sans_accents(texte)


# ---------------------------------------------------------------------------
# 1. Le LEXIQUE : quels mots votent pour quel calculateur.
#    Poids 2 = le mot suffit presque seul ; poids 1 = il appuie.
#    Comparé sur la forme normalisée, en MOTS ENTIERS : « per » ne matche pas
#    « personne ». Un motif terminé par `*` est un PRÉFIXE de mot (« revend* »
#    matche « revendu »).
# ---------------------------------------------------------------------------

_LEXIQUE: dict[str, tuple[tuple[str, int], ...]] = {
    "pret_relais": (
        ("pret relais", 8),
        ("relais", 6),
        ("acheter avant de vendre", 6),
    ),
    "lissage_prets": (
        ("lissage", 8),
        ("lisse*", 6),
        ("echeance lissee", 8),
    ),
    "capacite_acquisition": (
        ("capacite d'acquisition", 5),
        ("jusqu'a quel prix", 5),
        ("peut-il acheter", 4),
        ("peut acheter", 4),
        ("prix maximal", 4),
    ),
    "investissement_locatif": (
        ("investissement locatif", 5),
        ("rendement locatif", 5),
        ("rendement brut", 4),
        ("effort d'epargne", 4),
    ),
    "remuneration_dirigeant": (
        ("remuneration ou dividendes", 6),
        ("remuneration du dirigeant", 6),
        ("president de sas", 5),
        ("gerant majoritaire", 5),
        ("sasu", 4),
        ("eurl", 4),
    ),
    "comparaison_statuts_dirigeant": (
        ("comparer les statuts", 8),
        ("comparateur de statuts", 8),
        ("comparaison des statuts", 8),
        ("changement de statut", 6),
        ("changer de statut", 6),
        ("quel statut", 6),
        ("selarl", 5),
        ("selas", 5),
        ("exercice individuel", 4),
        ("entreprise individuelle", 4),
        ("bnc", 2),
    ),
    "societe_civile": (
        ("societe civile", 5),
        ("sci", 5),
        ("impot sur les societes", 4),
    ),
    "projection_patrimoine": (
        ("projection du patrimoine", 4),
        ("evolution du patrimoine", 4),
        ("projeter le patrimoine", 4),
        ("patrimoine dans", 3),
    ),
    "budget": (
        ("budget", 3),
        ("reste a vivre", 3),
        ("capacite d'epargne", 3),
        ("train de vie", 2),
        ("taux d'epargne", 2),
        ("epargne de precaution", 4),
        ("depenses", 2),
        ("charges mensuelles", 2),
        ("fin de mois", 2),
    ),
    "donation": (
        ("donation*", 2),
        ("donner", 2),
        ("donne", 1),
        ("don familial", 2),
        ("don d'argent", 2),
        ("de son vivant", 3),
        # « Transmettre » se dit d'une donation comme d'une succession : il vote pour
        # les deux, et seul un autre mot (« décès », « de son vivant ») tranche.
        ("transmission", 2),
        ("transmettre", 2),
        ("donne-t-il", 2),
        ("nue-propriete", 2),
        ("nue propriete", 2),
    ),
    "frais_notaire": (
        ("frais de notaire", 2),
        ("notaire", 2),
        ("frais d'acquisition", 2),
        ("frais d'achat", 1),
    ),
    "credit": (
        ("emprunt*", 2),
        ("credit", 2),
        ("pret", 2),
        ("mensualite*", 2),
        ("capacite d'emprunt", 2),
        ("taux d'endettement", 1),
        ("assurance emprunteur", 1),
    ),
    "epargne": (
        ("epargn*", 2),
        ("place*", 2),
        ("interets composes", 2),
        ("capitalisation", 1),
        ("par mois pendant", 2),
        ("chaque mois", 1),
    ),
    # Épargne et retraite. Le contrat projeté se reconnaît à ses poches et à sa valeur au
    # terme ; la sortie du PER à « sortie », « capital ou rente », « déblocage » ; la
    # comparaison aux enveloppes nommées.
    "assurance_vie": (
        ("unites de compte", 4),
        ("unite de compte", 4),
        ("fonds euro*", 4),
        ("fonds en euro*", 4),
        ("valeur au terme", 3),
        ("multisupport", 3),
        ("valorisation", 2),
    ),
    "per_sortie": (
        ("sortie du per", 6),
        ("sortir du per", 6),
        ("sortie en capital", 5),
        ("capital ou rente", 6),
        ("ou en rente", 3),
        ("capital fractionne", 5),
        ("deblocage*", 5),
        ("debloquer", 5),
        ("versements deduits", 3),
        ("liquide", 2),
        ("liquidation", 2),
    ),
    "comparaison_enveloppes": (
        ("livret*", 3),
        ("pea", 3),
        ("compte-titres", 3),
        ("compte titres", 3),
        ("enveloppe*", 4),
        ("ou placer", 4),
        ("quel support", 3),
    ),
    "rachat_assurance_vie": (
        ("rachat*", 2),
        ("rachet*", 2),
        ("retrait", 2),
        ("retirer", 2),
        ("assurance-vie", 1),
        ("assurance vie", 1),
    ),
    "impot_revenu": (
        ("impot sur le revenu", 2),
        ("quel impot", 2),
        ("impot d'un couple", 2),
        ("impot pour un couple", 2),
        ("impot d'un celibataire", 2),
        ("impot pour un celibataire", 2),
        ("impot d'une personne seule", 2),
        ("impot pour une personne seule", 2),
        ("combien d'impot*", 1),
        ("paie d'impot*", 2),
        ("paye d'impot*", 2),
        ("ir", 3),
        ("imposable*", 1),
        ("tmi", 2),
        ("tranche marginale", 2),
        ("taux moyen", 1),
        ("revenu imposable", 1),
    ),
    # LE DIAGNOSTIC : la phrase qui parle de niches, de réductions à partir de la dépense ou
    # d'outre-mer défiscalisant, plus que du seul revenu imposable.
    "diagnostic_ir": (
        ("diagnostic*", 4),
        ("girardin", 4),
        ("niche*", 3),
        ("plafonnement des niches", 3),
        ("frais reels", 3),
        ("emploi a domicile", 3),
        ("salarie a domicile", 3),
        ("fcpi", 3),
        ("sofica", 3),
        ("parent isole", 3),
        ("reduction* d'impot", 2),
        ("credit* d'impot", 2),
        ("salaires", 1),
        ("plafonds", 1),
    ),
    "per_deduction": (
        ("per", 3),
        ("plan epargne retraite", 4),
        ("plan d'epargne retraite", 4),
        ("deduire", 2),
        ("deductible*", 2),
        ("madelin", 2),
        ("impot en moins", 1),
        ("economie d'impot", 1),
    ),
    "flat_tax_vs_bareme": (
        ("flat tax", 2),
        ("pfu", 2),
        ("prelevement forfaitaire", 2),
        ("dividende*", 2),
        ("option bareme", 1),
    ),
    "plus_value_immobiliere": (
        ("plus-value*", 1),
        ("plus value*", 1),
        ("residence secondaire", 2),
        ("revend*", 2),
        ("revente", 2),
        ("vend*", 1),
        ("vente", 1),
        ("immobilier*", 1),
        ("appartement", 1),
        ("maison", 1),
        ("bien immobilier", 2),
    ),
    "succession": (
        ("succession*", 3),
        ("heritage", 2),
        ("herite*", 2),
        ("laisse", 2),
        ("deces", 1),
        ("au deces", 2),
        ("defunt", 2),
        ("transmission", 2),
        ("transmettre", 2),
        ("droits de succession", 3),
    ),
    # Le diagnostic succession : les mots du foyer et du conjoint, que la succession d'une part
    # déclarée ne porte pas.
    "diagnostic_succession": (
        ("diagnostic succession", 6),
        ("dernier vivant", 5),
        ("donation entre epoux", 5),
        ("devolution", 5),
        ("qui herite", 4),
        ("premier deces", 4),
        ("second deces", 4),
        ("quotite disponible", 4),
        ("reserve hereditaire", 4),
        ("biens communs", 3),
        ("communaute", 3),
        ("regime matrimonial", 3),
        ("usufruit du conjoint", 4),
    ),
    "ifi": (
        ("ifi", 3),
        ("fortune immobiliere", 2),
        ("patrimoine immobilier", 1),
    ),
    "revenus_fonciers": (
        ("micro-foncier", 3),
        ("micro foncier", 3),
        ("foncier*", 2),
        ("loyer*", 2),
        ("location nue", 2),
    ),
    "lmnp": (
        ("lmnp", 3),
        ("micro-bic", 2),
        ("micro bic", 2),
        ("meuble*", 2),
        ("amortissement*", 1),
    ),
    "demembrement": (
        ("demembrement", 3),
        ("usufruit*", 2),
        ("nue-propriete", 1),
        ("nue propriete", 1),
    ),
    "droit_partage": (
        ("droit de partage", 3),
        ("partage*", 1),
        ("divorce*", 2),
        ("indivision", 2),
    ),
    # Le tableau d'amortissement partage son vocabulaire avec `credit` : les motifs ci-dessous
    # sont ceux qui disent l'ÉCHÉANCIER, pas la mensualité, et leur poids les fait gagner quand
    # ils sont là. « Prêt de 300 000 sur 20 ans, quelle mensualité » reste au calculateur de
    # crédit.
    "tableau_amortissement": (
        ("tableau d'amortissement", 3),
        ("tableau de remboursement", 3),
        ("echeancier*", 3),
        ("tableau de pret", 3),
        ("remboursement anticipe", 3),
        ("rembourser par anticipation", 3),
        ("capital restant du", 2),
        ("taeg", 2),
        ("amortissement d'un pret", 3),
    ),
    "cession_titres": (
        ("parts sociales", 3),
        ("cession de parts", 3),
        ("cession de titres", 3),
        ("vente de parts", 3),
        ("droits sociaux", 3),
        ("cede ses parts", 3),
        ("valeurs mobilieres", 2),
        ("cession d'entreprise", 2),
        ("titres", 1),
        ("actions", 2),
        ("sa societe", 1),
    ),
    # La rente viagère partage « rente » avec le retrait programmé : « viagère » et la fiscalité
    # propre à ce régime la font gagner, même sur « sortie en rente viagère » (7 contre 6).
    "rente_viagere": (
        ("rente viagere", 7),
        ("titre onereux", 5),
        ("fraction imposable", 4),
        ("entree en jouissance", 4),
        ("taux de conversion", 2),
        ("rente nette", 1),
    ),
    # Le diagnostic retraite : la pension À VENIR des régimes obligatoires, pas la rente d'un
    # capital. « retraite » seul ne départage rien ; les mots de la carrière (trimestres,
    # points, relevé, âge légal, taux plein) le font gagner. Le diagnostic de prévoyance : arrêt
    # de travail, invalidité, décès de l'assuré et ce que touche sa famille. « décès » seul ne
    # départage rien (succession) ; les mots de la protection du revenu le font gagner.
    "diagnostic_prevoyance": (
        ("prevoyance", 8),
        ("arret de travail", 5),
        ("arret maladie", 5),
        ("indemnites journalieres", 5),
        ("invalidite", 4),
        ("capital deces", 4),
        ("que touche sa famille", 5),
        ("que touche sa femme", 5),
        ("que touche son mari", 5),
        ("s'il decede", 2),
        ("si elle decede", 2),
        ("madelin", 4),
        ("rente education", 4),
        ("maintien de salaire", 4),
    ),
    "rachat_trimestres": (
        ("rachat de trimestre*", 9),
        ("racheter des trimestres", 9),
        ("versement pour la retraite", 8),
        ("annees d'etudes", 4),
    ),
    "diagnostic_retraite": (
        ("diagnostic retraite", 8),
        ("bilan retraite", 6),
        ("trimestre*", 3),
        ("agirc", 3),
        ("arrco", 3),
        ("releve de carriere", 4),
        ("age legal", 3),
        ("taux plein", 3),
        ("taux de remplacement", 4),
        ("pension de retraite", 3),
        ("quelle pension", 3),
        ("decote", 2),
        ("surcote", 2),
    ),
    "rente_retraite": (
        ("rente*", 3),
        ("retrait programme", 3),
        ("sortie en rente", 3),
        ("epuiser le capital", 2),
        ("jusqu'a quel age", 3),
        ("retraite", 1),
    ),
}

_SEUIL_SCORE = 2
# Au plus trois calculateurs proposés quand la phrase n'en désigne pas un seul.
_CANDIDATS_MAX = 3


def _motif_present(motif: str, phrase_normale: str) -> bool:
    if motif.endswith("*"):
        patron = r"\b" + re.escape(motif[:-1]) + r"\w*"
    else:
        patron = r"\b" + re.escape(motif) + r"\b"
    return re.search(patron, phrase_normale) is not None


def _classement(phrase_normale: str) -> list[tuple[str, int]]:
    """Les calculateurs que la phrase évoque, du plus au moins voté."""
    scores: dict[str, int] = {}
    for cle, motifs in _LEXIQUE.items():
        score = sum(poids for motif, poids in motifs if _motif_present(motif, phrase_normale))
        if score:
            scores[cle] = score
    return sorted(scores.items(), key=lambda kv: kv[1], reverse=True)


def _choisir_calculateur(phrase_normale: str) -> str | None:
    classement = _classement(phrase_normale)
    if not classement:
        return None
    meilleur, score = classement[0]
    if score < _SEUIL_SCORE:
        return None
    if len(classement) > 1 and classement[1][1] == score:
        return None  # ex aequo : on ne tranche pas, on propose (`_candidats`)
    return meilleur


def _candidats(phrase_normale: str) -> tuple[str, ...]:
    """Les ex aequo de tête, ou, sous le seuil, les calculateurs qu'un mot évoque."""
    classement = _classement(phrase_normale)
    if not classement:
        return ()
    tete = classement[0][1]
    return tuple(cle for cle, score in classement if score == tete)[:_CANDIDATS_MAX]


# ---------------------------------------------------------------------------
# 2. Les QUANTITÉS : montants, durées, taux, effectifs - lus à leurs mots voisins.
# ---------------------------------------------------------------------------

_RE_MONTANT = re.compile(
    r"(\d{1,3}(?:[   .]\d{3})+|\d+(?:,\d+)?)\s*(k€|keur|k eur|k|m€|meur|m)?\s*"
    r"(?:€|eur(?:os?)?)?",
    re.IGNORECASE,
)
_RE_POURCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
_RE_ANNEES = re.compile(r"(\d+(?:[.,]5)?)\s*ans?\b")
_RE_ANNEE_CIVILE = re.compile(r"\b(20\d{2})\b")
_RE_ENFANTS = re.compile(r"(\d+)\s*enfants?")
_ENFANTS_EN_LETTRES = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5,
    "six": 6, "sept": 7, "huit": 8,
}
_RE_ENFANTS_EN_LETTRES = re.compile(
    r"\b(" + "|".join(_ENFANTS_EN_LETTRES) + r")\s+enfants?\b"
)


@dataclass(frozen=True)
class _Quantite:
    valeur: float
    debut: int
    fin: int


def _nombre(texte: str) -> float:
    return float(texte.replace(" ", "").replace(" ", "").replace(" ", "").replace(".", "").replace(",", "."))


def _montants(phrase: str) -> list[_Quantite]:
    """Les montants en euros de la phrase, positions comprises.

    Un nombre nu n'est un montant que s'il porte un séparateur de milliers, un
    suffixe (k, M) ou un symbole monétaire : « 25 ans » et « 3,4 % » ne doivent
    jamais devenir des euros.
    """
    trouves = []
    for m in _RE_MONTANT.finditer(phrase):
        brut, suffixe = m.group(1), (m.group(2) or "").lower()
        apres = phrase[m.end():m.end() + 1]
        a_symbole = "€" in phrase[m.start():m.end()] or "eur" in phrase[m.start():m.end()].lower()
        a_milliers = bool(re.search(r"\d[   .]\d{3}", brut))
        if not (a_symbole or a_milliers or suffixe):
            continue
        valeur = _nombre(brut)
        if suffixe.startswith("k"):
            valeur *= 1_000
        elif suffixe.startswith("m"):
            valeur *= 1_000_000
        # un « % » juste après disqualifie (c'est un taux)
        if apres == "%":
            continue
        trouves.append(_Quantite(valeur=valeur, debut=m.start(), fin=m.end()))
    return trouves


# Une ponctuation entre un montant et un mot les sépare : le mot appartient à la
# proposition voisine. « 220 000 €, loyer 900 € » : « loyer » nomme 900, pas 220 000.
_PONCTUATION = re.compile(r"[;:!?()]|[,.](?!\d)")
_PENALITE_PONCTUATION = 100


def _champ_du_montant(
    normale: str,
    quantites: list[_Quantite],
    i: int,
    regles: tuple[tuple[str, str, str], ...],
    fenetre: int = 45,
) -> str | None:
    """LE MOT LE PLUS PROCHE NOMME LE MONTANT.

    Chaque règle est (patron, champ, côté) avec côté « avant », « apres » ou « deux ».
    Le texte lu s'arrête aux montants voisins ; un mot séparé du montant par une
    ponctuation coûte cher (il nomme le montant d'à côté). Le champ du mot le moins
    coûteux gagne ; aucun mot, None : le montant reste dehors."""
    q = quantites[i]
    debut = max(quantites[i - 1].fin if i > 0 else 0, q.debut - fenetre)
    fin = min(quantites[i + 1].debut if i + 1 < len(quantites) else len(normale), q.fin + fenetre)
    gauche, droite = normale[debut:q.debut], normale[q.fin:fin]
    meilleur: tuple[int, str] | None = None
    for patron, champ, cote in regles:
        if cote in ("avant", "deux"):
            for m in re.finditer(patron, gauche):
                ecart = gauche[m.end():]
                cout = len(ecart) + (_PENALITE_PONCTUATION if _PONCTUATION.search(ecart) else 0)
                if meilleur is None or cout < meilleur[0]:
                    meilleur = (cout, champ)
        if cote in ("apres", "deux"):
            for m in re.finditer(patron, droite):
                ecart = droite[:m.start()]
                cout = len(ecart) + (_PENALITE_PONCTUATION if _PONCTUATION.search(ecart) else 0)
                if meilleur is None or cout < meilleur[0]:
                    meilleur = (cout, champ)
    return meilleur[1] if meilleur else None


def _contexte_avant(phrase_normale: str, quantite: _Quantite, fenetre: int = 40) -> str:
    return phrase_normale[max(0, quantite.debut - fenetre):quantite.debut]


def _contexte_autour(phrase_normale: str, quantite: _Quantite, fenetre: int = 40) -> str:
    return phrase_normale[max(0, quantite.debut - fenetre):quantite.fin + fenetre]


def _premier_taux(phrase: str, *, exclure_assurance: bool) -> float | None:
    """Le premier pourcentage de la phrase ; « assurance » à côté le disqualifie
    (ou le réserve, selon l'appelant)."""
    normale = _normaliser(phrase)
    for m in _RE_POURCENT.finditer(normale):
        voisinage = normale[max(0, m.start() - 25):m.end() + 15]
        # Une tranche marginale d'imposition n'est le taux d'AUCUN prêt.
        if re.search(r"\b(tmi|tranche|marginale?|imposition)\b[^%]{0,15}$", normale[max(0, m.start() - 25):m.start()]):
            continue
        est_assurance = "assurance" in voisinage
        if exclure_assurance and est_assurance:
            continue
        if not exclure_assurance and not est_assurance:
            continue
        return float(m.group(1).replace(",", "."))
    return None


def _duree_annees(phrase: str) -> int | None:
    """Une durée en années, seulement si ses voisins disent une DURÉE (sur, pendant,
    depuis, durée, détention, il y a) : « ma fille a 25 ans » n'en est pas une."""
    normale = _normaliser(phrase)
    for m in _RE_ANNEES.finditer(normale):
        avant = normale[max(0, m.start() - 25):m.start()]
        if re.search(r"(sur|pendant|depuis|duree de|detention|il y a|dans)\s*$", avant):
            return int(float(m.group(1).replace(",", ".")))
    return None


def _situation(phrase_normale: str) -> str | None:
    if re.search(r"\b(marie|maries|mariee|pacse|pacses|pacsee|couple|nous deux)\b", phrase_normale):
        return "couple"
    if re.search(r"\b(celibataire|veuf|veuve|divorce|divorcee|seul|seule)\b", phrase_normale):
        return "celibataire"
    return None


def _domicile(phrase_normale: str) -> str | None:
    """Le département d'outre-mer NOMMÉ dans la phrase, ou None.

    Seuls les noms sans équivoque : « la réunion » seule est aussi une réunion de
    travail, et poser un domicile à tort retirerait 30 % d'impôt en silence. Elle ne
    compte que précédée d'un verbe de résidence ou de « île de ».
    """
    if re.search(r"\b(martinique|martiniquais|martiniquaise|guadeloupe|guadeloupeen|guadeloupeenne)\b", phrase_normale):
        return "guadeloupe_martinique_reunion"
    if re.search(
        r"\b(ile de la reunion|reunionnais|reunionnaise|"
        r"(habite|vit|reside|domicilie|domiciliee|resident|residente) (a|sur|de) la reunion)\b",
        phrase_normale,
    ):
        return "guadeloupe_martinique_reunion"
    if re.search(r"\b(guyane|guyanais|guyanaise|mayotte|mahorais|mahoraise)\b", phrase_normale):
        return "guyane_mayotte"
    return None


def _enfants(phrase_normale: str) -> int | None:
    m = _RE_ENFANTS.search(phrase_normale)
    if m:
        return int(m.group(1))
    m = _RE_ENFANTS_EN_LETTRES.search(phrase_normale)
    if m:
        return _ENFANTS_EN_LETTRES[m.group(1)]
    if "sans enfant" in phrase_normale or "aucun enfant" in phrase_normale:
        return 0
    return None


def _annee_civile(phrase_normale: str) -> int | None:
    m = _RE_ANNEE_CIVILE.search(phrase_normale)
    return int(m.group(1)) if m else None


_LIENS_PAR_MOT: tuple[tuple[str, str], ...] = (
    ("arriere-petit", "arriere_petit_enfant"),
    ("arriere petit", "arriere_petit_enfant"),
    ("petit-fils", "petit_enfant"),
    ("petite-fille", "petit_enfant"),
    ("petit-enfant", "petit_enfant"),
    ("petit enfant", "petit_enfant"),
    ("petits-enfants", "petit_enfant"),
    ("fils", "enfant"),
    ("fille", "enfant"),
    ("enfant", "enfant"),
    ("epoux", "epoux_pacs"),
    ("epouse", "epoux_pacs"),
    ("mari", "epoux_pacs"),
    ("femme", "epoux_pacs"),
    ("conjoint", "epoux_pacs"),
    ("partenaire", "epoux_pacs"),
    ("frere", "frere_soeur"),
    ("soeur", "frere_soeur"),
    ("neveu", "neveu_niece"),
    ("niece", "neveu_niece"),
)


def _lien(phrase_normale: str) -> str | None:
    for mot, lien in _LIENS_PAR_MOT:
        if mot in phrase_normale:
            return lien
    return None


# ---------------------------------------------------------------------------
# 3. La POSE par calculateur : quel montant va dans quel champ, à ses voisins.
# ---------------------------------------------------------------------------


# Les postes du budget qu'une phrase nomme sans équivoque, par le mot le plus proche du montant,
# devant ou derrière (« 800 EUR d'alimentation », « un loyer de 1 200 EUR »). « Revenus » sans
# autre précision va aux salaires, le poste de revenu par défaut : le libellé du champ et la
# phrase rappelée en tête du formulaire le montrent.
_POSTES_BUDGET: tuple[tuple[str, str, str], ...] = (
    (r"\bsalaires?\b", "salaires", "deux"),
    (r"\b(pensions?|retraites?)\b(?! complementaire)", "pensions_retraite", "deux"),
    (r"\bloyers? (encaisses?|percus?|recus?)\b", "revenus_fonciers", "deux"),
    (r"\brevenus? (fonciers?|locatifs?)\b", "revenus_fonciers", "deux"),
    (r"\b(revenus?|gagne\w*)\b", "salaires", "deux"),
    (r"\bloyers?\b", "loyer", "deux"),
    (r"\bcredit (immobilier|de la residence|residence|habitat)", "credit_residence_principale", "deux"),
    (r"\bcredit (a la consommation|conso)", "credit_consommation", "deux"),
    (r"\bcredit (auto|voiture|vehicule)", "credit_vehicule", "deux"),
    (r"\b(alimentation|courses)\b", "alimentation", "deux"),
    (r"\bimpots?\b", "impot_revenu", "deux"),
    (r"\btaxes? foncieres?\b", "taxe_fonciere", "deux"),
    (r"\b(loisirs|sorties)\b", "loisirs", "deux"),
    (r"\bvacances\b", "vacances", "deux"),
    (r"\b(epargne disponible|livrets?)\b", "epargne_disponible", "deux"),
)


def _poser_budget(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    montants = _montants(phrase)
    for i, quantite in enumerate(montants):
        poste = _champ_du_montant(normale, montants, i, _POSTES_BUDGET)
        if poste is not None and poste not in p:
            p[poste] = quantite.valeur
    m = re.search(r"(\d+)\s*personnes?", normale)
    if m:
        p["personnes_foyer"] = int(m.group(1))
    return p


def _poser_projection(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    duree = _duree_annees(phrase)
    if duree is not None:
        p["horizon_ans"] = duree
    montants = _montants(phrase)
    for i, quantite in enumerate(montants):
        apres = _segment_apres(normale, montants, i, fenetre=40)
        for patron, champ in (
            (r"\bimmobilier\b", "valeur_immobilier"),
            (r"\b(financier|placements?)\b", "valeur_financier"),
            (r"\b(professionnel|societe)\b", "valeur_professionnel"),
            (r"\b(tresorerie|liquidites|livrets?)\b", "tresorerie"),
        ):
            if re.search(patron, apres) and champ not in p:
                p[champ] = quantite.valeur
                break
    return p


def _taux_et_duree(phrase: str, p: dict[str, object]) -> None:
    taux = _premier_taux(phrase, exclure_assurance=True)
    if taux is not None:
        p["taux_annuel_pct"] = taux
    duree = _duree_annees(phrase)
    if duree is not None:
        p["duree_ans"] = duree


# Au-delà, un revenu dit sans « par mois » ni « par an » est plus vraisemblablement
# annuel : on ne tranche pas, le calcul ne part pas seul.
_REVENU_MENSUEL_PLAUSIBLE = 15_000.0
_A_CONFIRMER = "_a_confirmer"
# Ce que la lecture a déduit (une part calculée).
_REMARQUE = "_remarque"


def _periodicite(apres: str, avant: str) -> str | None:
    """« an » ou « mois », lu aux mots qui bordent le montant ; None si rien ne le dit."""
    if re.search(r"^\W*(?:\w+\W+){0,2}?(par an|annuels?|annuelles?|l'an|/ ?an)\b", apres) or re.search(
        r"\b(annuels?|annuelles?) (de|:)?\s*$", avant
    ):
        return "an"
    if re.search(r"^\W*(?:\w+\W+){0,2}?(par mois|mensuels?|mensuelles?|/ ?mois)\b", apres) or re.search(
        r"\b(mensuels?|mensuelles?) (de|:)?\s*$", avant
    ):
        return "mois"
    return None


def _poser_capacite_acquisition(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        avant = _contexte_avant(normale, q)
        apres = _segment_apres(normale, quantites, i, 30)
        if "apport" in apres:
            p.setdefault("apport", q.valeur)
        elif (
            "gagne" in avant or "revenu" in avant or "revenu" in apres
            or re.match(r"\W*(nets?|de salaires?)\b", apres)
        ):
            if "revenus_mensuels" in p:
                continue
            # Le champ est mensuel : un montant annuel se divise par douze.
            periodicite = _periodicite(apres, avant)
            if periodicite == "an":
                p["revenus_mensuels"] = round(q.valeur / 12.0, 2)
            else:
                p["revenus_mensuels"] = q.valeur
                if periodicite is None and q.valeur > _REVENU_MENSUEL_PLAUSIBLE:
                    p[_A_CONFIRMER] = True
    _taux_et_duree(phrase, p)
    if "neuf" in normale:
        p["type_bien"] = "neuf"
    return p


_REGLES_LOCATIF: tuple[tuple[str, str, str], ...] = (
    (r"\bapport\b", "apport", "deux"),
    (r"\b(loyers?|loue\w*|location)\b", "loyer_mensuel", "deux"),
    (r"\bcharges?\b", "charges_annuelles", "deux"),
    (r"\btravaux\b", "travaux", "deux"),
    (r"\b(prix|achat|achete\w*|acquis\w*|appartement|studio|maison|bien|immeuble)\b", "prix", "deux"),
)


def _poser_locatif(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        champ = _champ_du_montant(normale, quantites, i, _REGLES_LOCATIF) or "prix"
        p.setdefault(champ, q.valeur)
    _taux_et_duree(phrase, p)
    tmi = _tmi(normale)
    if tmi:
        p["tmi_pct"] = tmi
    p["annee_revenus"] = _annee_civile(normale) or _defaut_annee_ps()
    return p


_REGLES_RELAIS: tuple[tuple[str, str, str], ...] = (
    (r"\b(estime\w*|vaut|valeur|vendre|vente|vendu)\b", "valeur_bien_vendu", "deux"),
    (r"\b(reste\w*|restant|du|doit)\b", "capital_restant_du", "deux"),
    (r"\b(achat|achete\w*|acquer\w*|acquisition|nouveau)\b", "prix_achat", "deux"),
    (r"\bapport\b", "apport", "deux"),
)


def _poser_relais(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        champ = _champ_du_montant(normale, quantites, i, _REGLES_RELAIS)
        if champ:
            p.setdefault(champ, q.valeur)
    return p


_REGLES_LISSAGE: tuple[tuple[str, str, str], ...] = (
    (r"\b(taux zero|ptz|second|deuxieme|aide|employeur)\b", "pret_2_capital", "deux"),
    (r"\b(principal|pret|emprunt\w*)\b", "capital", "deux"),
)


def _poser_lissage(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        champ = _champ_du_montant(normale, quantites, i, _REGLES_LISSAGE) or "capital"
        p.setdefault(champ, q.valeur)
    _taux_et_duree(phrase, p)
    if "pret_2_capital" in p and re.search(r"\b(taux zero|ptz)\b", normale):
        p["pret_2_taux_pct"] = 0.0
    differe = re.search(r"differe\w* (?:de )?(\d+) ans?", normale)
    if differe:
        p["pret_2_differe_mois"] = int(differe.group(1)) * 12
        p["pret_2_type_differe"] = "total"
    return p


def _etiquette(normale: str, quantites: list[_Quantite], i: int, fenetre: int = 30) -> str:
    """Les mots qui NOMMENT le montant. Le français met le complément après (« 60 000 € de loyers »)
    ; une liste le met avant (« loyers 60 000 €, charges 10 000 € »).
    """
    apres = _segment_apres(normale, quantites, i, fenetre)
    if re.match(r"\s*(de |d'|d’|en |pour )", apres):
        return apres
    q = quantites[i]
    debut = quantites[i - 1].fin if i > 0 else 0
    avant = normale[max(debut, q.debut - fenetre):q.debut]
    return avant if re.search(r"[a-z]{4,}", avant) else apres


def _poser_societe_civile(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        apres = _etiquette(normale, quantites, i, 30)
        if "loyer" in apres:
            p.setdefault("loyers_annuels", q.valeur)
        elif "charge" in apres:
            p.setdefault("charges", q.valeur)
        elif "interet" in apres:
            p.setdefault("interets", q.valeur)
        elif "amortissement" in apres:
            p.setdefault("amortissement", q.valeur)
    tmi = _tmi(normale)
    if tmi:
        p["tmi_pct"] = tmi
    p["annee"] = _annee_civile(normale) or _defaut_annee_ps()
    return p


def _poser_remuneration_dirigeant(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    if "gerant" in normale or "sarl" in normale or "eurl" in normale:
        p["statut"] = "gerant_majoritaire"
    elif "president" in normale or "sas" in normale:
        p["statut"] = "president_sas"
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        apres = _etiquette(normale, quantites, i, 40)
        if "resultat" in apres or "benefice" in apres:
            p.setdefault("resultat_avant_remuneration", q.valeur)
        elif "remuneration" in apres or "salaire" in apres:
            p.setdefault("cout_remuneration", q.valeur)
        elif "capital" in apres or "compte courant" in apres:
            p.setdefault("base_dividendes", q.valeur)
    if "artisan" in normale:
        p["activite"] = "artisanale"
    elif "liberal" in normale:
        p["activite"] = "liberale"
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    # L'année par défaut est la dernière que tous les barèmes connaissent.
    from calculateurs_charlie.boite_a_outils.dirigeant import millesimes_dirigeant

    connues = millesimes_dirigeant()
    annee = _annee_civile(normale)
    p["annee"] = annee if annee in connues else (connues[-1] if connues else annee)
    return p


def _poser_comparaison_statuts(phrase: str, normale: str) -> dict[str, object]:
    """Le résultat, l'activité ou la caisse, le foyer. La caisse se lit au métier nommé, par la même
    table que le diagnostic de prévoyance.
    """
    from calculateurs_charlie.boite_a_outils.preremplissage_prevoyance import _caisse
    from calculateurs_charlie.boite_a_outils.statuts_dirigeant import PROFESSIONS

    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        apres = _etiquette(normale, quantites, i, 40)
        if "resultat" in apres or "benefice" in apres:
            p.setdefault("resultat_avant_remuneration", q.valeur)
        elif "capital" in apres or "compte courant" in apres:
            p.setdefault("base_dividendes", q.valeur)
    caisse = _caisse(normale)
    if caisse in PROFESSIONS:
        p["profession"] = caisse
    elif "agent general" in normale:
        p["profession"] = "cavamac"
    elif "artisan" in normale:
        p["profession"] = "artisanale"
    elif "commer" in normale:
        p["profession"] = "commerciale"
    elif "liberal" in normale:
        p["profession"] = "liberale"
    if p.get("profession") == "carmf":
        if re.search(r"\bsecteur (2|deux)\b", normale):
            p["secteur_medecin"] = "secteur_2"
        elif "non conventionne" in normale:
            p["secteur_medecin"] = "non_conventionne"
        elif re.search(r"\bsecteur (1|un)\b", normale):
            p["secteur_medecin"] = "secteur_1"
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    from calculateurs_charlie.boite_a_outils.dirigeant import millesimes_dirigeant

    connues = millesimes_dirigeant()
    annee = _annee_civile(normale)
    p["annee"] = annee if annee in connues else (connues[-1] if connues else annee)
    return p


_RE_PLUSIEURS = re.compile(
    r"\b(\d+|deux|trois|quatre|cinq|six|sept|huit) (enfants|petits?-enfants|heritiers|"
    r"beneficiaires|neveux|nieces|freres|soeurs)\b"
)


_RE_PLURIEL_SANS_NOMBRE = re.compile(
    r"\b(ses|leurs|des|aux|les) (enfants|petits?-enfants|heritiers|beneficiaires|neveux|nieces)\b"
)


def _part_de_chacun(normale: str, total: float) -> tuple[float | None, int]:
    """« 600 000 € à ses deux enfants » : la part de CHACUN, celle que le calculateur
    taxe (il taxe un héritier, un donataire). Parts égales, dites par la phrase ; « à
    chacun » dit déjà la part. « À ses enfants » sans leur nombre : la part ne se
    devine pas, None (le total taxé comme une seule part serait une réponse fausse).
    Rend (montant ou None, nombre de parts : 1 quand rien n'est divisé)."""
    if re.search(r"\bchacun(e)?\b|\bpar (enfant|tete|heritier)\b", normale):
        return total, 1
    m = _RE_PLUSIEURS.search(normale)
    if m is None:
        return (None, 1) if _RE_PLURIEL_SANS_NOMBRE.search(normale) else (total, 1)
    brut = m.group(1)
    n = int(brut) if brut.isdigit() else _ENFANTS_EN_LETTRES.get(brut, 0)
    if n < 2:
        return total, 1
    return round(total / n), n


def _euros(montant: float) -> str:
    return f"{montant:,.0f}".replace(",", " ") + " €"


def _poser_donation(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    montants = _montants(phrase)
    if montants:
        part, parts = _part_de_chacun(normale, montants[0].valeur)
        divise = parts > 1
        if part is None:
            p[_REMARQUE] = (
                f"{_euros(montants[0].valeur)} pour plusieurs donataires : indiquez la part "
                "de chacun."
            )
        else:
            p["montant"] = part
        if divise:
            # La part déduite se dit en remarque ; le nombre de parts va au calcul, qui dit aussi
            # le total.
            p["donataires_meme_part"] = parts
            p[_REMARQUE] = (
                f"{_euros(montants[0].valeur)} en parts égales : "
                f"{_euros(p['montant'])} par donataire."
            )
    lien = _lien(normale)
    if lien:
        p["lien"] = lien
    if "nue-propriete" in normale or "nue propriete" in normale:
        p["nue_propriete"] = True
    if "don familial" in normale or "somme d'argent" in normale:
        p["don_familial_argent"] = True
    m_age = re.search(r"j'ai (\d+) ans|donateur (?:a|de) (\d+) ans", normale)
    if m_age:
        p["age_donateur"] = int(m_age.group(1) or m_age.group(2))
    return p


def _poser_frais_notaire(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    montants = _montants(phrase)
    if montants:
        p["prix"] = montants[0].valeur
    if "neuf" in normale or "vefa" in normale:
        p["type_bien"] = "neuf"
    elif "ancien" in normale:
        p["type_bien"] = "ancien"
    return p


# Ce qui nomme un montant dans une phrase de crédit. « Par mois » seul ne tranche pas
# (une mensualité ou un revenu) : il ne vote que faiblement, derrière le montant.
_REGLES_CREDIT: tuple[tuple[str, str, str], ...] = (
    (r"\b(mensualites?|echeances?|rembourse\w*)\b", "mensualite", "deux"),
    (r"\b(revenus?|gagne\w*|salaires?|nets?)\b", "revenus_mensuels", "deux"),
    (r"\b(emprunt\w*|pret|credit|capital|financ\w*)\b", "capital", "deux"),
)


def _poser_credit(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        champ = _champ_du_montant(normale, quantites, i, _REGLES_CREDIT)
        if champ is None:
            champ = "mensualite" if "par mois" in _contexte_autour(normale, q, 20) else "capital"
        elif champ == "capital" and _periodicite(_segment_apres(normale, quantites, i, 20), "") == "mois":
            champ = "mensualite"  # « emprunter avec 1 500 € par mois » : personne n'emprunte par mois
        p.setdefault(champ, q.valeur)
    taux = _premier_taux(phrase, exclure_assurance=True)
    if taux is not None:
        p["taux_annuel_pct"] = taux
    assurance = _premier_taux(phrase, exclure_assurance=False)
    if assurance is not None:
        p["taux_assurance_pct"] = assurance
    duree = _duree_annees(phrase)
    if duree is not None:
        p["duree_ans"] = duree
    question_de_capacite = "capacite" in normale or re.search(
        r"\bcombien\b.{0,30}\bemprunter\b", normale
    )
    if "capital" not in p and ("mensualite" in p or question_de_capacite):
        p["mode"] = "capacite"
    elif "capital" in p:
        p["mode"] = "mensualite"
    return p


def _poser_epargne(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    for q in _montants(phrase):
        autour = _contexte_autour(normale, q, 25)
        if "par mois" in autour or "mensuel" in autour or "chaque mois" in autour:
            p.setdefault("versement_mensuel", q.valeur)
        else:
            p.setdefault("capital_initial", q.valeur)
    taux = _premier_taux(phrase, exclure_assurance=True)
    if taux is not None:
        p["taux_annuel_pct"] = taux
    duree = _duree_annees(phrase)
    if duree is not None:
        p["duree_ans"] = duree
    if "versement_mensuel" in p and "capital_initial" not in p:
        p["capital_initial"] = 0.0
    return p


_REGLES_RACHAT: tuple[tuple[str, str, str], ...] = (
    (r"\b(rachat|rachet\w*|retir\w*|retrait)\b", "montant_rachat", "deux"),
    (r"\b(primes?|vers\w*|versements?)\b", "primes_versees", "deux"),
    # « dont 140 000 » : la part versée d'un contrat, toujours DEVANT le montant.
    (r"\bdont\b", "primes_versees", "avant"),
    (r"\b(contrat|valeur|encours|vaut|epargne)\b", "valeur_contrat", "deux"),
)
# L'ancienneté dite en années (« assurance-vie de 12 ans », « ouverte il y a 10 ans »).
_RE_ANCIENNETE = re.compile(
    r"(?:(?:contrat|assurance[- ]vie|ouvert\w*|souscrit\w*) (?:de |depuis |il y a |"
    r"(?:\w+ ){0,2}(?:il y a|depuis) )|(?:il y a|depuis) )(\d{1,2}) ans\b"
)


def _anciennete_contrat(normale: str) -> str | None:
    if "plus de huit ans" in normale or "plus de 8 ans" in normale:
        return "plus_de_8_ans"
    m = _RE_ANCIENNETE.search(normale)
    if m is None:
        return None
    ans = int(m.group(1))
    if ans >= 8:
        return "plus_de_8_ans"
    return "entre_4_et_8_ans" if ans >= 4 else "moins_de_4_ans"


def _poser_rachat_av(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    restants: list[float] = []
    for i, q in enumerate(quantites):
        champ = _champ_du_montant(normale, quantites, i, _REGLES_RACHAT)
        if champ is None or champ in p:
            restants.append(q.valeur)
        else:
            p[champ] = q.valeur
    # Un montant que rien ne nomme prend la place libre, dans l'ordre naturel de la
    # phrase type : la valeur du contrat d'abord.
    for valeur in restants:
        for cle in ("valeur_contrat", "primes_versees", "montant_rachat"):
            if cle not in p:
                p[cle] = valeur
                break
    duree = _anciennete_contrat(normale)
    if duree:
        p["duree_contrat"] = duree
    if _situation(normale) == "couple":
        p["couple"] = True
    p["annee_rachat"] = _annee_civile(normale) or _defaut_annee_ps()
    return p


def _foyer_de_la_phrase(normale: str, p: dict[str, object]) -> None:
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants


def _poser_assurance_vie(phrase: str, normale: str) -> dict[str, object]:
    """Le versement initial, le versement mensuel, la part en unités de compte, la durée."""
    p: dict[str, object] = {}
    for q in _montants(phrase):
        apres = normale[q.fin:q.fin + 25]
        if re.match(r"\s*(par mois|mensuel|chaque mois)", apres):
            p.setdefault("versement_mensuel", q.valeur)
        else:
            p.setdefault("valeur_initiale", q.valeur)
    m_uc = re.search(r"(\d+(?:[.,]\d+)?)\s*% (?:en |d'|de |sur (?:les )?)?(?:unites? de compte|uc)\b", normale)
    if m_uc:
        p["part_unites_compte_pct"] = float(m_uc.group(1).replace(",", "."))
    m_euros = re.search(r"fonds (?:en )?euros? (?:a |de )?(\d+(?:[.,]\d+)?)\s*%", normale)
    if m_euros:
        p["rendement_fonds_euros_pct"] = float(m_euros.group(1).replace(",", "."))
    duree = _duree_annees(phrase)
    if duree is not None:
        p["duree_ans"] = duree
    return p


def _poser_per_sortie(phrase: str, normale: str) -> dict[str, object]:
    """La valeur du PER, ses versements déduits, l'âge à la liquidation, le motif."""
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        etiquette = _etiquette(normale, quantites, i)
        apres = normale[q.fin:q.fin + 30]
        if "revenu" in etiquette or "imposable" in apres:
            p.setdefault("revenu_imposable", q.valeur)
        elif re.match(r"\s*(?:€|eur\w*)?\s*de versements? (?:non )?deduits", apres):
            cle = "versements_non_deduits" if "non deduit" in apres else "versements_deduits"
            p.setdefault(cle, q.valeur)
        else:
            p.setdefault("valeur_per", q.valeur)
    m_age = re.search(r"(?:liquide|liquidation|retraite|part|sortie) (?:a |des |vers )?(\d{2}) ans", normale)
    if m_age:
        p["age_liquidation"] = int(m_age.group(1))
    if "residence principale" in normale:
        p["cas"] = "residence_principale"
    elif re.search(r"\b(invalidite|surendettement|chomage|liquidation judiciaire|deces de son conjoint|deces du conjoint)\b", normale):
        p["cas"] = "accident_de_la_vie"
    m_conv = re.search(r"conversion (?:de |a )?(\d+(?:[.,]\d+)?)\s*%", normale)
    if m_conv:
        p["taux_conversion_pct"] = float(m_conv.group(1).replace(",", "."))
    _foyer_de_la_phrase(normale, p)
    p["annee_revenus"] = _annee_civile(normale) or _defaut_annee_impot()
    return p


def _poser_enveloppes(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    for q in _montants(phrase):
        apres = normale[q.fin:q.fin + 25]
        if re.match(r"\s*(par mois|mensuel|chaque mois)", apres):
            p.setdefault("versement_mensuel", q.valeur)
        else:
            p.setdefault("capital_initial", q.valeur)
    taux = _premier_taux(phrase, exclure_assurance=True)
    if taux is not None:
        p["rendement_pct"] = taux
    duree = _duree_annees(phrase)
    if duree is not None:
        p["duree_ans"] = duree
    tmi = _tmi(normale)
    if tmi is not None:
        p["tmi_pct"] = tmi
    if "versement_mensuel" in p and "capital_initial" not in p:
        p["capital_initial"] = 0.0
    return p


def _poser_impot_revenu(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    montants = _montants(phrase)
    if montants:
        p["revenu_imposable"] = montants[0].valeur
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants
    p["annee_revenus"] = _annee_civile(normale) or _defaut_annee_impot()
    return p


_REGLES_DIAGNOSTIC: tuple[tuple[str, str, str], ...] = (
    (r"\bgirardin\b", "girardin_industriel", "deux"),
    (r"\b(pensions?|retraites?)\b", "pensions_1", "deux"),
    (r"\b(revenus? fonciers?|loyers?)\b", "revenus_fonciers", "deux"),
    (r"\bdividendes?\b", "dividendes", "deux"),
    (r"\bfcpi\b", "fcpi", "deux"),
    (r"\bsofica\b", "sofica", "deux"),
    (r"\b(emploi|salarie) a domicile\b", "emploi_domicile", "deux"),
    (r"\bdons?\b", "dons", "deux"),
    (r"\b(salaires?|revenus?|gagne\w*)\b", "salaires_1", "deux"),
)


def _poser_diagnostic_ir(phrase: str, normale: str) -> dict[str, object]:
    """Les montants nommés vont à leur ligne ; deux salaires vont aux deux déclarants."""
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        champ = _champ_du_montant(normale, quantites, i, _REGLES_DIAGNOSTIC) or "salaires_1"
        if champ == "salaires_1" and "salaires_1" in p:
            champ = "salaires_2"
        p.setdefault(champ, q.valeur)
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants
    p["annee_revenus"] = _annee_civile(normale) or _defaut_annee_impot()
    return p


_REGLES_PER: tuple[tuple[str, str, str], ...] = (
    (r"\b(vers\w*|mettre|placer|cotis\w*)\b", "versement", "deux"),
    (r"\b(revenus?|gagne\w*|salaires?|imposable)\b", "revenu_imposable", "deux"),
)


def _poser_per(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        champ = _champ_du_montant(normale, quantites, i, _REGLES_PER) or "versement"
        if champ == "revenu_imposable":
            p.setdefault("revenu_imposable", q.valeur)
            p.setdefault("revenus_professionnels", q.valeur)
        else:
            p.setdefault("versement", q.valeur)
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants
    if "tns" in normale or "independant" in normale or "liberal" in normale:
        p["statut"] = "tns"
    p["annee_revenus"] = _annee_civile(normale) or aujourd_hui().year
    return p


def _poser_flat_tax(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    for q in _montants(phrase):
        # Le revenu du foyer s'annonce AVANT son montant (« revenu du foyer
        # 60 000 ») : ce voisinage passe en premier, sinon le mot « dividendes »
        # de la proposition précédente happerait le montant du foyer.
        avant = _contexte_avant(normale, q, 25)
        autour = _contexte_autour(normale, q, 30)
        if "revenu" in avant or "foyer" in avant or "gagne" in avant:
            p.setdefault("revenu_imposable", q.valeur)
        elif "dividende" in autour:
            p.setdefault("montant", q.valeur)
            p.setdefault("nature", "dividendes")
        elif "plus-value" in autour or "plus value" in autour or "cession" in autour:
            p.setdefault("montant", q.valeur)
            p.setdefault("nature", "plus_value")
        elif "interet" in autour:
            p.setdefault("montant", q.valeur)
            p.setdefault("nature", "interets")
        else:
            p.setdefault("montant", q.valeur)
    if "nature" not in p:
        if "dividende" in normale:
            p["nature"] = "dividendes"
        elif "cession" in normale or "plus-value" in normale or "plus value" in normale:
            p["nature"] = "plus_value"
        elif "interet" in normale:
            p["nature"] = "interets"
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants
    p["annee_revenus"] = _annee_civile(normale) or _defaut_annee_impot()
    return p


# L'achat se lit en mois et année, ou en année ; la vente « le mois prochain », « dans 3 mois », «
# dans 2 ans », « aujourd'hui », « cette année », « l'année prochaine », comptée depuis
# `aujourd_hui`. Les années RÉVOLUES se comptent en BORNE BASSE : le jour du mois n'est pas dit,
# un mois inconnu se prend au plus défavorable (décembre pour l'achat, janvier pour la vente). La
# base du compte se dit sous la phrase.
_MOIS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}
_NOMS_MOIS = {n: m for m, n in _MOIS.items()}
_RE_ACHAT_DATE = re.compile(
    r"\b(?:achete\w*|acquis\w*|achat|paye\w*)\b[^,;.]{0,40}?\b(?:("
    + "|".join(_MOIS)
    + r") )?((?:19|20)\d{2})\b"
)
_RE_VENTE_RELATIVE = re.compile(
    r"\b(?:revend\w*|vend\w*|cede\w*|cession|vente)\b[^,;.]{0,30}?"
    r"\b(le mois prochain|ce mois[ -]ci|aujourd'?\s?hui|maintenant|cette annee|"
    r"l'?\s?annee prochaine|dans (\d+) (mois|ans?))\b"
)


def _duree_par_dates(normale: str) -> tuple[int, int, str] | None:
    """(années révolues en borne basse, année de cession, base du compte), ou None."""
    achat = _RE_ACHAT_DATE.search(normale)
    vente = _RE_VENTE_RELATIVE.search(normale)
    if achat is None or vente is None:
        return None
    jour = aujourd_hui()
    mois_achat = _MOIS.get(achat.group(1) or "")
    annee_achat = int(achat.group(2))
    dit = vente.group(1)
    rang = jour.year * 12 + jour.month - 1  # rang du mois courant, janvier = 0
    mois_vente_connu = True
    if dit == "le mois prochain":
        rang += 1
    elif vente.group(2):
        n = int(vente.group(2))
        rang += n if vente.group(3) == "mois" else 12 * n
    elif "annee" in dit:
        annee = jour.year + (1 if "prochaine" in dit else 0)
        rang = annee * 12  # janvier : la vente au plus tôt dans l'année dite
        mois_vente_connu = False
    annee_vente, mois_vente = divmod(rang, 12)
    mois_vente += 1
    debut = annee_achat * 12 + (mois_achat or 12) - 1
    ecart = rang - debut
    if ecart <= 0:
        return None
    revolues = (ecart - 1) // 12
    de = f"{_NOMS_MOIS[mois_achat]} {annee_achat}" if mois_achat else str(annee_achat)
    a = f"{_NOMS_MOIS[mois_vente]} {annee_vente}" if mois_vente_connu else str(annee_vente)
    return revolues, annee_vente, f"Durée de détention comptée {elide_de(de)} à {a}, en années révolues."


def _poser_pv_immo(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    for q in _montants(phrase):
        # Le mot le plus PROCHE du montant gagne : dans « acheté 200 000 en
        # 2012, revendu 320 000 », la fenêtre du second montant contient encore
        # « acheté » - c'est « revendu », plus proche, qui dit son sens.
        contexte = _contexte_avant(normale, q, 35)
        pos_achat = max(contexte.rfind(m) for m in ("achete", "acquis", "paye"))
        pos_vente = max(contexte.rfind(m) for m in ("revend", "vend", "cede"))
        if pos_achat > pos_vente:
            p.setdefault("prix_achat", q.valeur)
        elif pos_vente > pos_achat:
            p.setdefault("prix_vente", q.valeur)
        else:
            for cle in ("prix_achat", "prix_vente"):
                if cle not in p:
                    p[cle] = q.valeur
                    break
    par_dates = _duree_par_dates(normale)
    duree = _duree_annees(phrase)
    if par_dates is not None:
        # Une vente datée par rapport à aujourd'hui passe avant « dans N ans » lu comme
        # une durée : c'est la date de la vente, pas celle de la détention.
        p["duree_detention_ans"], annee_vente, p[_REMARQUE] = par_dates
        # Une année de cession sans barème chargé ne se pose pas : le défaut affiché la prend.
        if annee_vente in millesimes_prelevements():
            p["annee_cession"] = annee_vente
    elif duree is not None:
        p["duree_detention_ans"] = duree
    else:
        # « acheté en 2012, revendu en 2026 » : la durée est l'écart des années.
        annees = [int(a) for a in _RE_ANNEE_CIVILE.findall(normale)]
        if len(annees) >= 2 and annees[1] > annees[0]:
            p["duree_detention_ans"] = annees[1] - annees[0]
            p.setdefault("annee_cession", annees[1])
    if "annee_cession" not in p:
        annee = _annee_civile(normale)
        if annee is not None and re.search(
            rf"\b(achete\w*|acquis\w*|achat|depuis)\b[^,;]{{0,40}}\b{annee}\b", normale
        ):
            annee = None
        p["annee_cession"] = annee or _defaut_annee_ps()
    return p


# Le millésime par défaut est le DERNIER CHARGÉ, jamais une année extrapolée.
def _defaut_annee_impot() -> int:
    return max(millesimes_impot())


def _defaut_annee_ps() -> int:
    return max(millesimes_prelevements())


def _defaut_annee_cession() -> int:
    """Le dernier millésime COMPLET d'une cession (barème, PS et CEHR)."""
    return max(millesimes_cession())


def _segment_apres(normale: str, quantites: list[_Quantite], i: int, fenetre: int = 60) -> str:
    q = quantites[i]
    fin = quantites[i + 1].debut if i + 1 < len(quantites) else q.fin + fenetre
    return normale[q.fin:fin]


def _poser_succession(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        apres = _segment_apres(normale, quantites, i)
        if "avant 70" in apres:
            p.setdefault("capitaux_avant_70", q.valeur)
        elif "apres 70" in apres:
            p.setdefault("primes_apres_70", q.valeur)
        elif "assurance" in apres:
            # avant ou après 70 ans ne se devine pas : la case reste vide
            continue
        elif "part_taxable" not in p:
            part, parts = _part_de_chacun(normale, q.valeur)
            divise = parts > 1
            if part is None:
                p[_REMARQUE] = (
                    f"{_euros(q.valeur)} pour plusieurs héritiers : indiquez la part de "
                    "chacun."
                )
                continue
            p["part_taxable"] = part
            if divise:
                # Le total des droits de toutes les parts se dit au résultat.
                p["heritiers_meme_part"] = parts
                p[_REMARQUE] = (
                    f"{_euros(q.valeur)} en parts égales : "
                    f"{_euros(p['part_taxable'])} par héritier."
                )
    lien = _lien(normale)
    if lien:
        p["lien"] = lien
    if "handicap" in normale:
        p["handicap"] = True
    return p


def _poser_ifi(phrase: str, normale: str) -> dict[str, object]:
    montants = _montants(phrase)
    return {"patrimoine_net_taxable": montants[0].valeur} if montants else {}


_RE_TMI = re.compile(r"tmi (?:de |a )?(\d{1,2})")


def _tmi(normale: str) -> str | None:
    m = _RE_TMI.search(normale)
    if m and m.group(1) in ("0", "11", "30", "41", "45"):
        return m.group(1)
    return None


def _poser_foncier(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        # le complément SUIT le montant (« 12 000 € de loyers ») : la fenêtre
        # avant attraperait le marqueur du montant précédent
        apres = _segment_apres(normale, quantites, i, 30)
        if "loyer" in apres:
            p.setdefault("loyers_annuels", q.valeur)
        elif "charge" in apres:
            p.setdefault("charges_reelles", q.valeur)
    tmi = _tmi(normale)
    if tmi:
        p["tmi_pct"] = tmi
    p["annee_revenus"] = _annee_civile(normale) or _defaut_annee_ps()
    return p


def _poser_lmnp(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        apres = _segment_apres(normale, quantites, i, 30)
        if "recette" in apres or "loyer" in apres:
            p.setdefault("recettes_annuelles", q.valeur)
        elif "amortissement" in apres:
            p.setdefault("amortissement_declare", q.valeur)
        elif "charge" in apres:
            p.setdefault("charges_reelles", q.valeur)
    tmi = _tmi(normale)
    if tmi:
        p["tmi_pct"] = tmi
    p["annee_revenus"] = _annee_civile(normale) or _defaut_annee_ps()
    return p


def _poser_demembrement(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    montants = _montants(phrase)
    if montants:
        p["valeur_pleine_propriete"] = montants[0].valeur
    m_age = re.search(r"(?:usufruitier (?:de |a )?|j'ai |agee? de |\ba )(\d+) ans", normale)
    if m_age:
        p["age_usufruitier"] = int(m_age.group(1))
    m_duree = re.search(r"(?:pendant|pour|duree (?:fixe )?de|sur) (\d+) ans", normale)
    if m_duree:
        p["duree_fixe_ans"] = int(m_duree.group(1))
    return p


def _poser_droit_partage(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    montants = _montants(phrase)
    if montants:
        p["actif_net_partage"] = montants[0].valeur
    if "divorce" in normale or "pacs" in normale:
        p["nature"] = "divorce_pacs"
    elif "succession" in normale or "indivision" in normale:
        p["nature"] = "autre"
    return p


def _poser_cession_titres(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        avant = _contexte_avant(normale, q)
        apres = _segment_apres(normale, quantites, i, 40)
        if "acqui" in avant or "achet" in avant or "souscri" in avant:
            p.setdefault("prix_acquisition", q.valeur)
        elif "d'acquisition" in apres or "a l'achat" in apres or "d'achat" in apres:
            p.setdefault("prix_acquisition", q.valeur)
        elif "frais" in avant or "frais" in apres:
            p.setdefault("frais_cession", q.valeur)
        elif "moins-value" in apres or "moins value" in apres:
            p.setdefault("moins_values_imputables", q.valeur)
        elif "revenu" in avant or "revenu" in apres:
            p.setdefault("revenu_imposable", q.valeur)
        else:
            p.setdefault("prix_cession", q.valeur)
    duree = _duree_annees(phrase)
    if duree is not None:
        p["duree_detention_ans"] = duree
    # « acquis avant 2018 » est un fait, pas une année de cession : une phrase de cession charrie
    # plusieurs années (acquisition, seuil de 2018, vente) et les confondre choisirait le mauvais
    # millésime. L'année de cession ne se lit donc JAMAIS d'un nombre nu : le formulaire pose le
    # dernier millésime complet, visible et modifiable.
    if "avant 2018" in normale or "avant le 1er janvier 2018" in normale:
        p["titres_acquis_avant_2018"] = True
    elif "apres 2018" in normale or "depuis 2018" in normale:
        p["titres_acquis_avant_2018"] = False
    p["annee_cession"] = _defaut_annee_cession()
    if "retraite" in normale and ("dirigeant" in normale or "gerant" in normale):
        p["dirigeant_retraite"] = True
    if "parts sociales" in normale or "sarl" in normale:
        p["nature_titres"] = "parts_sociales"
    elif "prepond" in normale or "sci" in normale:
        p["nature_titres"] = "preponderance_immobiliere"
    elif "actions" in normale:
        p["nature_titres"] = "actions"
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants
    return p


def _poser_amortissement(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        avant = _contexte_avant(normale, q)
        apres = _segment_apres(normale, quantites, i, 25)[:25]
        if "anticip" in avant or "rembourse par" in avant:
            p.setdefault("montant_anticipe", q.valeur)
        elif "frais de dossier" in avant or "frais de dossier" in apres:
            p.setdefault("frais_dossier", q.valeur)
        elif "garantie" in avant or "garantie" in apres or "caution" in apres:
            p.setdefault("frais_garantie", q.valeur)
        elif "revenu" in avant or "gagne" in avant or "revenu" in apres:
            p.setdefault("revenus_mensuels", q.valeur)
        else:
            p.setdefault("capital", q.valeur)
    taux = _premier_taux(phrase, exclure_assurance=True)
    if taux is not None:
        p["taux_annuel_pct"] = taux
    assurance = _premier_taux(phrase, exclure_assurance=False)
    if assurance is not None:
        p["taux_assurance_pct"] = assurance
    duree = _duree_annees(phrase)
    if duree is not None:
        p["duree_ans"] = duree
    p["mode_assurance"] = (
        "capital_restant" if "capital restant du" in normale else "capital_initial"
    )
    # « différé de 24 mois » : le nombre de MOIS ne se confond pas avec la durée
    # du prêt, qui se dit en années dans la même phrase.
    m_differe = re.search(r"differe (?:de |partiel de )?(\d+) mois", normale)
    if m_differe:
        p["differe_mois"] = int(m_differe.group(1))
    # Le moment du remboursement anticipé : « au bout de 5 ans » ou « au mois 60 ».
    m_annee = re.search(r"(?:au bout de|apres) (\d+) ans", normale)
    m_mois = re.search(r"au mois (\d+)", normale)
    if m_mois:
        p["mois_anticipe"] = int(m_mois.group(1))
    elif m_annee and "montant_anticipe" in p:
        p["mois_anticipe"] = int(m_annee.group(1)) * 12
    if "montant_anticipe" in p:
        p["mode_anticipe"] = (
            "baisser_echeance"
            if "baisser la mensualite" in normale or "baisser l'echeance" in normale
            else "raccourcir_duree"
        )
    return p


def _poser_rente(phrase: str, normale: str) -> dict[str, object]:
    p: dict[str, object] = {}
    montants = _montants(phrase)
    if montants:
        p["capital"] = montants[0].valeur
    # L'âge CIBLE se lit à « jusqu'à » ; sans ce voisin, un âge est celui du
    # départ. Deux âges dans une phrase et aucun voisin : rien ne se pose.
    m_cible = re.search(r"jusqu'a (?:l'age de )?(\d+) ans", normale)
    p["age_cible"] = int(m_cible.group(1)) if m_cible else AGE_CIBLE_DEFAUT
    # Le « a 67 ans » nu ne vaut que dans la zone qui PRÉCÈDE « jusqu'à » :
    # cherché sur toute la phrase, il attraperait l'âge cible lui-même.
    zone = normale[: m_cible.start()] if m_cible else normale
    m_depart = re.search(
        r"(?:part|partir|depart|il a|elle a|age de|des|a) (?:a |en |ses )?(\d+) ans", zone
    )
    if m_depart:
        p["age_depart"] = int(m_depart.group(1))
    taux = _premier_taux(phrase, exclure_assurance=True)
    if taux is not None:
        p["taux_rendement_pct"] = taux
    m_index = re.search(r"index\w* (?:de |a )?(\d+(?:[.,]\d+)?)\s*%", normale)
    if m_index:
        p["indexation_pct"] = float(m_index.group(1).replace(",", "."))
    if (
        "sans entamer" in normale
        or "sans toucher au capital" in normale
        or "sans consommer" in normale
    ):
        p["mode"] = "revenu_seul"
    return p


def _poser_rente_viagere(phrase: str, normale: str) -> dict[str, object]:
    """La rente (ou son capital), l'âge au premier versement, le foyer. Une rente dite
    « par mois » se lit sur l'année (x 12, une règle écrite) ; un âge sans voisin qui dise
    le début du service (« à partir de », « dès ») ne se pose pas."""
    p: dict[str, object] = {}
    montants = _montants(phrase)
    for i, q in enumerate(montants):
        etiquette = _etiquette(normale, montants, i)
        apres = normale[q.fin:q.fin + 20]
        if "revenu" in etiquette or "gagne" in etiquette:
            p.setdefault("revenu_imposable", q.valeur)
        elif "capital" in etiquette or "convertir" in etiquette or "converti" in etiquette:
            p.setdefault("capital", q.valeur)
        elif "rente_annuelle" not in p:
            mensuelle = re.match(r"\s*(par mois|mensuel)", apres) is not None
            p["rente_annuelle"] = q.valeur * 12 if mensuelle else q.valeur
    m_age = re.search(r"(?:a partir de|des|a l'age de|entree en jouissance a) (\d{2,3}) ans", normale)
    if m_age:
        p["age_entree_jouissance"] = int(m_age.group(1))
    m_taux = re.search(r"(?:taux de )?conversion (?:de |a )?(\d+(?:[.,]\d+)?)\s*%", normale)
    if m_taux:
        p["taux_conversion_pct"] = float(m_taux.group(1).replace(",", "."))
    situation = _situation(normale)
    if situation:
        p["situation"] = situation
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants"] = enfants
    p["annee_revenus"] = _annee_civile(normale) or _defaut_annee_impot()
    return p


def _poser_diagnostic_succession(phrase: str, normale: str) -> dict[str, object]:
    """Le foyer que la phrase décrit : statut, régime, enfants, biens communs ou propres,
    assurance-vie datée. Ce qui n'est pas dit (âges, option du conjoint) reste au formulaire.
    """
    p: dict[str, object] = {}
    if re.search(r"\bpacs", normale):
        p["statut"] = "pacs"
    elif "concubin" in normale or "union libre" in normale:
        p["statut"] = "concubin"
    elif re.search(r"\b(marie|maries|mariee|mariees|epoux)\b", normale):
        p["statut"] = "marie"
    elif re.search(r"\b(celibataire|veuf|veuve|divorce|divorcee|seul|seule)\b", normale):
        p["statut"] = "seul"
    if re.search(r"\b(regime|loi|droit)( matrimonial)? etranger", normale):
        p["regime_matrimonial"] = "regime_etranger"
    elif "societe d'acquets" in normale or "societe d acquets" in normale:
        p["regime_matrimonial"] = "separation_biens_societe_acquets"
    elif "franco-allemand" in normale or "franco allemand" in normale:
        p["regime_matrimonial"] = "participation_acquets_franco_allemande"
    elif "communaute universelle" in normale:
        p["regime_matrimonial"] = (
            "communaute_universelle_attribution_integrale"
            if "attribution integrale" in normale
            else "communaute_universelle"
        )
    elif "separation de biens" in normale:
        p["regime_matrimonial"] = "separation_biens"
    elif "participation aux acquets" in normale:
        p["regime_matrimonial"] = "participation_acquets"
    elif "communaute" in normale:
        p["regime_matrimonial"] = "communaute_legale"
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants_communs"] = enfants
    quantites = _montants(phrase)
    for i, q in enumerate(quantites):
        apres = _segment_apres(normale, quantites, i)
        if "assurance" in apres:
            if "avant 70" in apres:
                p.setdefault("av_client_avant_70", q.valeur)
            elif "apres 70" in apres:
                p.setdefault("av_client_apres_70", q.valeur)
            # Sans l'âge des versements, la case reste vide.
        elif "commun" in apres or "indivis" in apres:
            p.setdefault("biens_communs", q.valeur)
        elif "propre" in apres or "patrimoine" in apres or "biens" in apres:
            p.setdefault("biens_propres_client", q.valeur)
    return p


_MOIS_FR = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7,
    "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12,
}


def _nombre_avant(normale: str, motif: str) -> float | None:
    """Le nombre écrit juste avant `motif` (« 9 000 points »), espaces de milliers lus."""
    m = re.search(r"(\d[\d \u00a0\u202f.]*(?:,\d+)?)\s*" + motif, normale)
    if not m:
        return None
    brut = re.sub(r"[ \u00a0\u202f.]", "", m.group(1)).replace(",", ".")
    try:
        return float(brut)
    except ValueError:
        return None


def _poser_rachat_trimestres(phrase: str, normale: str) -> dict[str, object]:
    """La naissance et le statut (comme le diagnostic retraite), le nombre de trimestres à racheter
    et l'option."""
    diag = _poser_diagnostic_retraite(phrase, normale)
    p: dict[str, object] = {
        k: v for k, v in diag.items()
        if k in ("annee_naissance", "mois_naissance", "age_depart_envisage", "enfants_eleves")
        or (k == "statut" and v in ("salarie", "independant"))
    }
    n = diag.get("trimestres_acquis")
    if n is None:
        m = re.search(r"\b(\d{1,2}) pour\b|\bracheter (\d{1,2})\b|\ben racheter (\d{1,2})\b", normale)
        if m:
            n = int(next(g for g in m.groups() if g))
    if n is not None and 1 <= int(n) <= 12:
        p["trimestres_rachetes"] = int(n)
    if re.search(r"taux et (?:la )?duree", normale):
        p["option_rachat"] = "taux_duree"
    elif "taux seul" in normale:
        p["option_rachat"] = "taux_seul"
    return p


def _poser_diagnostic_retraite(phrase: str, normale: str) -> dict[str, object]:
    """La naissance (année, et mois quand il est dit), le statut, les trimestres et les
    points du relevé, l'âge de départ envisagé, les enfants. Un âge ne se pose comme
    départ que derrière « à », « partir à » ou « départ à »."""
    p: dict[str, object] = {}
    m = re.search(r"\bne(?:e)? le (\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", normale)
    if m:
        p["mois_naissance"] = int(m.group(2))
        p["annee_naissance"] = int(m.group(3))
    else:
        m = re.search(r"\bne(?:e)? (?:en )?(?:(" + "|".join(_MOIS_FR) + r") )?(\d{4})\b", normale)
        if m:
            p["annee_naissance"] = int(m.group(2))
            if m.group(1):
                p["mois_naissance"] = _MOIS_FR[m.group(1)]
    trimestres = _nombre_avant(normale, r"trimestres?")
    if trimestres is not None and trimestres == int(trimestres):
        p["trimestres_acquis"] = int(trimestres)
    points = _nombre_avant(normale, r"points? (?:agirc|arrco)")
    if points is not None:
        p["points_agirc_arrco"] = points
    if re.search(r"\b(salarie|salariee|cadre|employe|employee)\b", normale):
        p["statut"] = "salarie"
    elif re.search(r"\b(artisan|commercant|commercante|independant|independante|tns)\b", normale):
        p["statut"] = "independant"
    elif re.search(r"\b(liberal|liberale|medecin|avocat|avocate|notaire|architecte)\b", normale):
        p["statut"] = "profession_liberale"
    m = re.search(r"(?:\ba|partir a|depart a|part a) (\d{2}) ans(?: et (\d{1,2}) mois)?", normale)
    if m:
        p["age_depart_envisage"] = int(m.group(1))
        if m.group(2):
            p["mois_depart_envisage"] = int(m.group(2))
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants_eleves"] = enfants
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    return p


def _poser_diagnostic_prevoyance(phrase: str, normale: str) -> dict[str, object]:
    """Le statut, le revenu, le couple, les enfants, le crédit. Un montant se range par
    le mot qui le nomme (crédit, emprunt : le capital restant dû ; sinon le revenu)."""
    p: dict[str, object] = {}
    if re.search(r"\b(artisan|commercant|commercante|independant|independante|tns|gerant majoritaire)\b", normale):
        p["statut"] = "independant"
    elif re.search(r"\b(fonctionnaire)\b", normale):
        p["statut"] = "fonctionnaire"
    elif re.search(r"\b(president de sas|president de sasu|gerant minoritaire)\b", normale):
        p["statut"] = "dirigeant_assimile"
    elif re.search(r"\b(medecin)\b", normale):
        p["statut"], p["caisse_liberale"] = "profession_liberale", "carmf"
    elif re.search(r"\b(infirmier|infirmiere|kine|kinesitherapeute|orthophoniste)\b", normale):
        p["statut"], p["caisse_liberale"] = "profession_liberale", "carpimko"
    elif re.search(r"\b(expert-comptable|expert comptable)\b", normale):
        p["statut"], p["caisse_liberale"] = "profession_liberale", "cavec"
    elif re.search(r"\b(liberal|liberale|architecte|psychologue|osteopathe)\b", normale):
        p["statut"] = "profession_liberale"
    elif re.search(r"\b(salarie|salariee|cadre|employe|employee)\b", normale):
        p["statut"] = "salarie"
    if re.search(r"\b(marie|mariee|epoux|epouse)\b", normale):
        p["situation_couple"] = "marie"
    elif re.search(r"\b(pacse|pacsee|pacs)\b", normale):
        p["situation_couple"] = "pacse"
    elif re.search(r"\b(concubin|concubine|union libre)\b", normale):
        p["situation_couple"] = "concubin"
    elif re.search(r"\b(celibataire|seul|seule|divorce|divorcee)\b", normale):
        p["situation_couple"] = "seul"
    montants = _montants(phrase)
    for i, q in enumerate(montants):
        etiquette = _etiquette(normale, montants, i)
        if any(m in etiquette for m in ("credit", "emprunt", "pret", "capital restant")):
            p.setdefault("capital_restant_du", q.valeur)
        else:
            p.setdefault("revenu_net_annuel", q.valeur)
    enfants = _enfants(normale)
    if enfants is not None:
        p["enfants_a_charge"] = enfants
    m = re.search(r"\bne(?:e)? en (\d{4})\b", normale)
    if m:
        p["annee_naissance"] = int(m.group(1))
    domicile = _domicile(normale)
    if domicile:
        p["domicile"] = domicile
    return p


_POSEURS = {
    "diagnostic_succession": _poser_diagnostic_succession,
    "diagnostic_prevoyance": _poser_diagnostic_prevoyance,
    "pret_relais": _poser_relais,
    "lissage_prets": _poser_lissage,
    "donation": _poser_donation,
    "succession": _poser_succession,
    "ifi": _poser_ifi,
    "revenus_fonciers": _poser_foncier,
    "lmnp": _poser_lmnp,
    "demembrement": _poser_demembrement,
    "droit_partage": _poser_droit_partage,
    "frais_notaire": _poser_frais_notaire,
    "credit": _poser_credit,
    "epargne": _poser_epargne,
    "rachat_assurance_vie": _poser_rachat_av,
    "impot_revenu": _poser_impot_revenu,
    "diagnostic_ir": _poser_diagnostic_ir,
    "per_deduction": _poser_per,
    "flat_tax_vs_bareme": _poser_flat_tax,
    "plus_value_immobiliere": _poser_pv_immo,
    "cession_titres": _poser_cession_titres,
    "tableau_amortissement": _poser_amortissement,
    "diagnostic_retraite": _poser_diagnostic_retraite,
    "rachat_trimestres": _poser_rachat_trimestres,
    "rente_retraite": _poser_rente,
    "rente_viagere": _poser_rente_viagere,
    "assurance_vie": _poser_assurance_vie,
    "per_sortie": _poser_per_sortie,
    "comparaison_enveloppes": _poser_enveloppes,
    "budget": _poser_budget,
    "projection_patrimoine": _poser_projection,
    "capacite_acquisition": _poser_capacite_acquisition,
    "investissement_locatif": _poser_locatif,
    "societe_civile": _poser_societe_civile,
    "remuneration_dirigeant": _poser_remuneration_dirigeant,
    "comparaison_statuts_dirigeant": _poser_comparaison_statuts,
}

# Les champs SANS lesquels on ne lance pas le calcul tout seul. Le formulaire peut compléter le
# reste par ses défauts AFFICHÉS (millésime le plus récent, bien ancien...). Une entrée est un
# champ, ou un GROUPE de champs dont un seul suffit.
_CHAMPS_REQUIS_POUR_LANCER: dict[str, tuple[str | tuple[str, ...], ...]] = {
    "donation": ("montant", "lien"),
    # Ce que le calcul exige.
    "frais_notaire": ("prix", "type_bien"),
    "credit": (("capital", "mensualite"), "taux_annuel_pct", "duree_ans"),
    "epargne": (("capital_initial", "versement_mensuel", "objectif_capital"), "taux_annuel_pct", "duree_ans"),
    # Épargne et retraite. Le rendement d'une enveloppe de marché est une hypothèse : elle doit
    # être dite.
    "assurance_vie": (("valeur_initiale", "versement_mensuel"), "duree_ans"),
    "per_sortie": ("valeur_per", "versements_deduits", "revenu_imposable", "situation"),
    "comparaison_enveloppes": (("capital_initial", "versement_mensuel"), "duree_ans", "rendement_pct"),
    "rachat_assurance_vie": (
        "valeur_contrat",
        "primes_versees",
        "montant_rachat",
        "duree_contrat",
    ),
    "impot_revenu": ("revenu_imposable", "situation"),
    "diagnostic_ir": (
        "situation",
        (
            "salaires_1", "salaires_2", "pensions_1", "pensions_2", "benefices",
            "revenus_fonciers", "loyers_micro_foncier", "dividendes", "autres_revenus_mobiliers",
            "autres_revenus",
        ),
    ),
    # Le plafond se calcule des revenus professionnels ou se lit sur l'avis.
    "per_deduction": (
        "versement", ("revenus_professionnels", "plafond_avis"), "revenu_imposable", "situation",
    ),
    "flat_tax_vs_bareme": ("montant", "nature", "revenu_imposable", "situation"),
    "plus_value_immobiliere": ("prix_achat", "prix_vente", "duree_detention_ans"),
    "succession": ("part_taxable", "lien"),
    # Le diagnostic IFI part d'un net déclaré ou d'un actif.
    "ifi": (
        (
            "patrimoine_net_taxable", "residence_principale", "autres_biens", "scpi_opci",
            "parts_societes", "uc_immobilieres", "bois_forets", "biens_ruraux_bail_long",
            "parts_gfa", "demembrement_968_pleine_propriete",
        ),
    ),
    "revenus_fonciers": ("loyers_annuels", "charges_reelles", "tmi_pct"),
    "lmnp": ("recettes_annuelles", "charges_reelles", "tmi_pct"),
    "demembrement": ("valeur_pleine_propriete", "age_usufruitier"),
    "droit_partage": ("actif_net_partage", "nature"),
    "cession_titres": (
        "prix_cession",
        "prix_acquisition",
        "revenu_imposable",
        "situation",
    ),
    "tableau_amortissement": ("capital", "taux_annuel_pct", "duree_ans"),
    # La naissance au mois près suffit : tout le reste enrichit le diagnostic.
    "diagnostic_retraite": ("annee_naissance", "mois_naissance"),
    # Le rachat : la naissance et le nombre de trimestres, le reste enrichit.
    "rachat_trimestres": ("annee_naissance", "mois_naissance", "trimestres_rachetes"),
    # Le statut suffit : tout le reste enrichit le diagnostic, et ce qui manque se dit.
    "diagnostic_prevoyance": ("statut",),
    "rente_retraite": ("capital", "age_depart", "taux_rendement_pct"),
    # Une rente viagère se donne par son montant, ou par son capital et le taux de conversion :
    # (rente OU capital) ET (rente OU taux).
    "rente_viagere": (
        ("rente_annuelle", "capital", "rente_visee"),
        ("rente_annuelle", "taux_conversion_pct"),
        "age_entree_jouissance",
        "revenu_imposable",
        "situation",
    ),
    # Le budget part dès qu'un revenu et une dépense sont dits (`conditions_de_lancement`).
    "budget": (),
    # Les hypothèses de taux ne se lisent pas dans une phrase : elles se saisissent.
    "projection_patrimoine": (
        "horizon_ans", "taux_immobilier_pct", "taux_financier_pct",
        (
            "valeur_immobilier", "valeur_financier", "valeur_professionnel", "valeur_autres",
            "tresorerie", "revenus_annuels", "pret_1_capital", "pret_2_capital", "pret_3_capital",
        ),
    ),
    "capacite_acquisition": ("revenus_mensuels", "taux_annuel_pct", "duree_ans"),
    "investissement_locatif": (
        "prix", "loyer_mensuel", ("tmi_pct", "revenu_imposable"), "taux_annuel_pct", "duree_ans",
    ),
    "pret_relais": (
        "valeur_bien_vendu", "prix_achat", "taux_complementaire_pct", "duree_complementaire_ans",
    ),
    "lissage_prets": ("capital", "taux_annuel_pct", "duree_ans", "pret_2_capital", "pret_2_duree_ans"),
    "diagnostic_succession": (
        (
            "biens_communs", "biens_propres_client", "biens_propres_conjoint", "acquets_client",
            "acquets_conjoint", "residence_principale", "av_client_avant_70", "av_client_apres_70",
            "av_conjoint_avant_70", "av_conjoint_apres_70",
        ),
    ),
    "societe_civile": ("loyers_annuels", "charges", "tmi_pct"),
    "remuneration_dirigeant": ("statut", "resultat_avant_remuneration", "cout_remuneration", "situation"),
    "comparaison_statuts_dirigeant": ("resultat_avant_remuneration", "situation"),
}


# Le budget : un revenu ET une dépense. Les repères du foyer n'entrent pas dans le reste à vivre.
_REVENUS_BUDGET = ("salaires", "revenus_professionnels", "pensions_retraite", "revenus_fonciers")
_HORS_DEPENSES_BUDGET = frozenset(
    {*_REVENUS_BUDGET, "personnes_foyer", "epargne_disponible", "revenu_annuel_foyer",
     "pensions_recues", "prestations_sociales", "revenus_financiers", "autres_revenus"}
)


def conditions_de_lancement(cle: str) -> tuple[tuple[str, ...], ...]:
    """Ce qu'il faut pour qu'un calcul parte seul : chaque groupe demande au moins un de ses champs.
    """
    if cle == "budget":
        info = info_calculateur("budget")
        depenses = tuple(
            ch.cle for ch in (info.champs if info else ()) if ch.cle not in _HORS_DEPENSES_BUDGET
        )
        if "alimentation" in depenses:
            depenses = ("alimentation", *(d for d in depenses if d != "alimentation"))
        return (_REVENUS_BUDGET, depenses)
    return tuple(
        champ if isinstance(champ, tuple) else (champ,)
        for champ in _CHAMPS_REQUIS_POUR_LANCER.get(cle, ())
    )


@dataclass(frozen=True)
class Comprehension:
    """Ce que la lecture réglée a compris. `lancable` = tous les champs requis
    sont posés, le calcul peut partir directement (le formulaire reste éditable)."""

    calculateur: str | None
    parametres: dict[str, object] = field(default_factory=dict)
    lancable: bool = False
    # Les champs qui manquent pour que le calcul parte seul (clés du catalogue), dans l'ordre du
    # formulaire.
    manquants: tuple[str, ...] = ()
    # Ce que la lecture a déduit de la phrase et qui se dit (« 600 000 EUR en parts
    # égales : 300 000 EUR par héritier »).
    remarque: str | None = None
    # Sans calculateur désigné : les deux ou trois plausibles, chacun déjà lu dans la phrase.
    candidats: tuple["Comprehension", ...] = ()


def _lire_pour(cle: str, phrase: str, normale: str) -> Comprehension:
    """La phrase lue POUR un calculateur donné : ses champs, ce qui manque, lançable."""
    parametres = _POSEURS[cle](phrase, normale)
    a_confirmer = bool(parametres.pop(_A_CONFIRMER, False))
    remarque = parametres.pop(_REMARQUE, None)

    # LA CAPACITÉ D'EMPRUNT D'UN REVENU : le calculateur de crédit part
    # d'une mensualité ; « capacité d'emprunt avec 6 000 EUR de revenus » est la
    # question de la capacité d'acquisition (taux d'effort, apport, échéances en cours).
    if (
        cle == "credit"
        and parametres.get("mode") == "capacite"
        and "mensualite" not in parametres
        and "revenus_mensuels" in parametres
    ):
        return _lire_pour("capacite_acquisition", phrase, normale)

    # Un champ absent du catalogue est jeté.
    fiche = info_calculateur(cle)
    champs_connus = {ch.cle for ch in fiche.champs} if fiche else set()
    parametres = {k: v for k, v in parametres.items() if k in champs_connus}

    # Une condition non remplie se nomme par son premier champ, une fois (deux groupes
    # peuvent commencer par le même : la rente viagère).
    manquants = list(
        dict.fromkeys(
            groupe[0]
            for groupe in conditions_de_lancement(cle)
            if not any(champ in parametres for champ in groupe)
        )
    )
    lancable = not manquants and not a_confirmer
    # La phrase parle d'enfants et leur nombre n'a pas été lu : le calcul partirait avec zéro
    # enfant, donc avec trop d'impôt.
    if (
        "enfants" in champs_connus
        and "enfants" not in parametres
        and re.search(r"\benfants?\b", normale)
    ):
        lancable = False
        manquants.append("enfants")
    # Un financement annoncé sans son taux ou sans sa durée ne se calcule pas seul.
    if cle == "investissement_locatif" and re.search(
        r"\b(finance|financee?|credit|emprunt|pret)\b", normale
    ):
        for champ in ("taux_annuel_pct", "duree_ans"):
            if champ not in parametres:
                lancable = False
                manquants.append(champ)
    ordre = [ch.cle for ch in fiche.champs] if fiche else []
    manquants = sorted(set(manquants), key=lambda c: ordre.index(c) if c in ordre else len(ordre))
    return Comprehension(
        calculateur=cle,
        parametres=parametres,
        lancable=lancable,
        manquants=tuple(manquants),
        remarque=remarque if isinstance(remarque, str) else None,
    )


def comprendre_phrase(phrase: str) -> Comprehension:
    """La phrase -> calculateur + champs, par lexique et lecture réglée, ou rien.

    Un calculateur sans vainqueur net rend None, avec les candidats plausibles (`candidats`,
    chacun déjà lu). Une quantité sans mots voisins reste dehors.
    """
    if not phrase or not phrase.strip():
        return Comprehension(calculateur=None)
    normale = _normaliser(phrase)
    cle = _choisir_calculateur(normale)
    if cle is None:
        candidats: list[Comprehension] = []
        for c in _candidats(normale):
            lu = _lire_pour(c, phrase, normale)
            # Deux candidats peuvent mener au même calculateur (crédit réorienté).
            if all(x.calculateur != lu.calculateur for x in candidats):
                candidats.append(lu)
        return Comprehension(calculateur=None, candidats=tuple(candidats))
    return _lire_pour(cle, phrase, normale)
