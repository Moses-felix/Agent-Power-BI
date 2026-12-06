"""Lecture du modèle sémantique Power BI (format PBIP / TMDL) : tables, colonnes, mesures DAX,
relations et requêtes Power Query (M).

Le modèle donne le SENS MÉTIER des données : l'agent l'utilise pour reprendre les définitions
exactes des indicateurs du rapport (ex. « Marge » = DIVIDE([Profit], [Ventes])).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

# Tables générées automatiquement par Power BI (dates locales) : sans intérêt pour l'utilisateur
_TABLES_AUTO = re.compile(r"^(LocalDateTable_|DateTableTemplate_)")
# Mesures de mise en forme (couleurs, icônes, SVG, thème...) : masquées par défaut
_MESURES_TECHNIQUES = re.compile(r"^(couleur|color|colour|icône|icone|icon|svg|thème|theme|fond|background|"
                                 r"font|police|libellé|label|titre dynamique|tooltip|infobulle|url)", re.I)


@dataclass
class Colonne:
    nom: str
    type: str = ""
    source: str = ""          # sourceColumn (nom dans la requête M)
    expression: str = ""      # colonne calculée DAX
    format: str = ""
    masquee: bool = False


@dataclass
class Mesure:
    nom: str
    table: str
    expression: str
    description: str = ""
    dossier: str = ""
    format: str = ""
    masquee: bool = False

    @property
    def technique(self) -> bool:
        return bool(_MESURES_TECHNIQUES.match(self.nom)) or "couleur" in self.dossier.lower() \
            or bool(re.fullmatch(r'\s*(IF\(.*)?"#[0-9A-Fa-f]{6}".*', self.expression.replace("\n", " ")))


@dataclass
class TablePbi:
    nom: str
    description: str = ""
    colonnes: list[Colonne] = field(default_factory=list)
    mesures: list[Mesure] = field(default_factory=list)
    requete_m: str = ""
    masquee: bool = False


@dataclass
class Relation:
    de: str
    vers: str
    active: bool = True
    filtrage: str = "simple"


@dataclass
class Modele:
    nom: str
    tables: dict[str, TablePbi]
    relations: list[Relation]
    parametres: dict[str, str]

    @property
    def mesures(self) -> list[Mesure]:
        return [m for t in self.tables.values() for m in t.mesures]


# ------------------------------------------------------------------------------ analyse TMDL
def _nom(brut: str) -> str:
    brut = brut.strip()
    if brut.startswith("'") and brut.endswith("'"):
        return brut[1:-1].replace("''", "'")
    return brut


def _indent(ligne: str) -> int:
    return len(ligne) - len(ligne.lstrip("\t"))


_ENTETE = re.compile(r"^(measure|column|partition|hierarchy|calculationGroup|calculationItem)\s+"
                     r"('(?:[^']|'')*'|[^=\s]+(?:\s+[^=\s]+)*?)\s*(=\s*(.*))?$")


def _bloc_expression(lignes: list[str], i: int, debut: str, niveau: int) -> tuple[str, int]:
    """Expression d'une mesure / colonne : reste de la ligne d'en-tête + lignes plus indentées
    (ou bloc ``` ... ```). Renvoie (expression, index de la ligne suivante)."""
    morceaux = []
    if debut.strip().startswith("```"):
        i += 1
        while i < len(lignes) and not lignes[i].strip().startswith("```"):
            morceaux.append(lignes[i].strip("\t")); i += 1
        return "\n".join(morceaux).strip(), i + 1
    if debut.strip():
        morceaux.append(debut.strip())
    i += 1
    while i < len(lignes):
        l = lignes[i]
        if l.strip() and _indent(l) <= niveau + 1:
            break
        morceaux.append(l[niveau + 2:] if _indent(l) >= niveau + 2 else l.strip())
        i += 1
    return "\n".join(morceaux).strip(), i


def _proprietes(lignes: list[str], i: int, niveau: int) -> tuple[dict, int]:
    """Propriétés « clé: valeur » d'un objet (indentées de niveau+1). Renvoie (props, index suivant)."""
    props = {}
    while i < len(lignes):
        l = lignes[i]
        if l.strip() and _indent(l) <= niveau:
            break
        if _indent(l) == niveau + 1:
            m = re.match(r"^\s*(\w+)\s*:\s*(.*)$", l)
            if m:
                props[m.group(1)] = m.group(2).strip()
            elif l.strip() in ("isHidden",):
                props["isHidden"] = "true"
            elif re.match(r"^\s*source\s*=", l):          # partition : source = <M>
                expr, i = _bloc_expression(lignes, i, l.split("=", 1)[1], niveau + 1)
                props["source"] = expr
                continue
        i += 1
    return props, i


def lire_table(chemin: Path) -> TablePbi:
    lignes = chemin.read_text(encoding="utf-8").splitlines()
    table, description = None, []
    i = 0
    while i < len(lignes):
        l = lignes[i]
        s = l.strip()
        niv = _indent(l)
        if s.startswith("///"):
            description.append(s[3:].strip()); i += 1; continue
        if niv == 0 and s.startswith("table "):
            table = TablePbi(nom=_nom(s[6:]), description=" ".join(description)); description = []
            i += 1; continue
        if table is None:
            i += 1; continue
        if niv == 0 and s == "isHidden" or (niv == 1 and s == "isHidden"):
            table.masquee = True; i += 1; continue
        m = _ENTETE.match(s) if niv == 1 else None
        if not m:
            if s and not s.startswith("///"):
                description = []
            i += 1; continue
        genre, nom, a_expr, reste = m.group(1), _nom(m.group(2)), m.group(3), m.group(4) or ""
        expr = ""
        if a_expr:
            expr, i = _bloc_expression(lignes, i, reste, niv)
        else:
            i += 1
        props, i = _proprietes(lignes, i, niv)
        desc = " ".join(description); description = []
        if genre == "measure":
            table.mesures.append(Mesure(nom=nom, table=table.nom, expression=expr, description=desc,
                                        dossier=props.get("displayFolder", ""), format=props.get("formatString", ""),
                                        masquee=props.get("isHidden") == "true"))
        elif genre == "column":
            table.colonnes.append(Colonne(nom=nom, type=props.get("dataType", ""), source=props.get("sourceColumn", ""),
                                          expression=expr, format=props.get("formatString", ""),
                                          masquee=props.get("isHidden") == "true"))
        elif genre == "partition" and props.get("source"):
            table.requete_m = props["source"]
    if table is None:
        raise ValueError(f"Aucune table dans {chemin.name}")
    return table


def _relations(chemin: Path) -> list[Relation]:
    if not chemin.exists():
        return []
    rel, res = None, []
    for l in chemin.read_text(encoding="utf-8").splitlines():
        s = l.strip()
        if s.startswith("relationship "):
            rel = {"de": "", "vers": "", "active": True, "filtrage": "simple"}; res.append(rel)
        elif rel is not None and ":" in s:
            k, v = (x.strip() for x in s.split(":", 1))
            if k == "fromColumn":
                rel["de"] = v.replace("'", "")
            elif k == "toColumn":
                rel["vers"] = v.replace("'", "")
            elif k == "isActive":
                rel["active"] = v != "false"
            elif k == "crossFilteringBehavior":
                rel["filtrage"] = "double" if v == "bothDirections" else v
    return [Relation(**r) for r in res]


def _parametres(chemin: Path) -> dict[str, str]:
    """Paramètres Power Query (expressions.tmdl) : DossierSource = "…" etc."""
    if not chemin.exists():
        return {}
    res = {}
    for m in re.finditer(r"^expression\s+('(?:[^']|'')*'|\S+)\s*=\s*(\"[^\"]*\")", chemin.read_text(encoding="utf-8"), re.M):
        res[_nom(m.group(1))] = m.group(2).strip('"')
    return res


@lru_cache(maxsize=32)
def _charger(dossier: str, signature: float) -> Modele:
    d = Path(dossier) / "definition"
    tables = {}
    for f in sorted((d / "tables").glob("*.tmdl")):
        try:
            t = lire_table(f)
        except Exception:
            continue
        if not _TABLES_AUTO.match(t.nom):
            tables[t.nom] = t
    return Modele(nom=Path(dossier).stem.replace(".SemanticModel", ""), tables=tables,
                  relations=[r for r in _relations(d / "relationships.tmdl")
                             if not _TABLES_AUTO.match(r.de) and not _TABLES_AUTO.match(r.vers)],
                  parametres=_parametres(d / "expressions.tmdl"))


def charger(dossier_modele: Path | None) -> Modele | None:
    """Modèle sémantique d'un tableau (mis en cache, relu si un fichier TMDL change)."""
    if not dossier_modele or not (dossier_modele / "definition").exists():
        return None
    sig = max((f.stat().st_mtime for f in (dossier_modele / "definition").rglob("*.tmdl")), default=0)
    return _charger(str(dossier_modele), sig)


# ------------------------------------------------------------------------------ recherche
def _norm(t: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()


def chercher_mesures(modele: Modele, mot_cle: str = "", inclure_techniques: bool = False) -> list[Mesure]:
    """Mesures dont le nom, le dossier, la description ou l'expression contient le mot-clé
    (sans tenir compte des accents ni de la casse). Les correspondances sur le nom passent en premier."""
    mc = _norm(mot_cle.strip())
    res = []
    for m in modele.mesures:
        if m.technique and not inclure_techniques:
            continue
        if not mc:
            res.append((0, m)); continue
        if mc in _norm(m.nom):
            res.append((0 if _norm(m.nom) == mc else 1, m))
        elif mc in _norm(m.dossier) or mc in _norm(m.description):
            res.append((2, m))
        elif mc in _norm(m.expression):
            res.append((3, m))
    return [m for _, m in sorted(res, key=lambda x: x[0])]


def trouver_mesure(modele: Modele, nom: str) -> Mesure | None:
    n = _norm(nom.strip().strip("[]'"))
    return next((m for m in modele.mesures if _norm(m.nom) == n), None)


def trouver_table(modele: Modele, nom: str) -> TablePbi | None:
    n = _norm(nom.strip().strip("'"))
    return next((t for t in modele.tables.values() if _norm(t.nom) == n), None)


def resume(modele: Modele) -> str:
    """Vue d'ensemble compacte du modèle (tables visibles, nombre de mesures, relations)."""
    lignes = [f"Modèle « {modele.nom} » : {len(modele.tables)} tables, {len(modele.mesures)} mesures."]
    for t in modele.tables.values():
        nb = sum(1 for m in t.mesures if not m.technique)
        cols = [c.nom for c in t.colonnes if not c.masquee][:12]
        lignes.append(f"- {t.nom}{' (masquée)' if t.masquee else ''} : "
                      f"{len(t.colonnes)} colonnes{f', {nb} mesures' if nb else ''}"
                      f"{' — ' + ', '.join(cols) if cols else ''}")
    if modele.relations:
        lignes.append("Relations : " + " ; ".join(f"{r.de} → {r.vers}" for r in modele.relations))
    return "\n".join(lignes)
