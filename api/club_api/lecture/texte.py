"""Le texte d'un document, page par page.

Seuls les PDF qui contiennent du texte et les fichiers .txt se lisent. Une photo ou un scan n'est
qu'une image : il n'y a rien à vérifier dedans, donc rien à proposer.
"""

from __future__ import annotations

import io
import logging
import re
import zlib

import pdfplumber
from pdfminer.ascii85 import ascii85decode, asciihexdecode
from pdfminer.pdfdevice import PDFTextDevice
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
from pdfminer.pdfinterp import PDFPageInterpreter
from pdfminer.pdftypes import stream_value
from pdfminer.psparser import literal_name
from pdfplumber.utils import cluster_objects

# En mode détaillé, pdfminer écrit le contenu du document dans le journal.
logging.getLogger("pdfminer").setLevel(logging.WARNING)

TAILLE_MAX = 20 * 1024 * 1024
PAGES_MAX = 200
# Un PDF est compressé : un fichier minuscule peut remplir la mémoire une fois ouvert.
FLUX_MAX = 10 * 1024 * 1024
FLUX_TOTAL_MAX = 100 * 1024 * 1024
CONTENU_PAR_PAGE = 3 * 1024 * 1024
LETTRES_PAR_PAGE = 50_000
TRAITS_PAR_PAGE = 50_000

SANS_TEXTE = "Document sans texte lisible"
TROP_LOURD = "Document trop lourd : 20 Mo au plus"
TROP_DENSE = "PDF trop lourd une fois ouvert : envoyez seulement les pages utiles"
PROTEGE = "PDF protégé par un mot de passe : enregistrez une copie sans protection"
ABIME = "PDF illisible : le fichier est abîmé ou incomplet"
FORMAT = "Format non pris en charge : envoyez un PDF avec du texte ou un fichier .txt"

_IMAGES = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"II*\0", b"MM\0*", b"BM", b"RIFF")
_EXTENSIONS_D_IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".tif", ".tiff", ".bmp", ".webp", ".heic")
# Un caractère que le PDF ne sait pas traduire en lettre.
_CARACTERE_INCONNU = re.compile(r"\(cid:[0-9]+\)")


class DocumentRefuse(ValueError):
    """Le document ne peut pas être lu. `motif` se montre tel quel."""

    def __init__(self, motif: str):
        super().__init__(motif)
        self.motif = motif


def texte_du_document(octets: bytes, nom: str, *, limite: int | None = None) -> list[str]:
    """Une chaîne par page, ou `[]` si rien n'est lisible.

    Une page sans texte reste une chaîne vide : la numérotation des pages ne bouge pas. La lecture
    s'arrête à la page qui dépasse `limite` caractères au total : les suivantes restent vides.
    """
    if len(octets) > TAILLE_MAX:
        raise DocumentRefuse(TROP_LOURD)
    nom = nom.lower()
    if b"%PDF-" in octets[:1024]:
        pages = _pages_du_pdf(octets, limite)
    elif not octets.strip() or octets.startswith(_IMAGES) or nom.endswith(_EXTENSIONS_D_IMAGES):
        return []
    elif nom.endswith(".txt"):
        pages = [_texte_brut(octets)]
    else:
        raise DocumentRefuse(ABIME if nom.endswith(".pdf") else FORMAT)
    pages = [_CARACTERE_INCONNU.sub("", p).encode("utf-8", "replace").decode() for p in pages]
    return pages if any(p.strip() for p in pages) else []


def _texte_brut(octets: bytes) -> str:
    if octets.startswith((b"\xff\xfe", b"\xfe\xff")):
        return octets.decode("utf-16", "replace")
    if b"\0" in octets:
        raise DocumentRefuse(FORMAT)
    try:
        return octets.decode("utf-8-sig")
    except UnicodeDecodeError:
        return octets.decode("cp1252", "replace")


def _pages_du_pdf(octets: bytes, limite: int | None) -> list[str]:
    motif = ABIME
    try:
        _refuser_ce_qui_gonfle(octets)
        with pdfplumber.open(io.BytesIO(octets)) as pdf:
            nombre = len(pdf.pages)
            if 0 < nombre <= PAGES_MAX:
                pages, total = [""] * nombre, 0
                for i, page in enumerate(pdf.pages):
                    _Compteur.verifier(page)
                    pages[i] = _texte_de_la_page(page)
                    page.close()  # libère la mémoire de la page
                    total += len(pages[i])
                    if limite is not None and total > limite:
                        break
                return pages
            if nombre:
                motif = f"Document de {nombre} pages : {PAGES_MAX} au plus"
    except Exception as e:  # un PDF abîmé peut faire échouer la bibliothèque de mille façons
        causes = (e, *e.args)
        if any(isinstance(c, (PDFPasswordIncorrect, PDFEncryptionError)) for c in causes):
            motif = PROTEGE
        elif isinstance(e, DocumentRefuse):
            motif = e.motif
    raise DocumentRefuse(motif)


def _refuser_ce_qui_gonfle(octets: bytes) -> None:
    """Décompresse chaque flux par petits morceaux, sans rien garder, et s'arrête à la limite."""
    total = 0
    for m in re.finditer(rb"(?<!end)stream\r?\n", octets):
        # Une image ne se décompresse pas pour lire du texte.
        description = octets[max(0, m.start() - 1000):m.start()].rpartition(b" obj")[2]
        if re.search(rb"/Subtype\s*/Image", description):
            continue
        filtres = [f.decode() for f in re.findall(
            rb"/(FlateDecode|Fl|ASCII85Decode|A85|ASCIIHexDecode|AHx)\b", description)]
        if filtres[:1] in (["FlateDecode"], ["Fl"]) and len(filtres) == 1:
            taille = _taille_decompressee(octets, m.end())
        else:
            fin = octets.find(b"endstream", m.end())
            taille = _taille_du_flux(octets[m.end():fin if fin > 0 else None], filtres)
        total += taille
        if taille > FLUX_MAX or total > FLUX_TOTAL_MAX:
            raise DocumentRefuse(TROP_DENSE)


def _taille_du_flux(brut: bytes, filtres: list[str]) -> int:
    """La taille d'un flux une fois ouvert, y compris s'il est écrit en texte (ASCII85, hexadécimal)."""
    # Compressé deux fois, un flux cache sa vraie taille : aucun logiciel courant ne le fait.
    if sum(f in ("FlateDecode", "Fl") for f in filtres) > 1:
        raise DocumentRefuse(TROP_DENSE)
    try:
        for filtre in filtres:
            if filtre in ("ASCII85Decode", "A85"):
                brut = ascii85decode(brut)
            elif filtre in ("ASCIIHexDecode", "AHx"):
                brut = asciihexdecode(brut)
            elif filtre in ("FlateDecode", "Fl"):
                return _taille_decompressee(brut, 0)
    except ValueError:
        pass  # abîmé ou chiffré : l'ouverture du document dira lequel
    return len(brut)


def _taille_decompressee(octets: bytes, debut: int) -> int:
    flux, taille = zlib.decompressobj(), 0
    try:
        for i in range(debut, len(octets), 65536):
            morceau = octets[i:i + 65536]
            while morceau and not flux.eof and taille <= FLUX_MAX:
                taille += len(flux.decompress(morceau, 1024 * 1024))
                morceau = flux.unconsumed_tail
            if flux.eof or taille > FLUX_MAX:
                break
    except zlib.error:
        pass  # pas un flux compressé, ou abîmé : ce qui précède compte
    return taille


class _Compteur(PDFTextDevice):
    """Parcourt une page sans rien garder, pour la refuser avant de la charger en mémoire."""

    lettres = traits = 0

    @classmethod
    def verifier(cls, page) -> None:
        # Une page peut se dire « image » pour échapper à la première mesure.
        for c in page.page_obj.contents:
            flux = stream_value(c)
            if flux.rawdata is not None and _taille_du_flux(
                    flux.rawdata, [literal_name(f) for f, _ in flux.get_filters()]) > FLUX_MAX:
                raise DocumentRefuse(TROP_DENSE)
        if sum(len(stream_value(c).get_data()) for c in page.page_obj.contents) > CONTENU_PAR_PAGE:
            raise DocumentRefuse(TROP_DENSE)
        compteur = cls(page.pdf.rsrcmgr)
        PDFPageInterpreter(page.pdf.rsrcmgr, compteur).process_page(page.page_obj)

    def render_char(self, matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate) -> float:
        self.lettres += 1
        if self.lettres > LETTRES_PAR_PAGE:
            raise DocumentRefuse(TROP_DENSE)
        return 0

    def begin_figure(self, name, bbox, matrix) -> None:
        # Une figure peut en appeler d'autres, qui en appellent d'autres.
        self.paint_path(None, False, False, False, [])

    def paint_path(self, graphicstate, stroke, fill, evenodd, path) -> None:
        self.traits += 1 + len(path)
        if self.traits > TRAITS_PAR_PAGE:
            raise DocumentRefuse(TROP_DENSE)


def _texte_de_la_page(page) -> str:
    """Le texte ligne par ligne, avec une tabulation là où le PDF laisse un blanc de colonne.

    Sans elle, « 45 000 » et « 120 000 » côte à côte se liraient comme un seul nombre. À l'inverse,
    une espace étroite entre deux groupes de chiffres devient insécable : c'est un même nombre.
    """
    lignes = []
    mots = page.extract_words(extra_attrs=["size"])
    for ligne in cluster_objects(mots, "doctop", 3):
        ligne = sorted(ligne, key=lambda m: m["x0"])
        morceaux = [ligne[0]["text"]]
        for avant, mot in zip(ligne, ligne[1:]):
            # Une espace mesure un quart de la taille des lettres, et 0,6 en chasse fixe.
            blanc = (mot["x0"] - avant["x1"]) / (mot["size"] or 1)
            milliers = avant["text"][-1].isdigit() and re.match(r"[0-9]{3}(?![0-9])", mot["text"])
            espace = "\u00a0" if milliers and blanc < 0.4 else " "
            morceaux += ["\t" if blanc > 0.7 else espace, mot["text"]]
        lignes.append("".join(morceaux))
    return "\n".join(lignes)
