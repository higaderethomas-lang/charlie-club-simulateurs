"""Les prélèvements sociaux sur une PENSION de retraite : de la pension brute à la nette.

Trois pièges :
1. LA CSG D'UNE PENSION N'EST PAS CELLE DU CAPITAL. Quatre taux (0 %, 3,8 %, 6,6 %, 8,3 %, art.
L136-8 III du code de la sécurité sociale) selon le revenu fiscal de référence de l'avant-dernière
année, comparé à des SEUILS qui montent par demi-part et par quart de part : jusqu'au seuil
d'exonération inclus, aucune CSG ; jusqu'au seuil du taux réduit inclus, 3,8 % ; sous le seuil du
taux normal, 6,6 % ; à partir de lui, 8,3 %. Le taux médian et le taux normal emportent aussi la
CASA (0,3 %) ; la CRDS (0,5 %) est due dès que la CSG l'est.
2. LES SEUILS D'OUTRE-MER SONT PLUS HAUTS. En Guadeloupe, en Martinique et à La Réunion, puis en
Guyane, les seuils de la première part et des parts suivantes ont leurs propres valeurs : un foyer
de Fort-de-France au taux de métropole paierait trop.
3. LA COMPLÉMENTAIRE PAIE UNE COTISATION MALADIE DE PLUS (1 %), pas la base.

SANS REVENU FISCAL DE RÉFÉRENCE, le taux ne se devine pas : le calcul retient le taux normal, qui
donne la BORNE BASSE de la pension nette, et le dit. Un taux réduit appliqué à tort promettrait un
net qui n'existe pas.

Le passage au taux supérieur exige de franchir le seuil DEUX années de suite (lissage) : non
calculé ici, le seuil d'une année est comparé au revenu saisi, et le résultat le dit.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.retraite import parametres as P


@dataclass(frozen=True)
class TauxPension:
    niveau: str
    csg_pct: float
    csg_deductible_pct: float
    crds_pct: float
    casa_pct: float
    rfr_connu: bool
    annee: int
    territoire: str

    @property
    def total_base_pct(self) -> float:
        return self.csg_pct + self.crds_pct + self.casa_pct

    @property
    def total_complementaire_pct(self) -> float:
        return self.total_base_pct + P.COTISATION_MALADIE_COMPLEMENTAIRE_PCT


def taux_sur_pension(
    *,
    rfr: float | None,
    nombre_parts: float | None,
    annee: int,
    territoire: str | None = None,
) -> TauxPension | None:
    """Le niveau de CSG d'une pension versée en `annee`, ou None (aucun seuil avant elle).

    Les seuils sont ceux de l'année ou, à défaut, les derniers publiés avant elle POUR LE
    TERRITOIRE : ceux de l'outre-mer paraissent à part. `annee` du résultat dit lesquels."""
    connus = {t for s in P.SEUILS_CSG_PENSIONS.values() for t in s}
    terr = territoire if territoire in connus else "metropole"
    annee = P.millesime_publie([a for a, s in P.SEUILS_CSG_PENSIONS.items() if terr in s], annee)
    if annee is None:
        return None
    seuils = P.SEUILS_CSG_PENSIONS[annee]
    if rfr is None or nombre_parts is None or nombre_parts <= 0:
        niveau, connu = "normal", False
    else:
        s = seuils[terr]
        if rfr <= s.exoneration.pour(nombre_parts):
            niveau = "exoneration"
        elif rfr <= s.reduit.pour(nombre_parts):
            niveau = "reduit"
        elif rfr < s.median.pour(nombre_parts):
            niveau = "median"
        else:
            niveau = "normal"
        connu = True
    csg, deductible = P.TAUX_CSG_PENSIONS[niveau]
    return TauxPension(
        niveau=niveau,
        csg_pct=csg,
        csg_deductible_pct=deductible,
        crds_pct=0.0 if niveau == "exoneration" else P.CRDS_PCT,
        casa_pct=P.CASA_PCT if niveau in ("median", "normal") else 0.0,
        rfr_connu=connu,
        annee=annee,
        territoire=terr,
    )
