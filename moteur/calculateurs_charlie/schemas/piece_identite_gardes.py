"""Contrôles de plausibilité d'une pièce d'identité lue."""

from __future__ import annotations

import re
import unicodedata

_LONGUEUR_MIN_SUITE = 6

_PREFIXE_PUIS_CHIFFRES = re.compile(r"^[A-Z]{0,3}(\d+)$")


def _numero_nu(numero: str | None) -> str:
    """Le numero sans ses separateurs de lisibilite, en capitales."""
    return re.sub(r"[\s.\-_/]", "", numero or "").upper()


def _suite(chiffres: str) -> bool:
    """Chaque chiffre suit le precedent, en montant ou en descendant (0 apres 9)."""
    pas = {(int(b) - int(a)) % 10 for a, b in zip(chiffres, chiffres[1:])}
    return pas in ({1}, {9})


def numero_d_exemple(numero: str | None) -> bool:
    """Le numéro est-il un exemple : une suite de chiffres, avec ou sans préfixe (« 123456789 ») ?
    """
    nu = _numero_nu(numero)
    if not nu:
        return False
    trouve = _PREFIXE_PUIS_CHIFFRES.match(nu)
    if trouve is None:
        return False
    chiffres = trouve.group(1)
    if len(chiffres) < _LONGUEUR_MIN_SUITE:
        return False
    return _suite(chiffres)


def piece_francaise(type_piece: str | None, nationalite: str | None) -> bool:
    """Une carte d'identite ou un passeport dont le titulaire est francais."""
    return (type_piece or "").casefold() in ("cni", "passeport") and _francaise(nationalite) is True


def _francaise(nationalite: str | None) -> bool | None:
    """Vrai / faux / None quand la piece ne dit pas sa nationalite."""
    brut = (nationalite or "").strip()
    if not brut:
        return None
    nu = unicodedata.normalize("NFKD", brut).encode("ascii", "ignore").decode().casefold()
    return nu.startswith("francais") or nu in ("fra", "fr", "france")


_MOTS_DE_LIBELLE = re.compile(
    r"\bautorit|\bauthorit|\bdomicile\b|\baddress\b|\bnationalit|\bsurname\b"
    r"|\bgiven names\b|\bdate of\b|\bdate de\b|\bsignature\b|\breservee?s?\b|\breserved\b"
    r"|\binstanties\b|\bopmerkingen\b|\bvermerke\b|\bpassport no\b|\bpage\b",
)
_FRAGMENT_DE_RUBRIQUE = re.compile(r"^\s*[/|(]")


def _sans_accents_minuscules(valeur: str) -> str:
    nu = unicodedata.normalize("NFKD", valeur).encode("ascii", "ignore").decode()
    return " ".join(nu.casefold().split())


def autorite_qui_n_en_est_pas_une(valeur: str | None) -> bool:
    """La case « autorité de délivrance » porte-t-elle autre chose qu'une autorité ?"""
    if not valeur or not valeur.strip():
        return False
    nu = _sans_accents_minuscules(valeur)
    if _FRAGMENT_DE_RUBRIQUE.search(nu) or _MOTS_DE_LIBELLE.search(nu):
        return True
    return not re.search(r"[a-z]{3,}", nu)


def adresse_plausible(valeur: str | None) -> bool:
    """La case « adresse » porte-t-elle une adresse ?"""
    if not valeur or not valeur.strip():
        return True
    nu = _sans_accents_minuscules(valeur)
    if _FRAGMENT_DE_RUBRIQUE.search(nu) or _MOTS_DE_LIBELLE.search(nu):
        return False
    return bool(re.search(r"\d", nu)) and bool(re.search(r"[a-z]{3,}", nu))
