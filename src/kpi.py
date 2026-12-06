"""Aperçu KPI d'un tableau de bord : exécute les requêtes « kpi » du registre et met en forme les valeurs."""
from __future__ import annotations

import math
from dataclasses import dataclass

import pandas as pd

from src import donnees
from src.registre import tableaux


@dataclass
class ValeurKpi:
    libelle: str
    valeur: str
    delta: str | None = None          # « +1,25 % »
    delta_brut: float | None = None
    detail: str | None = None
    erreur: str | None = None
    brut: float | None = None         # valeur numérique (alertes) ; None pour une date ou un texte
    format: str = "nombre"


def _vide(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x)) or (x is pd.NaT)


def nombre_fr(x: float, dec: int = 0) -> str:
    s = f"{x:,.{dec}f}".replace(",", " ").replace(".", ",")
    return s.replace(" ", " ")


def abrege(x: float) -> str:
    for seuil, suffixe in ((1e12, "Bn"), (1e9, "Md"), (1e6, "M"), (1e3, "k")):
        if abs(x) >= seuil:
            return f"{nombre_fr(x / seuil, 2)} {suffixe}"
    return nombre_fr(x, 0)


def formater(x, fmt: str) -> str:
    if _vide(x):
        return "—"
    if fmt == "texte":
        return str(x)
    if fmt == "date":
        return pd.Timestamp(x).strftime("%d/%m/%Y")
    x = float(x)
    if fmt == "entier":
        return nombre_fr(x, 0)
    if fmt == "pourcentage":
        return f"{nombre_fr(x * 100, 2)} %"
    if fmt == "monnaie":
        return f"{nombre_fr(x, 2 if abs(x) < 10_000 else 0)} $"
    if fmt == "monnaie_abrege":
        return f"{abrege(x)} $"
    if fmt == "abrege":
        return abrege(x)
    return nombre_fr(x, 2 if abs(x) < 1000 else 0)


def calculer(tag: str) -> list[ValeurKpi]:
    """Calcule les KPI d'un tableau (une erreur sur un KPI n'empêche pas les autres)."""
    tb = tableaux()[tag]
    donnees.charger(tag)
    res = []
    for k in tb.kpi:
        try:
            df = donnees.executer(k.sql, [tag])
            if df.empty:
                res.append(ValeurKpi(k.libelle, "—", detail="aucune donnée"))
                continue
            l = df.iloc[0]
            d = l.get("delta")
            d = None if _vide(d) else float(d)
            v = l.get("valeur")
            brut = None
            if k.format not in ("texte", "date") and not _vide(v):
                try:
                    brut = float(v)
                except (TypeError, ValueError):
                    brut = None
            res.append(ValeurKpi(
                libelle=k.libelle, valeur=formater(l.get("valeur"), k.format),
                delta=None if d is None else f"{'+' if d >= 0 else '−'}{nombre_fr(abs(d) * 100, 2)} %",
                delta_brut=d,
                detail=None if _vide(l.get("detail")) else (
                    formater(l["detail"], "date") if isinstance(l["detail"], pd.Timestamp) else str(l["detail"])),
                brut=brut, format=k.format))
        except Exception as e:
            res.append(ValeurKpi(k.libelle, "—", erreur=str(e), format=k.format))
    return res


def en_texte(tag: str) -> str:
    """KPI sous forme de texte (pour l'agent)."""
    lignes = []
    for v in calculer(tag):
        t = f"- {v.libelle} : {v.valeur}"
        if v.delta:
            t += f" ({v.delta})"
        if v.detail:
            t += f" — {v.detail}"
        if v.erreur:
            t += f" [erreur : {v.erreur[:120]}]"
        lignes.append(t)
    return "\n".join(lignes)
