"""Garde de confidentialite : noms interdits, secrets, typographie.

Usage : python outils/garde_confidentialite.py [chemin] [--interdits FICHIER]
                                                [--indexes] [--message FICHIER]
Code de sortie 0 si rien, 1 sinon ; une ligne `fichier:ligne: motif` par trouvaille
(ligne 0 : le nom du fichier lui-meme).

Liste des mots interdits : un mot ou groupe de mots par ligne. Une entree d'au moins six
lettres est cherchee comme sous-chaine (attrape pseudos, camelCase, suffixes `_key`) ;
une entree plus courte, ou prefixee par `=`, n'est cherchee qu'en mot entier (lettres
seulement : `_` et chiffres collent au mot). Les groupes de mots matchent avec tiret,
tiret bas, espaces multiples, rien, ou un retour a la ligne entre les mots.
"""
from __future__ import annotations

import argparse
import bisect
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import NamedTuple

DOSSIERS_IGNORES = {
    ".git", "node_modules", ".venv", ".next", "__pycache__", ".pytest_cache", ".superpowers",
}
DOSSIERS_IGNORES_RELATIFS = {("docs", "superpowers")}
LISTE_PAR_DEFAUT = Path(__file__).with_name("mots_interdits.txt")
SEUIL_SOUS_CHAINE = 6
SEPARATEURS = r"[\s_\-]*"

# Les motifs sont decoupes pour que ce fichier ne se signale pas lui-meme.
_NOMS_CLE = r"(?:api[_-]?key|apikey|secret|token|passw(?:or)?d|private[_-]?key)"
CLE_AFFECTEE = re.compile(
    r"(?i)" + _NOMS_CLE + r"[\w-]{0,40}[\"']?\s*[:=]\s*"
    r"(?:\"(?P<q>[^\"\s]{12,})\"|'(?P<s>[^'\s]{12,})'|(?P<n>[A-Za-z0-9_\-+/=]{12,}))"
)
PREFIXES_SECRETS = re.compile(
    r"\bsk-[A-Za-z0-9_-]{20,}"
    r"|\bgh[pousr]" r"_[A-Za-z0-9]{20,}"
    r"|\bgithub_pat" r"_[A-Za-z0-9_]{20,}"
    r"|\bAK" r"IA[0-9A-Z]{16}\b"
    r"|\bxox[baprs]" r"-[A-Za-z0-9-]{10,}"
    r"|\bey" r"J[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]*"
    r"|-----BEGIN " r"[A-Z ]*PRIVATE KEY-----"
)
# U+2014 tiret cadratin, U+2013 tiret demi-cadratin, U+00B7 point median.
TYPOGRAPHIE = re.compile("[\u2014\u2013\u00b7]")


class Trouvaille(NamedTuple):
    fichier: str
    ligne: int
    motif: str


def _normaliser(texte: str) -> str:
    sans_accents = "".join(
        c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c)
    )
    return sans_accents.casefold()


def _compiler(entree: str):
    """(mot, motif sur texte normalise, motif camelCase sur texte brut ou None) ; None si vide."""
    mot_entier_force = entree.startswith("=")
    brut = entree.lstrip("=").strip()
    n = _normaliser(brut)
    jetons = [t for t in re.split(r"[\s_\-]+", n) if t]
    if not any(c.isalnum() for c in n) or not jetons:
        return None
    corps = SEPARATEURS.join(re.escape(t) for t in jetons)
    lettres = sum(c.isalpha() for c in n)
    camel = None
    if mot_entier_force or lettres < SEUIL_SOUS_CHAINE:
        lettre = r"[^\W\d_]"
        if re.match(lettre, jetons[0][0]):
            corps = rf"(?<!{lettre})" + corps
        if re.match(lettre, jetons[-1][-1]):
            corps += rf"(?!{lettre})"
        if brut.isalpha() and brut.isupper() and len(brut) >= 2:
            # Sigle en majuscules : la casse marque la frontiere dans XYZClient, getXYZ.
            camel = re.compile(
                r"(?:(?<![A-Za-z])|(?<=[a-z]))" + re.escape(brut) + r"(?:(?![A-Za-z])|(?=[A-Z][a-z]))"
            )
    return brut, re.compile(corps), camel


def _compiler_tous(entrees: list[str]) -> list:
    return [m for m in (_compiler(e) for e in entrees) if m is not None]


def charger_interdits(chemin: Path) -> list[str] | None:
    """Les entrees de la liste, ou None si elle est absente (poste sans la liste)."""
    if not chemin.is_file():
        return None
    lignes = (l.strip() for l in chemin.read_text(encoding="utf-8").splitlines())
    return [l for l in lignes if l and not l.startswith("#")]


def _valeur_secrete(m: re.Match) -> bool:
    valeur = m.group("q") or m.group("s") or m.group("n")
    return any(c.isdigit() for c in valeur)


def _nom_de_fichier_secret(relatif: str) -> bool:
    nom = relatif.rsplit("/", 1)[-1].lower()
    if nom.startswith(".env"):
        return not nom.endswith((".example", ".sample", ".template"))
    return nom.endswith((".pem", ".key"))


def _scanner_texte(relatif: str, texte: str, motifs: list) -> list[Trouvaille]:
    trouvailles: list[Trouvaille] = []
    lignes = texte.splitlines()
    for numero, ligne in enumerate(lignes, start=1):
        if PREFIXES_SECRETS.search(ligne) or any(
            _valeur_secrete(m) for m in CLE_AFFECTEE.finditer(ligne)
        ):
            trouvailles.append(Trouvaille(relatif, numero, "secret"))
        if TYPOGRAPHIE.search(ligne):
            trouvailles.append(Trouvaille(relatif, numero, "typographie"))
    normalisees = [_normaliser(l) for l in lignes]
    debuts, position = [], 0
    for l in normalisees:
        debuts.append(position)
        position += len(l) + 1
    plat = "\n".join(normalisees)
    for mot, motif, camel in motifs:
        for m in motif.finditer(plat):
            numero = bisect.bisect_right(debuts, m.start())
            trouvailles.append(Trouvaille(relatif, numero, mot))
        if camel:
            for numero, ligne in enumerate(lignes, start=1):
                if camel.search(ligne):
                    trouvailles.append(Trouvaille(relatif, numero, mot))
    return trouvailles


def _decoder(donnees: bytes) -> list[str]:
    """Decodages plausibles (utf-8, utf-16 avec ou sans BOM, latin-1) ; [] pour un binaire."""
    if donnees.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return [donnees.decode("utf-16")]
        except UnicodeDecodeError:
            return []
    if b"\x00" in donnees:
        textes = []
        for codec in ("utf-16-le", "utf-16-be"):
            try:
                texte = donnees.decode(codec)
            except UnicodeDecodeError:
                continue
            if "\x00" not in texte:
                textes.append(texte)
        return textes
    try:
        return [donnees.decode("utf-8")]
    except UnicodeDecodeError:
        return [donnees.decode("latin-1")]


class ErreurGit(RuntimeError):
    """git a echoue : en mode indexes, la garde ne doit jamais conclure « rien »."""


def _git(racine: Path, *args: str) -> bytes | None:
    try:
        r = subprocess.run(["git", *args], cwd=racine, capture_output=True, check=False)
    except OSError as e:
        raise ErreurGit(f"git introuvable ou inutilisable ({e})") from e
    return r.stdout if r.returncode == 0 else None


def _noms(sortie: bytes) -> list[str]:
    return [n for n in sortie.decode("utf-8", "replace").split("\0") if n]


def _sources(racine: Path, indexes: bool):
    """Couples (chemin relatif, octets) a scanner."""
    if indexes:
        sortie = _git(racine, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
        if sortie is None:
            raise ErreurGit("git diff --cached a echoue (hors depot git ?)")
        for nom in _noms(sortie):
            blob = _git(racine, "show", f":{nom}")
            if blob is None:
                raise ErreurGit(f"git show a echoue pour {nom}")
            yield nom, blob
        return
    sortie = None
    if (racine / ".git").exists():
        sortie = _git(racine, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if sortie is not None:
        # Source git : seul `.git` est exclu, un fichier suivi de force reste verifie.
        chemins = [n for n in _noms(sortie) if n.split("/")[0] != ".git"]
    else:
        chemins = []
        for c in sorted(racine.rglob("*")):
            parties = c.relative_to(racine).parts
            if any(p in DOSSIERS_IGNORES for p in parties[:-1]):
                continue
            if any(parties[: len(r)] == r for r in DOSSIERS_IGNORES_RELATIFS):
                continue
            chemins.append("/".join(parties))
    for nom in sorted(chemins):
        chemin = racine / nom
        if chemin.is_file():
            try:
                yield nom, chemin.read_bytes()
            except OSError:
                continue


def scanner(
    racine: Path,
    interdits: list[str],
    indexes: bool = False,
    ignores: list[str] | None = None,
) -> list[Trouvaille]:
    """Scanne `racine`. En mode `indexes`, les blobs indexes (pas le disque).

    Les binaires non lus sont ajoutes a `ignores` s'il est fourni."""
    racine = Path(racine)
    motifs = _compiler_tous(interdits)
    trouvailles: list[Trouvaille] = []
    for relatif, donnees in _sources(racine, indexes):
        if _nom_de_fichier_secret(relatif):
            trouvailles.append(Trouvaille(relatif, 0, "fichier secret"))
        chemin_norm = _normaliser(relatif)
        for mot, motif, camel in motifs:
            if motif.search(chemin_norm) or (camel and camel.search(relatif)):
                trouvailles.append(Trouvaille(relatif, 0, mot))
        textes = _decoder(donnees)
        if not textes:
            if ignores is not None:
                ignores.append(relatif)
            continue
        for texte in textes:
            trouvailles += _scanner_texte(relatif, texte, motifs)
    return list(dict.fromkeys(trouvailles))


def scanner_message(texte: str, interdits: list[str]) -> list[Trouvaille]:
    """Scanne un message de commit (les lignes `#` de git sont ignorees)."""
    motifs = _compiler_tous(interdits)
    gardees = "\n".join(l for l in texte.splitlines() if not l.startswith("#"))
    return list(dict.fromkeys(_scanner_texte("message de commit", gardees, motifs)))


def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(description=__doc__)
    parseur.add_argument("chemin", nargs="?", default=str(Path(__file__).resolve().parent.parent))
    parseur.add_argument("--interdits", default=str(LISTE_PAR_DEFAUT))
    parseur.add_argument("--indexes", action="store_true", help="contenu indexe seulement")
    parseur.add_argument("--message", help="fichier contenant un message de commit")
    args = parseur.parse_args(argv)

    interdits = charger_interdits(Path(args.interdits))
    if interdits is None:
        print(
            "garde: mots_interdits.txt absent, noms interdits non verifies "
            "(secrets et typographie controles)",
            file=sys.stderr,
        )
        interdits = []
    if args.message:
        texte = Path(args.message).read_text(encoding="utf-8", errors="replace")
        trouvailles = scanner_message(texte, interdits)
    else:
        ignores: list[str] = []
        try:
            trouvailles = scanner(Path(args.chemin).resolve(), interdits, args.indexes, ignores)
        except ErreurGit as e:
            print(f"garde: ERREUR git, controle impossible: {e}", file=sys.stderr)
            return 2
        for nom in ignores:
            print(f"garde: binaire non lu, a verifier a la main: {nom}", file=sys.stderr)
    for t in trouvailles:
        print(f"{t.fichier}:{t.ligne}: {t.motif}")
    return 1 if trouvailles else 0


if __name__ == "__main__":
    sys.exit(main())
