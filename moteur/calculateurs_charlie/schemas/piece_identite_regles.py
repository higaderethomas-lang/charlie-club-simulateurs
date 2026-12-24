"""Jusqu'à quand une pièce d'identité est-elle valable ?"""

from __future__ import annotations

from datetime import date, timedelta

from calculateurs_charlie.schemas.commun import SOURCES_SANS_PIECE, STATUT_LIGNE_A_CONFIRMER
from calculateurs_charlie.texte.formats_fr import date_de_fiche

FENETRE_PROROGATION_CNI = (date(2004, 1, 2), date(2013, 12, 31))
ANNEES_PROROGATION_CNI = 5

TYPE_CNI = "cni"


def _plus_annees(jour: date, annees: int) -> date:
    try:
        return jour.replace(year=jour.year + annees)
    except ValueError:
        return jour.replace(month=2, day=28, year=jour.year + annees)


def expiration_opposable(piece, naissance=None) -> date | None:
    """La date à laquelle la pièce cesse réellement d'être valable."""
    imprimee = date_de_fiche(getattr(piece, "date_expiration", None))
    if imprimee is None:
        return None
    if (getattr(piece, "type", None) or "").casefold() != TYPE_CNI:
        return imprimee
    delivree = date_de_fiche(getattr(piece, "date_delivrance", None))
    if delivree is None:
        return imprimee
    if not (FENETRE_PROROGATION_CNI[0] <= delivree <= FENETRE_PROROGATION_CNI[1]):
        return imprimee
    if _majeur_le(_jour(naissance), delivree) is False:
        return imprimee
    return _plus_annees(imprimee, ANNEES_PROROGATION_CNI)


def _jour(naissance) -> date | None:
    """Une date de naissance donnee en date ou en texte, ou None."""
    if naissance is None or isinstance(naissance, date):
        return naissance
    return date_de_fiche(str(naissance))


def _justifiee(piece) -> bool:
    """La pièce vient-elle d'un document, et non d'un champ recopié ?"""
    source = getattr(piece, "source", None)
    if source is None:
        return True
    return (getattr(source, "document_id", None) or "") not in SOURCES_SANS_PIECE


def numero_refuse(piece) -> bool:
    """La lecture de cette piece a-t-elle rendu un numero d'exemple, vide depuis ?"""
    return (
        getattr(piece, "statut", None) == STATUT_LIGNE_A_CONFIRMER
        and not getattr(piece, "numero", None)
    )


def _aujourd_hui() -> date:
    """La date du jour, pour ordonner des pièces entre elles."""
    from calculateurs_charlie.horloge import aujourd_hui

    return aujourd_hui()


DEBUT_CNI_FORMAT_CARTE = date(2021, 8, 2)
TYPE_PASSEPORT = "passeport"


def _plus_duree(delivree: date, annees: int) -> date:
    return _plus_annees(delivree, annees) - timedelta(days=1)


def bornes_d_expiration(piece) -> tuple[date, date] | None:
    """Les bornes de l'expiration d'après la durée légale, quand seule la délivrance se lit ; None
    sinon.
    """
    delivree = date_de_fiche(getattr(piece, "date_delivrance", None))
    if delivree is None:
        return None
    type_ = (getattr(piece, "type", None) or "").casefold()
    if type_ == TYPE_CNI:
        if delivree < FENETRE_PROROGATION_CNI[0] or delivree >= DEBUT_CNI_FORMAT_CARTE:
            duree_min, duree_max = 10, 10
        else:
            duree_min, duree_max = 10, 15
    elif type_ == TYPE_PASSEPORT:
        duree_min, duree_max = 5, 10
    else:
        return None
    return _plus_duree(delivree, duree_min), _plus_duree(delivree, duree_max)


EXPIREE, INCONNUE, VALABLE = 0, 1, 2


def niveau_de_validite(piece, aujourd_hui: date, naissance=None) -> int:
    """Valable, inconnue ou expirée."""
    expire, _ = expiration_connue(piece, naissance)
    if expire is not None:
        return VALABLE if expire > aujourd_hui else EXPIREE
    bornes = bornes_d_expiration(piece)
    if bornes is None:
        return INCONNUE
    au_plus_tot, au_plus_tard = bornes
    if au_plus_tot > aujourd_hui:
        return VALABLE
    if au_plus_tard <= aujourd_hui:
        return EXPIREE
    return INCONNUE


def _vide(piece) -> bool:
    """Ni numero, ni date lisible : on ne sait rien de cette piece."""
    return not getattr(piece, "numero", None) and (
        date_de_fiche(getattr(piece, "date_delivrance", None)) is None
        and date_de_fiche(getattr(piece, "date_expiration", None)) is None
    )


def _rang_du_statut(piece) -> int:
    """Une saisie passe devant une lecture, une lecture devant une lecture à confirmer."""
    statut = getattr(piece, "statut", None)
    if statut in ("corrige", "valide"):
        return 2
    if statut == STATUT_LIGNE_A_CONFIRMER:
        return 0
    return 1


def _cle_de_choix(piece, aujourd_hui: date, naissance=None) -> tuple:
    """Ce qui classe une piece parmi celles d'une meme personne : la plus grande fait foi."""
    delivree = date_de_fiche(getattr(piece, "date_delivrance", None))
    expire = expiration_opposable(piece, naissance)
    niveau = niveau_de_validite(piece, aujourd_hui, naissance)
    if niveau == EXPIREE:
        bornes = bornes_d_expiration(piece)
        fin = expire or (bornes[1] if bornes else date.min)
        dates = (fin, delivree is not None, delivree or date.min)
    else:
        dates = (delivree is not None, delivree or date.min, expire is not None, expire or date.min)
    type_ = getattr(piece, "type", None) or ""
    source = getattr(piece, "source", None)
    return (
        _justifiee(piece),
        not _vide(piece),
        not numero_refuse(piece),
        niveau,
        dates,
        _rang_du_statut(piece),
        sum((
            bool(getattr(piece, "numero", None)),
            bool(getattr(piece, "autorite_delivrance", None)),
            type_ not in ("", "autre"),
        )),
        (
            type_,
            getattr(piece, "numero", None) or "",
            getattr(piece, "date_delivrance", None) or "",
            getattr(piece, "date_expiration", None) or "",
            getattr(piece, "autorite_delivrance", None) or "",
            str(getattr(piece, "statut", None) or ""),
            (getattr(source, "document_id", None) or "") if source is not None else "",
            str(getattr(source, "page", None) or "") if source is not None else "",
            ",".join(sorted(getattr(piece, "champs_corriges", None) or [])),
        ),
    )


def piece_retenue(pieces, aujourd_hui: date | None = None, naissance=None):
    """La piece d'identite qui fait foi parmi `pieces`, ou None si la liste est vide."""
    jour = aujourd_hui or _aujourd_hui()
    retenue, cle_retenue = None, None
    for piece in pieces or []:
        cle = _cle_de_choix(piece, jour, naissance)
        if retenue is None or cle >= cle_retenue:
            retenue, cle_retenue = piece, cle
    return retenue


def _majeur_le(naissance: date | None, jour: date) -> bool | None:
    if naissance is None:
        return None
    return _plus_annees(naissance, 18) <= jour


def expiration_connue(piece, naissance=None) -> tuple[date | None, bool]:
    """(la date où la pièce cesse d'être valable, déduite ?) ; (None, False) si on ne sait pas."""
    lue = expiration_opposable(piece, naissance)
    if lue is not None:
        return lue, False
    delivree = date_de_fiche(getattr(piece, "date_delivrance", None))
    type_ = (getattr(piece, "type", None) or "").casefold()
    if delivree is None or type_ not in (TYPE_CNI, TYPE_PASSEPORT):
        return None, False
    majeur = _majeur_le(date_de_fiche(naissance) if isinstance(naissance, str) else naissance, delivree)
    if type_ == TYPE_PASSEPORT:
        duree = None if majeur is None else (10 if majeur else 5)
    elif delivree < FENETRE_PROROGATION_CNI[0] or delivree >= DEBUT_CNI_FORMAT_CARTE:
        duree = 10
    else:
        duree = None if majeur is None else (15 if majeur else 10)
    if duree is None:
        bornes = bornes_d_expiration(piece)
        if bornes is None or bornes[0] != bornes[1]:
            return None, False
        return bornes[0], True
    return _plus_duree(delivree, duree), True
