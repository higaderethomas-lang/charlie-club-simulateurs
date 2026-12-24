"""Le plafond de loyer mensuel du Pinel et du Denormandie, par zone et par année (art. 199 novovicies
du CGI).

LES RÈGLES, relues :
- LE PLAFOND AU M² (métropole, charges non comprises) vient de BOI-BAREME-000017 (barème annuel,
  indexé sur la variation de l'indice de référence des loyers, art. 199 novovicies XI). Il
  s'applique « aux baux conclus, reconduits ou renouvelés au cours de l'année considérée » et «
  doit être respecté pendant toute la durée de la location » (le plafond de l'année où le bail a
  commencé reste valable, il ne change pas d'une année sur l'autre pour un même bail en cours) :
  legifiscal.fr, « Pinel : actualisation 2025/2026 des plafonds de loyers ».
- LE COEFFICIENT MULTIPLICATEUR DE SURFACE (BOI-IR-RICI-360-20-30-20131008 § 120, Duflot, repris à
  l'identique par le Pinel et le Denormandie, art. 199 novovicies lui-même renvoyant mutatis
  mutandis aux commentaires du Pinel pour le Denormandie, BOI-IR-RICI-365-20) : coefficient = 0,7
  + 19 / S, arrondi à la 2e décimale, PLAFONNÉ à 1,2. S est la surface à prendre en compte
  (surface utile : surface habitable + la moitié des annexes, annexes retenues dans la limite de 8
  m², BOI-IR-RICI-230-20-20 § 320 à 380). Le loyer plafond mensuel = plafond au m² x coefficient x
  S.
- LE DENORMANDIE SUIT LES MÊMES PLAFONDS QUE LE PINEL (même renvoi), et les mêmes zones (Abis, A,
  B1, B2, C, art. D304-1 du code de la construction et de l'habitation).

SURFACE UTILE INCONNUE : l'appelant qui n'a que la surface habitable doit ajouter la part
d'annexes la PLUS FAVORABLE au contribuable avant d'appeler ce module (4 m², soit la moitié du
plafond de 8 m² d'annexes), jamais la surface habitable seule : sinon le plafond calculé serait
trop bas, et une alerte de dépassement pourrait tomber sur un loyer qui respecte en réalité son
vrai plafond. Dans le doute, aucune alerte.
"""

from __future__ import annotations

# BOI-BAREME-000017 (actualité du 2026, legifiscal.fr, moneyvox.fr, weblex.fr, relus le
# 2026-10-26). EUR par m² et par mois, charges non comprises, métropole.
PLAFONDS_LOYER_M2: dict[int, dict[str, float]] = {
    2024: {"a_bis": 18.89, "a": 14.03, "b1": 11.31, "b2": 9.83, "c": 9.83},
    2025: {"a_bis": 19.51, "a": 14.49, "b1": 11.68, "b2": 10.15, "c": 10.15},
    2026: {"a_bis": 19.71, "a": 14.64, "b1": 11.80, "b2": 10.26, "c": 10.26},
}

# LES PLAFONDS OUTRE-MER : BOI-BAREME-000017 § 160, Pinel et Duflot outre-mer, EUR par m² et par
# mois, charges non comprises ; relus sur BOFiP le 2026-10-29 (version du 10 mars 2026 pour
# 2026, du 17 février 2025 pour 2025) ; 2024 relu le 2026-10-30 sur la version archivée du 11
# mars 2024 (BOI-BAREME-000017-20240311 § 160). Deux zones : « dom » (départements d'outre-mer,
# Saint-Martin, Saint-Pierre-et-Miquelon) et « pacifique » (Polynésie française,
# Nouvelle-Calédonie, îles Wallis et Futuna) ; le même coefficient de surface.
PLAFONDS_LOYER_M2_OUTRE_MER: dict[int, dict[str, float]] = {
    2024: {"dom": 11.65, "pacifique": 14.18},
    2025: {"dom": 12.02, "pacifique": 14.28},
    2026: {"dom": 12.21, "pacifique": 14.46},
}

# Le territoire au code INSEE (trois premiers chiffres) : Guadeloupe 971, Martinique 972,
# Guyane 973, La Réunion 974, Saint-Pierre-et-Miquelon 975, Mayotte 976, Saint-Martin 978 ;
# Wallis et Futuna 986, Polynésie française 987, Nouvelle-Calédonie 988. Saint-Barthélemy
# (977) n'est pas au barème.
_ZONE_OUTRE_MER = {
    **dict.fromkeys(("971", "972", "973", "974", "975", "976", "978"), "dom"),
    **dict.fromkeys(("986", "987", "988"), "pacifique"),
}


def zone_outre_mer_de_la_commune(code_insee: str | None) -> str | None:
    """« dom » ou « pacifique » pour une commune d'outre-mer au barème, None sinon."""
    code = (code_insee or "").strip()
    return _ZONE_OUTRE_MER.get(code[:3]) if len(code) == 5 else None


COEFFICIENT_MIN_SURFACE = 19.0
COEFFICIENT_BASE = 0.7
COEFFICIENT_MAX = 1.2


def coefficient_surface(surface: float) -> float | None:
    """0,7 + 19 / S, arrondi au centième, plafonné à 1,2 (BOI-IR-RICI-360-20-30 § 120).
    `None` : surface nulle ou négative, rien ne se divise par zéro."""
    if surface is None or surface <= 0:
        return None
    return min(COEFFICIENT_MAX, round(COEFFICIENT_BASE + COEFFICIENT_MIN_SURFACE / surface, 2))


def plafond_loyer_mensuel(zone: str | None, surface: float | None, annee: int) -> float | None:
    """Le loyer plafond mensuel (EUR, charges non comprises) d'un logement de `surface` m² (surface
    à prendre en compte, cf. docstring du module) en zone `zone`, pour l'année `annee`."""
    bareme = (PLAFONDS_LOYER_M2_OUTRE_MER if zone in ("dom", "pacifique") else PLAFONDS_LOYER_M2).get(annee)
    if bareme is None or not zone:
        return None
    plafond_m2 = bareme.get(zone)
    coefficient = coefficient_surface(surface) if surface else None
    if plafond_m2 is None or coefficient is None:
        return None
    return plafond_m2 * coefficient * float(surface)


# LES PLAFONDS DE RESSOURCES DU LOCATAIRE : BOI-BAREME-000017 § 270 (métropole) et § 280
# (outre-mer), plafonds annuels, versions du 11 mars 2024, du 17 février 2025 et du 10 mars 2026.
# Les ressources s'entendent du revenu fiscal de référence de l'avant-dernière année précédant la
# signature du bail (art. 2 terdecies D de l'annexe III au CGI), comparé au plafond de l'année du
# bail. Lignes : personne seule, couple, puis personne seule ou couple ayant 1 à 4 personnes à
# charge ; la dernière valeur est la majoration par personne à charge à partir de la cinquième. B2
# et C partagent leur colonne ; le Denormandie suit les mêmes plafonds que le Pinel.
PLAFONDS_RESSOURCES_LOCATAIRE: dict[int, dict[str, tuple[int, ...]]] = {
    2024: {
        "a_bis": (43475, 64976, 85175, 101693, 120995, 136151, 15168),
        "a": (43475, 64976, 78104, 93556, 110753, 124630, 13886),
        "b1": (35435, 47321, 56905, 68699, 80816, 91078, 10161),
        "b2": (31892, 42588, 51215, 61830, 72735, 81971, 9142),
        "dom": (31589, 42186, 50731, 61243, 72044, 81192, 9063),
        "pacifique": (34369, 45896, 55192, 66630, 78380, 88333, 9859),
    },
    2025: {
        "a_bis": (43953, 65691, 86112, 102812, 122326, 137649, 15335),
        "a": (43953, 65691, 78963, 94585, 111971, 126001, 14039),
        "b1": (35825, 47842, 57531, 69455, 81705, 92080, 10273),
        "b2": (32243, 43056, 51778, 62510, 73535, 82873, 9243),
        "dom": (32602, 43539, 52358, 63207, 74354, 83795, 9354),
        "pacifique": (34607, 46213, 55573, 67090, 78921, 88943, 9928),
    },
    2026: {
        "a_bis": (44344, 66276, 86878, 103727, 123415, 138874, 15471),
        "a": (44344, 66276, 79666, 95427, 112968, 127122, 14164),
        "b1": (36144, 48268, 58043, 70073, 82432, 92900, 10364),
        "b2": (32530, 43439, 52239, 63066, 74189, 83611, 9325),
        "dom": (33105, 44211, 53165, 64182, 75500, 85087, 9499),
        "pacifique": (35049, 46803, 56283, 67947, 79929, 90079, 10055),
    },
}


def plafond_ressources_locataire(
    zone: str | None, en_couple: bool, personnes_a_charge: int, annee: int,
) -> int | None:
    bareme = PLAFONDS_RESSOURCES_LOCATAIRE.get(annee)
    if bareme is None or not zone or personnes_a_charge is None or personnes_a_charge < 0:
        return None
    ligne = bareme.get("b2" if zone == "c" else zone)
    if ligne is None:
        return None
    if personnes_a_charge == 0:
        return ligne[1] if en_couple else ligne[0]
    if personnes_a_charge <= 4:
        return ligne[1 + personnes_a_charge]
    return ligne[5] + (personnes_a_charge - 4) * ligne[6]
