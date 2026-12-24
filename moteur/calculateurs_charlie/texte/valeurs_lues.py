"""Nettoyage des valeurs lues sur une pièce."""

from __future__ import annotations

import re

from calculateurs_charlie.texte.normalisation import sans_accents

IMAGE_MARKDOWN = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_PUCE_DE_TETE = re.compile("^[ \t]*[-*\u2022\u00b7\u2013\u2014][ \t]+(?=[^\\W\\d_])")
VALEUR_COURTE = 80


def sans_image_markdown(texte: str) -> str:
    """Le texte sans référence d'image du markdown OCR, espaces resserrés."""
    if "![" not in texte:
        return texte
    return " ".join(IMAGE_MARKDOWN.sub(" ", texte).split())


def sans_puce_de_tete(texte: str) -> str:
    """« - La Ciotat » -> « La Ciotat » ; un texte long ou sur plusieurs lignes, intact."""
    if len(texte) > VALEUR_COURTE or "\n" in texte:
        return texte
    return _PUCE_DE_TETE.sub("", texte)


_ACCENTS_SURS: dict[str, str] = {
    "ingenieur": "ingénieur", "ingenieure": "ingénieure", "medecin": "médecin",
    "veterinaire": "vétérinaire", "gerant": "gérant", "gerante": "gérante",
    "president": "président", "presidente": "présidente", "salarie": "salarié",
    "salariee": "salariée", "employe": "employé", "employee": "employée",
    "secretaire": "secrétaire", "electricien": "électricien", "mecanicien": "mécanicien",
    "kinesitherapeute": "kinésithérapeute", "independant": "indépendant",
    "independante": "indépendante", "liberal": "libéral", "liberale": "libérale",
    "generaliste": "généraliste", "specialiste": "spécialiste",
    "agree": "agréé", "superieur": "supérieur", "superieure": "supérieure",
    "etudiant": "étudiant", "etudiante": "étudiante",
    "maitrise": "maîtrise", "metier": "métier", "methodes": "méthodes", "developpeur": "développeur",
    "developpeuse": "développeuse",
    "redacteur": "rédacteur", "redactrice": "rédactrice", "chargee": "chargée",
    "deleguee": "déléguée", "delegue": "délégué", "regisseur": "régisseur",
    "operateur": "opérateur", "operatrice": "opératrice", "infirmiere": "infirmière",
    "pediatre": "pédiatre",
    "therapeute": "thérapeute", "generale": "générale", "general": "général",
    "ecoles": "écoles", "mere": "mère", "pere": "père",
    "republique": "république", "francaise": "française", "francais": "français",
    "algerie": "algérie", "algerienne": "algérienne", "algerien": "algérien",
    "senegal": "sénégal", "senegalaise": "sénégalaise", "senegalais": "sénégalais",
    "etats": "états", "americaine": "américaine", "americain": "américain",
    "bresil": "brésil", "bresilienne": "brésilienne", "bresilien": "brésilien",
    "coree": "corée", "perou": "pérou", "suede": "suède", "suedoise": "suédoise",
    "suedois": "suédois", "norvege": "norvège", "norvegienne": "norvégienne",
    "norvegien": "norvégien", "grece": "grèce", "equateur": "équateur", "egypte": "égypte",
    "ethiopie": "éthiopie", "emirats": "émirats",
    "tcheque": "tchèque", "neerlandaise": "néerlandaise",
    "neerlandais": "néerlandais",
    "credit": "crédit", "societe": "société", "epargne": "épargne", "prevoyance": "prévoyance",
    "cooperative": "coopérative", "cooperatif": "coopératif", "federal": "fédéral",
    "federale": "fédérale", "federation": "fédération", "regionale": "régionale",
    "regional": "régional", "mutualite": "mutualité", "securite": "sécurité", "sante": "santé",
    "vendee": "vendée", "ardeche": "ardèche", "drome": "drôme", "isere": "isère",
    "herault": "hérault", "pyrenees": "pyrénées", "correze": "corrèze", "lozere": "lozère",
    "nievre": "nièvre", "ariege": "ariège", "rhone": "rhône", "bearn": "béarn",
    "ile": "île", "chateau": "château", "eglise": "église", "ecole": "école",
    "universite": "université", "liberte": "liberté", "egalite": "égalité",
    "fraternite": "fraternité", "marechal": "maréchal", "hopital": "hôpital",
    "theatre": "théâtre", "etoile": "étoile", "elysee": "élysée", "residence": "résidence",
    "batiment": "bâtiment", "allee": "allée", "prefecture": "préfecture",
    "etienne": "étienne",
}
_MOT = re.compile(r"[^\W\d_]+")
_PETITS_MOTS = frozenset({
    "de", "du", "des", "d", "la", "le", "les", "l", "en", "et", "au", "aux", "chez", "sur",
    "pour", "a", "à", "par", "un", "une",
})


def _en_capitales(texte: str) -> bool:
    lettres = [c for c in texte if c.isalpha()]
    return len(lettres) > 1 and all(c.isupper() for c in lettres)


def avec_accents_surs(texte: str) -> str:
    """Rétablit les accents sûrs d'un nom ; chaque mot garde sa casse."""

    def accentuer(m: re.Match) -> str:
        mot = m.group(0)
        forme = _ACCENTS_SURS.get(mot.lower())
        if forme is None or forme == mot.lower():
            return mot
        if _en_capitales(mot):
            return forme.upper()
        return forme[:1].upper() + forme[1:] if mot[:1].isupper() else forme

    return _MOT.sub(accentuer, texte)


def ville_lue(texte: str) -> str:
    """« LYON » -> « Lyon », « SAINT-JEAN-DE-LUZ » -> « Saint-Jean-de-Luz » ; accents sûrs."""
    from calculateurs_charlie.texte.etat_civil_piece import lieu_en_casse_normale

    return avec_accents_surs(lieu_en_casse_normale(texte) or texte)


_VOYELLES = frozenset("aeiouyàâäéèêëîïôöùûüÿœæ")
_MOTS_COURTS = frozenset({
    "art", "bar", "bio", "bus", "cap", "vin", "ski", "son", "spa", "zoo", "aide", "roi",
})
_SIGLES_A_VOYELLE = frozenset({
    "ratp", "insee", "urssaf", "anpe", "afpa", "apec", "ehpad", "ademe", "inrae", "inra",
    "onera", "ifop", "ipsos", "unedic", "ocde", "otan", "onu", "unesco", "inserm", "cea",
    "ena", "esat", "orias", "amf", "acpr", "axa", "edf", "gdf", "ape", "itep",
})
_GRANDES_VILLES = frozenset({
    "paris", "marseille", "lyon", "toulouse", "nice", "nantes", "montpellier", "strasbourg",
    "bordeaux", "lille", "rennes", "reims", "toulon", "saint-etienne", "le havre", "grenoble",
    "dijon", "angers", "nimes", "villeurbanne", "clermont-ferrand", "le mans",
    "aix-en-provence", "brest", "amiens", "limoges", "annecy", "perpignan",
    "boulogne-billancourt", "metz", "besancon", "orleans", "rouen", "mulhouse", "caen",
    "nancy", "argenteuil", "montreuil", "avignon", "poitiers", "versailles", "pau",
})
_LIEU_EN_FIN = re.compile(r"^(?P<tete>.*\b(?:DE|DU|À|A)\s+|.*\bD['’])(?P<lieu>[^\s'’].*)$")


def _est_un_sigle(mot: str) -> bool:
    bas = mot.lower()
    if bas in _PETITS_MOTS or bas in _ACCENTS_SURS:
        return False
    if bas in _SIGLES_A_VOYELLE or not (set(bas) & _VOYELLES):
        return True
    return len(mot) <= 3 and bas not in _MOTS_COURTS


def _grande_ville(lieu: str) -> bool:
    import unicodedata

    brut = unicodedata.normalize("NFKD", lieu.strip().lower())
    return "".join(c for c in brut if not unicodedata.combining(c)) in _GRANDES_VILLES


_DATE_EN_FIN = re.compile(r"[\s,;:(-]*(?:\b(?:depuis le|du|le)\s*)?\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\)?\s*$", re.IGNORECASE)


def profession_lue(texte: str) -> str:
    """« INGENIEUR CHEZ EDF » -> « Ingénieur chez EDF », « Ingenieur » -> « Ingénieur »."""
    texte = _DATE_EN_FIN.sub("", texte) or texte
    if _en_capitales(texte):
        lieu = _LIEU_EN_FIN.match(texte.strip())
        if lieu and _grande_ville(lieu.group("lieu")):
            return profession_lue(lieu.group("tete")) + ville_lue(lieu.group("lieu"))
        premier = True

        def casse(m: re.Match) -> str:
            nonlocal premier
            mot = m.group(0)
            bas = mot.lower()
            rendu = (
                mot if _est_un_sigle(mot)
                else bas[:1].upper() + bas[1:] if premier
                else bas
            )
            premier = False
            return rendu

        texte = _MOT.sub(casse, texte)
    return avec_accents_surs(texte)


_LIGNE_DE_TOTAL = re.compile(
    r"^(?:sous[- ]?)?(?:total(?:e|es|aux)?|totaux)"
    r"(?:\s+(?:des|du|de|general|generale|titres|supports|contrat|compte|portefeuille|valorisation|au|en)\b.*)?$"
)


def est_ligne_de_total(libelle: str | None, isin: str | None = None) -> bool:
    """Ce libellé est-il la ligne de total d'un tableau de supports ?"""
    if isin or not libelle:
        return False
    return bool(_LIGNE_DE_TOTAL.match(" ".join(sans_accents(libelle).lower().split()).strip(" :")))
