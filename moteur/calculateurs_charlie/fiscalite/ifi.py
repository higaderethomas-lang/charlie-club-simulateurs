"""IFI : l'assiette, le passif, le barème 977, la décote, les dons, le plafonnement.

Le moteur reçoit le patrimoine immobilier PAR CATÉGORIE, chacune à sa valeur vénale au 1er janvier
pour la part du foyer, et applique les règles écrites de chaque catégorie :

- la résidence principale détenue en direct, abattue de 30 % (art. 973 I) ;
- les autres immeubles détenus en direct, imposables en entier (art. 965 1°) ; un bien dont le
  foyer a l'usufruit s'y range à sa valeur en PLEINE propriété (art. 968, règle générale) ;
- les parts de SCPI, d'OPCI, de sociétés civiles, et les unités de compte immobilières des
  contrats rachetables, pour leur FRACTION IMMOBILIÈRE (art. 965 2°, 972) : le coefficient vient
  de la société (la valeur IFI publiée par la société de gestion) ; sans lui, la valeur entière,
  borne haute vraie, et le résultat le dit ;
- les bois et forêts et parts de groupements forestiers, exonérés aux trois quarts (art. 976 I et
  II) ; les biens ruraux loués par bail à long terme et les parts de GFA, exonérés aux trois
  quarts jusqu'au seuil, à moitié au-delà, le seuil apprécié séparément pour les uns et les autres
  (art. 976 III et IV ; BOI-PAT-IFI-30-20 § 210) ;
- les biens professionnels, exonérés (art. 975) : affichés, jamais taxés ;
- les démembrements des exceptions de l'art. 968 (usufruit légal, réserve d'usufruit sur vente de
  la nue-propriété) : chacun imposé sur sa part de l'art. 669.

Le passif : les dettes déductibles (art. 974 I), le prêt in fine pour sa part FICTIVEMENT non
amortie (art. 974 II, années pleines écoulées), le prêt du cercle familial ou d'une société
contrôlée écarté sauf caractère normal justifié (art. 974 III ; un prêt entre membres du foyer ne
se déduit jamais), la limitation des dettes des patrimoines de plus de 5 millions (art. 974 IV,
sauf objectif non principalement fiscal prouvé), puis l'IFI théorique lui-même, dette du 1er
janvier : le TARIF de l'art. 977, 1 (le barème seul, la décote est au 2), compte non tenu de cet
impôt et moins les impôts étrangers imputables (BOI-PAT-IFI-20-40-10 § 80, un seul passage).

LA LIQUIDATION (BOI-PAT-IFI-40 § 1 et 10) : barème, décote, réduction pour dons (art. 978),
plafonnement sur l'IFI après dons (art. 979 ; BOI-PAT-IFI-40-30-10 § 40), puis imputation des
impôts acquittés hors de France (art. 980), en dernier comme dans les exemples du BOFiP. Le
BOI-PAT-IFI-40 § 1 parle d'une base arrondie à la dizaine de milliers d'euros ; aucun exemple du
BOFiP ne l'applique (7 931 810, 4 964 310) : la base reste à l'euro, l'impôt s'arrondit à l'euro
(art. 1724).

TESTÉ CONTRE LES EXEMPLES DU BOFiP, recalculés à l'euro : décote (40-10 § 20), plafonnement
(40-30-10 § 220 et 230, IFI théorique compris), IFI déduit et impôt étranger (20-40-10 § 80),
limitation des dettes (20-40-10 § 300), prêt in fine (20-40-20 § 30), biens ruraux (30-20 § 230).
Sources relues le 2026-10-08 sur bofip.impots.gouv.fr (versions en vigueur) et le CGI consolidé au
2026-09-01.

À LA CHARGE DE L'UTILISATEUR : qualifier un bien (est-il professionnel ? la résidence est-elle
principale ? l'engagement de gestion forestière est-il pris ?). Le moteur applique la règle de la
catégorie déclarée.

LES VALEURS LÉGALES SONT PAR MILLÉSIME (l'année d'imposition, patrimoine au 1er janvier). Un
millésime absent rend None, jamais une extrapolation.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from calculateurs_charlie.fiscalite.bareme_usufruit import part_nue_propriete_pct, part_usufruit_pct
from calculateurs_charlie.texte.formats_fr import arrondi_half_up, euro, pct


@dataclass(frozen=True)
class ParametresIfi:
    """Les valeurs légales d'une année d'imposition à l'IFI."""

    # Art. 964 : le seuil d'imposition. « supérieure à » : 1 300 000 pile n'est pas imposable.
    seuil_imposition: float
    # Art. 977 I : (seuil supérieur de tranche, taux en %), le dernier sans plafond.
    bareme: tuple[tuple[float | None, float], ...]
    # Art. 977 II : décote = constante - taux x patrimoine, de début (inclus) à fin (exclue).
    decote_debut: float
    decote_fin: float
    decote_constante: float
    decote_taux_pct: float
    # Art. 973 I : abattement sur la résidence principale.
    abattement_rp_pct: float
    # Art. 976 I et II : bois et forêts, parts de groupements forestiers.
    exoneration_bois_pct: float
    # Art. 976 III et IV : biens ruraux en bail à long terme, parts de GFA (seuil apprécié
    # séparément pour chacun, BOI-PAT-IFI-30-20 § 210).
    exoneration_rural_pct: float
    seuil_rural: float
    exoneration_rural_au_dela_pct: float
    # Art. 974 IV : au-delà de ce patrimoine (valeur brute imposable), les dettes qui dépassent
    # cette part de sa valeur ne se déduisent que pour cette fraction de l'excédent.
    dettes_seuil_patrimoine: float
    dettes_part_pct: float
    dettes_excedent_deductible_pct: float
    # Art. 978 : réduction pour dons.
    reduction_dons_pct: float
    reduction_dons_plafond: float
    # Art. 979 : l'IFI et les impôts de l'année précédente, bornés à cette part des revenus.
    plafonnement_pct: float


# LE MILLÉSIME DE L'IFI EST L'ANNÉE D'IMPOSITION (patrimoine au 1er janvier). Chaque
# valeur ci-dessous porte son article et sa date de relecture.
_IFI_DEPUIS_2018 = ParametresIfi(
    # Art. 964 1° et 2° CGI (création, loi 2017-1837 art. 31, non modifié) ; F138
    # (service-public, vérifiée le 06/03/2026), relu le 2026-10-08.
    seuil_imposition=1_300_000.0,
    # Art. 977, 1 CGI, seule référence la loi 2017-1837 art. 31 (identique de l'IFI 2018 à
    # 2026) ; BOI-PAT-IFI-40-10-20180608 ; F138, relu le 2026-10-08.
    bareme=(
        (800_000.0, 0.0),
        (1_300_000.0, 0.50),
        (2_570_000.0, 0.70),
        (5_000_000.0, 1.00),
        (10_000_000.0, 1.25),
        (None, 1.50),
    ),
    # Art. 977, 2 CGI : « égale ou supérieure à 1 300 000 € et inférieure à 1 400 000 € »,
    # 17 500 - 1,25 % ; BOI-PAT-IFI-40-10-20180608 § 20, relu le 2026-10-08.
    decote_debut=1_300_000.0,
    decote_fin=1_400_000.0,
    decote_constante=17_500.0,
    decote_taux_pct=1.25,
    # Art. 973 I CGI (dernière modification LF 2024 art. 27, hors abattement) ;
    # BOI-PAT-IFI-20-30-20-20240605 § 30 à 70, relu le 2026-10-08.
    abattement_rp_pct=30.0,
    # Art. 976 I et II CGI (renvoi au 793 2 2°) ; BOI-PAT-IFI-30-20-20180608 § 40 à 120,
    # relu le 2026-10-08.
    exoneration_bois_pct=75.0,
    # Art. 976 III al. 2 et IV CGI, non modifié depuis 2018 : 101 897 EUR (la hausse de la
    # LF 2025 ne touche que le 793 bis, droits de mutation) ; BOI-PAT-IFI-30-20-20180608
    # § 160 à 230, relu le 2026-10-08.
    exoneration_rural_pct=75.0,
    seuil_rural=101_897.0,
    exoneration_rural_au_dela_pct=50.0,
    # Art. 974 IV CGI (dernière modification LF 2019 art. 48) ; BOI-PAT-IFI-20-40-10-
    # 20240605 § 270 à 330, relu le 2026-10-08.
    dettes_seuil_patrimoine=5_000_000.0,
    dettes_part_pct=60.0,
    dettes_excedent_deductible_pct=50.0,
    # Art. 978 CGI (dernière modification LF 2025 art. 77) ; BOI-PAT-IFI-40-20-20-20230503
    # § 60 à 100 ; F138, relu le 2026-10-08.
    reduction_dons_pct=75.0,
    reduction_dons_plafond=50_000.0,
    # Art. 979 CGI (dernière modification LF 2019 art. 202) ; BOI-PAT-IFI-40-30-10-20181122,
    # relu le 2026-10-08.
    plafonnement_pct=75.0,
)

# La loi de finances pour 2026 (loi 2026-103 du 19/02/2026) ne touche ni le seuil, ni le barème,
# ni la décote, ni les dons, ni le plafonnement ; l'impôt sur la fortune improductive voté en
# première lecture n'est pas dans le texte promulgué. Elle ajoute un VII à l'art. 975 (parts dont
# les actifs ont supporté la taxe de l'art. 235 ter C sur les holdings patrimoniales : exonérées):
# ces biens se déclarent en biens exonérés (relu le 2026-10-08). Un millésime se rajoute ici après
# lecture de la loi de finances de son année, jamais par recopie de la ligne précédente. 2027 : la
# loi n° 2026-1330 du 30/12/2026 ne modifie aucun des articles 964 à 983 (lue au JO le 2027-01-02).
PARAMETRES: dict[int, ParametresIfi] = {annee: _IFI_DEPUIS_2018 for annee in range(2018, 2028)}

# Le démembrement des exceptions de l'art. 968 : le droit que le foyer détient.
DROITS_968 = ("usufruit", "nue_propriete")


def millesimes_ifi() -> tuple[int, ...]:
    """Les années d'imposition dont les valeurs sont écrites ici, dans l'ordre."""
    return tuple(sorted(PARAMETRES))


@dataclass(frozen=True)
class LigneActif:
    """Une catégorie d'actif : sa valeur déclarée, ce qui n'est pas taxé, ce qui l'est."""

    cle: str
    libelle: str
    valeur: float
    exoneration: float  # abattement, exonération ou part hors fraction imposable
    taxable: float
    regle: str  # la règle appliquée, en mots, avec son article


@dataclass(frozen=True)
class LignePassif:
    cle: str
    libelle: str
    montant: float  # le montant déclaré (ou le capital d'un prêt in fine)
    deduit: float
    regle: str


@dataclass(frozen=True)
class ResultatIfi:
    patrimoine_net_taxable: float
    imposable: bool
    impot_avant_decote: float
    decote: float
    impot_du: float
    taux_moyen_pct: float
    # Ce qui suit vaut zéro ou None tant que rien n'est déclaré.
    compose: bool = False
    residence_principale: float = 0.0
    abattement_residence_principale: float = 0.0
    autres_biens: float = 0.0
    # Le total des dettes DÉDUITES, IFI théorique compris.
    dettes: float = 0.0
    # `impot_du` est l'IFI APRÈS réduction pour dons et plafonnement ;
    # `impot_avant_plafonnement` celui du barème, de la décote et des dons.
    impot_avant_plafonnement: float = 0.0
    plafonnement_calcule: bool = False
    plafonnement: float = 0.0
    # Le diagnostic complet.
    millesime: int | None = None
    actif: tuple[LigneActif, ...] = ()
    passif: tuple[LignePassif, ...] = ()
    actif_brut: float = 0.0  # valeurs déclarées, avant abattements et exonérations
    exonerations: float = 0.0  # abattements, exonérations, part non immobilière
    actif_imposable: float = 0.0
    dettes_avant_limitation: float = 0.0
    limitation_dettes: float = 0.0  # ce que l'art. 974 IV retire du passif
    ifi_theorique_deduit: float = 0.0
    dons: float = 0.0
    reduction_dons: float = 0.0
    imputation_etrangere: float = 0.0
    taux_marginal_pct: float = 0.0
    resident: bool = True
    # Ce que le calcul a supposé faute de donnée, en mots : un coefficient manquant pris
    # à 100 % (borne haute), un prêt familial écarté...
    avertissements: tuple[str, ...] = field(default=())


def _bareme(net: float, p: ParametresIfi) -> tuple[float, float]:
    """(impôt du tarif de l'art. 977 I, taux de la dernière tranche atteinte)."""
    impot, plancher, marginal = 0.0, 0.0, 0.0
    for plafond, taux in p.bareme:
        haut = net if plafond is None else min(net, plafond)
        if haut > plancher:
            impot += (haut - plancher) * taux / 100.0
            marginal = taux
        if plafond is None or net <= plafond:
            break
        plancher = plafond
    return impot, marginal


def _arrondi(n: float) -> float:
    return float(arrondi_half_up(n, 0))


def _positif(*valeurs: float | None) -> bool:
    return all(v is None or v >= 0 for v in valeurs)


def calculer_ifi(
    *,
    patrimoine_net_taxable: float | None = None,
    residence_principale: float | None = None,
    autres_biens: float | None = None,
    dettes: float | None = None,
    revenus_annee_precedente: float | None = None,
    impots_annee_precedente: float | None = None,
    # Le diagnostic complet : tout est facultatif.
    annee: int | None = None,
    scpi_opci: float | None = None,
    scpi_opci_coefficient_pct: float | None = None,
    parts_societes: float | None = None,
    parts_societes_coefficient_pct: float | None = None,
    uc_immobilieres: float | None = None,
    uc_immobilieres_coefficient_pct: float | None = None,
    bois_forets: float | None = None,
    biens_ruraux_bail_long: float | None = None,
    parts_gfa: float | None = None,
    biens_professionnels: float | None = None,
    demembrement_968_pleine_propriete: float | None = None,
    demembrement_968_droit: str | None = None,
    age_usufruitier_968: int | None = None,
    pret_in_fine_montant: float | None = None,
    pret_in_fine_duree_ans: int | None = None,
    pret_in_fine_ecoule_ans: int | None = None,
    pret_familial: float | None = None,
    pret_familial_normal: bool = False,
    dettes_hors_objectif_fiscal: bool = False,
    dons: float | None = None,
    impots_etrangers: float | None = None,
    non_resident: bool = False,
) -> ResultatIfi | None:
    """L'IFI d'un patrimoine déclaré, ou None (rien à calculer, saisie impossible, millésime non
    chargé).

    Dès qu'une catégorie d'actif est déclarée, le net taxable se compose d'elles ; le net déclaré
    d'un bloc ne sert que seul (il sort d'une déclaration : son passif, IFI théorique compris, y
    est déjà). Les deux à la fois se refusent.

    `annee` absente : le dernier millésime chargé. Le plafonnement se calcule quand les REVENUS de
    l'année précédente sont déclarés et que le foyer réside en France ; des impôts absents valent
    alors zéro.
    """
    millesime = annee if annee is not None else max(PARAMETRES)
    p = PARAMETRES.get(millesime)
    if p is None:
        return None

    actifs_declares = (
        residence_principale, autres_biens, scpi_opci, parts_societes, uc_immobilieres,
        bois_forets, biens_ruraux_bail_long, parts_gfa, biens_professionnels,
        demembrement_968_pleine_propriete,
    )
    passifs_declares = (dettes, pret_in_fine_montant, pret_familial)
    compose = any(v is not None for v in actifs_declares)
    if compose and patrimoine_net_taxable is not None:
        return None
    if not compose and patrimoine_net_taxable is not None and any(
        v is not None for v in passifs_declares
    ):
        return None
    if not _positif(*actifs_declares, *passifs_declares, dons, revenus_annee_precedente,
                    impots_annee_precedente, patrimoine_net_taxable, impots_etrangers):
        return None
    for coef in (scpi_opci_coefficient_pct, parts_societes_coefficient_pct,
                 uc_immobilieres_coefficient_pct):
        if coef is not None and not 0 <= coef <= 100:
            return None

    avertissements: list[str] = []
    actif: list[LigneActif] = []
    passif: list[LignePassif] = []
    rp = float(residence_principale or 0.0)
    abattement_rp = 0.0
    dettes_deduites = 0.0
    dettes_avant_limitation = 0.0
    limitation = 0.0
    ifi_theorique = 0.0

    if compose:
        def ligne(cle, libelle, valeur, taxable, regle):
            actif.append(LigneActif(cle, libelle, _arrondi(valeur), _arrondi(valeur - taxable),
                                    _arrondi(taxable), regle))

        if residence_principale is not None:
            abattement_rp = rp * p.abattement_rp_pct / 100.0
            ligne("residence_principale", "Résidence principale", rp, rp - abattement_rp,
                  "abattement de 30 % (art. 973 I)")
        if autres_biens is not None:
            ligne("autres_biens", "Autres immeubles détenus en direct", autres_biens,
                  autres_biens, "imposables en entier (art. 965 1°)")
        for cle, libelle, valeur, coef, article in (
            ("scpi_opci", "Parts de SCPI et d'OPCI", scpi_opci, scpi_opci_coefficient_pct,
             "art. 965 2°"),
            ("parts_societes", "Parts de sociétés civiles et autres sociétés",
             parts_societes, parts_societes_coefficient_pct, "art. 965 2°"),
            ("uc_immobilieres", "Unités de compte immobilières (contrats rachetables)",
             uc_immobilieres, uc_immobilieres_coefficient_pct, "art. 972"),
        ):
            if valeur is None:
                continue
            if coef is None:
                coef = 100.0
                if valeur > 0:
                    avertissements.append(
                        f"{libelle} : sans le coefficient immobilier de la société, la "
                        "valeur entière est retenue. C'est une borne haute : la fraction "
                        "imposable est celle des actifs immobiliers dans l'actif de la société."
                    )
            ligne(cle, libelle, valeur, valeur * coef / 100.0,
                  f"fraction immobilière de {_pct(coef)} ({article})")
        if bois_forets is not None:
            ligne("bois_forets", "Bois et forêts, groupements forestiers", bois_forets,
                  bois_forets * (100.0 - p.exoneration_bois_pct) / 100.0,
                  f"exonération de {_pct(p.exoneration_bois_pct)} (art. 976 I et II)")
        # Le seuil s'apprécie séparément pour les biens loués et pour les parts de GFA
        # (BOI-PAT-IFI-30-20 § 210) : deux lignes, deux seuils.
        for cle, libelle, v, article in (
            ("biens_ruraux_bail_long", "Biens ruraux loués par bail à long terme",
             biens_ruraux_bail_long, "art. 976 III"),
            ("parts_gfa", "Parts de groupements fonciers agricoles", parts_gfa, "art. 976 IV"),
        ):
            if v is None:
                continue
            # Les parts taxées s'arrondissent chacune, comme l'exemple du BOFiP (30-20
            # § 230 : 500 000 donnent 25 474 + 199 052).
            taxe = (_arrondi(min(v, p.seuil_rural) * (100.0 - p.exoneration_rural_pct) / 100.0)
                    + _arrondi(max(0.0, v - p.seuil_rural)
                               * (100.0 - p.exoneration_rural_au_dela_pct) / 100.0))
            ligne(cle, libelle, v, taxe,
                  f"exonération de {_pct(p.exoneration_rural_pct)} jusqu'à "
                  f"{_euros(p.seuil_rural)}, de {_pct(p.exoneration_rural_au_dela_pct)} "
                  f"au-delà ({article})")
        if biens_professionnels is not None:
            ligne("biens_professionnels", "Biens professionnels", biens_professionnels, 0.0,
                  "exonérés (art. 975)")
        if demembrement_968_pleine_propriete is not None:
            droit = demembrement_968_droit
            if droit not in DROITS_968:
                return None
            part = (part_usufruit_pct if droit == "usufruit" else part_nue_propriete_pct)(
                age_usufruitier_968
            )
            if part is None:
                return None
            v = demembrement_968_pleine_propriete
            ligne("demembrement_968",
                  "Biens démembrés, en " + ("usufruit" if droit == "usufruit" else
                                            "nue-propriété") + " (exception de l'art. 968)",
                  v, v * part / 100.0,
                  f"{_pct(part)} de la pleine propriété (art. 968 et 669)")

        actif_imposable = sum(l.taxable for l in actif)

        # LE PASSIF (art. 974).
        if dettes is not None:
            passif.append(LignePassif("dettes", "Dettes déductibles", _arrondi(dettes),
                                      _arrondi(dettes), "art. 974 I"))
            dettes_avant_limitation += dettes
        if pret_in_fine_montant is not None:
            deduit = _part_in_fine(pret_in_fine_montant, pret_in_fine_duree_ans,
                                   pret_in_fine_ecoule_ans)
            if deduit is None:
                return None
            passif.append(LignePassif(
                "pret_in_fine", "Prêt in fine", _arrondi(pret_in_fine_montant), _arrondi(deduit),
                "déduit pour sa part fictivement non amortie (art. 974 II)"))
            dettes_avant_limitation += deduit
        if pret_familial is not None:
            deduit = pret_familial if pret_familial_normal else 0.0
            passif.append(LignePassif(
                "pret_familial", "Prêt du cercle familial ou d'une société contrôlée",
                _arrondi(pret_familial), _arrondi(deduit),
                "caractère normal justifié (art. 974 III)" if pret_familial_normal
                else "non déduit sans preuve de son caractère normal (art. 974 III)"))
            dettes_avant_limitation += deduit
            if not pret_familial_normal and pret_familial > 0:
                avertissements.append(
                    "Le prêt du cercle familial n'est pas déduit : il ne l'est que si le "
                    "redevable justifie du caractère normal de ses conditions."
                )

        # Art. 974 IV : la limitation des dettes des patrimoines de plus de 5 millions.
        dettes_deduites = dettes_avant_limitation
        if actif_imposable > p.dettes_seuil_patrimoine and not dettes_hors_objectif_fiscal:
            part = actif_imposable * p.dettes_part_pct / 100.0
            if dettes_avant_limitation > part:
                dettes_deduites = part + (dettes_avant_limitation - part) * (
                    p.dettes_excedent_deductible_pct / 100.0
                )
                limitation = dettes_avant_limitation - dettes_deduites
                passif.append(LignePassif(
                    "limitation", "Limitation des dettes (patrimoine de plus de 5 MEUR)",
                    0.0, -_arrondi(limitation),
                    f"au-delà de {_pct(p.dettes_part_pct)} de la valeur des biens, "
                    f"déduites à {_pct(p.dettes_excedent_deductible_pct)}, sauf dettes "
                    "sans objectif principalement fiscal (art. 974 IV)"))

        net_avant_ifi = max(0.0, actif_imposable - dettes_deduites)
        # L'IFI THÉORIQUE, DETTE DU 1ER JANVIER (BOI-PAT-IFI-20-40-10 § 80) : le tarif
        # appliqué au net, compte non tenu de cet impôt ; un seul passage, comme
        # l'exemple du BOFiP (8 MEUR : 73 190 déduits, IFI 72 338).
        if net_avant_ifi > p.seuil_imposition:
            tarif = _arrondi(_bareme(net_avant_ifi, p)[0])
            ifi_theorique = max(0.0, tarif - float(impots_etrangers or 0.0))
            passif.append(LignePassif(
                "ifi_theorique", "IFI théorique dû au 1er janvier", tarif,
                ifi_theorique, "tarif appliqué au net, compte non tenu de l'IFI"
                + (", moins les impôts étrangers" if impots_etrangers else "")
                + " (BOI-PAT-IFI-20-40-10 § 80)"))
        patrimoine_net_taxable = max(0.0, net_avant_ifi - ifi_theorique)
        dettes_deduites += ifi_theorique
    if patrimoine_net_taxable is None:
        return None

    actif_brut = sum(l.valeur for l in actif)
    exonerations = sum(l.exoneration for l in actif)
    commun = dict(
        compose=compose,
        residence_principale=_arrondi(rp),
        abattement_residence_principale=_arrondi(abattement_rp),
        autres_biens=_arrondi(float(autres_biens or 0.0)),
        dettes=_arrondi(dettes_deduites),
        millesime=millesime,
        actif=tuple(actif),
        passif=tuple(passif),
        actif_brut=_arrondi(actif_brut),
        exonerations=_arrondi(exonerations),
        actif_imposable=_arrondi(sum(l.taxable for l in actif)),
        dettes_avant_limitation=_arrondi(dettes_avant_limitation),
        limitation_dettes=_arrondi(limitation),
        ifi_theorique_deduit=ifi_theorique,
        dons=_arrondi(float(dons or 0.0)),
        resident=not non_resident,
    )

    if patrimoine_net_taxable <= p.seuil_imposition:
        return ResultatIfi(
            patrimoine_net_taxable=_arrondi(patrimoine_net_taxable),
            imposable=False,
            impot_avant_decote=0.0,
            decote=0.0,
            impot_du=0.0,
            taux_moyen_pct=0.0,
            avertissements=tuple(avertissements),
            **commun,
        )

    impot, marginal = _bareme(patrimoine_net_taxable, p)
    decote = 0.0
    if p.decote_debut <= patrimoine_net_taxable < p.decote_fin:
        decote = p.decote_constante - p.decote_taux_pct / 100.0 * patrimoine_net_taxable
        decote = max(0.0, min(decote, impot))
    apres_decote = _arrondi(impot - decote)

    # Art. 978 : 75 % des dons, dans la limite de 50 000 EUR, sans rendre plus que l'impôt.
    reduction_dons = 0.0
    if dons:
        reduction_dons = min(_arrondi(dons * p.reduction_dons_pct / 100.0),
                             p.reduction_dons_plafond, apres_decote)
    avant_plafonnement = apres_decote - reduction_dons

    # Art. 979 : l'IFI et les impôts de l'année précédente, bornés à 75 % des revenus de
    # cette année-là, pour le redevable domicilié en France. L'excédent vient en moins de
    # l'IFI, qui ne descend pas sous zéro.
    plafonnement = 0.0
    calcule = revenus_annee_precedente is not None and not non_resident
    if calcule:
        plafond = revenus_annee_precedente * p.plafonnement_pct / 100.0
        total = avant_plafonnement + float(impots_annee_precedente or 0.0)
        plafonnement = _arrondi(min(avant_plafonnement, max(0.0, total - plafond)))
    elif revenus_annee_precedente is not None and non_resident:
        avertissements.append(
            "Le plafonnement ne s'applique pas : il est réservé au redevable domicilié en "
            "France et au non-résident « Schumacker » (art. 979 ; BOI-PAT-IFI-40-30-10 § 20)."
        )
    apres_plafonnement = avant_plafonnement - plafonnement

    # Art. 980 : l'impôt acquitté hors de France sur les biens qui y sont situés s'impute
    # en dernier, sans restitution. Sa limite (l'IFI français afférent à ces biens, pays
    # par pays) demande la ventilation de l'actif par pays : bornée ici à l'IFI, et dit.
    imputation_etrangere = 0.0
    if impots_etrangers:
        imputation_etrangere = min(_arrondi(impots_etrangers), apres_plafonnement)
        avertissements.append(
            "Les impôts acquittés hors de France s'imputent dans la limite de l'IFI français "
            "afférent aux biens situés dans chaque pays (art. 980) : le calcul ne ventile "
            "pas l'actif par pays et les impute en entier."
        )
    impot_du = apres_plafonnement - imputation_etrangere

    return ResultatIfi(
        patrimoine_net_taxable=_arrondi(patrimoine_net_taxable),
        imposable=True,
        impot_avant_decote=_arrondi(impot),
        decote=_arrondi(decote),
        impot_du=impot_du,
        taux_moyen_pct=float(arrondi_half_up(impot_du / patrimoine_net_taxable * 100.0, 2)),
        impot_avant_plafonnement=avant_plafonnement,
        plafonnement_calcule=calcule,
        plafonnement=plafonnement,
        reduction_dons=reduction_dons,
        imputation_etrangere=imputation_etrangere,
        taux_marginal_pct=marginal,
        avertissements=tuple(avertissements),
        **commun,
    )


def _part_in_fine(montant: float, duree_ans: int | None, ecoulees: int | None) -> float | None:
    """La part d'un prêt in fine déductible au 1er janvier : le capital diminué de
    l'amortissement fictif des années écoulées (art. 974 I, 2e alinéa). Sans durée,
    aucune règle à appliquer : None."""
    if duree_ans is None or duree_ans <= 0 or ecoulees is None or ecoulees < 0:
        return None
    ecoulees = min(ecoulees, duree_ans)
    return montant - montant * ecoulees / duree_ans


def _pct(n: float) -> str:
    return pct(n)


def _euros(n: float) -> str:
    return euro(n)
