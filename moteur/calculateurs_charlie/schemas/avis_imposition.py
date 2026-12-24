TYPES_D_AVIS = frozenset({"avis_imposition", "avis_situation_declarative"})


def est_un_avis(type_piece: str | None) -> bool:
    """La pièce est-elle un avis d'impôt sur le revenu, ASDIR comprise ?"""
    return (type_piece or "") in TYPES_D_AVIS
