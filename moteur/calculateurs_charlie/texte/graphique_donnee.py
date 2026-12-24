"""Les graduations et les valeurs courtes d'un graphique."""

from __future__ import annotations
from decimal import ROUND_HALF_UP, Decimal
_NBSP = "\u00a0"
_FINE = "\u202f"


def _milliers(n: int) -> str:
    return f"{n:,}".replace(",", _FINE)


def _decimal_fr(v: float, decimales: int) -> str:
    quantum = Decimal(1).scaleb(-decimales)
    texte = str(Decimal(str(v)).quantize(quantum, rounding=ROUND_HALF_UP))
    if decimales:
        texte = texte.rstrip("0").rstrip(".")
    if texte.startswith("-") and not texte.strip("-0."):
        texte = texte[1:]
    return texte.replace(".", ",")


def valeur_courte(v: float, unite: str) -> str:
    """Une valeur d'axe ou d'étiquette, courte : « 150 k€ », « 1,2 M€ », « 35 % »."""
    if unite == "pct":
        return f"{_decimal_fr(v, 1)}{_NBSP}%"
    if unite == "nombre":
        return _decimal_fr(v, 1) if abs(v) < 999.95 else _milliers(int(_decimal_fr(v, 0)))
    a = abs(v)
    signe = "-" if v < 0 else ""
    if a >= 999_500:
        return f"{signe}{_decimal_fr(a / 1_000_000, 1 if a < 10_000_000 else 0)}{_NBSP}M€"
    if a >= 10_000:
        return f"{signe}{_milliers(int(_decimal_fr(a / 1000, 0)))}{_NBSP}k€"
    if a >= 999.5:
        return f"{signe}{_decimal_fr(a / 1000, 1)}{_NBSP}k€"
    texte = _decimal_fr(a, 0)
    return f"{signe if texte != '0' else ''}{texte}{_NBSP}€"
