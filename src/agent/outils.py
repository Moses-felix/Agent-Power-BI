"""Outils de l'agent : données (DuckDB), modèle Power BI (mesures DAX, requêtes M), KPI, graphiques, statistiques."""
from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd
import plotly.express as px
from langchain_core.tools import tool

from src import donnees, kpi, modele_pbi, prevision
from src.agent.contexte import session
from src.config import LIGNES_MAX_RESULTAT
from src.registre import tableaux, trouver


def _md(df: pd.DataFrame, n: int = LIGNES_MAX_RESULTAT) -> str:
    """Tableau markdown compact (nombres arrondis, textes longs tronqués)."""
    d = df.head(n).copy()

    def nombre(v) -> str:
        # Milliers séparés par une espace (le LLM recopie mieux « 63 026 791 » que « 63026791 »),
        # jamais de notation scientifique.
        if pd.isna(v):
            return ""
        if abs(v) < 1000:
            return f"{v:.4f}".rstrip("0").rstrip(".")
        texte = f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 10_000 else f"{v:,.2f}".removesuffix(".00")
        return texte.replace(",", " ") if abs(v) >= 10_000 else texte.replace(",", "")

    for c in d.columns:
        if pd.api.types.is_bool_dtype(d[c]):
            continue
        if pd.api.types.is_float_dtype(d[c]) or pd.api.types.is_integer_dtype(d[c]):
            d[c] = d[c].map(nombre)
        elif pd.api.types.is_datetime64_any_dtype(d[c]):
            d[c] = d[c].dt.strftime("%Y-%m-%d").where(d[c].dt.normalize() == d[c], d[c].astype(str))
        elif d[c].dtype == object:
            d[c] = d[c].map(lambda v: (str(v)[:150] + "…") if isinstance(v, str) and len(v) > 150 else v)
    return d.to_markdown(index=False, disable_numparse=True)


def _etape(_outil: str, **args) -> None:
    session().etapes.append({"outil": _outil, "args": {k: v for k, v in args.items() if v not in ("", None)}})


LIGNES_MAX_EXPORT = 500


def _donnees_json(df) -> dict:
    """Résultat d'une requête sous forme sérialisable (affichage « Données utilisées » + export CSV)."""
    d = df.head(LIGNES_MAX_EXPORT)
    lignes = []
    for ligne in d.itertuples(index=False):
        vals = []
        for v in ligne:
            if v is None or (isinstance(v, float) and v != v):
                vals.append(None)
            elif hasattr(v, "isoformat"):
                vals.append(v.isoformat())
            elif hasattr(v, "item"):
                vals.append(v.item())
            elif isinstance(v, (int, float, str, bool)):
                vals.append(v)
            else:
                vals.append(str(v))
        lignes.append(vals)
    return {"colonnes": [str(c) for c in df.columns], "lignes": lignes, "total": int(len(df))}


def _n(x: float) -> str:
    """Nombre lisible au format français (abrégé au-delà de 10 000)."""
    x = float(x)
    return kpi.abrege(x) if abs(x) >= 10_000 else kpi.nombre_fr(x, 2 if abs(x) >= 1 else 4)


def _resoudre_table(table: str) -> tuple[str, str]:
    """« superstore.transactions » ou « transactions » (cherchée dans les tableaux de la conversation)."""
    t = table.strip().replace('"', "")
    if "." in t:
        tag, nom = t.split(".", 1)
        tb = trouver(tag)
        if not tb:
            raise ValueError(f"Tableau inconnu : {tag}")
        return tb.tag, nom
    for tag in session().portee():
        if t in donnees.charger(tag).tables:
            return tag, t
    raise ValueError(f"Table « {t} » introuvable. Appelez lister_tables pour voir les tables disponibles.")


def _modele(tableau: str = ""):
    res = []
    for tag in session().portee(tableau):
        m = modele_pbi.charger(tableaux()[tag].modele)
        if m:
            res.append((tag, m))
    return res


# ============================================================================ données
@tool
def lister_tables(tableau: str = "") -> str:
    """Liste les tables de données (schéma DuckDB = tag du tableau) avec leur nombre de lignes et leurs colonnes.

    Args:
        tableau: tag d'un tableau (ex. 'nasdaq'). Vide = tableaux de la conversation.
    """
    _etape("lister_tables", tableau=tableau)
    blocs = []
    for tag in session().portee(tableau):
        tb, etat = tableaux()[tag], donnees.charger(tag)
        dt = donnees.date_donnees(tag)
        lignes = [f"## /{tag} — {tb.nom} (données mises à jour le {dt:%d/%m/%Y %H:%M})" if dt else f"## /{tag} — {tb.nom}"]
        for nom, info in etat.tables.items():
            cols = [c for c, _ in donnees.colonnes(tag, nom)]
            lignes.append(f"- {tag}.{nom} ({info['lignes']} lignes) : " + ", ".join(f'"{c}"' if not c.isidentifier() else c for c in cols[:30])
                          + (" …" if len(cols) > 30 else ""))
        lignes += [f"(erreur de chargement : {e})" for e in etat.erreurs]
        blocs.append("\n".join(lignes))
    return "\n\n".join(blocs)


@tool
def decrire_table(table: str) -> str:
    """Décrit une table : colonnes et types, valeurs possibles des colonnes texte peu variées, 3 lignes d'exemple.
    À appeler avant d'écrire une requête sur une table que tu ne connais pas encore.

    Args:
        table: 'tag.table' (ex. 'superstore.transactions') ou simplement le nom de la table.
    """
    _etape("decrire_table", table=table)
    tag, nom = _resoudre_table(table)
    cols = donnees.colonnes(tag, nom)
    if not cols:
        return f"Table {tag}.{nom} introuvable."
    q = f'"{tag}"."{nom}"'
    lignes = [f"Table {tag}.{nom} — {donnees.executer(f'SELECT count(*) AS n FROM {q}').n[0]} lignes", "Colonnes :"]
    for c, typ in cols:
        info = ""
        if typ in ("VARCHAR",):
            v = donnees.executer(f'SELECT "{c}" AS v, count(*) AS n FROM {q} GROUP BY 1 ORDER BY n DESC LIMIT 16')
            if len(v) <= 15:
                info = " — valeurs : " + ", ".join(f"'{x}'" for x in v.v if x is not None)
        elif typ.startswith(("TIMESTAMP", "DATE")):
            v = donnees.executer(f'SELECT min("{c}") AS a, max("{c}") AS b FROM {q}')
            info = f" — du {v.a[0]} au {v.b[0]}"
        lignes.append(f'- "{c}" ({typ}){info}')
    lignes += ["Exemple :", _md(donnees.executer(f"SELECT * FROM {q} LIMIT 3"))]
    return "\n".join(lignes)


@tool
def requete_sql(requete: str) -> str:
    """Exécute UNE requête SQL de lecture (dialecte DuckDB) sur les données des tableaux de bord.
    Préfixe chaque table par son tag (ex. FROM nasdaq.cours) et mets entre guillemets doubles les colonnes
    qui contiennent des espaces, accents ou majuscules (ex. "Order Date", "Variation %").
    Le résultat est gardé pour creer_graphique et analyser_serie.

    Args:
        requete: requête SELECT ou WITH, sans point-virgule final.
    """
    _etape("requete_sql", requete=requete)
    s = session()
    try:
        df = donnees.executer(requete, s.tags)
    except donnees.RequeteRefusee as e:
        return f"Requête refusée : {e}"
    except Exception as e:
        return (f"Erreur SQL : {str(e)[:600]}\nConseils : vérifie les noms avec decrire_table, préfixe les tables "
                f"par leur tag, mets les noms de colonnes avec espaces/accents entre guillemets doubles.")
    s.dernier_resultat, s.derniere_requete = df, requete
    if s.etapes and s.etapes[-1]["outil"] == "requete_sql":
        s.etapes[-1]["donnees"] = _donnees_json(df)
    if df.empty:
        return "La requête ne renvoie aucune ligne."
    entete = f"{len(df)} ligne(s)" + (f", {LIGNES_MAX_RESULTAT} premières affichées" if len(df) > LIGNES_MAX_RESULTAT else "")
    return f"{entete} :\n{_md(df)}"


# ============================================================================ modèle Power BI
@tool
def chercher_mesures(mot_cle: str = "", tableau: str = "") -> str:
    """Cherche les mesures DAX du rapport Power BI par mot-clé (nom, dossier, description ou formule).
    Utilise-le dès qu'une question parle d'un indicateur du rapport (marge, ventes AP, taux de conversion...)
    pour reprendre SA définition exacte.

    Args:
        mot_cle: mot à chercher (ex. 'marge'). Vide = toutes les mesures.
        tableau: tag du tableau. Vide = tableaux de la conversation.
    """
    _etape("chercher_mesures", mot_cle=mot_cle, tableau=tableau)
    blocs = []
    for tag, m in _modele(tableau):
        trouvees = modele_pbi.chercher_mesures(m, mot_cle)
        if not trouvees:
            continue
        lignes = [f"## /{tag} — {len(trouvees)} mesure(s)" + (" (30 premières)" if len(trouvees) > 30 else "")]
        for x in trouvees[:30]:
            expr = " ".join(x.expression.split())
            lignes.append(f"- [{x.nom}] (table {x.table}{', ' + x.dossier if x.dossier else ''}) = "
                          f"{expr[:160]}{'…' if len(expr) > 160 else ''}")
        blocs.append("\n".join(lignes))
    return "\n\n".join(blocs) or f"Aucune mesure ne correspond à « {mot_cle} »."


@tool
def voir_mesure(nom: str, tableau: str = "") -> str:
    """Formule DAX complète d'une mesure, avec sa description, son format et les mesures qu'elle utilise.

    Args:
        nom: nom exact de la mesure (ex. 'Var % Ventes').
        tableau: tag du tableau. Vide = tableaux de la conversation.
    """
    import re
    _etape("voir_mesure", nom=nom, tableau=tableau)
    for tag, m in _modele(tableau):
        x = modele_pbi.trouver_mesure(m, nom)
        if not x:
            continue
        lignes = [f"Mesure [{x.nom}] — /{tag}, table {x.table}" + (f", dossier {x.dossier}" if x.dossier else ""),
                  f"Format : {x.format or '—'}", f"Description : {x.description}" if x.description else "",
                  "Formule DAX :", "```dax", x.expression, "```"]
        dep = []
        for ref in dict.fromkeys(re.findall(r"(?<![\w'\]])\[([^\]]+)\]", x.expression)):
            y = modele_pbi.trouver_mesure(m, ref)
            if y and y.nom != x.nom:
                dep.append(f"- [{y.nom}] = {' '.join(y.expression.split())[:200]}")
        if dep:
            lignes += ["Mesures utilisées :", *dep]
        return "\n".join(l for l in lignes if l)
    proches = [y.nom for _, m in _modele(tableau) for y in modele_pbi.chercher_mesures(m, nom.split()[0] if nom.split() else nom)][:10]
    return f"Mesure « {nom} » introuvable." + (f" Mesures proches : {', '.join(proches)}" if proches else "")


@tool
def voir_table_pbi(nom: str, tableau: str = "") -> str:
    """Table du modèle Power BI : colonnes (nom dans le rapport, type, colonne source) et requête Power Query (M).
    Sert à faire le lien entre les noms du rapport (souvent traduits, ex. « Montant ventes ») et les colonnes
    des fichiers de données (ex. "Sales"). Sans nom : vue d'ensemble du modèle (tables, relations).

    Args:
        nom: nom de la table dans le rapport (ex. 'Transactions'). Vide = résumé du modèle.
        tableau: tag du tableau. Vide = tableaux de la conversation.
    """
    _etape("voir_table_pbi", nom=nom, tableau=tableau)
    blocs = []
    for tag, m in _modele(tableau):
        if not nom.strip():
            blocs.append(f"## /{tag}\n{modele_pbi.resume(m)}")
            continue
        t = modele_pbi.trouver_table(m, nom)
        if not t:
            continue
        lignes = [f"Table « {t.nom} » (/{tag})" + (f" — {t.description}" if t.description else ""), "Colonnes :"]
        lignes += [f"- {c.nom} ({c.type})" + (f" ← source « {c.source} »" if c.source and c.source != c.nom else "")
                   + (f" = {' '.join(c.expression.split())[:150]}" if c.expression else "") for c in t.colonnes]
        nb = [x for x in t.mesures if not x.technique]
        if nb:
            lignes.append(f"Mesures ({len(nb)}) : " + ", ".join(f"[{x.nom}]" for x in nb[:40]))
        if t.requete_m:
            lignes += ["Requête Power Query (M) :", "```m", t.requete_m[:2500], "```"]
        blocs.append("\n".join(lignes))
    return "\n\n".join(blocs) or f"Table « {nom} » introuvable dans le modèle. Appelle voir_table_pbi sans nom pour la liste."


@tool
def apercu_kpi(tableau: str = "") -> str:
    """Valeurs actuelles des KPI principaux d'un tableau de bord (ceux de la carte d'aperçu).

    Args:
        tableau: tag du tableau. Vide = tableaux de la conversation.
    """
    _etape("apercu_kpi", tableau=tableau)
    return "\n\n".join(f"## /{tag} — {tableaux()[tag].nom}\n{kpi.en_texte(tag)}" for tag in session().portee(tableau))


# ============================================================================ graphiques et statistiques
_TYPES = {"barre": px.bar, "barre_horizontale": px.bar, "ligne": px.line, "aire": px.area,
          "camembert": px.pie, "nuage": px.scatter}


@tool
def creer_graphique(type: str, x: str, y: str, titre: str = "", couleur: str = "") -> str:
    """Crée un graphique à partir du résultat du DERNIER requete_sql (affiché sous la réponse).

    Args:
        type: 'barre' (classement), 'barre_horizontale' (classement avec longs libellés), 'ligne' (évolution),
              'aire', 'camembert' (parts d'un total, 8 parts max), 'nuage' (corrélation).
        x: colonne de l'axe X (ou des libellés pour un camembert).
        y: colonne(s) de valeurs ; plusieurs colonnes séparées par des virgules pour 'ligne' / 'barre'.
        titre: titre du graphique.
        couleur: colonne de regroupement par couleur (optionnel, ex. 'Symbol').
    """
    _etape("creer_graphique", type=type, x=x, y=y, titre=titre, couleur=couleur)
    s = session()
    df = s.dernier_resultat
    if df is None or df.empty:
        return "Aucun résultat à tracer : exécute d'abord requete_sql."
    ys = [c.strip() for c in y.split(",") if c.strip()]
    manquantes = [c for c in [x, *ys, couleur] if c and c not in df.columns]
    if manquantes:
        return f"Colonnes absentes du dernier résultat : {manquantes}. Colonnes disponibles : {list(df.columns)}"
    t = type.strip().lower()
    if t not in _TYPES:
        return f"Type inconnu : {type}. Types possibles : {', '.join(_TYPES)}"
    # barres : l'axe des catégories doit être le texte et l'axe des valeurs le nombre (le LLM les inverse parfois)
    if t in ("barre", "barre_horizontale") and len(ys) == 1 and pd.api.types.is_numeric_dtype(df[x])             and not pd.api.types.is_numeric_dtype(df[ys[0]]):
        x, ys = ys[0], [x]
    opts = {"title": titre or None, "template": "plotly_white"}
    if t == "camembert":
        fig = px.pie(df.head(12), names=x, values=ys[0], hole=0.45, **opts)
    elif t == "barre_horizontale":
        fig = px.bar(df, y=x, x=ys[0] if len(ys) == 1 else ys, color=couleur or None, orientation="h", **opts)
        fig.update_yaxes(autorange="reversed")
    else:
        fig = _TYPES[t](df, x=x, y=ys[0] if len(ys) == 1 else ys, color=couleur or None, **opts)
    if t in ("barre", "barre_horizontale"):
        fig.update_layout(barmode="group")               # plusieurs séries (ex. 2025 / 2026) côte à côte, pas empilées
    fig.update_xaxes(automargin=True)
    fig.update_yaxes(automargin=True)
    fig.update_layout(margin=dict(l=10, r=10, t=50 if titre else 20, b=10), legend_title_text="",
                      separators=", ", font=dict(family="Segoe UI, sans-serif"))
    s.graphiques.append(fig.to_json())
    return f"Graphique « {titre or t} » créé ({len(df)} points). Il sera affiché sous ta réponse : ne le décris pas en détail."


@tool
def analyser_serie(colonne_valeur: str, colonne_label: str, seuil_anomalie: float = 2.0) -> str:
    """Statistiques d'une colonne numérique du DERNIER résultat SQL : moyenne, médiane, écart-type, min/max,
    évolution entre le premier et le dernier point, tendance (pente), points anormaux (au-delà de N écarts-types).
    À utiliser pour les questions d'évolution, de comparaison ou d'anomalies.

    Args:
        colonne_valeur: colonne numérique à analyser.
        colonne_label: colonne des libellés (dates, noms...), dans l'ordre du résultat.
        seuil_anomalie: seuil en écarts-types (défaut 2).
    """
    _etape("analyser_serie", colonne_valeur=colonne_valeur, colonne_label=colonne_label)
    df = session().dernier_resultat
    if df is None or colonne_valeur not in df.columns or colonne_label not in df.columns:
        return "Colonnes absentes du dernier résultat : exécute d'abord requete_sql avec ces colonnes."
    v = pd.to_numeric(df[colonne_valeur], errors="coerce")
    d = pd.DataFrame({"label": df[colonne_label].astype(str), "v": v}).dropna()
    if len(d) < 2:
        return "Pas assez de valeurs numériques."
    m, e = d.v.mean(), d.v.std(ddof=0)
    pente = float(np.polyfit(np.arange(len(d)), d.v.to_numpy(dtype=float), 1)[0])
    z = (d.v - m) / e if e else d.v * 0
    anomalies = d[z.abs() > seuil_anomalie]
    premier, dernier = d.v.iloc[0], d.v.iloc[-1]
    evol = (dernier / premier - 1) * 100 if premier else None
    lignes = [f"{len(d)} valeurs — moyenne {_n(m)}, médiane {_n(d.v.median())}, écart-type {_n(e)}",
              f"min {_n(d.v.min())} ({d.label[d.v.idxmin()]}), max {_n(d.v.max())} ({d.label[d.v.idxmax()]})",
              f"du premier ({d.label.iloc[0]}) au dernier point ({d.label.iloc[-1]}) : {_n(premier)} → {_n(dernier)}"
              + (f" ({'+' if evol >= 0 else '−'}{kpi.nombre_fr(abs(evol), 2)} %)" if evol is not None else ""),
              f"tendance : {'hausse' if pente > 0 else 'baisse'} de {_n(abs(pente))} par point en moyenne",
              f"anomalies (> {seuil_anomalie} écarts-types) : "
              + (", ".join(f"{r.label} = {_n(r.v)}" for r in anomalies.itertuples()) if len(anomalies) else "aucune")]
    return "\n".join(lignes)


_MOTS_TAUX = ("taux", "marge", "part", "%", "pourcentage", "variation", "rendement", "conversion")


def _formater_comparaison(v, taux: bool) -> str:
    if v is None:
        return "—"
    if taux:
        return f"{kpi.nombre_fr(v * 100, 2)} %"
    return kpi.abrege(v) if abs(v) >= 10_000 else kpi.nombre_fr(v, 2 if abs(v) < 1000 and not float(v).is_integer() else 0)


@tool
def comparer(requete: str, libelle_a: str, libelle_b: str, titre: str = "") -> str:
    """MODE COMPARAISON : compare deux périodes ou deux éléments côte à côte (A puis B) ; les écarts B − A sont calculés ici.
    Deux périodes : A = la plus ANCIENNE, B = la plus RÉCENTE (l'écart se lit alors comme l'évolution).
    Le tableau A / B / écart / écart % s'affiche tout seul sous ta réponse.

    La requête SQL doit renvoyer exactement 3 colonnes, une ligne par indicateur comparé :
    1) le nom de l'indicateur (texte), 2) la valeur pour A, 3) la valeur pour B. Exemple :
      SELECT 'Ventes' AS indicateur, sum(CASE WHEN year("Order Date") = 2025 THEN "Sales" END) AS a,
             sum(CASE WHEN year("Order Date") = 2026 THEN "Sales" END) AS b FROM superstore.transactions
      UNION ALL SELECT 'Marge', sum(CASE WHEN ... THEN "Profit" END) / sum(CASE WHEN ... THEN "Sales" END), ... FROM ...
    Les taux (marge, part, taux de conversion...) se renvoient en fraction (0,125 pour 12,5 %).

    Args:
        requete: requête SQL (3 colonnes : indicateur, valeur A, valeur B).
        libelle_a: nom court de A (« 2025 », « West », « NVDA »).
        libelle_b: nom court de B.
        titre: titre du tableau de comparaison.
    """
    _etape("comparer", requete=requete, libelle_a=libelle_a, libelle_b=libelle_b, titre=titre)
    return _comparer("comparer", requete, libelle_a, libelle_b, titre or f"{libelle_a} / {libelle_b}",
                     chronologique=True)


_MOIS = [("janv", 1), ("jan", 1), ("fevr", 2), ("feb", 2), ("fev", 2), ("mars", 3), ("mar", 3), ("avr", 4), ("apr", 4),
         ("mai", 5), ("may", 5), ("juin", 6), ("jun", 6), ("juil", 7), ("jul", 7), ("aout", 8), ("aug", 8),
         ("sept", 9), ("sep", 9), ("oct", 10), ("nov", 11), ("dec", 12)]


def _cle_periode(libelle: str) -> tuple | None:
    """(année, mois, jour) lisible dans un libellé de période (« Semaine 1-7 déc. 2026 », « T3 2025 », « 2026 ») ;
    None si le libellé ne désigne pas une période (« West », « NVDA »)."""
    t = unicodedata.normalize("NFKD", libelle.lower()).encode("ascii", "ignore").decode()
    annee = re.search(r"\b(19|20)\d{2}\b", t)
    mois = next((n for m, n in _MOIS if re.search(rf"\b{m}", t)), None)
    trimestre = re.search(r"\b[tq]([1-4])\b", t)
    if mois is None and trimestre:
        mois = (int(trimestre.group(1)) - 1) * 3 + 1
    if annee is None and mois is None:
        return None
    sans_annee = re.sub(r"\b(19|20)\d{2}\b", " ", t)
    jour = re.search(r"\b([0-3]?\d)\b", sans_annee) if mois else None
    return (int(annee.group(0)) if annee else None, mois or 0, int(jour.group(1)) if jour else 0)


def _a_apres_b(libelle_a: str, libelle_b: str) -> bool:
    """Vrai si A et B sont deux périodes et que A est la plus récente (l'écart B − A serait alors inversé)."""
    a, b = _cle_periode(libelle_a), _cle_periode(libelle_b)
    if a is None or b is None:
        return False
    if a[0] is None or b[0] is None:                  # année absente d'un côté : on prend celle de l'autre
        a, b = (a[0] or b[0], *a[1:]), (b[0] or a[0], *b[1:])
    if a[0] is None:
        return a[1:] > b[1:]
    return a > b


def _comparer(outil: str, requete: str, libelle_a: str, libelle_b: str, titre: str, hypothese: str = "",
              chronologique: bool = False) -> str:
    """Calcule les écarts B − A d'une requête (indicateur, A, B) et enregistre le tableau (comparaison ou simulation).

    chronologique : si A et B sont deux périodes données dans le désordre, elles sont remises dans l'ordre
    (A = la plus ancienne, B = la plus récente) pour que l'écart se lise « évolution de A vers B »."""
    inverser = chronologique and _a_apres_b(libelle_a, libelle_b)
    if inverser:
        libelle_a, libelle_b = libelle_b, libelle_a
    s = session()
    try:
        df = donnees.executer(requete, s.tags)
    except donnees.RequeteRefusee as e:
        return f"Requête refusée : {e}"
    except Exception as e:
        return f"Erreur SQL : {str(e)[:600]}"
    if s.etapes and s.etapes[-1]["outil"] == outil:
        s.etapes[-1]["donnees"] = _donnees_json(df)
    if df.empty or len(df.columns) < 3:
        return "La requête doit renvoyer au moins une ligne et 3 colonnes (indicateur, A, B)."
    lignes = []
    for ind, a, b in df.iloc[:, :3].itertuples(index=False):
        if inverser:
            a, b = b, a
        a = None if pd.isna(a) else float(a)
        b = None if pd.isna(b) else float(b)
        taux = any(m in str(ind).lower() for m in _MOTS_TAUX) and all(x is None or abs(x) <= 1.5 for x in (a, b))
        ecart = None if a is None or b is None else b - a
        ecart_pct = None if ecart is None or not a else ecart / abs(a)
        signe = lambda x: ("+" if x > 0 else "−" if x < 0 else "")
        if ecart is None:
            ecart_txt = "—"
        elif taux:
            ecart_txt = f"{signe(ecart)}{kpi.nombre_fr(abs(ecart) * 100, 2)} pts"
        else:
            ecart_txt = signe(ecart) + _formater_comparaison(abs(ecart), False)
        lignes.append({"indicateur": str(ind), "a": a, "b": b, "ecart": ecart, "ecart_pct": ecart_pct, "taux": taux,
                       "a_txt": _formater_comparaison(a, taux), "b_txt": _formater_comparaison(b, taux),
                       "ecart_txt": ecart_txt,
                       "ecart_pct_txt": "—" if ecart_pct is None or taux else f"{signe(ecart_pct)}{kpi.nombre_fr(abs(ecart_pct) * 100, 2)} %"})
    carte = {"titre": titre, "libelle_a": libelle_a, "libelle_b": libelle_b, "lignes": lignes}
    if outil == "simuler":
        carte.update(genre="simulation", hypothese=hypothese)
    s.comparaisons.append(carte)
    tab = "\n".join(f"| {l['indicateur']} | {l['a_txt']} | {l['b_txt']} | {l['ecart_txt']} | {l['ecart_pct_txt']} |" for l in lignes)
    quoi = "Simulation enregistrée" if outil == "simuler" else "Comparaison enregistrée"
    if inverser:
        quoi += f" (périodes remises dans l'ordre chronologique : {libelle_a} puis {libelle_b} ; écart = évolution de {libelle_a} vers {libelle_b})"
    return (f"{quoi} (affichée sous ta réponse avec son bouton CSV : n'écris AUCUN tableau dans ta réponse) :\n"
            f"| Indicateur | {libelle_a} | {libelle_b} | Écart | Écart % |\n|---|---|---|---|---|\n{tab}\n"
            "Commente les écarts les plus importants (chiffres ci-dessus, recopiés tels quels) et ce qu'ils signifient."
            + (" Rappelle les hypothèses du scénario (ce qui change, ce qui est supposé constant) : c'est un calcul, "
               "pas une prévision." if outil == "simuler" else ""))


@tool
def simuler(requete: str, hypothese: str, titre: str = "") -> str:
    """SIMULATION « ET SI… » : applique une hypothèse aux données réelles et compare la situation actuelle au scénario.
    Le tableau Actuel / Scénario / écart s'affiche tout seul sous ta réponse.

    La requête SQL doit renvoyer 3 colonnes, une ligne par indicateur : nom, valeur ACTUELLE (données réelles),
    valeur SIMULÉE (même calcul avec l'hypothèse appliquée ligne à ligne). Tout le reste est supposé inchangé
    (volumes, coûts...) : choisis des formules simples et explicables. Exemple « si les remises baissaient de 5 points »
    (Superstore : prix catalogue = "Sales" / (1 - "Discount"), coût = "Sales" - "Profit", volumes inchangés) :
      WITH t AS (SELECT "Sales" AS v, "Sales" - "Profit" AS cout,
                        "Sales" / (1 - "Discount") * (1 - greatest("Discount" - 0.05, 0)) AS v2 FROM superstore.transactions)
      SELECT 'Ventes ($)', sum(v), sum(v2) FROM t
      UNION ALL SELECT 'Profit ($)', sum(v - cout), sum(v2 - cout) FROM t
      UNION ALL SELECT 'Marge (%)', sum(v - cout) / sum(v), sum(v2 - cout) / sum(v2) FROM t
    Les taux se renvoient en fraction (0,125 pour 12,5 %), avec l'unité dans le nom de l'indicateur.

    Args:
        requete: requête SQL (3 colonnes : indicateur, valeur actuelle, valeur simulée).
        hypothese: l'hypothèse en une phrase, avec ce qui est supposé constant (« remises −5 pts, volumes inchangés »).
        titre: titre du tableau.
    """
    _etape("simuler", requete=requete, hypothese=hypothese, titre=titre)
    return _comparer("simuler", requete, "Actuel", "Scénario", titre or f"Simulation : {hypothese}", hypothese)


def _refus_marche(requete: str) -> str | None:
    marches = sorted(t for t in prevision.tags_de_requete(requete) if prevision.est_marche(t))
    if marches:
        return (f"Prévision refusée : les données viennent d'un tableau de marchés financiers (/{', /'.join(marches)}). "
                "Ces modèles ne savent pas prévoir un cours de bourse ou de crypto, et afficher un prix futur serait trompeur. "
                "Utilise mesurer_risque (volatilité, variation habituelle sur un mois, plus forte baisse) et explique "
                "pourquoi tu ne donnes pas de prix futur.")
    return None


@tool
def prevoir(colonne_periode: str, colonne_valeur: str, horizon: int = 0, titre: str = "") -> str:
    """PRÉVISION des prochaines périodes d'une série du DERNIER résultat SQL (ventes, CA, commandes, cas...).
    La requête doit renvoyer UNE ligne par période (mois, trimestre, année, semaine ou jour), triée par date,
    sur TOUT l'historique disponible (pas de LIMIT), avec la valeur agrégée (sum, count...).
    Le modèle (lissage exponentiel / Holt-Winters) est d'abord testé sur le passé : s'il ne fait pas mieux qu'une
    référence naïve, aucune prévision n'est donnée. Le graphique (historique, prévision, fourchette) et le tableau
    des prévisions s'affichent tout seuls sous ta réponse. Interdit pour les cours de bourse / cryptos (mesurer_risque).

    Args:
        colonne_periode: colonne des périodes (date ou année).
        colonne_valeur: colonne numérique à prévoir.
        horizon: nombre de périodes à prévoir (0 = défaut : 6 mois, 4 trimestres, 3 ans...).
        titre: titre du graphique (ex. « Ventes mensuelles : prévision 6 mois »).
    """
    _etape("prevoir", colonne_periode=colonne_periode, colonne_valeur=colonne_valeur, horizon=horizon or None, titre=titre)
    s = session()
    df = s.dernier_resultat
    if df is None or colonne_valeur not in df.columns or colonne_periode not in df.columns:
        return "Colonnes absentes du dernier résultat : exécute d'abord requete_sql (une ligne par période, tout l'historique)."
    refus = _refus_marche(s.derniere_requete)
    if refus:
        return refus
    fmt = prevision.format_devine(colonne_valeur, df[colonne_valeur])
    pr = prevision.prevoir(df[colonne_periode].tolist(), pd.to_numeric(df[colonne_valeur], errors="coerce").tolist(),
                           horizon or None, fmt,
                           maintenant=prevision.date_reference(prevision.tags_de_requete(s.derniere_requete) or s.tags))
    if not pr.get("ok"):
        return f"Prévision impossible : {pr['raison']}"
    if not pr["fiable"]:
        return ("AUCUNE PRÉVISION À DONNER. " + " ".join(pr["lectures"])
                + " Explique-le simplement à l'utilisateur (la série est trop irrégulière pour être prolongée de façon fiable) "
                  "et propose plutôt une analyse de l'historique ou de la saisonnalité.")
    t = titre or f"{colonne_valeur} : prévision"
    s.graphiques.append(prevision.figure_prevision(pr, t))
    s.cartes.append({"genre": "prevision", "titre": t, **prevision.tableau_prevision(pr)})
    if s.etapes and s.etapes[-1]["outil"] == "prevoir":
        s.etapes[-1]["donnees"] = {"colonnes": ["Période", "Bas", "Le plus probable", "Haut"],
                                   "lignes": [[e, b, c, h] for e, b, c, h in zip(pr["prevision"]["etiquettes"], pr["prevision"]["bas"],
                                                                                 pr["prevision"]["central"], pr["prevision"]["haut"])],
                                   "total": pr["horizon"]}
    return ("Prévision calculée. Le graphique et le tableau période par période s'affichent sous ta réponse : "
            "n'écris AUCUN tableau ; cite seulement le prochain mois et le total, avec leur fourchette, dans tes phrases.\n"
            + "\n".join(f"- {l}" for l in pr["lectures"]) + f"\n- Méthode : {pr['methode']}."
            + "\nDans ta réponse : donne la fourchette (pas seulement le chiffre central), la fiabilité mesurée, "
              "et rappelle qu'une prévision prolonge les tendances passées (un événement nouveau peut la contredire). "
              "Recopie les chiffres tels quels, unités comprises.")


@tool
def mesurer_risque(colonne_date: str, colonne_prix: str, colonne_actif: str = "", titre: str = "") -> str:
    """RISQUE d'un cours de bourse ou de crypto, calculé sur le DERNIER résultat SQL (cours quotidiens, triés par date) :
    niveau de risque, volatilité annualisée, variation habituelle sur un mois (8 cas sur 10), fourchette indicative
    dans un mois, perte d'un jour à 95 %, plus forte baisse depuis un sommet, écart au plus haut.
    À utiliser à la place d'une prévision de prix (« combien vaudra… », « va-t-il monter… », « est-ce risqué… »).
    Le tableau s'affiche tout seul sous ta réponse.

    Args:
        colonne_date: colonne des dates (une ligne par jour de cotation).
        colonne_prix: colonne du cours (clôture).
        colonne_actif: colonne du nom / symbole si le résultat contient plusieurs actifs (comparaison de leur risque).
        titre: titre du tableau.
    """
    _etape("mesurer_risque", colonne_date=colonne_date, colonne_prix=colonne_prix, colonne_actif=colonne_actif, titre=titre)
    s = session()
    df = s.dernier_resultat
    if df is not None and colonne_actif and colonne_actif not in df.columns:
        colonne_actif = ""                        # un seul actif dans le résultat : la colonne n'est pas nécessaire
    manquantes = [c for c in (colonne_date, colonne_prix) if df is None or c not in df.columns]
    if df is None or manquantes:
        return f"Colonnes absentes du dernier résultat : {manquantes}. Exécute d'abord requete_sql (date, cours, et symbole si plusieurs)."
    fmt = "monnaie"
    if colonne_actif:
        resultats = []
        for nom, g in list(df.groupby(colonne_actif, sort=False))[:15]:
            rq = prevision.risque(g[colonne_date].tolist(), g[colonne_prix].tolist(), str(nom), fmt)
            if rq.get("ok"):
                resultats.append(rq)
        if not resultats:
            return "Mesure impossible : il faut au moins 30 cours quotidiens par actif."
        resultats.sort(key=lambda r: r["volatilite"], reverse=True)
        t = titre or "Risque comparé"
        s.cartes.append({"genre": "risque", "titre": t, "colonnes": prevision.COLONNES_RISQUE_COMPACT,
                         "lignes": [prevision.ligne_risque_compacte(r) for r in resultats],
                         "notes": [f"Période : {resultats[0]['periode']}. Mesure du risque passé, pas une prévision du prix futur.",
                                   "Volatilité annuelle : faible < 20 %, modéré < 35 %, élevé < 60 %, très élevé au-delà."]})
        return ("Risque mesuré (tableau affiché sous ta réponse) :\n"
                + "\n".join("- " + r["lectures"][0] + " " + r["lectures"][1] for r in resultats)
                + "\nNe donne aucun prix futur : explique ce que ces mesures veulent dire pour un investisseur.")
    rq = prevision.risque(df[colonne_date].tolist(), df[colonne_prix].tolist(), titre or colonne_prix, fmt)
    if not rq.get("ok"):
        return f"Mesure impossible : {rq['raison']}"
    s.cartes.append({"genre": "risque", "titre": titre or f"Risque : {colonne_prix}", "colonnes": rq["colonnes"], "lignes": rq["lignes"],
                     "notes": [f"Calculé sur {rq['points']} cours, {rq['periode']}. Mesure du risque passé, pas une prévision du prix futur."]})
    return ("Risque mesuré (tableau affiché sous ta réponse, ne le recopie pas) :\n" + "\n".join(f"- {l}" for l in rq["lectures"])
            + "\nNe donne aucun prix futur ; explique ces mesures simplement.")


OUTILS = [lister_tables, decrire_table, requete_sql, chercher_mesures, voir_mesure, voir_table_pbi,
          apercu_kpi, creer_graphique, analyser_serie, comparer, simuler, prevoir, mesurer_risque]
