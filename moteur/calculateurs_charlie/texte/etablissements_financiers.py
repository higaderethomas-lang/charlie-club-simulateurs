"""Les établissements financiers français et leurs noms."""

from __future__ import annotations

import re

from calculateurs_charlie.texte.normalisation import sans_accents

ETABLISSEMENTS: tuple[tuple[str, ...], ...] = (
    ("BNP Paribas", "BNP", "BNPP", "Banque Nationale de Paris", "Hello bank!", "Hello bank", "Hellobank"),
    ("Crédit Agricole", "CA", "CRCA", "Caisse régionale de Crédit Agricole", "Crédit Agricole mutuel"),
    ("LCL", "Le Crédit Lyonnais", "Crédit Lyonnais"),
    ("BforBank", "B for Bank"),
    ("Société Générale", "SG", "Socgen", "Société Générale SA"),
    ("BoursoBank", "Boursorama", "Boursorama Banque", "Bourso"),
    ("Banque Populaire", "BP", "BRED", "BRED Banque Populaire", "Banques Populaires"),
    ("Caisse d'Épargne", "CE", "Caisse d'Épargne et de Prévoyance", "CEPAC", "Caisses d'Épargne"),
    ("Crédit Mutuel", "CM", "CMB", "Crédit Mutuel de Bretagne", "CMNE", "Crédit Mutuel Nord Europe",
     "CMSO", "Crédit Mutuel Arkéa", "Arkéa"),
    ("CIC", "Crédit Industriel et Commercial", "Crédit Industriel et Commercial (CIC)"),
    ("Monabanq",),
    ("Fortuneo", "Fortuneo Banque"),
    ("La Banque Postale", "Banque Postale", "LBP", "La Poste"),
    ("HSBC", "HSBC France", "HSBC Continental Europe", "CCF", "Crédit Commercial de France"),
    ("AXA Banque", "Axa Banque"),
    ("Banque Palatine", "Palatine"),
    ("Crédit Coopératif",),
    ("Milleis Banque", "Milleis", "Barclays France"),
    ("Banque Transatlantique", "Transatlantique"),
    ("Natixis", "Natixis Interépargne", "Natixis IM"),
    ("Neuflize OBC", "Neuflize"),
    ("Rothschild & Co", "Rothschild Martin Maurel", "Martin Maurel"),
    ("Oddo BHF", "Oddo"),
    ("Banque de France", "BDF"),
    ("Qonto",),
    ("Revolut",),
    ("N26",),
    ("Predica", "Crédit Agricole Assurances", "CAA"),
    ("Spirica",),
    ("Sogécap", "Sogecap", "Société Générale Assurances"),
    ("Cardif", "BNP Paribas Cardif", "Cardif Assurance Vie"),
    ("Suravenir",),
    ("ACM Vie", "Assurances du Crédit Mutuel", "ACM", "ACMN", "ACMN Vie"),
    ("CNP Assurances", "CNP", "Caisse Nationale de Prévoyance"),
    ("Generali Vie", "Generali", "Generali France"),
    ("AXA", "AXA France", "AXA France Vie", "AXA Assurances"),
    ("Allianz", "Allianz Vie", "Allianz France"),
    ("Abeille Assurances", "Abeille Vie", "Aviva", "Aviva Vie", "Aviva France"),
    ("AG2R La Mondiale", "AG2R", "La Mondiale"),
    ("Swiss Life", "SwissLife", "Swiss Life France"),
    ("BPCE Vie", "BPCE Assurances", "Natixis Assurances"),
    ("Groupama Gan Vie", "Groupama", "Gan", "Gan Assurances"),
    ("MMA", "Mutuelles du Mans Assurances"),
    ("MAAF", "MAAF Assurances"),
    ("GMF", "Garantie Mutuelle des Fonctionnaires"),
    ("MACIF", "Macif"),
    ("MAIF", "Maif"),
    ("Matmut",),
    ("Apicil",),
    ("Malakoff Humanis",),
    ("Harmonie Mutuelle",),
)


def _cle(nom) -> str:
    texte = sans_accents(str(nom or "")).replace("&", " et ")
    return " ".join(re.sub(r"[\W_]+", " ", texte).split())


_PAR_NOM: dict[str, int] = {}
for _rang, _noms in enumerate(ETABLISSEMENTS):
    for _nom in _noms:
        _PAR_NOM[_cle(_nom)] = _rang
_MAX_MOTS = max(len(c.split()) for c in _PAR_NOM)


def etablissement(nom) -> int | None:
    """L'établissement que le nom désigne (son rang dans la table), ou None."""
    cle = _cle(nom)
    if not cle:
        return None
    if cle in _PAR_NOM:
        return _PAR_NOM[cle]
    mots = cle.split()
    for taille in range(min(len(mots), _MAX_MOTS), 0, -1):
        for debut in range(len(mots) - taille + 1):
            morceau = " ".join(mots[debut:debut + taille])
            if morceau in _PAR_NOM and (taille > 1 or len(morceau) > 2):
                return _PAR_NOM[morceau]
    return None


def meme_etablissement(a, b) -> bool:
    """Deux écritures désignent-elles le même établissement de la table ?"""
    ea, eb = etablissement(a), etablissement(b)
    return ea is not None and ea == eb
