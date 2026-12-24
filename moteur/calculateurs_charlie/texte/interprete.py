"""Range une valeur écrite en mots libres sur l'option d'une liste fermée."""

from __future__ import annotations

import re
import typing
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from calculateurs_charlie.texte.normalisation import sans_accents


_ARTICLES = frozenset({"le", "la", "les", "l", "un", "une", "des", "du", "de", "d", "au", "aux", "a"})


def forme(texte: object) -> str:
    """Minuscules, sans accents, « (e) » retiré, tirets et ponctuation en espace, espaces resserrés :
    la forme sur laquelle une table se lit.
    """
    plat = sans_accents(str(texte or "")).lower()
    plat = re.sub(r"\((?:e|s|es|ne|le|ve|x)\)", "", plat)
    plat = re.sub(r"[^0-9a-z]+", " ", plat)
    return " ".join(plat.split())


def _singulier(mot: str) -> str:
    if len(mot) > 3 and mot[-1] in "sx" and not mot.endswith("ss"):
        return mot[:-1]
    return mot


def forme_stricte(texte: object) -> str:
    """`forme`, sans les articles et au singulier : « Les Revenus complémentaires » et « revenu
    complementaire » sont la même écriture.
    """
    mots = forme(texte).split()
    gardes = [_singulier(m) for m in mots if m not in _ARTICLES]
    return " ".join(gardes) if gardes else " ".join(mots)


Marqueurs = tuple[str, ...]
Table = tuple[tuple[str, tuple[str | Marqueurs, ...]], ...]


def _present(marqueur: str, plat: str) -> bool:
    return re.search(r"(?:^| )" + re.escape(marqueur), plat) is not None


def _reconnait(marqueurs: str | Marqueurs, plat: str) -> bool:
    if isinstance(marqueurs, str):
        return _present(marqueurs, plat)
    return all(_present(m, plat) for m in marqueurs)


OBJECTIFS: Table = (
    ("preparer_retraite", (
        "retrait", "vieux jours", "vieillesse", "pension de retraite", "complement de pension",
        "completer ma pension", "completer sa pension", "ne travaillerai plus",
        "ne travaillera plus", "ne travaillerons plus", "plus de travail", "plus travailler",
        "cesser de travailler", "arreter de travailler", "fin de carriere", "apres ma carriere",
        "apres la carriere", "fin d activite", "cessation d activite", "per ", "plan epargne retraite",
    )),
    ("precaution", (
        "precaution", "coup dur", "coups durs", "matelas", "imprevu", "epargne de securite",
        "reserve de securite", "en cas de besoin", "accidents de la vie",
    )),
    ("transmettre", (
        "transm", "succession", "heritage", "heriti", "donation", "donner a mes", "donner a nos",
        "laisser a mes", "laisser a nos", "laisser quelque chose",
    )),
    ("aider_enfants", (
        "aider mes enfants", "aider nos enfants", "aider ses enfants", "aider les enfants",
        "etudes", "etudiant",
    )),
    ("proteger_conjoint", (
        "conjoint survivant", "proteger mon conjoint", "proteger ma conjointe", "proteger son conjoint",
        "proteger ma femme", "proteger mon mari", "proteger mon epou", "proteger ma compagne",
        "proteger mon compagnon",
    )),
    ("proteger_famille", (
        "proteger ma famille", "proteger notre famille", "proteger sa famille", "proteger les miens",
        "proteger mes proches", "proteger nos proches", "proteger ses proches", "mettre a l abri",
        "prevoyance", "proteger mes enfants", "proteger nos enfants", "proteger ses enfants",
    )),
    ("reduire_imposition", (
        "impot", "imposition", "fiscal", "defiscalis", "ifi ",
    )),
    ("projet_immobilier", (
        "immobili", "residence", "maison", "appartement", "logement", "proprietaire",
        "faire construire", "investissement locatif", "bien locatif",
    )),
    ("placer_tresorerie", (
        "tresorerie", "liquidite", "argent qui dort", "somme a placer", "argent a placer",
        "capital a placer", "court terme",
    )),
    ("revenus_complementaires", (
        "revenu", "rente", "cash flow", "flux de tresorerie", "complement de salaire", "loyer",
        "dividende",
    )),
    ("mobilite", ("mobilite", "expatri", "demenag")),
    ("constituer_capital", (
        "capital", "patrimoine", "fructifi", "faire travailler", "faire grossir", "valoris",
        "croissance", "faire croitre", "epargne", "epargner", "economi", "mettre de cote",
        "rentabilite",
    )),
)

OBJECTIFS_INVESTISSEMENT: Table = (
    ("levier", ("levier",)),
    ("couverture", ("couverture", "couvrir")),
    ("preservation", (
        "preserv", "securis", "garanti", "conserver mon capital", "conserver le capital",
        "ne pas perdre", "sans risque", "protection du capital", "proteger mon capital",
    )),
    ("revenus", ("revenu", "rente", "dividende", "loyer", "coupon")),
    ("croissance", ("croissance", "valoris", "fructifi", "dynamis", "performance", "plus value")),
)

PROFILS: Table = (
    ("securitaire", ("securit", "sans risque", "tres prudent", "conservateur")),
    ("prudent", ("prudent", "modere")),
    ("defensif", ("defensif",)),
    ("equilibre", ("equilibr", "mixte", "intermediaire")),
    ("offensif", ("offensif", "agressif", "audacieux", "tres dynamique")),
    ("dynamique", ("dynamique",)),
)

CAPACITES_PERTES: Table = (
    ("Très faible", ("tres faible", "aucune", "nulle")),
    ("Très élevée", ("tres eleve", "tres importante", "totale")),
    ("Faible", ("faible", "limitee", "petite")),
    ("Élevée", ("eleve", "importante", "forte")),
    ("Moyenne", ("moyen", "moderee", "partielle")),
)

CHARGES: Table = (
    ("Prestations familiales", ("allocations familiales", "prestations familiales", "paje", "rentree scolaire")),
    ("Aides au logement", ("aide au logement", "aides au logement", "apl ", "allocation logement")),
    ("Prime d'activité", ("prime d activite",)),
    ("Rente exonérée (accident du travail, invalidité)", ("rente accident", "accident du travail", "rente exoneree")),
    ("Autre revenu exonéré", ("revenu exonere", "revenus exoneres")),
    ("Pension versée à un enfant majeur", ("pension a un enfant majeur", "enfant majeur")),
    ("Pension alimentaire versée", ("pension alimentaire",)),
    ("Frais d'études", ("etude", "scolarite", "universite", "ecole")),
    ("Garde d'enfant hors du domicile", ("creche", "garde", "nounou", "assistante maternelle")),
    ("Emploi à domicile", ("emploi a domicile", "aide a domicile", "femme de menage", "menage", "jardinier", "cesu")),
    ("Dons aux organismes d'aide", ("restos du coeur", "aide aux personnes", "organisme d aide")),
    ("Dons", ("don", "association", "caritati")),
    ("Hébergement en établissement", ("ehpad", "maison de retraite", "hebergement")),
    ("Épargne programmée", ("epargne", "versement programme", "versements programmes")),
    ("Alimentation", ("alimentation", "courses", "nourriture")),
    ("Assurances habitation et véhicules", ("assurance habitation", "assurance auto", "assurance voiture",
                                            "multirisque")),
    ("Énergie et charges du logement", ("electricite", "chauffage", "energie", "charges de copropriete",
                                        "charges du logement")),
    ("Santé et mutuelle", ("mutuelle", "sante", "medecin", "dentiste")),
    ("Transports et véhicules", ("transport", "carburant", "essence", "voiture", "vehicule")),
    ("Loisirs et vacances", ("loisir", "vacances", "voyage", "sport")),
    ("Train de vie", ("train de vie", "depenses courantes", "vie courante")),
)

MODES_GESTION: Table = (
    ("sous_mandat", ("sous mandat", "mandat", "pilot", "deleg", "profil", "dedie", "horizon")),
    ("conseillee", ("conseil", "accompagn", "assist")),
    ("libre", ("libre", "direct", "moi meme", "seul", "autonome")),
)

TYPES_AVOIR: Table = (
    ("per", ("per ", "perin", "pero ", "perco", "perp ", "madelin", "article 83", "plan epargne retraite",
             "plan d epargne retraite", "prefon")),
    ("capitalisation", ("capitalisation", "capi ")),
    ("assurance_vie", ("assurance vie", "assurances vie", "assurance sur la vie", "av ")),
    ("pea", ("pea ",)),
    ("compte_titres", ("compte titre", "comptes titre", "cto ", "portefeuille titre")),
    ("compte_a_terme", ("compte a terme", "comptes a terme", "depot a terme", "depots a terme", "cat ")),
    ("compte_courant_associe", (("compte courant", "associ"),)),
    ("compte_courant", ("compte courant", "comptes courant", "compte cheque", "compte de depot", "compte a vue",
                        "compte bancaire")),
    ("pel", ("pel ", "plan epargne logement", "plan d epargne logement")),
    ("livret", ("livret", "ldd", "lep ", "cel ", "compte epargne logement", "compte d epargne logement")),
    ("fcpi_fip", ("fcpi", "fip ", "fonds d investissement de proximite", "fonds commun de placement dans l innovation")),
    ("sofica", ("sofica",)),
    ("epargne_salariale", ("pee ", "pei ", "epargne salariale", "interessement", "participation")),
    ("crowdfunding", ("crowdfunding", "crowdlending", "financement participatif")),
    ("titres_non_cotes", ("non cote", "private equity", "fcpr", "fpci", "titres de societe")),
)

NATURES_AVOIR_TABLE: Table = (
    ("compte_courant_associe", (("compte courant", "associ"),)),
    ("compte_a_terme", ("compte a terme", "depot a terme", "cat ")),
    ("compte_courant", ("compte courant", "compte cheque", "compte de depot", "compte a vue")),
    ("ldds", ("ldds", "ldd ", "developpement durable")),
    ("lep", ("lep ", "epargne populaire")),
    ("livret_jeune", ("livret jeune",)),
    ("cel", ("cel ", "compte epargne logement", "compte d epargne logement")),
    ("pel", ("pel ", "plan epargne logement", "plan d epargne logement")),
    ("livret_a", ("livret a ", "livret bleu")),
    ("livret_bancaire", ("livret bancaire", "super livret", "livret fiscalise")),
    ("pep_assurance", ("pep ", "epargne populaire en assurance")),
    ("assurance_vie_luxembourgeoise", (("assurance vie", "luxembourg"), "luxembourgeoise")),
    ("capitalisation", ("capitalisation", "capi ")),
    ("assurance_vie", ("assurance vie", "assurances vie", "av ")),
    ("pea_pme", ("pea pme",)),
    ("pea_jeune", ("pea jeune",)),
    ("pea", ("pea ",)),
    ("produit_structure", ("produit structure", "autocall")),
    ("actions_gratuites", ("actions gratuites", "stock option", "bspce")),
    ("fcpi", ("fcpi", "innovation")),
    ("fip", ("fip ", "proximite")),
    ("fcpr", ("fcpr", "fpci", "private equity", "capital investissement")),
    ("sofica", ("sofica",)),
    ("crowdfunding", ("crowdfunding", "crowdlending", "financement participatif")),
    ("opci", ("opci",)),
    ("perco", ("perco ",)),
    ("pee", ("pee ", "plan epargne entreprise", "plan d epargne entreprise")),
    ("pei", ("pei ", "interentreprise")),
    ("participation", ("participation", "interessement")),
    ("cet", ("cet ", "epargne temps")),
    ("titres_non_cotes", ("non cote", "titres de societe")),
    ("parts_sociales", ("parts sociales", "mutualiste")),
    ("crypto_actifs", ("crypto", "bitcoin", "ethereum")),
    ("metaux_precieux", ("metaux", "or physique", "lingot", "napoleon")),
    ("objets_collection", ("objets", "oeuvre", "tableau", "collection", "montre")),
    ("creance", ("creance", "pret consenti", "tiers")),
    ("compte_titres", ("compte titre", "comptes titre", "cto ", "portefeuille titre")),
)

CONTRE_TYPES_AVOIR: dict[str, tuple[str, ...]] = {
    "compte_courant": ("a terme", "associ"),
    "livret": ("plan epargne logement", "plan d epargne logement"),
}

TYPES_CREDIT: Table = (
    ("in_fine", ("in fine",)),
    ("dette_fiscale", ("impot", "fiscal", "dette fiscale")),
    ("dette_familiale", ("familial", "parents", "pret de mes", "pret de ma famille")),
    ("engagement", ("caution", "engagement", "garantie donnee")),
    ("professionnel", ("professionnel", "pro ", "entreprise", "societe", "cabinet", "officine")),
    ("consommation", ("consommation", "conso", "auto", "voiture", "vehicule", "travaux", "personnel",
                      "renouvelable", "revolving")),
    ("immobilier", ("immobili", "habitat", "residence", "maison", "appartement", "relais", "achat")),
)

NATURES_PRET_TABLE: Table = (
    ("relais", ("pret relais", "relais")),
    ("taux_zero", ("taux zero", "ptz")),
    ("action_logement", ("action logement",)),
    ("in_fine_adosse", ("in fine adosse", "adosse")),
    ("lombard", ("lombard", "nantissement du portefeuille")),
    ("rachat_credits", ("rachat de credit", "regroupement de credit")),
    ("decouvert", ("decouvert",)),
    ("acquisition_parts", ("acquisition de parts", "rachat de parts", "parts sociales", "achat d actions")),
    ("installation", ("installation",)),
    ("etudiant", ("etudiant",)),
    ("renouvelable", ("renouvelable", "revolving")),
    ("automobile", ("automobile", "voiture", "vehicule")),
    ("travaux", ("travaux", "renovation")),
    ("scpi", ("scpi",)),
    ("locatif", ("locatif", "pinel")),
    ("residence_secondaire", ("residence secondaire", "maison de vacances")),
    ("residence_principale", ("residence principale", "maison", "appartement")),
    ("personnel", ("pret personnel", "personnel")),
)

TYPES_PRET: Table = (
    ("in_fine", ("in fine",)),
    ("renouvelable", ("renouvelable", "revolving")),
    ("paliers", ("palier", "lisse")),
    ("taux_revisable", ("revisable", "variable")),
    ("non_amortissable", ("non amortissable",)),
    ("constantes_hors_assurance", ("hors assurance",)),
    ("echeances_constantes", ("constant", "amortissable", "taux fixe", "classique")),
)

NATURES_BIEN: Table = (
    ("scpi", ("scpi", "opci", "pierre papier")),
    ("parts_sci", ("sci ",)),
    ("bois_forets", ("bois", "foret", "groupement forestier")),
    ("biens_ruraux", ("terre agricole", "terres agricoles", "bail rural", "groupement foncier agricole", "gfa ",
                      "rural", "ferme", "vigne")),
    ("terrain", ("terrain",)),
    ("local_professionnel", ("local professionnel", "local commercial", "bureau", "murs commerciaux",
                             "locaux professionnels", "cabinet medical", "entrepot",
                             "immobilier professionnel", "immobilier d entreprise")),
    ("residence_secondaire", ("secondaire", "maison de vacances", "maison de campagne", "rs ")),
    ("residence_principale", ("principale", "rp ", "habitation", "domicile", "logement familial")),
    ("locatif", ("locati", "loue", "louee", "investissement", "pinel", "lmnp", "lmp", "denormandie",
                 "malraux", "meuble", "rapport")),
)

DROITS: Table = (
    ("nue_propriete", ("nue propriete", "nu propriet", "np ")),
    ("usufruit", ("usufruit",)),
    ("pleine_propriete", ("pleine propriete", "plein propriet", "pp ", "propriete pleine")),
)

PERIODICITES: Table = (
    ("trimestrielle", ("trimestr", "par trimestre", "tous les trois mois")),
    ("semestrielle", ("semestr", "par semestre", "tous les six mois")),
    ("mensuelle", ("mensuel", "par mois", "chaque mois", "tous les mois")),
    ("annuelle", ("annuel", "par an", "chaque annee", "tous les ans", "une fois par an")),
    ("ponctuelle", ("ponctuel", "une fois", "unique", "exceptionnel")),
)

HORIZONS_AVOIR: Table = (
    ("court", ("court terme", "court")),
    ("moyen", ("moyen terme", "moyen")),
    ("long", ("long terme", "long")),
)
DISPONIBILITES: Table = (
    ("differee", ("bloque", "differe", "indisponible", "immobilise")),
    ("immediate", ("immediat", "a vue", "a tout moment")),
    ("disponible", ("disponible", "rachetable", "liquide")),
)
RISQUES_AVOIR: Table = (
    ("sans_risque", ("sans risque", "garanti", "securit", "fonds euro")),
    ("defensif", ("defensif", "prudent")),
    ("equilibre", ("equilibr",)),
    ("offensif", ("offensif", "agressif")),
    ("dynamique", ("dynamique",)),
)
SOUS_TYPES_RETRAITE: Table = (
    ("madelin", ("madelin",)),
    ("perp", ("perp ",)),
    ("article_83", ("article 83", "art 83")),
    ("per_collectif", ("percol", "pereco", "perco", "per collectif")),
    ("per_obligatoire", ("pero ", "per obligatoire")),
    ("per_entreprise", ("per entreprise",)),
    ("per_individuel", ("perin", "per individuel", "per ")),
)
SUIVIS_CABINET: Table = (
    ("non_significatif", ("non significatif", "negligeable", "marginal")),
    ("cabinet", ("par le cabinet", "chez nous", "suivi par nous", "souscrit par le cabinet", "cabinet")),
    ("ailleurs", ("ailleurs", "autre conseiller", "autre etablissement", "banque", "en direct")),
)
NATURES_DONATION: Table = (
    ("present_d_usage", ("present d usage", "cadeau")),
    ("donation_partage", ("donation partage", "partage")),
    ("don_manuel", ("don manuel", "cheque", "virement", "don d argent")),
    ("donation_simple", ("donation simple", "donation notariee", "acte notarie", "donation")),
)
TYPES_PIECE_IDENTITE: Table = (
    ("titre_sejour", ("titre de sejour", "carte de resident", "titre sejour")),
    ("passeport", ("passeport",)),
    ("cni", ("carte d identite", "carte nationale", "cni ", "carte identite")),
)
CONVENTIONS_TAUX: Table = (("actuariel", ("actuariel",)), ("proportionnel", ("proportionnel",)))
ASSIETTES_ASSURANCE: Table = (
    ("capital_restant", ("capital restant", "crd", "restant du")),
    ("capital_initial", ("capital initial", "capital emprunte", "montant emprunte")),
)
DIFFERES: Table = (
    ("total", ("total",)),
    ("partiel", ("partiel",)),
    ("aucun", ("sans differe", "aucun", "pas de differe")),
)

_NEGATIONS = re.compile(r"(?:^| )(?:pas|sans|aucun|aucune|jamais|nullement) ")


@dataclass(frozen=True)
class Nature:
    """Une nature de champ : sa liste fermée et sa table."""

    nom: str
    defaut: Callable[[], tuple[str, ...]]
    theme: Callable[[str], str | None]
    libelle: str
    modele: bool = True
    negation: bool = False
    table: Table = ()


def themes_de_la_table(table: Table, texte: str, contre: dict[str, tuple[str, ...]] | None = None) -> list[str]:
    """Tous les thèmes que la table reconnaît dans le texte, dans l'ordre de la table."""
    plat = forme(texte)
    if not plat:
        return []
    plat_espace = plat + " "
    trouves = []
    for code, marqueurs in table:
        if any(_reconnait(m, plat_espace) for m in marqueurs) and not any(
            _present(c, plat_espace) for c in (contre or {}).get(code, ())
        ):
            trouves.append(code)
    return trouves


def _theme_par_table(table: Table, contre: dict[str, tuple[str, ...]] | None = None) -> Callable[[str], str | None]:
    def theme(texte: str) -> str | None:
        trouves = themes_de_la_table(table, texte, contre)
        return trouves[0] if trouves else None

    return theme


def _theme_vocabulaire(champ: str, table_en_plus: Table = ()) -> Callable[[str], str | None]:
    """Le thème d'un champ à vocabulaire fermé."""
    en_plus = _theme_par_table(table_en_plus)

    def theme(texte: str) -> str | None:
        from calculateurs_charlie.texte.vocabulaires import normaliser

        affirme, nies = separer_les_negations(champ, str(texte))
        trouve = en_plus(affirme)
        if trouve is None:
            canonique = normaliser(champ, affirme) if affirme.strip() else None
            trouve = canonique if canonique in _vocab(champ)() else None
        return None if trouve in nies else trouve

    return theme


_MOTS_NEGATIFS = frozenset({"pas", "non", "jamais", "ni", "plus", "sans", "aucun", "aucune", "nullement"})
_COUPURES = frozenset({"mais", "et", "ou", "car", "donc", "puis", "cependant", "toutefois"})
_FENETRE = 3


def _marqueurs_negatifs(nature: Nature) -> tuple[str, ...]:
    """Les marqueurs de la nature qui COMMENCENT par un mot de négation (« non salarie »)."""
    marqueurs: list[str] = []
    for _code, liste in nature.table:
        for m in liste:
            marqueurs.extend(m if isinstance(m, tuple) else (m,))
    if nature.nom in _LISTES_DES_VOCABULAIRES:
        from calculateurs_charlie.texte.vocabulaires import _INDICES

        for indices, _canonique in _INDICES.get(nature.nom, ()):
            marqueurs.extend(indices)
    if nature.nom == "regime_matrimonial":
        from calculateurs_charlie.texte.regimes_matrimoniaux import _INDICES as _REGIMES, _SANS_CONTRAT

        marqueurs.extend(m for indices, _c in _REGIMES for m in indices)
        marqueurs.extend(_SANS_CONTRAT)
    return tuple(f for f in (forme(m) for m in marqueurs) if f.split()[:1] and f.split()[0] in _MOTS_NEGATIFS)


def separer_les_negations(champ: str, texte: str) -> tuple[str, set[str]]:
    """(le texte sans ses parts niées, les thèmes niés)."""
    nature = nature_de(champ)
    if nature is None or nature.nom == "horizon":
        return texte, set()
    segments = [forme(morceau) for morceau in re.split(r"[,;.:!?()]", str(texte or ""))]
    if not any(set(seg.split()) & _MOTS_NEGATIFS for seg in segments):
        return texte, set()
    exceptions = _marqueurs_negatifs(nature)
    nies: set[str] = set()
    gardes: list[str] = []
    for seg in segments:
        mots = seg.split()
        i = 0
        while i < len(mots):
            mot = mots[i]
            reste = " ".join(mots[i:]) + " "
            if mot not in _MOTS_NEGATIFS or any(reste.startswith(e + " ") for e in exceptions):
                gardes.append(mot)
                i += 1
                continue
            fenetre: list[str] = []
            nie = None
            j = i + 1
            while j < len(mots) and len(fenetre) < _FENETRE and mots[j] not in _COUPURES | _MOTS_NEGATIFS:
                fenetre.append(mots[j])
                j += 1
                nie = nature.theme(" ".join(fenetre))
                if nie is not None:
                    break
            if nie is None:
                gardes.append(mot)
                i += 1
                continue
            nies.add(nie)
            i = j
        gardes.append(",")
    return " ".join(gardes).replace(" ,", ",").strip(" ,"), nies


def _theme_regime(texte: str) -> str | None:
    """Le régime : sa table (`regimes_matrimoniaux.normaliser`) ; « mariés sans contrat » prend le
    régime légal de l'union que le texte NOMME lui-même.
    """
    from calculateurs_charlie.texte.regimes_matrimoniaux import REGIMES, normaliser

    canonique = normaliser(str(texte), situation=str(texte))
    return canonique if canonique in REGIMES else None


def _theme_objectif(texte: str) -> str | None:
    """Le thème d'un objectif : son code s'il est écrit en code (`constitution_capital`), le code
    d'un libellé du catalogue par défaut, sinon la table.
    """
    from calculateurs_charlie.texte.objectifs_catalogue import (
        ANCIENS_CODES,
        CATALOGUE_DEFAUT,
        CODES_DEFAUT,
        libelle_du_catalogue,
    )

    brut = str(texte or "").strip()
    if brut in ANCIENS_CODES:
        return ANCIENS_CODES[brut]
    if brut in CODES_DEFAUT.values():
        return brut
    du_defaut = libelle_du_catalogue(brut, CATALOGUE_DEFAUT)
    if du_defaut is not None:
        return CODES_DEFAUT[du_defaut]
    return _theme_par_table(OBJECTIFS)(brut)


OUI_NON: Table = (
    ("Oui", ("bien sur", "tout a fait", "effectivement", "absolument", "evidemment", "affirmatif")),
    ("Non", ("pas du tout", "jamais", "aucunement", "negatif")),
)


def _theme_oui_non(texte: str) -> str | None:
    from calculateurs_charlie.texte.vocabulaires import oui_non

    lu = oui_non(texte)
    if lu is not None:
        return "Oui" if lu else "Non"
    plat = forme(texte)
    for code, marqueurs in OUI_NON:
        if any(plat == m or plat.startswith(m + " ") for m in marqueurs):
            return code
    return None


_LISTES_DES_VOCABULAIRES = {
    "civilite": "CIVILITES", "situation_matrimoniale": "SITUATIONS_MATRIMONIALES",
    "qualite_occupant": "QUALITES_OCCUPANT", "csp": "CSP", "statut": "STATUTS",
    "capacite_juridique": "CAPACITES_JURIDIQUES", "lien_avec_titulaire": "LIENS_AVEC_TITULAIRE",
    "origine_des_fonds": "ORIGINES_DES_FONDS",
}


def _vocab(champ: str) -> Callable[[], tuple[str, ...]]:
    """La liste fermée d'un vocabulaire."""
    def defaut() -> tuple[str, ...]:
        from calculateurs_charlie.texte import vocabulaires

        liste = getattr(vocabulaires, _LISTES_DES_VOCABULAIRES.get(champ, ""), None)
        return tuple(liste) if liste else tuple(vocabulaires.valeurs_canoniques(champ))

    return defaut


def _regimes() -> tuple[str, ...]:
    from calculateurs_charlie.texte.regimes_matrimoniaux import REGIMES

    return REGIMES


def _catalogue() -> tuple[str, ...]:
    from calculateurs_charlie.texte.objectifs_catalogue import CATALOGUE_DEFAUT

    return CATALOGUE_DEFAUT


def _tranches() -> tuple[str, ...]:
    from calculateurs_charlie.texte.objectifs_catalogue import HORIZONS_OBJECTIF

    return HORIZONS_OBJECTIF


def _profils() -> tuple[str, ...]:
    from calculateurs_charlie.texte.vocabulaires import LIBELLES_PROFIL

    return tuple(LIBELLES_PROFIL.values())


def _capacites() -> tuple[str, ...]:
    from calculateurs_charlie.texte.niveaux_profil import NIVEAUX_CAPACITE_SUBIR_PERTES

    return NIVEAUX_CAPACITE_SUBIR_PERTES


def _charges() -> tuple[str, ...]:
    from calculateurs_charlie.texte.natures_charges import LIBELLES_CHARGES

    return LIBELLES_CHARGES


def _du_schema(chemin: str) -> Callable[[], tuple[str, ...]]:
    return lambda: options_du_schema(chemin)


_DPE = re.compile(r"(?:^| )(?:classe|dpe|etiquette|lettre|note)(?: energie| energetique)? ([a-g])(?: |$)")


def _theme_dpe(texte: str) -> str | None:
    """La classe énergie d'un DPE écrite dans une phrase (« classe D », « DPE : e »)."""
    trouve = _DPE.search(forme(texte))
    return trouve.group(1).upper() if trouve else None


def _theme_profil(texte: str) -> str | None:
    from calculateurs_charlie.texte.vocabulaires import LIBELLES_PROFIL

    code = _theme_par_table(PROFILS)(texte)
    return LIBELLES_PROFIL.get(code) if code else None


_SITUATION_EN_PLUS: Table = (
    ("Pacsé(e)", ("pacs", "pacse", "pacte civil")),
    ("Union libre", ("en couple", "concubin", "vie maritale", "vivent ensemble", "compagnon", "compagne")),
)
_STATUT_EN_PLUS: Table = (
    ("Retraité(e)", ("retrait", "pensionne", "ancien fonctionnaire")),
    ("Travailleur non salarié (TNS)", ("auto entrepreneur", "micro entrepreneur", "freelance", "a son compte",
                                       "artisan", "commercant", "agriculteur", "exploitant agricole")),
    ("Fonctionnaire", ("fonction publique", "agent public", "titulaire de la fonction", "militaire",
                       "enseignant", "professeur des ecoles")),
    ("Sans activité professionnelle", ("au foyer", "demandeur d emploi", "chomage", "sans profession",
                                       "invalidite")),
)
_CSP_EN_PLUS: Table = (
    ("Retraités", ("retrait", "pensionne")),
    ("Autres personnes sans activité professionnelle", ("au foyer", "chomage", "demandeur d emploi",
                                                        "etudiant", "sans profession")),
)
_ORIGINE_EN_PLUS: Table = (
    ("Cession d'entreprise", (
        ("vente", "cabinet"), ("cession", "cabinet"), ("vente", "entreprise"), ("vente", "societe"),
        ("cession", "societe"), ("vente", "fonds de commerce"),
        ("vente", "officine"), ("vente", "clientele"), ("vente", "pharmacie"),
    )),
    ("Vente immobilière", (
        ("vente", "maison"), ("vente", "appartement"), ("vente", "immeuble"), ("vente", "residence"),
        ("vente", "terrain"), ("vente", "bien"), ("vente", "local"), ("cession", "immobili"),
    )),
    ("Rachat d'assurance-vie", ("rachat", ("assurance", "vie"))),
    ("Prime ou intéressement", ("prime", "interessement", "participation", "bonus")),
    ("Dividendes et revenus du capital", ("dividende",)),
    ("Capital ou rente de retraite", ("sortie en capital", "rente de retraite", "capital retraite")),
    ("Prêt ou crédit", ("pret", "credit", "emprunt")),
    ("Remploi d'un autre placement", ("remploi", "reinvesti", "arbitrage", "transfert")),
    ("Gains exceptionnels", ("loto", "jeu", "gain")),
    ("Épargne constituée", ("economies", "epargne", "livret", "mis de cote")),
)

_EN_PLUS_DES_VOCABULAIRES: dict[str, Table] = {
    "situation_matrimoniale": _SITUATION_EN_PLUS,
    "statut": _STATUT_EN_PLUS,
    "csp": _CSP_EN_PLUS,
    "origine_des_fonds": _ORIGINE_EN_PLUS,
}


def complement_de_vocabulaire(champ: str, texte: str) -> str | None:
    """Le libellé reconnu par la table complémentaire d'un vocabulaire."""
    table = _EN_PLUS_DES_VOCABULAIRES.get(champ)
    return _theme_par_table(table)(texte) if table else None


NATURES: dict[str, Nature] = {
    "civilite": Nature("civilite", _vocab("civilite"), _theme_vocabulaire("civilite"), "Civilité", modele=False),
    "situation_matrimoniale": Nature(
        "situation_matrimoniale", _vocab("situation_matrimoniale"),
        _theme_vocabulaire("situation_matrimoniale", _SITUATION_EN_PLUS), "Situation familiale",
        table=_SITUATION_EN_PLUS,
    ),
    "regime_matrimonial": Nature("regime_matrimonial", _regimes, _theme_regime, "Régime matrimonial"),
    "qualite_occupant": Nature(
        "qualite_occupant", _vocab("qualite_occupant"), _theme_vocabulaire("qualite_occupant"),
        "Occupation du logement",
    ),
    "csp": Nature("csp", _vocab("csp"), _theme_vocabulaire("csp", _CSP_EN_PLUS), "Catégorie socioprofessionnelle",
                  table=_CSP_EN_PLUS),
    "statut": Nature("statut", _vocab("statut"), _theme_vocabulaire("statut", _STATUT_EN_PLUS),
                     "Statut professionnel", table=_STATUT_EN_PLUS),
    "capacite_juridique": Nature(
        "capacite_juridique", _vocab("capacite_juridique"), _theme_vocabulaire("capacite_juridique"),
        "Capacité juridique",
    ),
    "lien_avec_titulaire": Nature(
        "lien_avec_titulaire", _vocab("lien_avec_titulaire"), _theme_vocabulaire("lien_avec_titulaire"),
        "Lien avec le titulaire",
    ),
    "origine_des_fonds": Nature(
        "origine_des_fonds", _vocab("origine_des_fonds"), _theme_vocabulaire("origine_des_fonds", _ORIGINE_EN_PLUS),
        "Origine des fonds", table=_ORIGINE_EN_PLUS,
    ),
    "objectif": Nature("objectif", _catalogue, _theme_objectif, "Objectif patrimonial du client",
                       negation=True, table=OBJECTIFS),
    "objectif_investissement": Nature(
        "objectif_investissement", lambda: ("Préservation du capital", "Croissance du capital", "Revenus",
                                            "Couverture du capital", "Exposition à effet de levier"),
        _theme_par_table(OBJECTIFS_INVESTISSEMENT), "Objectif d'investissement", negation=True,
        table=OBJECTIFS_INVESTISSEMENT,
    ),
    "horizon": Nature("horizon", _tranches, lambda texte: None, "Horizon", modele=False),
    "profil_risque": Nature("profil_risque", _profils, _theme_profil, "Profil de risque", table=PROFILS),
    "capacite_pertes": Nature(
        "capacite_pertes", _capacites, _theme_par_table(CAPACITES_PERTES), "Capacité à subir des pertes",
        table=CAPACITES_PERTES,
    ),
    "nature_charge": Nature("nature_charge", _charges, _theme_par_table(CHARGES), "Charge du budget", table=CHARGES),
    "mode_gestion": Nature(
        "mode_gestion", lambda: ("libre", "conseillee", "sous_mandat"), _theme_par_table(MODES_GESTION),
        "Mode de gestion", table=MODES_GESTION,
    ),
    "oui_non": Nature("oui_non", lambda: ("Oui", "Non"), _theme_oui_non, "Oui ou non", modele=False, table=OUI_NON),
    "AvoirFinancier.type": Nature("AvoirFinancier.type", _du_schema("AvoirFinancier.type"),
                                  _theme_par_table(TYPES_AVOIR, CONTRE_TYPES_AVOIR), "Type de contrat ou de compte",
                                  table=TYPES_AVOIR),
    "AvoirFinancier.nature_avoir": Nature("AvoirFinancier.nature_avoir", _du_schema("AvoirFinancier.nature_avoir"),
                                          _theme_par_table(NATURES_AVOIR_TABLE), "Nature de l'avoir",
                                          table=NATURES_AVOIR_TABLE),
    "AvoirFinancier.horizon": Nature("AvoirFinancier.horizon", _du_schema("AvoirFinancier.horizon"),
                                     _theme_par_table(HORIZONS_AVOIR), "Horizon de l'avoir", modele=False,
                                     table=HORIZONS_AVOIR),
    "AvoirFinancier.disponibilite": Nature(
        "AvoirFinancier.disponibilite", _du_schema("AvoirFinancier.disponibilite"),
        _theme_par_table(DISPONIBILITES), "Disponibilité de l'avoir", table=DISPONIBILITES,
    ),
    "AvoirFinancier.risque": Nature("AvoirFinancier.risque", _du_schema("AvoirFinancier.risque"),
                                    _theme_par_table(RISQUES_AVOIR), "Risque de l'avoir", table=RISQUES_AVOIR),
    "AvoirFinancier.suivi_cabinet": Nature(
        "AvoirFinancier.suivi_cabinet", _du_schema("AvoirFinancier.suivi_cabinet"),
        _theme_par_table(SUIVIS_CABINET), "Suivi par le cabinet", table=SUIVIS_CABINET,
    ),
    "AvoirFinancier.sous_type_retraite": Nature(
        "AvoirFinancier.sous_type_retraite", _du_schema("AvoirFinancier.sous_type_retraite"),
        _theme_par_table(SOUS_TYPES_RETRAITE), "Contrat d'épargne retraite", table=SOUS_TYPES_RETRAITE,
    ),
    "FluxRecurrent.periodicite": Nature(
        "FluxRecurrent.periodicite", _du_schema("FluxRecurrent.periodicite"), _theme_par_table(PERIODICITES),
        "Périodicité", modele=False, table=PERIODICITES,
    ),
    "Credit.type": Nature("Credit.type", _du_schema("Credit.type"), _theme_par_table(TYPES_CREDIT),
                          "Type de dette", table=TYPES_CREDIT),
    "Credit.periodicite_echeance": Nature(
        "Credit.periodicite_echeance", _du_schema("Credit.periodicite_echeance"), _theme_par_table(PERIODICITES),
        "Périodicité des échéances", modele=False, table=PERIODICITES,
    ),
    "Credit.type_pret": Nature("Credit.type_pret", _du_schema("Credit.type_pret"), _theme_par_table(TYPES_PRET),
                               "Mode de remboursement", table=TYPES_PRET),
    "Credit.convention_taux": Nature(
        "Credit.convention_taux", _du_schema("Credit.convention_taux"), _theme_par_table(CONVENTIONS_TAUX),
        "Convention de taux", modele=False, table=CONVENTIONS_TAUX,
    ),
    "Credit.assiette_assurance": Nature(
        "Credit.assiette_assurance", _du_schema("Credit.assiette_assurance"),
        _theme_par_table(ASSIETTES_ASSURANCE), "Assiette de l'assurance", modele=False, table=ASSIETTES_ASSURANCE,
    ),
    "Credit.differe_type": Nature("Credit.differe_type", _du_schema("Credit.differe_type"),
                                  _theme_par_table(DIFFERES), "Différé", modele=False, table=DIFFERES),
    "Credit.nature_pret": Nature("Credit.nature_pret", _du_schema("Credit.nature_pret"),
                                 _theme_par_table(NATURES_PRET_TABLE), "Nature du prêt", table=NATURES_PRET_TABLE),
    "Credit.suivi_cabinet": Nature("Credit.suivi_cabinet", _du_schema("Credit.suivi_cabinet"),
                                   _theme_par_table(SUIVIS_CABINET), "Suivi par le cabinet", table=SUIVIS_CABINET),
    "BienImmobilier.nature": Nature("BienImmobilier.nature", _du_schema("BienImmobilier.nature"),
                                    _theme_par_table(NATURES_BIEN), "Nature du bien", table=NATURES_BIEN),
    "BienImmobilier.horizon": Nature("BienImmobilier.horizon", _du_schema("BienImmobilier.horizon"),
                                     _theme_par_table(HORIZONS_AVOIR), "Horizon du bien", modele=False,
                                     table=HORIZONS_AVOIR),
    "BienImmobilier.disponibilite": Nature(
        "BienImmobilier.disponibilite", _du_schema("BienImmobilier.disponibilite"),
        _theme_par_table(DISPONIBILITES), "Disponibilité du bien", table=DISPONIBILITES,
    ),
    "BienImmobilier.risque": Nature("BienImmobilier.risque", _du_schema("BienImmobilier.risque"),
                                    _theme_par_table(RISQUES_AVOIR), "Risque du bien", table=RISQUES_AVOIR),
    "BienImmobilier.suivi_cabinet": Nature(
        "BienImmobilier.suivi_cabinet", _du_schema("BienImmobilier.suivi_cabinet"),
        _theme_par_table(SUIVIS_CABINET), "Suivi par le cabinet", table=SUIVIS_CABINET,
    ),
    "BienImmobilier.dpe_classe": Nature("BienImmobilier.dpe_classe", _du_schema("BienImmobilier.dpe_classe"),
                                        _theme_dpe, "Classe énergie", modele=False),
    "Associe.droit": Nature("Associe.droit", _du_schema("Associe.droit"), _theme_par_table(DROITS),
                            "Droit détenu", table=DROITS),
    "DonationConsentie.nature": Nature("DonationConsentie.nature", _du_schema("DonationConsentie.nature"),
                                       _theme_par_table(NATURES_DONATION), "Nature de la donation",
                                       table=NATURES_DONATION),
    "PieceIdentiteDetenue.type": Nature("PieceIdentiteDetenue.type", _du_schema("PieceIdentiteDetenue.type"),
                                        _theme_par_table(TYPES_PIECE_IDENTITE), "Pièce d'identité", modele=False,
                                        table=TYPES_PIECE_IDENTITE),
}

_ALIAS: dict[str, str] = {
    "objectifs": "objectif",
    "libelle_objectif": "objectif",
    "objectifs_investissement": "objectif_investissement",
    "horizon_placement": "horizon",
    "horizon_objectif": "horizon",
    "profil": "profil_risque",
    "profil_de_risque": "profil_risque",
    "capacite_subir_pertes": "capacite_pertes",
    "nature_charge": "nature_charge",
    "modes_gestion": "mode_gestion",
    "mode_gestion": "mode_gestion",
    "periodicite": "FluxRecurrent.periodicite",
    "periodicite_echeance": "Credit.periodicite_echeance",
    "type_pret": "Credit.type_pret",
    "type_avoir": "AvoirFinancier.type",
    "nature_bien": "BienImmobilier.nature",
    "type_credit": "Credit.type",
}


def nature_de(champ: str | None) -> Nature | None:
    """La nature d'un champ, d'après son nom ou un alias."""
    if not champ:
        return None
    if champ in NATURES:
        return NATURES[champ]
    if champ in _ALIAS:
        return NATURES[_ALIAS[champ]]
    attribut = champ.rsplit(".", 1)[-1]
    if attribut in NATURES:
        return NATURES[attribut]
    if attribut in _ALIAS:
        return NATURES[_ALIAS[attribut]]
    return None


def _literaux(annotation) -> tuple[str, ...]:
    if typing.get_origin(annotation) is typing.Literal:
        return tuple(a for a in typing.get_args(annotation) if isinstance(a, str))
    for argument in typing.get_args(annotation) or ():
        trouves = _literaux(argument)
        if trouves:
            return trouves
    return ()


def options_du_schema(chemin: str) -> tuple[str, ...]:
    """Les valeurs admises d'un champ énuméré du schéma de la fiche, lues sur son annotation."""
    from calculateurs_charlie.schemas import fiche_client

    classe, _, attribut = chemin.partition(".")
    modele = getattr(fiche_client, classe, None)
    champ = getattr(modele, "model_fields", {}).get(attribut) if modele is not None else None
    return _literaux(champ.annotation) if champ is not None else ()


@dataclass(frozen=True)
class Option:
    """Une option de la liste : son identifiant (ce qui s'écrit), son libellé (ce qui se lit), et,
    pour un horizon, ses bornes en années ([min, max[).
    """

    ident: str
    libelle: str
    borne_min: float | None = None
    borne_max: float | None = None


def _option(brute) -> Option | None:
    if isinstance(brute, Option):
        return brute
    if isinstance(brute, str):
        return Option(brute, brute) if brute.strip() else None
    if isinstance(brute, (tuple, list)) and len(brute) >= 2:
        return Option(str(brute[0]), str(brute[1]))
    if isinstance(brute, dict):
        if brute.get("non_reponse"):
            return None
        libelle = brute.get("libelle") or brute.get("label")
        ident = brute.get("code") or brute.get("valeur") or brute.get("id") or libelle
        if not libelle and not ident:
            return None
        return Option(str(ident), str(libelle or ident), brute.get("borne_min_annees"), brute.get("borne_max_annees"))
    return None


def options_de(champ: str, options: Iterable | None = None) -> list[Option]:
    """Les options d'un champ : celles de l'appelant, sinon la liste par défaut."""
    if options is not None:
        return [o for o in (_option(b) for b in options) if o is not None]
    nature = nature_de(champ)
    return [Option(o, o) for o in nature.defaut()] if nature is not None else []


def _lisible(ident: str) -> str:
    return ident.replace("_", " ")


def _theme_de_l_option(nature: Nature, option: Option) -> str | None:
    """Le thème d'une option : celui que la table lit sur son libellé, sinon sur son identifiant (un
    code du schéma, `assurance_vie`), sinon l'identifiant lui-même.
    """
    for texte in (option.libelle, option.ident, _lisible(option.ident)):
        trouve = nature.theme(texte)
        if trouve is not None:
            return trouve
    return None


def _par_egalite(texte: str, options: list[Option]) -> Option | None:
    cle = forme_stricte(texte)
    if not cle:
        return None
    egales = [o for o in options if cle in (forme_stricte(o.libelle), forme_stricte(_lisible(o.ident)))]
    return egales[0] if len({o.ident for o in egales}) == 1 else None


def _nie(nature: Nature, texte: str, theme: str | None) -> bool:
    """La valeur est-elle niée ?"""
    plat = " " + forme(texte) + " "
    for code, marqueurs in nature.table:
        if code != theme:
            continue
        for m in marqueurs:
            for morceau in (m if isinstance(m, tuple) else (m,)):
                plat = plat.replace(" " + morceau.strip() + " ", " ")
    return _NEGATIONS.search(plat) is not None


_NOMBRES_EN_LETTRES = {
    "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
    "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15,
    "seize": 16, "vingt": 20, "trente": 30, "quarante": 40, "dizaine": 10, "douzaine": 12,
    "quinzaine": 15, "vingtaine": 20, "trentaine": 30,
}
_NOMBRE = r"(\d+(?: \d)?|" + "|".join(_NOMBRES_EN_LETTRES) + r")"
_UNITE = r"(?: d)? (ans?|annees?|mois)(?: |$)"
_DUREE = re.compile(
    r"(?:^| )(?:dans|d ici(?: a)?|sous|horizon(?: de)?|pendant|sur|encore|reste|restent|au bout de)"
    r"(?: (?:environ|une|un|a peu pres|quelque|quelques|les|des|moins de|plus de))? " + _NOMBRE + _UNITE
)
_DUREE_SEULE = re.compile(r"^(?:environ )?" + _NOMBRE + _UNITE.replace("(?: |$)", "$"))
_ANNEE_VISEE = re.compile(r"(?:^| )(?:en|d ici|vers|pour|a partir de|horizon) (20\d{2})(?: |$)")


_DEUX_DUREES = re.compile(r"(?:^| )\d+ (?:ou|a|et|voire) \d+ (?:ans?|annees?|mois)(?: |$)")


def annees_ecrites(texte: str, *, annee_courante: int | None = None) -> float | None:
    """La durée en années que le texte ÉCRIT (« dans 8 ans », « une dizaine d'années », « en 2035 »
    rapporté à `annee_courante`), ou None.
    """
    plat = forme(texte)
    if _DEUX_DUREES.search(plat):
        return None
    vues: set[float] = set()
    for brut, unite in _DUREE.findall(plat) + _DUREE_SEULE.findall(plat):
        brut = brut.replace(" ", ".")
        valeur = _NOMBRES_EN_LETTRES.get(brut)
        if valeur is None:
            try:
                valeur = float(brut)
            except ValueError:
                continue
        vues.add(round(float(valeur) / 12, 4) if unite == "mois" else float(valeur))
    if annee_courante is not None:
        for annee in _ANNEE_VISEE.findall(plat):
            ecart = int(annee) - int(annee_courante)
            if 0 <= ecart <= 80:
                vues.add(float(ecart))
    return vues.pop() if len(vues) == 1 else None


_BORNE_MOINS = re.compile(r"(?:moins (?:de |d )?|inferieure? a )(\d+(?:[.,]\d+)?)")
_BORNE_PLUS = re.compile(r"(?:plus de |au dela de |superieure? a )(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?) ans? (?:et|ou) plus")
_BORNE_ENTRE = re.compile(r"(?:de |entre )(\d+(?:[.,]\d+)?) (?:ans? )?(?:a|et) (?:moins de )?(\d+(?:[.,]\d+)?)")


def bornes_du_libelle(libelle: str) -> tuple[float | None, float | None] | None:
    """Les bornes [min, max[ en années que le libellé d'une tranche écrit."""
    plat = forme(libelle).replace(" 1 an", " 1 ans")
    entre = _BORNE_ENTRE.search(plat)
    if entre:
        mini, maxi = float(entre.group(1)), float(entre.group(2))
        return mini, (maxi if "moins" in plat[entre.start():entre.end()] else maxi + 1e-9)
    plus = _BORNE_PLUS.search(plat)
    if plus:
        borne = float(plus.group(1) or plus.group(2))
        return (borne if plus.group(2) else borne + 1e-9), None
    moins = _BORNE_MOINS.search(plat)
    if moins:
        return None, float(moins.group(1))
    return None


def _horizon(texte: str, options: list[Option], annee_courante: int | None) -> Option | None:
    annees = annees_ecrites(texte, annee_courante=annee_courante)
    if annees is None:
        return None
    contenantes = []
    for o in options:
        mini, maxi = o.borne_min, o.borne_max
        if mini is None and maxi is None:
            lues = bornes_du_libelle(o.libelle)
            if lues is None:
                continue
            mini, maxi = lues
        if (mini is None or annees >= mini) and (maxi is None or annees < maxi):
            contenantes.append(o)
    return contenantes[0] if len(contenantes) == 1 else None


@dataclass
class Lecture:
    """L'option retenue (ou None), et pourquoi."""

    option: Option | None
    etape: str
    theme: str | None = None
    candidates: list[Option] = field(default_factory=list)


def lire(champ: str, valeur, options: Iterable | None = None, *, annee_courante: int | None = None) -> Lecture:
    """La lecture déterministe d'une valeur libre pour un champ à liste fermée."""
    from calculateurs_charlie.texte.fausses_contradictions import sans_valeur

    nature = nature_de(champ)
    liste = options_de(champ, options)
    if valeur is None or isinstance(valeur, (bool, int, float)) or not liste:
        return Lecture(None, "vide")
    texte = str(valeur)
    egale = _par_egalite(texte, liste)
    if egale is not None:
        return Lecture(egale, "egalite")
    if sans_valeur(valeur, orale=False):
        return Lecture(None, "vide")
    if nature is None:
        return Lecture(None, "residu")
    if nature.nom == "horizon":
        trouvee = _horizon(texte, liste, annee_courante)
        return Lecture(trouvee, "horizon") if trouvee else Lecture(None, "hors_liste")
    if nature.negation:
        theme = nature.theme(texte)
        if _nie(nature, texte, theme):
            return Lecture(None, "nie", theme)
    else:
        affirme, nies = separer_les_negations(champ, texte)
        theme = nature.theme(affirme) if affirme.strip() else None
        if nies and (theme is None or theme in nies):
            return Lecture(None, "nie", theme)
    if theme is None:
        return Lecture(None, "residu")
    portent = [o for o in liste if theme in (o.ident, o.libelle)] or [
        o for o in liste if _theme_de_l_option(nature, o) == theme
    ]
    if not portent:
        return Lecture(None, "hors_liste", theme)
    if len({o.ident for o in portent}) > 1:
        return Lecture(None, "ambigu", theme, portent)
    return Lecture(portent[0], "table", theme)


def interpreter_sans_modele(champ: str, valeur, options: Iterable | None = None, *,
                            annee_courante: int | None = None) -> str | None:
    """L'identifiant de l'option que la valeur désigne, par l'égalité ou la table ; None sinon."""
    lecture = lire(champ, valeur, options, annee_courante=annee_courante)
    return lecture.option.ident if lecture.option is not None else None


def meme_option(champ: str, a, b, options: Iterable | None = None) -> bool | None:
    """Deux valeurs libres désignent-elles la même option ?"""
    if nature_de(champ) is None:
        return None
    la = interpreter_sans_modele(champ, a, options)
    lb = interpreter_sans_modele(champ, b, options)
    if la is None or lb is None:
        return None
    return la == lb
