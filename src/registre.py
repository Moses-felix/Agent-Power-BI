"""Registre des tableaux de bord : lecture de config/tableaux.yaml et résolution des tags (/nasdaq)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

from src.config import FICHIER_REGISTRE, RACINE_PROJETS


@dataclass
class Source:
    fichier: Path
    feuilles: list[str] | None = None        # Excel : feuilles à charger (None = toutes)
    tables: dict[str, str] = field(default_factory=dict)   # Excel : feuille -> nom de table
    table: str | None = None                 # CSV : nom de table


@dataclass
class Kpi:
    libelle: str
    sql: str
    format: str = "nombre"


@dataclass
class Tableau:
    tag: str
    nom: str
    description: str
    dossier: Path
    modele: Path | None
    sources: list[Source]
    kpi: list[Kpi]
    alias: list[str] = field(default_factory=list)
    questions_exemples: list[str] = field(default_factory=list)

    @property
    def fichiers(self) -> list[Path]:
        return [s.fichier for s in self.sources]


def _lire(chemin: Path, mtime: float) -> dict[str, Tableau]:
    brut = yaml.safe_load(chemin.read_text(encoding="utf-8")) or {}
    tableaux = {}
    for tag, c in brut.items():
        dossier = RACINE_PROJETS / c["dossier"]
        sources = [Source(fichier=dossier / s["fichier"], feuilles=s.get("feuilles"),
                          tables=s.get("tables") or {}, table=s.get("table"))
                   for s in c.get("sources", [])]
        kpis = [Kpi(libelle=k["libelle"], sql=k["sql"], format=k.get("format", "nombre")) for k in c.get("kpi", [])]
        tableaux[tag] = Tableau(
            tag=tag, nom=c.get("nom", tag), description=" ".join(str(c.get("description", "")).split()),
            dossier=dossier, modele=(dossier / c["modele"]) if c.get("modele") else None,
            sources=sources, kpi=kpis, alias=[a.lower() for a in c.get("alias", [])],
            questions_exemples=c.get("questions_exemples", []))
    return tableaux


@lru_cache(maxsize=4)
def _lire_cache(chemin: str, mtime: float) -> dict[str, Tableau]:
    return _lire(Path(chemin), mtime)


def tableaux(chemin: Path = FICHIER_REGISTRE) -> dict[str, Tableau]:
    """Tous les tableaux du registre (relu automatiquement si le YAML change)."""
    return _lire_cache(str(chemin), chemin.stat().st_mtime)


def trouver(tag: str) -> Tableau | None:
    """Tableau correspondant à un tag ou un alias (« /NASDAQ », « ia »...)."""
    t = tag.strip().lstrip("/").lower()
    tous = tableaux()
    if t in tous:
        return tous[t]
    return next((tb for tb in tous.values() if t in tb.alias), None)


def extraire_tags(texte: str) -> tuple[list[str], list[str], str]:
    """Sépare les tags d'un message.

    Renvoie (tags reconnus, tags inconnus, texte restant). Seuls les tags placés en tête de message
    sont interprétés (« /nasdaq /crypto compare... ») : un « /mot » au milieu d'une phrase reste du texte.
    """
    reconnus, inconnus = [], []
    reste = texte.strip()
    while True:
        m = re.match(r"/([\w-]+)\s*", reste)
        if not m:
            break
        tb = trouver(m.group(1))
        if tb:
            if tb.tag not in reconnus:
                reconnus.append(tb.tag)
        else:
            inconnus.append(m.group(1))
        reste = reste[m.end():]
    return reconnus, inconnus, reste.strip()
