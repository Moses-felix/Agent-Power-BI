"""Guide de découverte d'un tableau de bord : ce qu'il contient et ce qu'on peut lui demander.

Assemble config/guides.yaml (explications des KPI, questions par thème) avec ce qui se calcule tout seul :
tables disponibles (lignes, colonnes) et indicateurs du rapport Power BI (mesures DAX, par dossier).
"""
from __future__ import annotations

import re
from functools import lru_cache

import yaml

from src import donnees, modele_pbi
from src.config import DOSSIER_PROJET
from src.registre import tableaux

FICHIER_GUIDES = DOSSIER_PROJET / "config" / "guides.yaml"

# dossiers de mesures purement visuels (mise en page, couleurs, SVG, cartes...) : sans intérêt pour l'utilisateur
_DOSSIERS_VISUELS = re.compile(r"mise en page|svg|card|carte|couleur|color|format|s[ée]lection|selection|tooltip|"
                               r"s[ée]lecteur|titre|title|ic[oô]ne|icon|image|th[eè]me|layout|visuel", re.I)
_NOMS_VISUELS = re.compile(r"colou?r|couleur|toggle|transparent|convert|green|\bred\b|rouge|\bvert\b|arrow|fl[eè]che|"
                           r"label|libell|ic[oô]ne|icon|svg|url|image|tooltip|titre|title|format|selected|"
                           r"s[ée]lection|dummy|blank|spacer|placeholder|bouton|button", re.I)
MESURES_MAX = 60


@lru_cache(maxsize=4)
def _lire(mtime: float) -> dict:
    return yaml.safe_load(FICHIER_GUIDES.read_text(encoding="utf-8")) or {}


def _guides() -> dict:
    return _lire(FICHIER_GUIDES.stat().st_mtime) if FICHIER_GUIDES.exists() else {}


def _dossier_lisible(dossier: str) -> str:
    """« 1. Indicateurs\\Écarts » -> « Indicateurs » ; vide -> « Indicateurs »."""
    haut = (dossier or "").replace("/", "\\").split("\\")[0]
    haut = re.sub(r"^\s*\d+\s*[.\-–)]\s*", "", haut).strip()
    return haut or "Indicateurs"


def mesures_du_rapport(tag: str) -> list[dict]:
    """[{dossier, mesures: [{nom, description}]}] : mesures utiles du modèle Power BI, regroupées par dossier."""
    tb = tableaux()[tag]
    try:
        modele = modele_pbi.charger(tb.modele)
    except Exception:
        return []
    groupes: dict[str, list[dict]] = {}
    n = 0
    for m in modele.mesures if modele else []:
        if m.technique or m.masquee or _DOSSIERS_VISUELS.search(m.dossier or "") \
                or _NOMS_VISUELS.search(m.nom) or m.nom.startswith("_"):
            continue
        if n >= MESURES_MAX:
            break
        groupes.setdefault(_dossier_lisible(m.dossier), []).append({"nom": m.nom, "description": m.description})
        n += 1
    return [{"dossier": d, "mesures": ms} for d, ms in groupes.items()]


def tables_disponibles(tag: str) -> list[dict]:
    etat = donnees.charger(tag)
    res = []
    for nom, meta in etat.tables.items():
        cols = [c for c, _ in donnees.colonnes(tag, nom)]
        res.append({"nom": nom, "lignes": meta.get("lignes"), "colonnes": cols})
    return res


def guide(tag: str) -> dict:
    tb = tableaux()[tag]
    g = _guides().get(tag, {})
    explications = g.get("kpi") or {}
    themes = g.get("themes") or ([{"titre": "Exemples", "questions": tb.questions_exemples}]
                                 if tb.questions_exemples else [])
    return {
        "tag": tag, "nom": tb.nom, "alias": tb.alias,
        "a_savoir": " ".join(str(g.get("a_savoir") or tb.description).split()),
        "kpi": [{"libelle": k.libelle, "explication": explications.get(k.libelle, "")} for k in tb.kpi],
        "themes": themes,
        "tables": tables_disponibles(tag),
        "mesures": mesures_du_rapport(tag),
    }


def a_savoir(tag: str) -> str:
    """Présentation du tableau pour un lecteur (sans les consignes techniques destinées à l'agent)."""
    g = _guides().get(tag) or {}
    texte = g.get("a_savoir") or tableaux()[tag].description.split("ATTENTION")[0]
    return " ".join(str(texte).split())


def explication_kpi(tag: str, libelle: str) -> str:
    return ((_guides().get(tag) or {}).get("kpi") or {}).get(libelle, "")


def en_markdown(tag: str) -> str:
    """Version texte du guide (commande /guide)."""
    g = guide(tag)
    lignes = [f"### {g['nom']} · `/{tag}`", "", g["a_savoir"], "", "**Les KPI affichés**", ""]
    lignes += [f"- **{k['libelle']}** : {k['explication'] or '—'}" for k in g["kpi"]]
    lignes += ["", "**Exemples de questions**", ""]
    for th in g["themes"]:
        lignes.append(f"- *{th['titre']}* : " + " · ".join(f"« {q} »" for q in th["questions"]))
    if g["mesures"]:
        noms = [m["nom"] for grp in g["mesures"] for m in grp["mesures"]][:15]
        lignes += ["", f"**Indicateurs du rapport Power BI** (extrait) : {', '.join(noms)}…",
                   "Demandez par exemple : « Que mesure l'indicateur X ? »"]
    return "\n".join(lignes)
