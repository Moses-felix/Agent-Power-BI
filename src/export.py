"""Export d'une conversation : Markdown, page HTML interactive, et documents (PDF, Word, PowerPoint, Excel) via src/documents."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import datetime

LIGNES_DANS_EXPORT = 30


def nom_fichier(titre: str) -> str:
    """Nom de fichier ASCII sans espaces, ex. « Ventes 2025 par région » -> conversation-ventes-2025-par-region."""
    t = unicodedata.normalize("NFKD", titre or "").encode("ascii", "ignore").decode()
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()[:60]
    return f"conversation-{t}" if t else "conversation"


def date_lisible(iso: str | None) -> str:
    """« 05/12/2026 à 14:32 » à partir d'un horodatage ISO (avec ou sans décalage)."""
    if not iso:
        return ""
    try:
        d = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    return f"{d:%d/%m/%Y} à {d:%H:%M}"


# réponses de repli de l'agent (quota épuisé, analyse interrompue...) : jamais dans un document présenté
ECHECS = ("Toutes les IA gratuites", "L'analyse demandait trop d'étapes", "Je n'ai pas réussi à terminer l'analyse",
          "Erreur inattendue")


def sans_latex(t: str) -> str:
    from src.documents import sans_latex as f
    return f(t or "")


def est_echec(m: dict) -> bool:
    return m.get("role") == "assistant" and str(m.get("contenu") or "").strip().startswith(ECHECS)


def _cle(q: str) -> str:
    return re.sub(r"\W+", " ", unicodedata.normalize("NFKD", q or "").encode("ascii", "ignore").decode().lower()).strip()


def _question_propre(q: str) -> str:
    """« [Mode prévision] prévois … » -> « Prévois … » ; « c'est quoi le cmv?» -> « C'est quoi le cmv ? »."""
    q = re.sub(r"^\s*\[Mode [^\]]*\]\s*", "", q or "").strip()
    q = re.sub(r"\s*\?$", " ?", q)
    return q[:1].upper() + q[1:]


def echanges(messages: list[dict]) -> list[dict]:
    """La conversation telle qu'on la présente : [{"q": texte, "r": message}] ou [{"kpi": dict}].

    Sans les réponses en échec ; une question posée plusieurs fois n'apparaît qu'une fois (dernière réponse réussie),
    une question restée sans réponse valable n'apparaît pas."""
    out: list[dict] = []
    question = None
    for m in messages:
        if m["role"] == "user":
            # commandes (/aide, /guide, /superstore...) : pas des questions d'analyse
            question = None if m["contenu"].strip().startswith("/") else _question_propre(m["contenu"])
        elif m["role"] == "kpi":
            k = json.loads(m["contenu"]) if isinstance(m["contenu"], str) else m["contenu"]
            out = [e for e in out if not ("kpi" in e and e["kpi"].get("nom") == k.get("nom"))]
            out.append({"kpi": k})
        elif m["role"] == "assistant" and question and not est_echec(m) and (m.get("contenu") or m.get("graphiques")):
            q = question
            out = [e for e in out if not ("q" in e and _cle(e["q"]) == _cle(q))]
            out.append({"q": q, "r": m})
    return out


def date_seule(iso: str | None = None) -> str:
    try:
        d = datetime.fromisoformat(iso) if iso else datetime.now()
    except ValueError:
        return iso or ""
    return f"{d:%d/%m/%Y}"


def noms_tableaux(tags: list[str] | None) -> str:
    try:
        from src.registre import tableaux
        tb = tableaux()
        return ", ".join(tb[t].nom if t in tb else t for t in tags or []) or "—"
    except Exception:
        return ", ".join(tags or []) or "—"


def _sous_titre(tags) -> str:
    noms = noms_tableaux(tags)
    return "Synthèse d'analyse" + (f" · {noms}" if noms != "—" else "") + f" · préparée le {date_seule()}"


def _jour(texte: str | None) -> str:
    """« données du 05/12/2026 à 00:05 » -> « 05/12/2026 »."""
    m = re.search(r"\d{2}/\d{2}/\d{4}", texte or "")
    return m.group(0) if m else ""


def _a_retenir(contenu: str) -> list[str]:
    """Puces de la partie « À retenir » d'une réponse."""
    from src.documents import depuis_markdown
    blocs, dedans = depuis_markdown(contenu), False
    for b in blocs:
        if b["t"] == "titre":
            dedans = b["texte"].lower().startswith("à retenir")
        elif dedans and b["t"] == "liste":
            return [x.strip() for x in b["items"] if x.strip() and not x.startswith("    ")]
    return []


def _tableau_md(donnees: dict, n: int = LIGNES_DANS_EXPORT) -> str:
    cols, lignes = donnees.get("colonnes", []), donnees.get("lignes", [])[:n]
    if not cols:
        return ""

    def cel(v) -> str:
        return "" if v is None else str(v).replace("|", "\\|").replace("\n", " ")

    md = ["| " + " | ".join(cel(c) for c in cols) + " |", "|" + "---|" * len(cols)]
    md += ["| " + " | ".join(cel(v) for v in l) + " |" for l in lignes]
    total = donnees.get("total", len(lignes))
    if total > len(lignes):
        md.append(f"\n*{len(lignes)} premières lignes sur {total}.*")
    return "\n".join(md)


def en_markdown(conv: dict, messages: list[dict], libelles: dict[str, str]) -> str:
    out = [f"# {conv.get('titre') or 'Synthèse'}", "",
           f"*{_sous_titre(conv.get('tags'))}*", ""]
    ech = echanges(messages)
    points = [p for e in ech if "q" in e for p in _a_retenir(e["r"]["contenu"])[:2]][:8]
    if points:
        out += ["## Points clés", "", *(f"- {p}" for p in points), ""]
    n = 0
    for e in ech:
        if "kpi" in e:
            k = e["kpi"]
            out += [f"## Indicateurs clés — {k.get('nom', '')}" + (f" (données au {_jour(k.get('date'))})" if _jour(k.get("date")) else ""), "", "| Indicateur | Valeur | Détail |",
                    "|---|---|---|"]
            out += [f"| {v.get('libelle', '')} | {v.get('valeur', '')} | {' · '.join(x for x in (v.get('delta'), v.get('detail')) if x)} |"
                    for v in k.get("valeurs", []) if not v.get("erreur")]
            out.append("")
            continue
        n += 1
        m = e["r"]
        out += [f"## {n}. {e['q']}", "", sans_latex(m["contenu"]), ""]
        if m.get("graphiques"):
            out += [f"*{len(m['graphiques'])} graphique(s) : visibles dans les versions PDF, Word, PowerPoint et HTML.*", ""]
    # détail technique regroupé en annexe : le corps du document reste lisible en réunion
    annexe, n = [], 0
    for e in ech:
        if "q" not in e:
            continue
        n += 1
        etapes = e["r"].get("etapes") or []
        tables = [x["donnees"] for x in etapes if x.get("donnees") and x["donnees"].get("colonnes")]
        requetes = [x["args"]["requete"].strip() for x in etapes if (x.get("args") or {}).get("requete")]
        if tables or requetes:
            annexe += [f"### Question {n}", ""]
            for d in tables:
                annexe += [_tableau_md(d), ""]
            for r in requetes:
                annexe += ["```sql", r, "```", ""]
    if annexe:
        out += ["---", "", "## Annexe : données et calculs", "", *annexe]
    return "\n".join(out).strip() + "\n"


_MODELE_HTML = """<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITRE__</title>
<script src="https://cdn.jsdelivr.net/npm/marked@15/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3/dist/purify.min.js"></script>
<script src="https://cdn.plot.ly/plotly-basic-4.1.1.min.js"></script>
<style>
  body{margin:0;background:#0b1220;color:#e6ebf5;font:15px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
  main{max-width:860px;margin:0 auto;padding:32px 20px 60px}
  h1{font-size:24px;margin:0 0 4px} h2.q{font-size:18px;margin:34px 0 8px;color:#fff}
  .points{background:#111a2e;border-left:3px solid #2ee6b6;border-radius:10px;padding:10px 18px 10px 14px} .meta{color:#8b98b3;font-size:13px;margin-bottom:28px}
  .msg{margin:18px 0;padding:14px 18px;border-radius:14px}
  .user{background:#1b2a4a;margin-left:15%} .assistant{background:#111a2e;border:1px solid #22304d}
  .kpi{background:#0f1729;border:1px dashed #2a3a5c}
  .quand{color:#8b98b3;font-size:12px;margin-bottom:6px}
  table{border-collapse:collapse;margin:8px 0;font-size:13px} th,td{border:1px solid #2a3a5c;padding:4px 8px;text-align:left}
  th{background:#16213a} pre{background:#0a0f1c;padding:10px;border-radius:8px;overflow:auto;font-size:12px}
  h4{margin:14px 0 4px;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#2ee6b6}
  details{margin-top:10px;color:#b7c2d8} summary{cursor:pointer;color:#8fb8ff}
  .graph{height:380px;margin-top:10px} a{color:#8fb8ff}
  .bandeau{background:#16264f;border-bottom:1px solid #2a3a5c;color:#b7c2d8;font-size:13px;padding:10px 20px;text-align:center}
  .comp td.pos{color:#3ccf6e} .comp td.neg{color:#ff6b6b} .comp td:not(:first-child){text-align:right}
</style>
</head>
<body>
__BANDEAU__<main id="app"></main>
<script id="donnees" type="application/json">__DONNEES__</script>
<script>
const D = JSON.parse(document.getElementById("donnees").textContent);
const PAL = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"];
const md = t => DOMPurify.sanitize(marked.parse(t || ""));
const esc = t => String(t ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const app = document.getElementById("app");
// tableaux des outils juste avant « Interprétation » (sinon « À retenir », sinon après le 1er paragraphe) ; « Chiffres clés » vide retiré
function placerTableaux(h, tabs) {
  h = h.replace(/<h4>Chiffres clés<\\/h4>\\s*(?=<h\\d|$)/i, "");
  if (!tabs) return h;
  for (const [re, apres] of [[/<h4>Interprétation<\\/h4>/i, 0], [/<h4>À retenir<\\/h4>/i, 0], [/<\\/p>/i, 4]]) {
    const k = h.search(re);
    if (k >= 0) return h.slice(0, k + apres) + tabs + h.slice(k + apres);
  }
  return h + tabs;
}
app.innerHTML = `<h1>${esc(D.titre)}</h1><div class="meta">${esc(D.meta)}</div>` +
  (D.points.length ? `<h4>Points clés</h4><div class="points"><ul>${D.points.map(p => `<li>${md(p).replace(/^<p>|<\\/p>\\s*$/g, "")}</li>`).join("")}</ul></div>` : "");
D.messages.forEach((m, i) => {
  const div = document.createElement("div");
  div.className = "msg " + m.role;
  if (m.role === "user") { const t = document.createElement("h2"); t.className = "q"; t.textContent = m.contenu; app.appendChild(t); return; }
  let h = m.entete ? `<div class="quand">${esc(m.entete)}</div>` : "";
  if (m.role === "kpi") {
    h += `<table><tr><th>Indicateur</th><th>Valeur</th><th>Détail</th></tr>` +
      m.kpi.map(v => `<tr><td>${esc(v.libelle)}</td><td><b>${esc(v.valeur)}</b></td><td>${esc([v.delta, v.detail].filter(Boolean).join(' · '))}</td></tr>`).join("") + `</table>`;
  } else {
    h += md((m.contenu || "").replace(/^[ ]*[*][*](Interprétation|À retenir|Chiffres clés)[ ]*:?[*][*][ ]*:?[ ]*$/gim, "\\n#### $1\\n"));
  }
  let tabs = "";
  (m.comparaisons || []).forEach(c => {
    const cl = v => v == null ? "" : v > 0 ? "pos" : v < 0 ? "neg" : "";
    tabs += `<table class="comp"><tr><th>${esc(c.titre)}</th><th>${esc(c.libelle_a)}</th><th>${esc(c.libelle_b)}</th><th>Écart</th><th>Écart %</th></tr>` +
      c.lignes.map(l => `<tr><td>${esc(l.indicateur)}</td><td>${esc(l.a_txt)}</td><td>${esc(l.b_txt)}</td><td class="${cl(l.ecart)}">${esc(l.ecart_txt)}</td><td class="${cl(l.ecart)}">${esc(l.ecart_pct_txt)}</td></tr>`).join("") + `</table>`;
  });
  (m.cartes || []).forEach(c => {
    tabs += `<table class="comp"><tr>` + c.colonnes.map((x, k) => `<th>${k ? "" : esc(c.titre) + " — "}${esc(x)}</th>`).join("") + `</tr>` +
      c.lignes.map(l => `<tr>${l.map(v => `<td>${esc(v)}</td>`).join("")}</tr>`).join("") + `</table>` +
      (c.notes || []).map(n => `<div class="meta">${esc(n)}</div>`).join("");
  });
  h = placerTableaux(h, tabs);
  if (m.etapes && m.etapes.length) {
    h += `<details><summary>Détail du calcul (${m.etapes.length} étapes)</summary><ol>` +
      m.etapes.map(e => `<li>${esc(e.libelle)}${e.requete ? `<pre>${esc(e.requete)}</pre>` : ""}</li>`).join("") + `</ol></details>`;
  }
  (m.tableaux || []).forEach(t => {
    h += `<details><summary>Données utilisées (${t.total} ligne(s))</summary><table><tr>` + t.colonnes.map(c => `<th>${esc(c)}</th>`).join("") + `</tr>` +
      t.lignes.map(l => `<tr>${l.map(v => `<td>${esc(v)}</td>`).join("")}</tr>`).join("") + `</table></details>`;
  });
  (m.graphiques || []).forEach((_, j) => { h += `<div class="graph" id="g${i}_${j}"></div>`; });
  div.innerHTML = h;
  app.appendChild(div);
  (m.graphiques || []).forEach((g, j) => {
    try {
      const fig = typeof g === "string" ? JSON.parse(g) : g;
      const layout = Object.assign({}, fig.layout || {}, {paper_bgcolor: "#111a2e", plot_bgcolor: "#111a2e", barmode: "group",
        font: {color: "#e6ebf5"}, colorway: PAL});
      const PX = ["#636efa", "#ef553b", "#00cc96", "#ab63fa", "#ffa15a", "#19d3f3", "#ff6692", "#b6e880"];
      const conv = c => { const k = typeof c === "string" ? PX.indexOf(c.toLowerCase()) : -1; return k >= 0 ? PAL[k] : c; };
      (fig.data || []).forEach(t => { if (t.marker && t.marker.color) t.marker.color = Array.isArray(t.marker.color) ? t.marker.color.map(conv) : conv(t.marker.color);
        if (t.line && t.line.color) t.line.color = conv(t.line.color); });
      Plotly.newPlot(`g${i}_${j}`, fig.data, layout, {displaylogo: false, responsive: true});
    } catch (e) { console.error(e); }
  });
});
</script>
</body>
</html>
"""


def en_html(conv: dict, messages: list[dict], libelles: dict[str, str], partage: bool = False) -> str:
    """Page HTML autonome : s'ouvre dans n'importe quel navigateur (bibliothèques chargées depuis un CDN).

    partage=True : page publique en lecture seule (sans le détail technique : requêtes SQL, données brutes)."""
    msgs, n = [], 0
    ech = echanges(messages)
    for e in ech:
        if "kpi" in e:
            k = e["kpi"]
            msgs.append({"role": "kpi", "entete": f"Indicateurs clés — {k.get('nom', '')}" + (f" · données au {_jour(k.get('date'))}" if _jour(k.get("date")) else ""),
                         "kpi": [v for v in k.get("valeurs", []) if not v.get("erreur")]})
            continue
        n += 1
        m = e["r"]
        msgs.append({"role": "user", "contenu": f"{n}. {e['q']}"})
        etapes = [] if partage else (m.get("etapes") or [])
        msgs.append({
            "comparaisons": (m.get("extras") or {}).get("comparaisons", []),
            "cartes": (m.get("extras") or {}).get("cartes", []),
            "role": "assistant", "contenu": sans_latex(m["contenu"]), "graphiques": m.get("graphiques") or [], "entete": "",
            "etapes": [{"libelle": libelles.get(x["outil"], x["outil"]),
                        "requete": (x.get("args") or {}).get("requete")} for x in etapes],
            "tableaux": [{**x["donnees"], "lignes": x["donnees"]["lignes"][:200]}
                         for x in etapes if x.get("donnees") and x["donnees"].get("colonnes")],
        })
    meta = _sous_titre(conv.get("tags"))
    points = [p for e in ech if "q" in e for p in _a_retenir(e["r"]["contenu"])[:2]][:8]
    donnees = {"titre": conv.get("titre") or "Synthèse", "meta": meta, "messages": msgs, "points": points}
    brut = json.dumps(donnees, ensure_ascii=False, default=str).replace("</", "<\\/")
    titre = (conv.get("titre") or "Conversation").replace("&", "&amp;").replace("<", "&lt;")
    bandeau = ("<div class='bandeau'>Conversation partagée en lecture seule depuis l'<b>Agent Power BI</b>, "
               "un assistant qui répond aux questions sur des tableaux de bord Power BI.</div>") if partage else ""
    return _MODELE_HTML.replace("__TITRE__", titre).replace("__BANDEAU__", bandeau).replace("__DONNEES__", brut)


# ============================================================================ documents (PDF, Word, PowerPoint...)
def decrire_etape(e: dict, libelles: dict[str, str]) -> str:
    """Une étape de l'agent en phrase lisible (même texte que dans l'interface)."""
    a = e.get("args") or {}
    d = e.get("donnees")
    n = f" → {d['total']} ligne(s) obtenue(s)" if d else ""
    textes = {
        "requete_sql": f"Calcul sur les données du tableau (requête SQL){n}",
        "lister_tables": "Inventaire des tables de données disponibles",
        "decrire_table": f"Lecture de la structure de la table « {a.get('table', '?')} »",
        "chercher_mesures": f"Recherche des indicateurs du rapport liés à « {a.get('mot_cle', '?')} »",
        "voir_mesure": f"Lecture de la formule DAX de l'indicateur « {a.get('nom', '?')} »",
        "voir_table_pbi": f"Lecture du modèle Power BI (table « {a.get('nom', '?')} »)",
        "apercu_kpi": "Lecture des KPI actuels du tableau de bord",
        "creer_graphique": f"Création du graphique{' « ' + a['titre'] + ' »' if a.get('titre') else ''}",
        "analyser_serie": "Analyse statistique de la série (tendance, valeurs inhabituelles)",
        "comparer": f"Comparaison « {a.get('libelle_a', 'A')} » / « {a.get('libelle_b', 'B')} »",
        "simuler": f"Simulation « {a.get('hypothese', '?')} » (calcul sur les données réelles)",
        "prevoir": f"Prévision de « {a.get('colonne_valeur', '?')} » (méthode testée sur le passé)",
        "mesurer_risque": f"Mesure du risque de « {a.get('colonne_prix', '?')} » (volatilité, baisses passées)",
    }
    return textes.get(e.get("outil"), libelles.get(e.get("outil"), e.get("outil", "")))


def _tuiles_kpi(k: dict) -> list[dict]:
    return [{"libelle": v.get("libelle", ""), "valeur": v.get("valeur", ""), "delta": v.get("delta"),
             "sens": None if v.get("delta_brut") is None else "hausse" if v["delta_brut"] > 0 else "baisse" if v["delta_brut"] < 0 else None,
             "detail": v.get("detail")} for v in k.get("valeurs", []) if not v.get("erreur")]


def _placer_tableaux(blocs: list[dict], tabs: list[dict]) -> list[dict]:
    """Tableaux des outils juste avant « Interprétation » (sinon « À retenir », sinon après le 1er paragraphe) ;
    intertitre « Chiffres clés » vide retiré."""
    def nom(b: dict) -> str:
        return (b.get("texte") or "").strip().lower() if b.get("t") == "titre" else ""
    blocs = [b for i, b in enumerate(blocs)
             if not (nom(b).startswith("chiffres cl") and (i + 1 == len(blocs) or blocs[i + 1].get("t") == "titre"))]
    if not tabs:
        return blocs
    for cle in ("interpr", "à retenir"):
        for i, b in enumerate(blocs):
            if nom(b).startswith(cle):
                return blocs[:i] + tabs + blocs[i:]
    k = next((i + 1 for i, b in enumerate(blocs) if b.get("t") == "paragraphe"), len(blocs))
    return blocs[:k] + tabs + blocs[k:]


def _blocs_reponse(m: dict, avec_donnees: bool, libelles: dict[str, str]) -> list[dict]:
    from src import graphiques_statiques as gs
    from src.documents import depuis_markdown
    blocs = depuis_markdown(m.get("contenu", ""))
    tabs: list[dict] = []
    for c in (m.get("extras") or {}).get("comparaisons", []):
        tabs.append({"t": "tableau", "titre": c.get("titre") or "Comparaison",
                      "colonnes": ["Indicateur", c["libelle_a"], c["libelle_b"], "Écart", "Écart %"],
                      "lignes": [[l["indicateur"], l["a_txt"], l["b_txt"], l["ecart_txt"], l["ecart_pct_txt"]] for l in c["lignes"]]})
    for c in (m.get("extras") or {}).get("cartes", []):
        tabs.append({"t": "tableau", "titre": c.get("titre"), "colonnes": c["colonnes"], "lignes": c["lignes"],
                     "note": " ".join(c.get("notes") or []) or None})
    blocs = _placer_tableaux(blocs, tabs)
    for g in m.get("graphiques") or []:
        png = gs.depuis_plotly(g)
        if png:
            blocs.append({"t": "image", "png": png, "legende": None})
    etapes = m.get("etapes") or []
    if avec_donnees:
        tables = [e["donnees"] for e in etapes if e.get("donnees") and e["donnees"].get("colonnes")]
        if tables:
            blocs.append({"t": "titre", "niveau": 3, "texte": "Données utilisées"})
            for d in tables:
                note = f"{min(50, len(d['lignes']))} premières lignes sur {d['total']}." if d["total"] > 50 else None
                blocs.append({"t": "tableau", "colonnes": d["colonnes"], "lignes": d["lignes"][:50], "note": note})
        if etapes:
            blocs.append({"t": "titre", "niveau": 3, "texte": "Détail du calcul"})
            blocs.append({"t": "liste", "ordonnee": True, "items": [decrire_etape(e, libelles) for e in etapes]})
            for e in etapes:
                if (e.get("args") or {}).get("requete"):
                    blocs.append({"t": "code", "texte": e["args"]["requete"].strip()})
    return blocs


def document_conversation(conv: dict, messages: list[dict], libelles: dict[str, str], avec_donnees: bool = False):
    """Document présentable en réunion : questions en intertitres numérotés, sans heures, sans nom d'IA,
    sans les réponses en échec ni les questions répétées ; « Points clés » en tête."""
    from src.documents import Document
    ech = echanges(messages)
    nb_q = sum(1 for e in ech if "q" in e)
    doc = Document(titre=conv.get("titre") or "Synthèse", sous_titre="Synthèse d'analyse",
                   infos=[("Tableaux de bord", noms_tableaux(conv.get("tags"))),
                          *([("Données au", _jour(next(e["kpi"].get("date") for e in ech if "kpi" in e)))]
                            if any("kpi" in e and _jour(e["kpi"].get("date")) for e in ech) else []),
                          ("Questions traitées", str(nb_q)),
                          ("Préparé le", date_seule())])
    points = [p for e in ech if "q" in e for p in _a_retenir(e["r"]["contenu"])[:2]][:8]
    if points:
        doc.ajouter("titre", niveau=1, texte="Points clés")
        doc.ajouter("liste", items=points, ordonnee=False)
    n = 0
    for e in ech:
        if "kpi" in e:
            k = e["kpi"]
            doc.ajouter("titre", niveau=2, texte=f"Indicateurs clés — {k.get('nom', '')}"
                        + (f" (données au {_jour(k.get('date'))})" if _jour(k.get("date")) else ""))
            doc.ajouter("kpis", tuiles=_tuiles_kpi(k))
            continue
        n += 1
        doc.ajouter("titre", niveau=2, texte=f"{n}. {e['q']}")
        doc.blocs += _blocs_reponse(e["r"], avec_donnees, libelles)
    return doc


def document_resume(conv: dict, messages: list[dict], mid: int, libelles: dict[str, str]):
    """Résumé d'une réponse : question, réponse, graphiques, données utilisées, détail du calcul."""
    from src.documents import Document
    i = next(k for k, m in enumerate(messages) if m["id"] == mid)
    m = messages[i]
    q = next((x for x in reversed(messages[:i]) if x["role"] == "user"), None)
    infos = [("Tableaux de bord", noms_tableaux(m.get("tags") or conv.get("tags"))), ("Préparé le", date_seule())]
    titre = _question_propre(q["contenu"]) if q else "Analyse"
    doc = Document(titre=titre if len(titre) <= 110 else titre[:107] + "…",
                   sous_titre=f"Synthèse d'analyse · {conv.get('titre') or ''}".rstrip(" ·"), infos=infos)
    doc.ajouter("titre", niveau=1, texte="Analyse")
    doc.blocs += _blocs_reponse(m, True, libelles)
    return doc
