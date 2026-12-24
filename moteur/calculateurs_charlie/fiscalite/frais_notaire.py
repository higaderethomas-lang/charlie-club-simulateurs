"""Frais d'acquisition immobilière : émoluments tarifés, formalités, droits, CSI.

Composantes, chacune sur son texte :
- émoluments proportionnels du notaire, barème par tranches de l'art. A444-91 du code de
  commerce (taux en vigueur depuis l'arrêté du 28/02/2020, inchangés depuis ; tarif
  prolongé jusqu'au 29/02/2028 par l'arrêté du 25/02/2026), bornés à 10 % de la valeur
  du bien (art. R444-9) sans descendre sous 90 EUR (art. A444-175), MAJORÉS outre-mer
  (art. A444-53 dans sa version du 01/03/2026 : Guadeloupe 23 %, Martinique 24 %, Guyane
  20 %, La Réunion et Mayotte 36 %) ; TVA sur les émoluments : 20 % en métropole, 8,5 %
  en Guadeloupe, Martinique et à La Réunion, aucune en Guyane et à Mayotte (art. 294 et
  296 du CGI) ;
- droits de mutation : dans l'ANCIEN (et un terrain acheté à un particulier), droit
  départemental (art. 1594 D, taux du département) + frais d'assiette de 2,37 % du droit
  départemental (art. 1647 V, a) + taxe communale ou fonds de péréquation de 1,20 %
  (art. 1584 et 1595 bis) ; dans le NEUF (VEFA soumise à la TVA sur le prix total),
  taxe de publicité foncière au taux réduit de 0,70 % (art. 1594 F quinquies A) + 2,14 %
  de frais d'assiette (art. 1647 V, b), soit 0,71498 % du prix HORS TVA ;
- contribution de sécurité immobilière : 0,10 % (art. 881 K), au moins 15 EUR
  (art. 881 M).

LE TAUX DÉPARTEMENTAL, PAR DÉPARTEMENT. La table vient du tableau de la DGFiP « Droits
d'enregistrement et taxe de publicité foncière : taux applicables au 1er juin 2026 »
(impots.gouv.fr, dmto_2026-06.pdf). La faculté de porter le droit à 5 % (loi n° 2025-127 du
14/02/2025, art. 116, II, A) vaut pour les actes passés du 01/04/2025 au 31/03/2028 ; elle ne
s'applique pas à une PREMIÈRE PROPRIÉTÉ destinée à la résidence principale (même article, II,
B ; primo-accédant au sens du I de l'art. L31-10-3 du code de la construction : pas propriétaire
de sa résidence principale dans les deux ans, § 106 et 107), qui garde le taux de l'art. 1594 D
du département (Savoie : 4,00 % voté au titre de l'art. 1594 F septies).

FORMALITÉS ET DÉBOURS : le tarif les rémunère acte par acte, ils ne se calculent pas sur le
prix. Le simulateur du notariat les estime par deux forfaits : 850 EUR HT de formalités et 400
EUR de débours, quel que soit le prix. Le moteur reprend ces deux forfaits quand on le lui
demande, les dit « estimation » et accepte le montant réel.
"""

from __future__ import annotations

from dataclasses import dataclass

from calculateurs_charlie.texte.formats_fr import arrondi_half_up

# Barème proportionnel de l'art. A444-91 (vente de gré à gré) : seuil supérieur
# de tranche, taux en %.
_EMOLUMENTS: tuple[tuple[float | None, float], ...] = (
    (6_500.0, 3.870),
    (17_000.0, 1.596),
    (60_000.0, 1.064),
    (None, 0.799),
)
_PLAFOND_EMOLUMENTS_PCT_VALEUR = 10.0  # R444-9
_PLANCHER_EMOLUMENTS = 90.0  # A444-175

TAUX_DEPARTEMENTAL_USUEL_PCT = 5.00
_FRAIS_ASSIETTE_PCT = 2.37  # du droit départemental (art. 1647 V, a)
_TAXE_COMMUNALE_PCT = 1.20  # art. 1584 et 1595 bis
_TPF_NEUF_PCT = 0.71498  # 0,70 % x 1,0214 (art. 1594 F quinquies A, 1647 V, b)
_CSI_PCT = 0.10  # art. 881 K
_CSI_MINIMUM = 15.0  # art. 881 M
_TAUX_DEPARTEMENTAL_MIN = 1.20  # bornes de l'art. 1594 D + faculté LF 2025
_TAUX_DEPARTEMENTAL_MAX = 5.00

# Les forfaits du simulateur du notariat, en métropole.
FORFAIT_FORMALITES_HT = 850.0
FORFAIT_DEBOURS = 400.0

TYPES_BIEN = ("ancien", "neuf", "terrain")

# Département -> (taux départemental en %, taux de l'art. 1594 D pour une première propriété),
# tableau DGFiP. Le second n'est écrit que s'il diffère du premier (département à 5 % : la
# première propriété reste à 4,50 %, sauf vote 1594 F septies). Corse : 2A et 2B à la ligne
# « 20 ».
_A_5 = (5.00, 4.50)
_A_450 = (4.50, 4.50)
_DMTO_PAR_DEPARTEMENT: dict[str, tuple[float, float]] = {
    **{f"{d:02d}": _A_5 for d in range(1, 96)},
    **{d: _A_450 for d in ("05", "06", "07", "16", "26", "48", "60", "65", "71")},
    "36": (3.80, 3.80),
    "73": (5.00, 4.00),
    "2A": _A_5,
    "2B": _A_5,
    "971": _A_450,
    "972": _A_5,
    "973": _A_5,
    "974": _A_5,
    "976": _A_450,
}
del _DMTO_PAR_DEPARTEMENT["20"]
SOURCE_DMTO = "tableau DGFiP des taux au 1er juin 2026"

# Outre-mer : (majoration des émoluments %, TVA sur les émoluments %, TVA immobilière %).
_OUTRE_MER = {
    "971": (23.0, 8.5, 8.5),
    "972": (24.0, 8.5, 8.5),
    "973": (20.0, 0.0, 0.0),
    "974": (36.0, 8.5, 8.5),
    "976": (36.0, 0.0, 0.0),
}
_TVA_METROPOLE_PCT = 20.0

LIBELLE_DEPARTEMENT_OUTRE_MER = {
    "971": "Guadeloupe",
    "972": "Martinique",
    "973": "Guyane",
    "974": "La Réunion",
    "976": "Mayotte",
}


def normaliser_departement(code: str | None) -> str | None:
    """« 972 », « 97 2 », « 1 » -> « 01 » ; un code hors table rend None."""
    if code is None:
        return None
    c = str(code).strip().upper().replace(" ", "")
    if c.isdigit() and len(c) == 1:
        c = f"0{c}"
    return c if c in _DMTO_PAR_DEPARTEMENT else None


def departement_du_code_postal(code_postal: str | None) -> str | None:
    """Le département d'un code postal français (corse : 20000 à 20190 = 2A, au-delà
    2B). Un code hors des départements (collectivités d'outre-mer, Monaco) rend None."""
    if not code_postal:
        return None
    cp = str(code_postal).strip().replace(" ", "")
    if len(cp) != 5 or not cp.isdigit():
        return None
    if cp.startswith("97"):
        if cp in ("97133", "97150"):  # Saint-Barthélemy, Saint-Martin
            return None
        return normaliser_departement(cp[:3])
    if cp.startswith("20"):
        return "2A" if int(cp) < 20200 else "2B"
    return normaliser_departement(cp[:2])


def taux_departemental(departement: str | None, *, premiere_propriete: bool = False) -> float | None:
    code = normaliser_departement(departement)
    if code is None:
        return None
    general, premiere = _DMTO_PAR_DEPARTEMENT[code]
    return premiere if premiere_propriete else general


@dataclass(frozen=True)
class ResultatFraisNotaire:
    prix: float
    type_bien: str
    taux_departemental_pct: float
    emoluments_ht: float
    emoluments_ttc: float
    droits_mutation: float
    contribution_securite: float
    total: float
    part_du_prix_pct: float
    departement: str | None = None
    premiere_propriete: bool = False
    majoration_outre_mer_pct: float = 0.0
    tva_emoluments_pct: float = _TVA_METROPOLE_PCT
    formalites_ht: float = 0.0
    debours: float = 0.0
    formalites_estimees: bool = False
    base_droits: float = 0.0  # le prix hors TVA pour le neuf
    tva_immobiliere_pct: float = _TVA_METROPOLE_PCT  # celle du prix du neuf


def _emoluments_ht(prix: float) -> float:
    total = 0.0
    plancher = 0.0
    for plafond, taux in _EMOLUMENTS:
        haut = prix if plafond is None else min(prix, plafond)
        if haut > plancher:
            total += (haut - plancher) * taux / 100.0
        if plafond is None or prix <= plafond:
            break
        plancher = plafond
    return total


def calculer_frais_notaire(
    *,
    prix: float | None,
    type_bien: str | None,
    taux_departemental_pct: float | None = None,
    departement: str | None = None,
    premiere_propriete: bool = False,
    avec_formalites: bool = False,
    formalites_et_debours: float | None = None,
) -> ResultatFraisNotaire | None:
    """Les frais d'acquisition, ou None : un prix absent ou un type inconnu refusent.

    Le taux saisi l'emporte sur celui du département ; sans l'un ni l'autre, le taux le plus
    répandu (5,00 %). Un taux hors des bornes légales (1,20 à 5,00) refuse.

    `formalites_et_debours` : le montant réel, TTC, quand le notaire l'a donné ; sinon,
    `avec_formalites` ajoute les deux forfaits du simulateur du notariat.
    """
    if prix is None or prix <= 0 or type_bien not in TYPES_BIEN:
        return None
    code = normaliser_departement(departement) if departement else None
    if departement and code is None:
        return None
    if taux_departemental_pct is not None:
        taux_dep = float(taux_departemental_pct)
    elif code is not None:
        taux_dep = taux_departemental(code, premiere_propriete=premiere_propriete)
    else:
        taux_dep = 4.50 if premiere_propriete else TAUX_DEPARTEMENTAL_USUEL_PCT
    if not (_TAUX_DEPARTEMENTAL_MIN <= taux_dep <= _TAUX_DEPARTEMENTAL_MAX):
        return None
    if formalites_et_debours is not None and formalites_et_debours < 0:
        return None

    majoration, tva, tva_immo = _OUTRE_MER.get(code or "", (0.0, _TVA_METROPOLE_PCT, _TVA_METROPOLE_PCT))
    emoluments_ht = _emoluments_ht(prix) * (1.0 + majoration / 100.0)
    # Dans la limite de 10 % de la valeur du bien, sans descendre sous 90 EUR : le plancher
    # l'emporte sur un tout petit prix.
    emoluments_ht = max(
        min(emoluments_ht, prix * _PLAFOND_EMOLUMENTS_PCT_VALEUR / 100.0), _PLANCHER_EMOLUMENTS
    )

    formalites_ht = debours = 0.0
    estimees = False
    if formalites_et_debours is not None:
        formalites_ttc = float(formalites_et_debours)
    elif avec_formalites:
        formalites_ht = FORFAIT_FORMALITES_HT * (1.0 + majoration / 100.0)
        debours = FORFAIT_DEBOURS
        formalites_ttc = formalites_ht * (1.0 + tva / 100.0) + debours
        estimees = True
    else:
        formalites_ttc = 0.0
    emoluments_ttc = emoluments_ht * (1.0 + tva / 100.0)

    if type_bien == "neuf":
        # La TPF réduite se calcule sur le prix hors TVA ; le prix saisi est TTC.
        base = prix / (1.0 + tva_immo / 100.0)
        droits = base * _TPF_NEUF_PCT / 100.0
    else:
        base = prix
        droits = prix * (taux_dep * (1.0 + _FRAIS_ASSIETTE_PCT / 100.0) + _TAXE_COMMUNALE_PCT) / 100.0
    csi = max(prix * _CSI_PCT / 100.0, _CSI_MINIMUM)
    total = emoluments_ttc + formalites_ttc + droits + csi

    return ResultatFraisNotaire(
        prix=prix,
        type_bien=type_bien,
        taux_departemental_pct=taux_dep,
        emoluments_ht=float(arrondi_half_up(emoluments_ht, 0)),
        emoluments_ttc=float(arrondi_half_up(emoluments_ttc, 0)),
        droits_mutation=float(arrondi_half_up(droits, 0)),
        contribution_securite=float(arrondi_half_up(csi, 0)),
        total=float(arrondi_half_up(total, 0)),
        part_du_prix_pct=float(arrondi_half_up(total / prix * 100.0, 2)),
        departement=code,
        premiere_propriete=premiere_propriete,
        majoration_outre_mer_pct=majoration,
        tva_emoluments_pct=tva,
        formalites_ht=float(arrondi_half_up(formalites_ht, 0)),
        debours=float(arrondi_half_up(debours, 0)) if estimees else float(arrondi_half_up(formalites_ttc, 0)),
        formalites_estimees=estimees,
        base_droits=float(arrondi_half_up(base, 0)),
        tva_immobiliere_pct=tva_immo,
    )
