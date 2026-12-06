"""Serveur web de l'agent : API JSON + interface (dossier web/).

Lancement local : uvicorn src.api.serveur:app --port 8000   (ou lancer.bat)
Les réponses de l'agent sont envoyées en flux NDJSON (une ligne JSON par événement) pour afficher
les étapes en direct : {"type": "message" | "etape" | "conversation" | "erreur" | "fin", ...}
"""
from __future__ import annotations

import json
import queue
import threading
import time
from collections import defaultdict, deque

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from langchain_core.messages import HumanMessage

from src import analyses, documents, donnees, export, guides, kpi, llm, prevision, rapport
from src.config import DOSSIER_DEMO, DOSSIER_PROJET, LONGUEUR_MAX_QUESTION, MODE_PUBLIC, QUESTIONS_PAR_HEURE
from src.conversations import Magasin
from src.registre import extraire_tags, tableaux

DOSSIER_WEB = DOSSIER_PROJET / "web"
LIBELLES_OUTILS = {
    "lister_tables": "Liste des tables", "decrire_table": "Description d'une table", "requete_sql": "Requête SQL",
    "chercher_mesures": "Recherche de mesures DAX", "voir_mesure": "Lecture d'une mesure DAX",
    "voir_table_pbi": "Lecture du modèle Power BI", "apercu_kpi": "Aperçu KPI",
    "creer_graphique": "Création d'un graphique", "analyser_serie": "Analyse statistique", "comparer": "Comparaison",
    "simuler": "Simulation", "prevoir": "Prévision", "mesurer_risque": "Mesure du risque",
}
COMMANDES = [
    {"commande": "/aide", "description": "Liste des tableaux de bord et mode d'emploi"},
    {"commande": "/guide", "description": "Que demander ? KPI expliqués, questions par thème, données disponibles"},
    {"commande": "/kpi", "description": "Réaffiche les KPI à jour des tableaux de la conversation"},
]

app = FastAPI(title="Agent Tableaux de bord Power BI", docs_url=None, redoc_url=None)
mag = Magasin()


# ============================================================================ utilitaires
def visiteur_de(x_visiteur: str | None) -> str:
    """En local, un seul utilisateur (toutes les conversations) ; en ligne, une liste par navigateur."""
    if not MODE_PUBLIC:
        return ""
    v = (x_visiteur or "").strip()
    if not (8 <= len(v) <= 64) or not v.replace("-", "").isalnum():
        raise HTTPException(400, "Identifiant de visiteur manquant.")
    return v


def conversation_de(cid: str, visiteur: str) -> dict:
    conv = mag.lire(cid, visiteur=visiteur if MODE_PUBLIC else None)
    if not conv:
        raise HTTPException(404, "Conversation introuvable.")
    return conv


NOMS_FORMATS = {"pdf": "PDF", "docx": "Word", "pptx": "PowerPoint", "html": "Page web", "md": "Markdown", "xlsx": "Excel"}


def _guillemets(t: str, n: int = 70) -> str:
    t = " ".join((t or "").split())
    return f"« {t if len(t) <= n else t[:n - 1].rstrip() + '…'} »"


def _question_de(m: dict) -> str:
    """Question qui précède une réponse (pour décrire l'activité)."""
    q = next((x for x in reversed(mag.messages(m["conversation_id"])) if x["role"] == "user" and x["id"] < m["id"]), None)
    return export._question_propre(q["contenu"]) if q else "Réponse"


def message_json(m: dict) -> dict:
    m = {k: m[k] for k in ("id", "role", "contenu", "graphiques", "etapes", "tags", "cree", "suggestions", "modele",
                           "extras", "favori", "avis") if k in m}
    if m["role"] == "kpi":
        m["kpi"] = json.loads(m.pop("contenu"))
    return m


def conversation_json(c: dict) -> dict:
    return {k: c.get(k) for k in ("id", "titre", "tags", "cree", "maj", "nb")}


_cache_kpi: dict[tuple, list[dict]] = {}


def kpi_actuels(tag: str, forcer: bool = False) -> dict:
    """KPI d'un tableau (recalculés seulement quand les données changent)."""
    cle = (tag, donnees._signature(tableaux()[tag]))
    if forcer or cle not in _cache_kpi:
        _cache_kpi[cle] = [v.__dict__ for v in kpi.calculer(tag)]
    dt = donnees.date_donnees(tag)
    valeurs = [{**v, "explication": guides.explication_kpi(tag, v["libelle"])} for v in _cache_kpi[cle]]
    return {"tag": tag, "nom": tableaux()[tag].nom, "valeurs": valeurs,
            "date": f"données du {dt:%d/%m/%Y à %H:%M}" if dt else ""}


def ajouter_kpi(cid: str, tag: str, forcer: bool = False) -> dict:
    contenu = kpi_actuels(tag, forcer)
    mid = mag.ajouter(cid, "kpi", json.dumps(contenu, ensure_ascii=False), tags=[tag])
    return {"id": mid, "role": "kpi", "kpi": contenu, "tags": [tag]}


def texte_aide() -> str:
    lignes = ["**Tableaux disponibles** — tapez `/` pour les voir, ou le tag pour l'ouvrir :", "",
              "| Tag | Tableau de bord |", "|---|---|"]
    for tag, tb in tableaux().items():
        alias = f" · aussi {', '.join('`/' + a + '`' for a in tb.alias)}" if tb.alias else ""
        lignes.append(f"| `/{tag}` | {tb.nom}{alias} |")
    lignes += ["", "**Utilisation**", "",
               "- `/nasdaq` ouvre le tableau et affiche ses KPI",
               "- `/nasdaq Quelle action a le plus monté ce mois ?` choisit le tableau et pose la question",
               "- `/nasdaq /crypto Compare…` plusieurs tableaux dans la même conversation",
               "- `/guide` ce que contient le tableau et les questions possibles",
               "- `/kpi` réaffiche les KPI à jour · `/aide` cette aide"]
    return "\n".join(lignes)


def _rapide(consigne: str) -> str | None:
    """Petite tâche (titre, relances) sur la chaîne « rapide » des IA ; None si aucune n'est disponible."""
    try:
        r, _ = llm.invoquer([HumanMessage(content=consigne)], usage="rapide", rapide=True, essais_max=4)
        return str(r.content).strip()
    except Exception as e:                           # le titre et les relances sont facultatifs
        print(f"[ia] tâche rapide abandonnée : {str(e)[:200]}", flush=True)
        return None


def generer_titre(question: str, reponse: str, tags: list[str]) -> str | None:
    """Titre court et propre (3 à 6 mots) ; None en cas d'échec (le titre provisoire reste)."""
    noms = ", ".join(tableaux()[t].nom for t in tags if t in tableaux())
    brut = _rapide(
        "Donne un titre de conversation en français, de 3 à 6 mots, qui résume le SUJET de la question "
        "(indicateur, période, élément comparé), sans reprendre le nom du tableau de bord ni les mots "
        "« tableau de bord », « question », « analyse ». Pas de guillemets, pas de deux-points, pas de point final, "
        "pas d'emoji ; majuscule seulement au premier mot et aux noms propres. Exemples : « Ventes 2025 par région », "
        "« Top 5 cryptos par capitalisation », « Cours de clôture de NVDA ». Réponds uniquement par le titre.\n"
        f"Tableau(x) de bord : {noms or 'aucun'}\nQuestion : {question[:400]}\nDébut de la réponse : {reponse[:300]}")
    if not brut:
        return None
    titre = " ".join(brut.splitlines()[0].split()).strip(" \"'«»*#.").strip()
    return titre[:60] if 3 <= len(titre) <= 80 else None


def suggerer_relances(question: str, reponse: str, tags: list[str]) -> list[str]:
    """3 questions de relance courtes, répondables avec les données du ou des tableaux de la conversation."""
    if not tags:
        return []
    contexte = []
    for t in tags:
        if t not in tableaux():
            continue
        etat = donnees.charger(t)
        tables = "; ".join(f"{n} ({', '.join(c for c, _ in donnees.colonnes(t, n)[:12])})" for n in etat.tables)
        contexte.append(f"- {tableaux()[t].nom} : {tables}")
    brut = _rapide(
        "Tu aides un utilisateur qui explore un tableau de bord Power BI et ne sait pas forcément quoi demander. "
        "Propose exactement 3 questions de relance en français, courtes (12 mots max), concrètes, différentes de la "
        "question posée, qui approfondissent ou élargissent la réponse (comparaison, évolution, détail, cause). "
        "Elles doivent pouvoir être répondues avec les données ci-dessous. Une question par ligne, sans numéro, "
        "sans puce, sans guillemets.\n"
        f"Données disponibles :\n{chr(10).join(contexte)}\n\nQuestion posée : {question[:400]}\n"
        f"Réponse donnée (extrait) : {reponse[:700]}")
    if not brut:
        return []
    res = []
    for l in brut.splitlines():
        l = l.strip().lstrip("-*•0123456789.) ").strip().strip("\"«»").strip()
        if 8 <= len(l) <= 140 and l.lower() != question.lower().strip():
            res.append(l if l.endswith("?") else l + " ?")
    return res[:3]


# ---------------------------------------------------------------- limite de questions (site public)
_historique_questions: dict[str, deque] = defaultdict(deque)
_verrou_limite = threading.Lock()


def verifier_limite(cle: str) -> None:
    if not MODE_PUBLIC:
        return
    maintenant = time.time()
    with _verrou_limite:
        q = _historique_questions[cle]
        while q and q[0] < maintenant - 3600:
            q.popleft()
        if len(q) >= QUESTIONS_PAR_HEURE:
            attente = int((q[0] + 3600 - maintenant) / 60) + 1 if q else 60
            raise HTTPException(429, f"Limite de la démo atteinte ({QUESTIONS_PAR_HEURE} questions par heure). "
                                     f"Réessayez dans {attente} min.")
        q.append(maintenant)


# ============================================================================ API
class NouvelleConversation(BaseModel):
    tags: list[str] = []


class MajConversation(BaseModel):
    titre: str | None = None
    tags: list[str] | None = None


class Saisie(BaseModel):
    texte: str


@app.get("/api/infos")
def infos():
    res = []
    for tag, tb in tableaux().items():
        dt = donnees.date_donnees(tag)
        res.append({"tag": tag, "nom": tb.nom, "alias": tb.alias, "description": tb.description,
                    "questions": tb.questions_exemples, "date": dt.isoformat() if dt else None})
    return {"tableaux": res, "commandes": COMMANDES, "public": MODE_PUBLIC, "demo": bool(DOSSIER_DEMO),
            "limite": QUESTIONS_PAR_HEURE if MODE_PUBLIC else None, "longueur_max": LONGUEUR_MAX_QUESTION,
            "ia": [m for m in llm.etat("agent") if m["active"]]}


@app.get("/api/guide/{tag}")
def guide_tableau(tag: str):
    if tag not in tableaux():
        raise HTTPException(404, "Tableau inconnu.")
    return guides.guide(tag)


@app.get("/api/ia")
def etat_ia():
    """État de la chaîne de relais (modèles actifs, disponibles ou en pause de quota)."""
    return {"agent": llm.etat("agent"), "rapide": llm.etat("rapide")}


@app.get("/api/conversations")
def lister(x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    return [conversation_json(c) for c in mag.lister(v if MODE_PUBLIC else None)]


@app.post("/api/conversations")
def creer(corps: NouvelleConversation, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    tags = [t for t in corps.tags if t in tableaux()]
    cid = mag.creer(tags=tags, visiteur=v)
    messages = [ajouter_kpi(cid, t) for t in tags]
    return {"conversation": conversation_json(mag.lire(cid)), "messages": messages}


@app.get("/api/conversations/{cid}")
def lire(cid: str, x_visiteur: str | None = Header(None)):
    conv = conversation_de(cid, visiteur_de(x_visiteur))
    return {"conversation": conversation_json(conv), "messages": [message_json(m) for m in mag.messages(cid)]}


@app.patch("/api/conversations/{cid}")
def modifier(cid: str, corps: MajConversation, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    conv = conversation_de(cid, v)
    nouveaux = []
    if corps.titre is not None:
        mag.renommer(cid, corps.titre)
        if " ".join(corps.titre.split()) != conv["titre"]:
            mag.noter(v, "renommage", "Conversation renommée", _guillemets(mag.lire(cid)["titre"]), cid)
    if corps.tags is not None:
        tags = [t for t in dict.fromkeys(corps.tags) if t in tableaux()]
        nouveaux = [ajouter_kpi(cid, t) for t in tags if t not in conv["tags"]]
        mag.definir_tags(cid, tags)
    return {"conversation": conversation_json(mag.lire(cid)), "messages": nouveaux}


@app.delete("/api/conversations/{cid}")
def supprimer(cid: str, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    conv = conversation_de(cid, v)
    mag.supprimer(cid)
    mag.noter(v, "suppression", "Conversation supprimée", _guillemets(conv["titre"]))
    return {"ok": True}


@app.delete("/api/conversations")
def vider(x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    if MODE_PUBLIC:
        n = mag.vider(v)
    else:
        n = 0
        for c in mag.lister():
            mag.supprimer(c["id"]); n += 1
    if n:
        mag.noter(v, "suppression", "Historique vidé", f"{n} conversation{'s' if n > 1 else ''} supprimée{'s' if n > 1 else ''}")
    return {"supprimees": n}


@app.get("/api/kpi/{tag}")
def kpi_tableau(tag: str):
    if tag not in tableaux():
        raise HTTPException(404, "Tableau inconnu.")
    return kpi_actuels(tag)


def fichier(contenu: bytes | str, format_: str, nom: str) -> Response:
    type_mime, ext = documents.FORMATS[format_]
    return Response(contenu, media_type=type_mime, headers={"Content-Disposition": f'attachment; filename="{nom}.{ext}"'})


def verifier_format(format_: str) -> str:
    if format_ not in documents.FORMATS:
        raise HTTPException(400, f"Format inconnu. Formats possibles : {', '.join(documents.FORMATS)}.")
    return format_


@app.get("/api/conversations/{cid}/export")
def exporter(cid: str, format: str = "html", x_visiteur: str | None = Header(None)):
    """Toute la conversation : html (page interactive), md, pdf, docx, pptx, xlsx (données)."""
    v = visiteur_de(x_visiteur)
    conv = conversation_de(cid, v)
    messages = mag.messages(cid)
    nom = export.nom_fichier(conv["titre"])
    format = verifier_format(format)
    mag.noter(v, "telechargement", f"Conversation téléchargée en {NOMS_FORMATS[format]}", _guillemets(conv["titre"]), cid)
    if format == "md":
        return fichier(export.en_markdown(conv, messages, LIBELLES_OUTILS), "md", nom)
    if format == "html":
        return fichier(export.en_html(conv, messages, LIBELLES_OUTILS), "html", nom)
    doc = export.document_conversation(conv, messages, LIBELLES_OUTILS, avec_donnees=(format == "xlsx"))
    return fichier(documents.generer(doc, format), format, nom)


def message_de(mid: int, visiteur: str) -> dict:
    m = mag.message(mid)
    if not m or (MODE_PUBLIC and m["visiteur"] != visiteur):
        raise HTTPException(404, "Message introuvable.")
    return m


@app.get("/api/messages/{mid}/resume")
def resume(mid: int, format: str = "pdf", x_visiteur: str | None = Header(None)):
    """Résumé d'une réponse (question, réponse, graphiques, données utilisées, détail du calcul) au format choisi."""
    v = visiteur_de(x_visiteur)
    m = message_de(mid, v)
    format = verifier_format(format)
    mag.noter(v, "telechargement", f"Résumé téléchargé en {NOMS_FORMATS[format]}", _guillemets(_question_de(m)),
              m["conversation_id"])
    conv = mag.lire(m["conversation_id"])
    messages = mag.messages(m["conversation_id"])
    doc = export.document_resume(conv, messages, mid, LIBELLES_OUTILS)
    nom = "resume-" + export.nom_fichier(doc.titre).removeprefix("conversation-")
    return fichier(documents.generer(doc, format), format, nom)


class Favori(BaseModel):
    favori: bool


class Avis(BaseModel):
    avis: int | None = None          # 1, -1 ou None (retiré)
    commentaire: str | None = None


@app.put("/api/messages/{mid}/favori")
def epingler(mid: int, corps: Favori, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    m = message_de(mid, v)
    mag.definir_favori(mid, corps.favori)
    if bool(m.get("favori")) != corps.favori:
        mag.noter(v, "favori", "Réponse ajoutée aux favoris" if corps.favori else "Réponse retirée des favoris",
                  _guillemets(_question_de(m)), m["conversation_id"])
    return {"ok": True, "favori": corps.favori}


@app.put("/api/messages/{mid}/avis")
def donner_avis(mid: int, corps: Avis, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    m = message_de(mid, v)
    if corps.avis not in (1, -1, None):
        raise HTTPException(400, "Avis attendu : 1, -1 ou null.")
    mag.definir_avis(mid, corps.avis, corps.commentaire)
    if corps.avis is not None and corps.avis != m.get("avis"):
        mag.noter(v, "avis", "Avis donné : réponse utile" if corps.avis == 1 else "Avis donné : réponse à améliorer",
                  _guillemets(_question_de(m)), m["conversation_id"])
    return {"ok": True}


@app.get("/api/favoris")
def favoris(x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    return mag.favoris(v if MODE_PUBLIC else None)


@app.get("/api/avis")
def liste_avis():
    """Avis donnés sur les réponses (pour améliorer l'agent) : réservé à l'usage local."""
    if MODE_PUBLIC:
        raise HTTPException(403, "Non disponible sur le site public.")
    return mag.avis()


# ---------------------------------------------------------------- partage en lecture seule
@app.post("/api/conversations/{cid}/partage")
def partager(cid: str, request: Request, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    conv = conversation_de(cid, v)
    if not conv.get("partage"):
        mag.noter(v, "partage", "Lien de partage créé", _guillemets(conv["titre"]), cid)
    jeton = mag.partager(cid)
    return {"jeton": jeton, "url": str(request.base_url).rstrip("/") + f"/partage/{jeton}"}


@app.delete("/api/conversations/{cid}/partage")
def ne_plus_partager(cid: str, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    conv = conversation_de(cid, v)
    if conv.get("partage"):
        mag.noter(v, "partage", "Partage désactivé", _guillemets(conv["titre"]), cid)
    mag.ne_plus_partager(cid)
    return {"ok": True}


@app.get("/partage/{jeton}")
def page_partagee(jeton: str):
    conv = mag.par_partage(jeton)
    if not conv:
        return Response("<!DOCTYPE html><meta charset='utf-8'><title>Lien expiré</title><p style='font-family:sans-serif;"
                        "padding:40px'>Ce lien de partage n'existe pas ou a été désactivé.</p>",
                        status_code=404, media_type="text/html; charset=utf-8")
    return Response(export.en_html(conv, mag.messages(conv["id"]), LIBELLES_OUTILS, partage=True),
                    media_type="text/html; charset=utf-8", headers={"X-Robots-Tag": "noindex"})


# ---------------------------------------------------------------- catalogue
@app.get("/api/catalogue/{tag}")
def catalogue(tag: str):
    """KPI à jour et historique (séries) d'un tableau, pour la page Catalogue."""
    if tag not in tableaux():
        raise HTTPException(404, "Tableau inconnu.")
    series = []
    for a in analyses.analyses(tag):
        if a.genre == "serie":
            r = analyses.executer(tag, a)
            series.append({**r.json(), **prevision.pour_serie(tag, a, r.points)})
    reps = [analyses.executer(tag, a).json() for a in analyses.analyses(tag) if a.genre == "repartition"][:1]
    return {**kpi_actuels(tag), "a_savoir": guides.a_savoir(tag), "series": series, "repartitions": reps}


# ---------------------------------------------------------------- rapports
class DemandeRapport(BaseModel):
    titre: str = ""
    pour: str = ""
    format: str = "pdf"
    sections: list[str] = []
    tableaux: dict[str, dict[str, list[str]]] = {}


@app.get("/api/rapports/options")
def options_rapport():
    return {"tableaux": rapport.options(), "sections": rapport.SECTIONS, "formats": list(documents.FORMATS)}


@app.post("/api/rapports")
def generer_rapport(corps: DemandeRapport, request: Request, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    format_ = verifier_format(corps.format)
    if "synthese_ia" in corps.sections:                 # la synthèse consomme le quota des IA
        verifier_limite(v or (request.client.host if request.client else "local"))
    fav = mag.favoris(v if MODE_PUBLIC else None) if "favoris" in corps.sections else None
    try:
        doc = rapport.construire(corps.model_dump(), favoris=fav)
    except ValueError as e:
        raise HTTPException(400, str(e))
    noms = ", ".join(tableaux()[t].nom for t in corps.tableaux if t in tableaux())
    mag.noter(v, "rapport", f"Rapport généré en {NOMS_FORMATS[format_]}", f"{_guillemets(doc.titre)} · {noms}" if noms else _guillemets(doc.titre))
    return fichier(documents.generer(doc, format_), format_, "rapport-" + export.nom_fichier(doc.titre).removeprefix("conversation-"))


# ---------------------------------------------------------------- alertes sur les KPI
CONDITIONS = {"inferieur": "passe sous", "superieur": "dépasse",
              "variation_inferieure": "a une évolution inférieure à", "variation_superieure": "a une évolution supérieure à",
              "prevision_inferieure": "a une prévision (prochaine période) inférieure à",
              "prevision_superieure": "a une prévision (prochaine période) supérieure à"}


def _serie_prevue(tag: str, libelle: str) -> tuple[analyses.Analyse | None, dict | None]:
    """Évolution (par son libellé) et sa prévision pour le Catalogue / les alertes prévisionnelles."""
    a = next((x for x in analyses.analyses(tag) if x.genre == "serie" and x.libelle == libelle), None)
    if not a or not prevision.prevoyable(tag, a):
        return a, None
    r = analyses.executer(tag, a)
    return a, prevision.pour_serie(tag, a, r.points).get("prevision")


class NouvelleAlerte(BaseModel):
    tag: str
    libelle: str
    condition: str
    seuil: float


def _texte_seuil(seuil: float, condition: str, format_: str) -> str:
    if condition.startswith("variation") or format_ == "pourcentage":
        return f"{kpi.nombre_fr(seuil * 100, 2)} %"
    return kpi.formater(seuil, format_ if format_ not in ("texte", "date") else "nombre")


@app.get("/api/alertes")
def lister_alertes(x_visiteur: str | None = Header(None)):
    """Règles d'alerte du visiteur, évaluées sur les KPI à jour."""
    v = visiteur_de(x_visiteur)
    res = []
    for a in mag.alertes(v):
        e = {**a, "nom": tableaux()[a["tag"]].nom if a["tag"] in tableaux() else a["tag"],
             "condition_txt": CONDITIONS.get(a["condition"], a["condition"]), "declenchee": False,
             "valeur_txt": "—", "disponible": False}
        if a["tag"] in tableaux() and a["condition"].startswith("prevision"):
            serie, pr = _serie_prevue(a["tag"], a["libelle"])
            if serie:
                e["seuil_txt"] = kpi.formater(a["seuil"], serie.format)
            if pr:
                e["disponible"] = True
                e["valeur_txt"] = f"{pr['affichees'][0]} prévu pour {pr['etiquettes'][0]} (entre {pr['bas_txt'][0]} et {pr['haut_txt'][0]})"
                e["declenchee"] = pr["central"][0] < a["seuil"] if a["condition"] == "prevision_inferieure" else pr["central"][0] > a["seuil"]
                mag.marquer_alerte(a["id"], e["declenchee"])
                e["declenchee_le"] = (a["declenchee_le"] or Magasin._maintenant()) if e["declenchee"] else None
            else:
                e["valeur_txt"] = "pas de prévision fiable pour le moment"
        elif a["tag"] in tableaux():
            val = next((x for x in kpi_actuels(a["tag"])["valeurs"] if x["libelle"] == a["libelle"]), None)
            if val:
                e["seuil_txt"] = _texte_seuil(a["seuil"], a["condition"], val.get("format", "nombre"))
                mesure = val.get("delta_brut") if a["condition"].startswith("variation") else val.get("brut")
                e["valeur_txt"] = (val.get("delta") or "—") if a["condition"].startswith("variation") else val["valeur"]
                if mesure is not None:
                    e["disponible"] = True
                    e["declenchee"] = mesure < a["seuil"] if a["condition"] in ("inferieur", "variation_inferieure") else mesure > a["seuil"]
                    mag.marquer_alerte(a["id"], e["declenchee"])
                    e["declenchee_le"] = (a["declenchee_le"] or Magasin._maintenant()) if e["declenchee"] else None
        e.setdefault("seuil_txt", kpi.nombre_fr(a["seuil"], 2))
        res.append(e)
    return res


@app.post("/api/alertes")
def creer_alerte(corps: NouvelleAlerte, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    if corps.condition not in CONDITIONS:
        raise HTTPException(400, "Condition inconnue.")
    if corps.tag not in tableaux():
        raise HTTPException(400, "Indicateur inconnu.")
    if corps.condition.startswith("prevision"):
        serie = next((x for x in analyses.analyses(corps.tag) if x.genre == "serie" and x.libelle == corps.libelle), None)
        if not serie or not prevision.prevoyable(corps.tag, serie):
            raise HTTPException(400, "Pas de prévision possible pour cette évolution.")
    elif corps.libelle not in [k.libelle for k in tableaux()[corps.tag].kpi]:
        raise HTTPException(400, "Indicateur inconnu.")
    if len(mag.alertes(v)) >= 30:
        raise HTTPException(400, "30 alertes au maximum.")
    aid = mag.ajouter_alerte(v, corps.tag, corps.libelle, corps.condition, corps.seuil)
    if corps.condition.startswith("prevision"):
        fmt = serie.format
    else:
        fmt = next((x.get("format", "nombre") for x in kpi_actuels(corps.tag)["valeurs"] if x["libelle"] == corps.libelle), "nombre")
    mag.noter(v, "alerte", "Alerte créée", f"{corps.libelle} {CONDITIONS[corps.condition]} "
              f"{_texte_seuil(corps.seuil, corps.condition, fmt)} · {tableaux()[corps.tag].nom}")
    return {"id": aid}


@app.delete("/api/alertes/{aid}")
def supprimer_alerte(aid: int, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    a = next((x for x in mag.alertes(v) if x["id"] == aid), None)
    if not a or not mag.supprimer_alerte(aid, v):
        raise HTTPException(404, "Alerte introuvable.")
    mag.noter(v, "alerte", "Alerte supprimée", f"{a['libelle']} · {tableaux()[a['tag']].nom if a['tag'] in tableaux() else a['tag']}")
    return {"ok": True}


# ---------------------------------------------------------------- activité récente
@app.get("/api/activite")
def activite(limite: int = 30, x_visiteur: str | None = Header(None)):
    return mag.activite(visiteur_de(x_visiteur), max(1, min(limite, 100)))


@app.post("/api/conversations/{cid}/messages")
def envoyer(cid: str, corps: Saisie, request: Request, x_visiteur: str | None = Header(None)):
    v = visiteur_de(x_visiteur)
    conv = conversation_de(cid, v)
    texte = corps.texte.strip()
    if not texte:
        raise HTTPException(400, "Message vide.")
    if len(texte) > LONGUEUR_MAX_QUESTION:
        raise HTTPException(400, f"Message trop long ({LONGUEUR_MAX_QUESTION} caractères maximum).")

    commande = texte.lower().split()[0] if texte.startswith("/") else ""
    tags, inconnus, question = extraire_tags(texte)
    if question:                                         # seules les vraies questions consomment le quota
        verifier_limite(v or (request.client.host if request.client else "local"))

    def flux():
        def ev(**e) -> str:
            return json.dumps(e, ensure_ascii=False, default=str) + "\n"

        def msg(m: dict) -> str:
            m.setdefault("cree", Magasin._maintenant())       # date et heure affichées sous le message
            return ev(type="message", message=m)

        if commande in ("/aide", "/help", "/tableaux"):
            mid = mag.ajouter(cid, "user", texte)
            yield msg({"id": mid, "role": "user", "contenu": texte, "tags": []})
            mid = mag.ajouter(cid, "assistant", texte_aide())
            yield msg({"id": mid, "role": "assistant", "contenu": texte_aide(), "graphiques": [], "etapes": []})
            yield ev(type="fin"); return
        if commande == "/guide":
            cibles = [t for t in (tags or conv["tags"])] or list(tableaux())[:1]
            mid = mag.ajouter(cid, "user", texte)
            yield msg({"id": mid, "role": "user", "contenu": texte, "tags": []})
            contenu = "\n\n---\n\n".join(guides.en_markdown(t) for t in cibles)
            mid = mag.ajouter(cid, "assistant", contenu)
            yield msg({"id": mid, "role": "assistant", "contenu": contenu, "graphiques": [], "etapes": []})
            yield ev(type="fin"); return
        if commande == "/kpi":
            if not conv["tags"]:
                yield ev(type="erreur", message="Aucun tableau dans cette conversation : tapez d'abord / puis un tag.")
            for t in conv["tags"]:
                yield msg(ajouter_kpi(cid, t, forcer=True))
            yield ev(type="fin"); return

        if inconnus:
            yield ev(type="erreur", message=f"Tag inconnu : {', '.join('/' + t for t in inconnus)}. "
                                            "Tapez / pour voir les tableaux disponibles.")
            if not tags and not question:
                yield ev(type="fin"); return
        actifs = conv["tags"]
        if tags:
            actifs = tags
            mag.definir_tags(cid, tags)
            for t in tags:
                if t not in conv["tags"]:
                    yield msg(ajouter_kpi(cid, t))
            yield ev(type="conversation", conversation=conversation_json(mag.lire(cid)))
        if not question:
            yield ev(type="fin"); return

        historique = [{"role": m["role"], "contenu": m["contenu"]} for m in mag.messages(cid)
                      if m["role"] in ("user", "assistant")]
        premiere_question = not any(m["role"] == "user" and extraire_tags(m["contenu"])[2] for m in historique)
        mid = mag.ajouter(cid, "user", question, tags=actifs)
        yield msg({"id": mid, "role": "user", "contenu": question, "tags": actifs})
        if premiere_question:
            noms = ", ".join(tableaux()[t].nom for t in actifs if t in tableaux())
            mag.noter(v, "conversation", "Nouvelle conversation",
                      _guillemets(export._question_propre(question)) + (f" · {noms}" if noms else ""), cid)
        yield ev(type="conversation", conversation=conversation_json(mag.lire(cid)))

        # l'agent tourne dans un thread ; ses étapes arrivent par une file
        file: queue.Queue = queue.Queue()

        def travail():
            from src.agent.graphe import repondre
            try:
                def rappel(e):
                    a = e.get("args", {})
                    detail = a.get("requete") or a.get("nom") or a.get("mot_cle") or a.get("table") or a.get("titre") or ""
                    file.put(("etape", {"outil": e["outil"], "libelle": LIBELLES_OUTILS.get(e["outil"], e["outil"]),
                                        "detail": str(detail)[:300]}))
                file.put(("resultat", repondre(question, actifs, historique, rappel=rappel)))
            except Exception as e:                         # ne doit pas arriver : repondre capture ses erreurs
                file.put(("resultat", {"reponse": f"Erreur inattendue : {e}", "graphiques": [], "etapes": []}))

        threading.Thread(target=travail, daemon=True).start()
        while True:
            try:
                genre, contenu = file.get(timeout=15)
            except queue.Empty:
                yield ev(type="attente")                 # garde la connexion ouverte (proxys)
                continue
            if genre == "etape":
                yield ev(type="etape", **contenu)
                continue
            r = contenu
            break
        extras = {k: r[k] for k in ("comparaisons", "cartes") if r.get(k)}
        mid = mag.ajouter(cid, "assistant", r["reponse"], graphiques=r["graphiques"], etapes=r["etapes"], tags=actifs,
                          modele=r.get("modele"), extras=extras)
        yield msg({"id": mid, "role": "assistant", "contenu": r["reponse"], "graphiques": r["graphiques"],
                   "etapes": r["etapes"], "tags": actifs, "modele": r.get("modele"), "suggestions": [], "extras": extras})

        # après la réponse (l'utilisateur peut déjà lire) : titre et questions de relance, en parallèle
        res: dict = {}
        taches = []
        if not r.get("erreur"):
            taches.append(threading.Thread(target=lambda: res.update(
                relances=suggerer_relances(question, r["reponse"], actifs))))
        if premiere_question and mag.lire(cid).get("titre_definitif") == 0:
            taches.append(threading.Thread(target=lambda: res.update(
                titre=generer_titre(question, r["reponse"], actifs))))
        for th in taches:
            th.start()
        for th in taches:
            th.join(timeout=40)
        if res.get("relances"):
            mag.definir_suggestions(mid, res["relances"])
            yield ev(type="suggestions", id=mid, suggestions=res["relances"])
        if res.get("titre"):
            mag.titre_automatique(cid, res["titre"])
        yield ev(type="conversation", conversation=conversation_json(mag.lire(cid)))
        yield ev(type="fin")

    return StreamingResponse(flux(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.exception_handler(HTTPException)
def erreur_http(_, exc: HTTPException):
    return JSONResponse({"erreur": exc.detail}, status_code=exc.status_code)


# ============================================================================ interface
@app.get("/")
def accueil():
    return FileResponse(DOSSIER_WEB / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=DOSSIER_WEB), name="static")
