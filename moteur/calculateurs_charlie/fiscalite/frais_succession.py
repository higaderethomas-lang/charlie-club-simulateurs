"""Frais de notaire d'une succession, indicatifs : les émoluments tarifés et la TVA.

Les frais d'un règlement de succession tiennent pour l'essentiel à trois actes au tarif réglementé
:
- la déclaration de succession, émolument proportionnel sur l'actif brut déclaré (art. A444-63 du
  code de commerce) : 1,548 % jusqu'à 6 500 EUR, 0,851 % jusqu'à 17 000, 0,580 % jusqu'à 30 000,
  0,426 % au-delà ;
- l'attestation de propriété immobilière après décès, sur la valeur des immeubles (art. A444-59) :
  1,935 %, 1,064 %, 0,726 %, 0,532 %, mêmes tranches ; elle se publie, et la contribution de
  sécurité immobilière de 0,10 % s'y ajoute (art. 879 du CGI) ;
- l'acte de notoriété, émolument fixe de 56,60 EUR (art. A444-66).

Taux de l'arrêté du 28/02/2020, que l'arrêté du 25/02/2026 (tarifs du 01/03/2026 au 29/02/2028)
n'a pas changés hors Alsace-Moselle ; vérifiés sur Légifrance le 2026-10-08. OUTRE-MER (art.
A444-53, version du 01/03/2026) : les émoluments sont majorés de 23 % en Guadeloupe, 24 % en
Martinique, 20 % en Guyane, 36 % à La Réunion et à Mayotte. TVA sur les émoluments : 20 % en
métropole, 8,50 % en Guadeloupe, Martinique et à La Réunion (art. 296 du CGI), non applicable en
Guyane et à Mayotte (art. 294).

LA LIMITE, DITE PAR LE RÉSULTAT : ni les débours (état civil, cadastre, hypothèques), ni les
émoluments de formalités, ni un inventaire, ni un partage (droit de 2,50 %, voir `droit_partage`)
ne sont comptés ; l'actif brut est pris égal à l'actif net déclaré. C'est un ordre de grandeur, et
il se dit tel.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.texte.formats_fr import arrondi_half_up

_TRANCHES_DECLARATION: tuple[tuple[float | None, float], ...] = (
    (6_500.0, 1.548),
    (17_000.0, 0.851),
    (30_000.0, 0.580),
    (None, 0.426),
)
_TRANCHES_ATTESTATION: tuple[tuple[float | None, float], ...] = (
    (6_500.0, 1.935),
    (17_000.0, 1.064),
    (30_000.0, 0.726),
    (None, 0.532),
)
ACTE_NOTORIETE_HT = 56.60
_CSI_PCT = 0.10

LIEUX = ("metropole", "guadeloupe", "martinique", "guyane", "reunion", "mayotte")
_MAJORATION_PCT = {
    "metropole": 0.0,
    "guadeloupe": 23.0,
    "martinique": 24.0,
    "guyane": 20.0,
    "reunion": 36.0,
    "mayotte": 36.0,
}
_TVA_PCT = {
    "metropole": 20.0,
    "guadeloupe": 8.5,
    "martinique": 8.5,
    "reunion": 8.5,
    "guyane": 0.0,
    "mayotte": 0.0,
}


@dataclass(frozen=True)
class FraisSuccession:
    lieu: str
    declaration_ht: float
    attestation_ht: float
    notoriete_ht: float
    majoration_ht: float
    tva: float
    contribution_securite: float
    total: float


def _bareme(assiette: float, tranches) -> float:
    total, plancher = 0.0, 0.0
    for plafond, taux in tranches:
        haut = assiette if plafond is None else min(assiette, plafond)
        if haut > plancher:
            total += (haut - plancher) * taux / 100.0
        if plafond is None or assiette <= plafond:
            break
        plancher = plafond
    return total


def frais_de_succession(
    *, actif_brut: float, immeubles: float = 0.0, lieu: str | None = "metropole"
) -> FraisSuccession | None:
    """Les frais tarifés d'un règlement de succession, ou None sans actif."""
    if actif_brut is None or actif_brut <= 0:
        return None
    lieu = lieu if lieu in LIEUX else "metropole"
    imm = max(0.0, min(immeubles or 0.0, actif_brut))
    declaration = _bareme(actif_brut, _TRANCHES_DECLARATION)
    attestation = _bareme(imm, _TRANCHES_ATTESTATION) if imm > 0 else 0.0
    base = declaration + attestation + ACTE_NOTORIETE_HT
    majoration = base * _MAJORATION_PCT[lieu] / 100.0
    tva = (base + majoration) * _TVA_PCT[lieu] / 100.0
    csi = imm * _CSI_PCT / 100.0
    r = lambda v: float(arrondi_half_up(v, 0))  # noqa: E731
    return FraisSuccession(
        lieu=lieu,
        declaration_ht=r(declaration),
        attestation_ht=r(attestation),
        notoriete_ht=float(arrondi_half_up(ACTE_NOTORIETE_HT, 2)),
        majoration_ht=r(majoration),
        tva=r(tva),
        contribution_securite=r(csi),
        total=r(base + majoration + tva + csi),
    )
