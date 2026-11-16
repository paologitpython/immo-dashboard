"""Mise en forme française des nombres affichés dans le dashboard."""

from __future__ import annotations

import pandas as pd

ESPACE_FINE = " "  # espace insécable fine : séparateur de milliers
NON_DISPONIBLE = "n. d."


def entier(valeur) -> str:
    """12345.6 -> « 12 346 »."""
    if valeur is None or pd.isna(valeur):
        return NON_DISPONIBLE
    return f"{valeur:,.0f}".replace(",", ESPACE_FINE)


def euros(valeur) -> str:
    """12345.6 -> « 12 346 € »."""
    if valeur is None or pd.isna(valeur):
        return NON_DISPONIBLE
    return f"{entier(valeur)}{ESPACE_FINE}€"


def euros_m2(valeur) -> str:
    if valeur is None or pd.isna(valeur):
        return NON_DISPONIBLE
    return f"{entier(valeur)}{ESPACE_FINE}€/m²"


def surface(valeur) -> str:
    if valeur is None or pd.isna(valeur):
        return NON_DISPONIBLE
    return f"{entier(valeur)}{ESPACE_FINE}m²"


def pourcentage(valeur, decimales: int = 1) -> str:
    """0.0345 -> « +3,5 % »."""
    if valeur is None or pd.isna(valeur):
        return NON_DISPONIBLE
    texte = f"{valeur * 100:+.{decimales}f}".replace(".", ",")
    return f"{texte}{ESPACE_FINE}%"
