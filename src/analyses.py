"""Analyses prêtes à l'emploi (config/analyses.yaml) : séries temporelles et répartitions de chaque tableau,
avec des commentaires calculés par des règles explicites (aucun chiffre n'est inventé).

Utilisé par le Catalogue (historique des indicateurs) et par le générateur de rapports.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import pandas as pd
import yaml

from src import donnees
from src.config import FICHIER_ANALYSES
from src.kpi import formater, nombre_fr


@dataclass
class Analyse:
    id: str
    genre: str                 # "serie" | "repartition"
    libelle: str
    sql: str
    format: str = "nombre"
    periodicite: str = "mois"
    somme: bool = True


@dataclass
class Resultat:
    analyse: Analyse
    tag: str
    points: list[tuple]                  # [(periode ou catégorie, valeur)]
    lectures: list[str] = field(default_factory=list)
    erreur: str | None = None

    def json(self) -> dict:
        a = self.analyse
        return {"id": a.id, "genre": a.genre, "libelle": a.libelle, "format": a.format, "tag": self.tag,
                "etiquettes": [_etiquette(p, a.periodicite) if a.genre == "serie" else str(p) for p, _ in self.points],
                "valeurs": [None if _vide(v) else float(v) for _, v in self.points],
                "affichees": [fmt(v, a.format) for _, v in self.points],
                "lectures": self.lectures, "erreur": self.erreur}


def _vide(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x)) or x is pd.NaT


def fmt(x, format_: str) -> str:
    """Valeur mise en forme ; les « monnaie_abrege » restent lisibles même petites."""
    if _vide(x):
        return "—"
    return formater(x, format_)


def pct(x: float, dec: int = 1) -> str:
    return f"{'+' if x > 0 else ''}{nombre_fr(x * 100, dec)} %".replace("+-", "−").replace("-", "−")


def _etiquette(p, periodicite: str) -> str:
    if isinstance(p, (pd.Timestamp,)) or hasattr(p, "strftime"):
        p = pd.Timestamp(p)
        return {"mois": p.strftime("%m/%Y"), "jour": p.strftime("%d/%m/%Y")}.get(periodicite, p.strftime("%Y"))
    if isinstance(p, float) and p.is_integer():
        return str(int(p))
    return str(p)


# ---------------------------------------------------------------- lecture du fichier de configuration
@lru_cache(maxsize=4)
def _lire(chemin: str, mtime: float) -> dict[str, list[Analyse]]:
    brut = yaml.safe_load(Path(chemin).read_text(encoding="utf-8")) or {}
    res = {}
    for tag, c in brut.items():
        liste = []
        for genre, cle in (("serie", "series"), ("repartition", "repartitions")):
            for a in c.get(cle) or []:
                liste.append(Analyse(id=a["id"], genre=genre, libelle=a["libelle"], sql=a["sql"],
                                     format=a.get("format", "nombre"), periodicite=a.get("periodicite", "mois"),
                                     somme=a.get("somme", True)))
        res[tag] = liste
    return res


def analyses(tag: str, chemin: Path = FICHIER_ANALYSES) -> list[Analyse]:
    if not chemin.exists():
        return []
    return _lire(str(chemin), chemin.stat().st_mtime).get(tag, [])


def trouver(tag: str, id_: str) -> Analyse | None:
    return next((a for a in analyses(tag) if a.id == id_), None)


# ---------------------------------------------------------------- exécution + commentaires
def executer(tag: str, a: Analyse) -> Resultat:
    try:
        donnees.charger(tag)
        df = donnees.executer(a.sql, [tag])
    except Exception as e:
        return Resultat(a, tag, [], erreur=str(e)[:300])
    if df.empty or len(df.columns) < 2:
        return Resultat(a, tag, [], erreur="aucune donnée")
    points = [(p, None if _vide(v) else float(v)) for p, v in zip(df.iloc[:, 0], df.iloc[:, 1])]
    r = Resultat(a, tag, points)
    r.lectures = lire_serie(r) if a.genre == "serie" else lire_repartition(r)
    return r


def lire_serie(r: Resultat) -> list[str]:
    """Meilleure / plus faible période, évolution entre la première et la dernière période complète, tendance."""
    a, pts = r.analyse, [(p, v) for p, v in r.points if v is not None]
    if len(pts) < 2:
        return ["Trop peu de périodes pour commenter l'évolution."]
    nom = {"mois": "mois", "jour": "jour", "annee": "année"}.get(a.periodicite, "période")
    eti = lambda p: _etiquette(p, a.periodicite)
    out = []
    meilleur = max(pts, key=lambda x: x[1])
    pire = min(pts, key=lambda x: x[1])
    feminin = nom == "année"
    out.append(f"{'Meilleure' if feminin else 'Meilleur'} {nom} : {eti(meilleur[0])} ({fmt(meilleur[1], a.format)}) ; "
               f"{'la plus faible' if feminin else 'le plus faible'} : {eti(pire[0])} ({fmt(pire[1], a.format)}).")
    # la dernière période mensuelle est souvent incomplète : on la signale et on l'exclut de l'évolution
    complets = pts
    if a.periodicite == "mois" and len(pts) >= 4:
        dernier = pts[-1][1]
        mediane = sorted(v for _, v in pts[-7:-1])[len(pts[-7:-1]) // 2]
        if mediane and dernier < 0.6 * mediane:
            complets = pts[:-1]
            out.append(f"Le dernier mois ({eti(pts[-1][0])}) est nettement plus bas : il est probablement incomplet "
                       "et n'est pas pris en compte dans l'évolution.")
    debut, fin = complets[0], complets[-1]
    if debut[1]:
        evo = fin[1] / debut[1] - 1
        sens = "hausse" if evo > 0.02 else "baisse" if evo < -0.02 else "stabilité"
        out.append(f"Évolution entre {eti(debut[0])} et {eti(fin[0])} : {pct(evo)} ({sens}), "
                   f"de {fmt(debut[1], a.format)} à {fmt(fin[1], a.format)}.")
    # tendance récente : moyenne des 3 dernières périodes complètes vs 3 précédentes
    if len(complets) >= 6:
        recent = sum(v for _, v in complets[-3:]) / 3
        avant = sum(v for _, v in complets[-6:-3]) / 3
        if avant:
            out.append(f"Sur les 3 dernières périodes, la moyenne est de {fmt(recent, a.format)}, soit {pct(recent / avant - 1)} "
                       "par rapport aux 3 précédentes.")
    return out


def lire_repartition(r: Resultat) -> list[str]:
    """N°1 et sa part, concentration des 3 premiers, dernier élément."""
    a, pts = r.analyse, [(c, v) for c, v in r.points if v is not None]
    if not pts:
        return []
    out = []
    premier, dernier = pts[0], pts[-1]
    total = sum(v for _, v in pts)
    if a.somme and total > 0 and all(v >= 0 for _, v in pts):
        part = premier[1] / total
        out.append(f"N°1 : « {premier[0]} » avec {fmt(premier[1], a.format)} ({pct(part).lstrip('+')} du total affiché).")
        if len(pts) > 3:
            top3 = sum(v for _, v in pts[:3]) / total
            out.append(f"Les 3 premiers représentent {pct(top3).lstrip('+')} du total affiché"
                       + (" : forte concentration, dépendance à surveiller." if top3 > 0.75 else "."))
        if part > 0.5 and len(pts) > 2:
            out.append(f"« {premier[0]} » pèse à lui seul plus de la moitié du total : point de vigilance.")
    else:
        out.append(f"N°1 : « {premier[0]} » ({fmt(premier[1], a.format)}).")
        if len(pts) > 1 and premier[1] is not None and dernier[1] is not None:
            ecart = premier[1] - dernier[1]
            # l'écart entre deux taux s'exprime en points
            ecart_txt = f"{nombre_fr(ecart * 100, 2)} pts" if a.format == "pourcentage" else fmt(ecart, a.format)
            out.append(f"Écart entre le premier et le dernier affiché : {ecart_txt}.")
        negatifs = [c for c, v in pts if v < 0]
        if negatifs:
            out.append(f"{len(negatifs)} élément(s) en négatif : {', '.join(f'« {c} »' for c in negatifs[:5])}.")
    if len(pts) > 1:
        out.append(f"Dernier affiché : « {dernier[0]} » ({fmt(dernier[1], a.format)}).")
    return out


# ---------------------------------------------------------------- qualité des données
def qualite(tag: str) -> list[dict]:
    """Par table : lignes, colonnes, cellules manquantes (%), lignes en double."""
    etat = donnees.charger(tag)
    res = []
    for nom, info in etat.tables.items():
        try:
            df = donnees.executer(f'SELECT * FROM "{tag}"."{nom}"', [tag])
        except Exception:
            continue
        cellules = df.shape[0] * max(df.shape[1], 1)
        manquantes = int(df.isna().sum().sum())
        try:
            doublons = int(df.duplicated().sum())
        except TypeError:                       # colonnes non hachables
            doublons = 0
        res.append({"table": nom, "lignes": int(df.shape[0]), "colonnes": int(df.shape[1]),
                    "manquantes_pct": manquantes / cellules if cellules else 0.0, "doublons": doublons})
    return res
