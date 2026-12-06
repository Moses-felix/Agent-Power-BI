"""Chargement des fichiers de données des tableaux de bord dans DuckDB et requêtes en lecture seule.

Chaque tableau devient un schéma DuckDB nommé d'après son tag (nasdaq.cours, superstore.transactions...).
Le chargement est paresseux (au premier usage) et refait automatiquement quand un fichier change
(les crons mettent les données à jour chaque jour).
"""
from __future__ import annotations

import json
import re
import warnings
import threading
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import pandas as pd

from src.config import DOSSIER_DEMO
from src.registre import Tableau, tableaux

_verrou = threading.RLock()
_con = duckdb.connect(":memory:")
_con.execute("SET enable_external_access = false")   # aucune lecture / écriture de fichier depuis le SQL
_etat: dict[str, "EtatChargement"] = {}


@dataclass
class EtatChargement:
    signature: tuple
    tables: dict[str, dict] = field(default_factory=dict)   # nom -> {fichier, feuille, lignes, colonnes_retirees}
    erreurs: list[str] = field(default_factory=list)


def nom_sql(texte: str) -> str:
    """« Chiffre d'affaires » -> chiffre_d_affaires ; « Opérations sur titres » -> operations_sur_titres."""
    t = unicodedata.normalize("NFKD", str(texte)).encode("ascii", "ignore").decode()
    t = re.sub(r"[^0-9a-zA-Z]+", "_", t).strip("_").lower()
    return t if t and not t[0].isdigit() else f"t_{t}"


def _manifeste() -> dict:
    """Version en ligne : description des tables figées (date de mise à jour, fichier d'origine...)."""
    f = DOSSIER_DEMO / "manifeste.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _signature(tb: Tableau) -> tuple:
    if DOSSIER_DEMO:
        return (tb.tag, _manifeste().get(tb.tag, {}).get("date"))
    return tuple((str(f), f.stat().st_mtime if f.exists() else None) for f in tb.fichiers)


def _lire_csv(chemin: Path) -> pd.DataFrame:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return pd.read_csv(chemin, sep=None, engine="python", encoding=enc)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Encodage non reconnu : {chemin.name}")


def _nettoyer(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Retire les colonnes d'images (base64) trop lourdes et convertit les colonnes de dates."""
    df = df.copy()
    df.columns = [str(c).replace("﻿", "").strip() for c in df.columns]
    df = df.loc[:, [not c.startswith("Unnamed:") or df[c].notna().any() for c in df.columns]]
    retirees = []
    for c in df.columns:
        if df[c].dtype == object or str(df[c].dtype).startswith("str"):
            s = df[c].dropna().astype(str)
            if len(s) and (s.str.startswith("data:").mean() > 0.5 or s.str.len().median() > 3000):
                retirees.append(c)
                continue
            if "date" in c.lower() and len(s):
                with warnings.catch_warnings():         # formats de date variés : pas d'avertissement
                    warnings.simplefilter("ignore")
                    conv = pd.to_datetime(df[c], errors="coerce", dayfirst=not s.iloc[0][:4].isdigit())
                if conv.notna().sum() >= 0.9 * df[c].notna().sum():
                    df[c] = conv
    return df.drop(columns=retirees), retirees


def _tables_source(src) -> list[tuple[str, str | None, pd.DataFrame]]:
    """[(nom_table, feuille, dataframe)] pour une source du registre."""
    f = src.fichier
    if f.suffix.lower() == ".csv":
        return [(src.table or nom_sql(f.stem), None, _lire_csv(f))]
    feuilles = pd.read_excel(f, sheet_name=src.feuilles if src.feuilles else None)
    return [(src.tables.get(nom) or nom_sql(nom), nom, df) for nom, df in feuilles.items()]


def charger(tag: str, forcer: bool = False) -> EtatChargement:
    """Charge (ou recharge si un fichier a changé) les tables d'un tableau dans le schéma <tag>."""
    tb = tableaux()[tag]
    sig = _signature(tb)
    with _verrou:
        etat = _etat.get(tag)
        if etat and etat.signature == sig and not forcer:
            return etat
        etat = EtatChargement(signature=sig)
        _con.execute(f'DROP SCHEMA IF EXISTS "{tag}" CASCADE')
        _con.execute(f'CREATE SCHEMA "{tag}"')
        if DOSSIER_DEMO:                                # version en ligne : tables figées en Parquet
            for nom, meta in _manifeste().get(tag, {}).get("tables", {}).items():
                df = pd.read_parquet(DOSSIER_DEMO / "tables" / tag / f"{nom}.parquet")
                _con.register("_df_tmp", df)
                _con.execute(f'CREATE TABLE "{tag}"."{nom}" AS SELECT * FROM _df_tmp')
                _con.unregister("_df_tmp")
                etat.tables[nom] = {**meta, "lignes": len(df)}
            _etat[tag] = etat
            return etat
        for src in tb.sources:
            if not src.fichier.exists():
                etat.erreurs.append(f"Fichier introuvable : {src.fichier}")
                continue
            try:
                for nom, feuille, df in _tables_source(src):
                    df, retirees = _nettoyer(df)
                    _con.register("_df_tmp", df)
                    _con.execute(f'CREATE TABLE "{tag}"."{nom}" AS SELECT * FROM _df_tmp')
                    _con.unregister("_df_tmp")
                    etat.tables[nom] = {"fichier": src.fichier.name, "feuille": feuille, "lignes": len(df),
                                        "colonnes_retirees": retirees}
            except Exception as e:                      # un fichier illisible n'empêche pas les autres
                etat.erreurs.append(f"{src.fichier.name} : {e}")
        _etat[tag] = etat
        return etat


def date_donnees(tag: str) -> pd.Timestamp | None:
    """Date de dernière modification des fichiers du tableau (= dernière mise à jour par le cron)."""
    if DOSSIER_DEMO:
        d = _manifeste().get(tag, {}).get("date")
        return pd.Timestamp(d).tz_convert("Europe/Paris") if d else None
    dates = [m for _, m in _signature(tableaux()[tag]) if m]
    return pd.Timestamp(max(dates), unit="s").tz_localize("UTC").tz_convert("Europe/Paris") if dates else None


def colonnes(tag: str, table: str) -> list[tuple[str, str]]:
    charger(tag)
    with _verrou:
        rows = _con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = ? AND table_name = ? ORDER BY ordinal_position", [tag, table]).fetchall()
    return [(r[0], r[1]) for r in rows]


# ---------------------------------------------------------------- requêtes en lecture seule
_INTERDITS = re.compile(
    r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|export|import|install|load|pragma|"
    r"set|reset|call|checkpoint|vacuum|grant|truncate|use)\b|read_(csv|parquet|json|text|blob)|"
    r"\b(glob|getenv)\s*\(|\b(from|join)\s*''", re.I)


class RequeteRefusee(ValueError):
    pass


def verifier_requete(sql: str) -> str:
    """Accepte uniquement une requête SELECT / WITH unique, sans accès fichier ni modification."""
    s = sql.strip().rstrip(";").strip()
    sans_chaines = re.sub(r"'(?:[^']|'')*'", "''", s)          # ignore le contenu des textes 'Won'...
    sans_chaines = re.sub(r'"(?:[^"]|"")*"', '""', sans_chaines)  # et des noms de colonnes "Order Date"
    if not re.match(r"^(select|with|from|values|summarize|describe)\b", sans_chaines, re.I):
        raise RequeteRefusee("Seules les requêtes de lecture (SELECT / WITH) sont autorisées.")
    if ";" in sans_chaines:
        raise RequeteRefusee("Une seule requête à la fois (pas de « ; »).")
    m = _INTERDITS.search(sans_chaines)
    if m:
        raise RequeteRefusee(f"Instruction non autorisée : « {m.group(0)} ».")
    return s


def executer(sql: str, tags: list[str] | None = None) -> pd.DataFrame:
    """Exécute une requête de lecture et renvoie un DataFrame (les tableaux cités sont chargés avant)."""
    s = verifier_requete(sql)
    a_charger = set(tags or [])
    for tag in tableaux():
        if re.search(rf'(?<![\w"]){re.escape(tag)}\s*\.|"{re.escape(tag)}"\s*\.', s, re.I):
            a_charger.add(tag)
    for tag in a_charger:
        charger(tag)
    with _verrou:
        return _con.execute(s).df()
