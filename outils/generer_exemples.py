"""Fabrique les trois clients fictifs du dossier `exemples/` : leurs fiches et leurs documents.

    python outils/generer_exemples.py

Seuls les noms sont connus. Dates, revenus, patrimoine et familles sont inventés. Le même code rend
toujours les mêmes fichiers, à l'octet près : ni date du jour, ni tirage au hasard.

`LECTURES` dit, pour chaque document, ce qu'une lecture fidèle y trouve. Les fiches en reprennent
les valeurs, et les tests vérifient que l'outil les retrouve dans les PDF.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent.parent / "exemples"

PERSONNAGES = (("Warren", "BUFFETT"), ("Benjamin", "GRAHAM"), ("Charlie", "MUNGER"))
MENTION = "Document fictif, pour s'exercer"

# --- Un PDF écrit à la main : une suite d'objets numérotés, puis la place de chacun

_LARGEUR, _HAUTEUR = 595, 842
_GAUCHE, _DROITE = 56, 539
_ENCRE, _GRIS, _FILET = "0.13 0.16 0.22", "0.42 0.45 0.52", "0.82 0.84 0.88"
# La largeur des signes d'un montant en Helvetica, en millièmes de corps : pour l'aligner à droite.
_LARGEURS = {" ": 278, ",": 278, ".": 278, "-": 333, "%": 889, "€": 556}


class Page:
    """Une page que l'on remplit de haut en bas."""

    def __init__(self, titre: str, sous_titre: str):
        self._ordres: list[str] = []
        self.y = 780
        self.ecrire(_GAUCHE, titre, corps=18, gras=True)
        self.y -= 20
        self.ecrire(_GAUCHE, sous_titre, corps=10, couleur=_GRIS)
        self.y -= 26
        self.ecrire(_GAUCHE, MENTION, corps=11, gras=True, couleur="0.70 0.22 0.12")
        self.y -= 12

    def ecrire(self, x: float, texte: str, *, corps=10.5, gras=False, couleur=_ENCRE) -> None:
        brut = texte.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        self._ordres.append(
            f"{couleur} rg BT /F{2 if gras else 1} {corps} Tf {x:.2f} {self.y:.2f} Td ({brut}) Tj ET")

    def _a_droite(self, x: float, texte: str) -> None:
        self.ecrire(x - sum(_LARGEURS.get(c, 556) for c in texte) * 10.5 / 1000, texte)

    def _filet(self) -> None:
        self._ordres.append(f"{_FILET} RG 0.6 w {_GAUCHE} {self.y:.2f} m {_DROITE} {self.y:.2f} l S")

    def section(self, titre: str) -> None:
        self.y -= 32
        self.ecrire(_GAUCHE, titre, corps=12.5, gras=True)
        self.y -= 8
        self._filet()

    def ligne(self, libelle: str, valeur: str) -> None:
        self.y -= 21
        self.ecrire(_GAUCHE, libelle)
        self.ecrire(300, valeur)

    def montants(self, libelle: str, *valeurs: str) -> None:
        """Un libellé, puis un montant par colonne, aligné à droite."""
        self.y -= 21
        self.ecrire(_GAUCHE, libelle)
        for rang, valeur in enumerate(reversed(valeurs)):
            self._a_droite(_DROITE - 110 * rang, valeur)

    def paragraphe(self, *lignes: str) -> None:
        self.y -= 8
        for ligne in lignes:
            self.y -= 16
            self.ecrire(_GAUCHE, ligne, couleur=_GRIS)

    def contenu(self, numero: int, total: int) -> bytes:
        self.y = 40
        self.ecrire(_GAUCHE, f"Page {numero} sur {total}. {MENTION}.", corps=8.5, couleur=_GRIS)
        return "\n".join(self._ordres).encode("cp1252")


def _pdf(titre: str, pages: list[Page]) -> bytes:
    enfants = " ".join(f"{6 + 2 * i} 0 R" for i in range(len(pages)))
    police = "<< /Type /Font /Subtype /Type1 /BaseFont /{} /Encoding /WinAnsiEncoding >>"
    objets = [
        b"<< /Type /Catalog /Pages 2 0 R /Lang (fr-FR) >>",
        f"<< /Type /Pages /Count {len(pages)} /Kids [{enfants}] >>".encode(),
        police.format("Helvetica").encode(),
        police.format("Helvetica-Bold").encode(),
        b"<< /Title (" + titre.encode("cp1252") + b") >>",
    ]
    for i, page in enumerate(pages):
        contenu = page.contenu(i + 1, len(pages))
        objets.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_LARGEUR} {_HAUTEUR}] /Contents {7 + 2 * i} 0 R "
            "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode())
        objets.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(contenu), contenu))
    sortie, places = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"), []
    for numero, objet in enumerate(objets, start=1):
        places.append(len(sortie))
        sortie += b"%d 0 obj\n%s\nendobj\n" % (numero, objet)
    table = len(sortie)
    sortie += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objets) + 1)
    sortie += b"".join(b"%010d 00000 n \n" % place for place in places)
    sortie += b"trailer\n<< /Size %d /Root 1 0 R /Info 5 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objets) + 1, table)
    return bytes(sortie)


# --- Les trois documents


def avis_impot_buffett() -> bytes:
    p = Page("Avis d'impôt sur les revenus de 2025", "Présentation simplifiée, établie en 2026")
    p.section("Le foyer")
    p.ligne("Déclarant 1", "Monsieur Warren BUFFETT")
    p.ligne("Date de naissance du déclarant 1", "14/05/1979")
    p.ligne("Date de naissance du déclarant 2", "02/11/1981")
    p.ligne("Code postal du domicile", "44000")
    p.ligne("Situation du foyer", "Marié")
    p.ligne("Enfants à charge", "2")
    p.ligne("Nombre de parts", "3,00")
    p.section("Le détail des revenus")
    p.y -= 21
    p.ecrire(_DROITE - 275, "Déclarant 1", gras=True)
    p.ecrire(_DROITE - 170, "Déclarant 2", gras=True)
    p.ecrire(_DROITE - 32, "Foyer", gras=True)
    p.montants("Salaires", "78 000", "46 000", "124 000")
    p.montants("Déduction de 10 %", "- 7 800", "- 4 600", "- 12 400")
    p.montants("Revenus fonciers nets", "7 200")
    p.section("Le calcul de l'impôt")
    p.montants("Revenu imposable", "118 800")
    p.montants("Revenu fiscal de référence", "118 800")
    p.montants("Taux marginal d'imposition", "30 %")
    p.montants("Impôt sur le revenu net", "18 234")
    p.paragraphe("Les montants sont en euros. Les prélèvements sociaux sur les loyers ne sont pas repris ici.")
    return _pdf("Avis d'impôt fictif", [p])


def questionnaire_graham() -> bytes:
    p = Page("Questionnaire investisseur", "Réponses recueillies en entretien")
    p.section("Vous")
    p.ligne("Client", "Monsieur Benjamin GRAHAM")
    p.ligne("Date de naissance", "3 septembre 1968")
    p.ligne("Code postal du domicile", "69002")
    p.ligne("Situation de famille", "Divorcé")
    p.ligne("Nombre d'enfants", "1")
    p.ligne("Statut professionnel", "Profession libérale")
    p.section("Vos revenus et votre épargne")
    p.montants("Bénéfices non commerciaux de 2025", "92 000 €")
    p.montants("Tranche marginale d'imposition", "41 %")
    p.montants("Épargne financière totale", "310 000 €")
    p.montants("Dont livrets et comptes", "45 000 €")
    p.section("Votre projet")
    p.ligne("Objectif", "Préparer la retraite")
    p.ligne("Horizon de placement", "10 ans")
    p.ligne("Si vos placements baissent de 15 %", "J'attends, sans vendre")
    p.ligne("Part que vous acceptez d'exposer", "La moitié de l'épargne")
    p.section("Le résultat")
    p.ligne("Profil de risque retenu", "Équilibré")
    p.paragraphe("Ce profil se relit chaque année, et à chaque changement de situation.")
    return _pdf("Questionnaire investisseur fictif", [p])


def bilan_munger() -> bytes:
    sous_titre = "Établi pour Monsieur Charlie MUNGER"
    p1 = Page("Bilan patrimonial", sous_titre)
    p1.section("La famille")
    p1.ligne("Client", "Monsieur Charlie MUNGER")
    p1.ligne("Date de naissance du client", "21/06/1954")
    p1.ligne("Date de naissance de la conjointe", "09/02/1957")
    p1.ligne("Code postal du domicile", "33000")
    p1.ligne("Situation familiale", "Marié")
    p1.ligne("Régime matrimonial", "Séparation de biens")
    p1.ligne("Nombre d'enfants", "3")
    p1.ligne("Enfants à charge", "0")
    p1.section("L'activité et les revenus de 2025")
    p1.ligne("Statut professionnel du client", "Retraité")
    p1.ligne("Statut professionnel de la conjointe", "Retraitée")
    p1.montants("Pensions de retraite du client", "42 000 €")
    p1.montants("Pensions de retraite de la conjointe", "18 000 €")
    p2 = Page("Le patrimoine du couple", sous_titre)
    p2.section("Ce que le couple possède")
    p2.montants("Résidence principale", "520 000 €")
    p2.montants("Appartement loué", "260 000 €")
    p2.montants("Patrimoine immobilier total", "780 000 €")
    p2.montants("Livrets et comptes", "60 000 €")
    p2.montants("Assurance vie", "430 000 €")
    p2.montants("Comptes de titres", "150 000 €")
    p2.montants("Patrimoine financier total", "640 000 €")
    p2.section("Ce que le couple doit")
    p2.montants("Capital restant dû", "45 000 €")
    p2.section("Les objectifs")
    p2.paragraphe("Préparer la transmission aux trois enfants.", "Garder un revenu stable pour le couple.")
    return _pdf("Bilan patrimonial fictif", [p1, p2])


# --- Ce qu'une lecture fidèle trouve : clé -> (page, valeur, extrait)

LECTURES: dict[str, dict[str, tuple[int, object, str]]] = {
    "avis-impot-buffett.pdf": {
        "civilite": (1, "M.", "Déclarant 1 Monsieur Warren BUFFETT"),
        "date_naissance": (1, "1979-05-14", ""),
        "conjoint_date_naissance": (1, "1981-11-02", ""),
        "code_postal": (1, "44000", ""),
        "situation_familiale": (1, "Marié(e)", "Situation du foyer Marié"),
        "enfants_a_charge": (1, 2, "Enfants à charge 2"),
        "nombre_parts": (1, 3, "Nombre de parts 3,00"),
        "annee_revenus": (1, 2025, "Avis d'impôt sur les revenus de 2025"),
        "revenu_salaires": (1, 78000, "Salaires 78 000"),
        "revenu_salaires_conjoint": (1, 46000, "Salaires 46 000"),
        "revenu_foncier_net": (1, 7200, "Revenus fonciers nets 7 200"),
        "revenu_imposable": (1, 118800, "Revenu imposable 118 800"),
        "revenu_fiscal_reference": (1, 118800, "Revenu fiscal de référence 118 800"),
        "tmi": (1, "30", "Taux marginal d'imposition 30 %"),
        "impot_net": (1, 18234, "Impôt sur le revenu net 18 234"),
    },
    "questionnaire-investisseur-graham.pdf": {
        "civilite": (1, "M.", "Client Monsieur Benjamin GRAHAM"),
        "date_naissance": (1, "1968-09-03", ""),
        "code_postal": (1, "69002", ""),
        "situation_familiale": (1, "Divorcé(e)", "Situation de famille Divorcé"),
        "nombre_enfants": (1, 1, "Nombre d'enfants 1"),
        "statut_professionnel": (1, "Profession libérale", "Statut professionnel Profession libérale"),
        "revenu_independant": (1, 92000, "Bénéfices non commerciaux de 2025 92 000 €"),
        "tmi": (1, "41", "Tranche marginale d'imposition 41 %"),
        "patrimoine_financier": (1, 310000, "Épargne financière totale 310 000 €"),
        "patrimoine_liquidites": (1, 45000, "Dont livrets et comptes 45 000 €"),
        "horizon_placement_ans": (1, 10, "Horizon de placement 10 ans"),
        "profil_risque": (1, "equilibre", "Profil de risque retenu Équilibré"),
    },
    "bilan-patrimonial-munger.pdf": {
        "civilite": (1, "M.", "Client Monsieur Charlie MUNGER"),
        "date_naissance": (1, "1954-06-21", ""),
        "conjoint_date_naissance": (1, "1957-02-09", ""),
        "code_postal": (1, "33000", ""),
        "situation_familiale": (1, "Marié(e)", "Situation familiale Marié"),
        "regime_matrimonial": (1, "Séparation de biens", "Régime matrimonial Séparation de biens"),
        "nombre_enfants": (1, 3, "Nombre d'enfants 3"),
        "enfants_a_charge": (1, 0, "Enfants à charge 0"),
        "statut_professionnel": (1, "Retraité(e)", "Statut professionnel du client Retraité"),
        "conjoint_statut_professionnel": (
            1, "Retraité(e)", "Statut professionnel de la conjointe Retraitée"),
        "revenu_pensions": (1, 42000, "Pensions de retraite du client 42 000 €"),
        "revenu_pensions_conjoint": (1, 18000, "Pensions de retraite de la conjointe 18 000 €"),
        "patrimoine_immobilier": (2, 780000, "Patrimoine immobilier total 780 000 €"),
        "patrimoine_liquidites": (2, 60000, "Livrets et comptes 60 000 €"),
        "patrimoine_financier": (2, 640000, "Patrimoine financier total 640 000 €"),
        "dettes": (2, 45000, "Capital restant dû 45 000 €"),
    },
}

DOCUMENTS = {
    "avis-impot-buffett.pdf": avis_impot_buffett,
    "questionnaire-investisseur-graham.pdf": questionnaire_graham,
    "bilan-patrimonial-munger.pdf": bilan_munger,
}

# Ce que le conseiller a noté lui-même en plus du document.
_SAISIES: dict[str, dict[str, object]] = {
    "avis-impot-buffett.pdf": {
        "regime_matrimonial": "Communauté réduite aux acquêts",
        "nombre_enfants": 2,
        "enfant_1_date_naissance": "2010-03-08",
        "enfant_2_date_naissance": "2013-10-25",
        "statut_professionnel": "Salarié(e)",
        "conjoint_statut_professionnel": "Fonctionnaire",
        "patrimoine_financier": 145000,
        "patrimoine_liquidites": 32000,
        "patrimoine_immobilier": 610000,
        "dettes": 198000,
        "profil_risque": "dynamique",
        "horizon_placement_ans": 15,
    },
    "questionnaire-investisseur-graham.pdf": {"annee_revenus": 2025, "patrimoine_immobilier": 380000},
    "bilan-patrimonial-munger.pdf": {"annee_revenus": 2025, "profil_risque": "prudent"},
}

# Le patrimoine pièce par pièce, comme le conseiller le décrit. Les sommes redonnent les totaux de la fiche.
_DETAILS: dict[str, list[tuple[str, dict[str, object]]]] = {
    "avis-impot-buffett.pdf": [
        ("bien", {"usage": "Résidence principale", "nom": "Nantes", "valeur": 430000, "achat": "2016-06-30",
                  "prix_achat": 340000, "qui": "Les deux"}),
        ("bien", {"usage": "Location nue", "nom": "Angers", "valeur": 180000, "achat": "2019-04-12",
                  "prix_achat": 150000, "loyers": 10800, "charges": 3600, "qui": "Les deux"}),
        ("credit", {"objet": "Résidence principale", "capital": 138000, "taux": 1.6, "mensualite": 1350,
                    "fin": "2036-06-30", "assurance": 48, "quotite_client": 50, "quotite_conjoint": 50}),
        ("credit", {"objet": "Investissement locatif", "capital": 60000, "taux": 1.4, "mensualite": 620,
                    "fin": "2035-04-12", "assurance": 22, "quotite_client": 100}),
        ("contrat", {"type": "Livret A", "valeur": 22000, "qui": "Client"}),
        ("contrat", {"type": "Compte ou autre livret", "valeur": 10000, "qui": "Conjoint"}),
        ("contrat", {"type": "Assurance-vie", "valeur": 78000, "ouverture": "2018-11-20", "versements": 62000,
                     "qui": "Client", "clause": "À vérifier"}),
        ("contrat", {"type": "Compte-titres", "valeur": 35000, "versements": 27000, "qui": "Client"}),
    ],
    "questionnaire-investisseur-graham.pdf": [
        ("bien", {"usage": "Résidence principale", "nom": "Lyon", "valeur": 380000, "achat": "2011-09-15",
                  "prix_achat": 260000, "qui": "Client"}),
        ("contrat", {"type": "Livret A", "valeur": 20000, "qui": "Client"}),
        ("contrat", {"type": "Compte ou autre livret", "valeur": 25000, "qui": "Client"}),
        ("contrat", {"type": "Assurance-vie", "valeur": 140000, "ouverture": "2009-03-02", "versements": 95000,
                     "qui": "Client", "clause": "Conjoint, puis enfants"}),
        ("contrat", {"type": "PER", "valeur": 60000, "ouverture": "2020-12-01", "versements": 50000,
                     "qui": "Client", "clause": "Enfants"}),
        ("contrat", {"type": "Compte-titres", "valeur": 65000, "versements": 48000, "qui": "Client"}),
    ],
    "bilan-patrimonial-munger.pdf": [
        ("bien", {"usage": "Résidence principale", "nom": "Bordeaux", "valeur": 520000, "achat": "1994-05-20",
                  "prix_achat": 160000, "qui": "Les deux"}),
        ("bien", {"usage": "Résidence secondaire", "nom": "Arcachon", "valeur": 260000, "achat": "2008-07-10",
                  "prix_achat": 190000, "qui": "Client"}),
        ("credit", {"objet": "Autre", "capital": 45000, "taux": 2.1, "mensualite": 980, "fin": "2030-11-05"}),
        ("contrat", {"type": "Livret A", "valeur": 22000, "qui": "Client"}),
        ("contrat", {"type": "Compte ou autre livret", "valeur": 38000, "qui": "Conjoint"}),
        ("contrat", {"type": "Assurance-vie", "valeur": 320000, "ouverture": "2004-02-16", "versements": 210000,
                     "qui": "Client", "clause": "Conjoint, puis enfants"}),
        ("contrat", {"type": "Assurance-vie", "valeur": 160000, "ouverture": "2012-10-08", "versements": 120000,
                     "qui": "Conjoint", "clause": "Enfants"}),
        ("contrat", {"type": "Compte-titres", "valeur": 100000, "versements": 70000, "qui": "Client"}),
        ("donation", {"date": "2012-12-20", "montant": 50000, "qui": "Client"}),
    ],
}

_OBJECTIFS = {
    "avis-impot-buffett.pdf": ["impots", "epargner", "proteger"],
    "questionnaire-investisseur-graham.pdf": ["retraite", "impots"],
    "bilan-patrimonial-munger.pdf": ["transmettre", "revenus"],
}


def _identifiant(texte: str) -> str:
    return hashlib.sha256(texte.encode()).hexdigest()[:32]


def fiche(document: str) -> dict:
    """La fiche du client de ce document, dans la forme que l'API enregistre."""
    prenom, nom = next(p for p in PERSONNAGES if p[1].lower() in document)
    champs = {
        cle: {"valeur": valeur, "statut": "validee", "source": f"{document}, page {page}"}
        for cle, (page, valeur, _) in LECTURES[document].items()
    }
    champs |= {
        cle: {"valeur": valeur, "statut": "saisie", "source": None}
        for cle, valeur in _SAISIES[document].items()
    }
    elements = [{"id": _identifiant(f"exemple {nom} {rang}"), "genre": genre, "valeurs": valeurs}
                for rang, (genre, valeurs) in enumerate(_DETAILS[document])]
    return {"id": _identifiant(f"exemple {prenom} {nom}"), "nom": nom, "prenom": prenom, "champs": champs,
            "elements": elements, "objectifs": _OBJECTIFS[document]}


def fichiers() -> dict[str, bytes]:
    """Le contenu du dossier `exemples/` : chemin relatif -> octets."""
    sortie = {}
    for document, fabriquer in DOCUMENTS.items():
        f = fiche(document)
        sortie[f"documents/{document}"] = fabriquer()
        sortie[f"clients/{f['prenom']}-{f['nom']}.json".lower()] = (
            json.dumps(f, ensure_ascii=False, indent=2) + "\n").encode()
    return sortie


def main() -> None:
    for chemin, octets in fichiers().items():
        cible = DOSSIER / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_bytes(octets)
        print(f"exemples/{chemin}")


if __name__ == "__main__":
    main()
