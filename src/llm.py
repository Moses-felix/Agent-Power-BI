"""Chaîne de relais des IA (config/modeles.yaml).

invoquer() essaie les modèles dans l'ordre. Quand l'un renvoie une erreur de quota, de clé ou de disponibilité,
il est mis de côté le temps indiqué par le fournisseur et le suivant prend le relais. Les fournisseurs autres que
Groq passent par leur API compatible OpenAI (langchain-openai).
"""
from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass
from functools import lru_cache

import yaml

from src.config import DOSSIER_PROJET, MODELE_LLM, TEMPERATURE

FICHIER_MODELES = DOSSIER_PROJET / "config" / "modeles.yaml"


@dataclass(frozen=True)
class ModeleIA:
    nom: str
    fournisseur: str
    modele: str
    cle_env: str
    url: str

    @property
    def id(self) -> str:
        return f"{self.fournisseur}:{self.modele}"

    @property
    def cle(self) -> str | None:
        v = os.getenv(self.cle_env)
        if not v and self.cle_env == "GROQ_API_KEY":
            try:                                    # compatibilité : secrets Streamlit
                import streamlit as st
                v = st.secrets.get("GROQ_API_KEY")
            except Exception:
                v = None
        return (v or "").strip() or None


class AucuneIADisponible(RuntimeError):
    """Tous les modèles de la chaîne sont sans clé, hors quota ou en panne."""


@lru_cache(maxsize=4)
def _lire(mtime: float) -> dict:
    return yaml.safe_load(FICHIER_MODELES.read_text(encoding="utf-8")) or {}


def _config() -> dict:
    if not FICHIER_MODELES.exists():                # repli : Groq seul
        return {"fournisseurs": {"groq": {"cle": "GROQ_API_KEY", "url": ""}},
                "agent": [{"nom": MODELE_LLM, "fournisseur": "groq", "modele": MODELE_LLM}],
                "rapide": [{"nom": "GPT-OSS 20B", "fournisseur": "groq", "modele": "openai/gpt-oss-20b"}]}
    return _lire(FICHIER_MODELES.stat().st_mtime)


def chaine(usage: str = "agent", toutes: bool = False) -> list[ModeleIA]:
    """Modèles de la chaîne (« agent » ou « rapide ») dont la clé est renseignée (toutes=True : sans filtre).

    LLM_MODEL dans .env force le modèle Groq placé en tête de la chaîne de l'agent."""
    c = _config()
    lignes = list(c.get(usage) or [])
    if usage == "agent" and os.getenv("LLM_MODEL"):
        lignes.insert(0, {"nom": os.getenv("LLM_MODEL"), "fournisseur": "groq", "modele": os.getenv("LLM_MODEL")})
    res, vus = [], set()
    for l in lignes:
        f = (c.get("fournisseurs") or {}).get(l["fournisseur"], {})
        m = ModeleIA(nom=l.get("nom") or l["modele"], fournisseur=l["fournisseur"], modele=l["modele"],
                     cle_env=f.get("cle", ""), url=f.get("url", ""))
        if m.id in vus:
            continue
        vus.add(m.id)
        if toutes or m.cle:
            res.append(m)
    return res


# ---------------------------------------------------------------- disponibilité
_indispo: dict[str, tuple[float, str]] = {}       # id -> (jusqu'à, raison)
_verrou = threading.Lock()


def marquer_indisponible(m: ModeleIA, secondes: float, raison: str) -> None:
    with _verrou:
        _indispo[m.id] = (time.time() + secondes, raison)
    print(f"[ia] {m.nom} indisponible {secondes:.0f} s ({raison}) -> modèle suivant", flush=True)


def disponible(m: ModeleIA) -> bool:
    jusqua, _ = _indispo.get(m.id, (0, ""))
    return jusqua <= time.time()


def etat(usage: str = "agent") -> list[dict]:
    """État de la chaîne pour l'interface (aucune clé n'est renvoyée)."""
    res = []
    for m in chaine(usage, toutes=True):
        jusqua, raison = _indispo.get(m.id, (0, ""))
        res.append({"nom": m.nom, "fournisseur": m.fournisseur, "active": bool(m.cle),
                    "disponible": bool(m.cle) and jusqua <= time.time(),
                    "raison": raison if jusqua > time.time() else ""})
    return res


# ---------------------------------------------------------------- clients
_clients: dict[tuple, object] = {}


def client(m: ModeleIA, outils: tuple = (), rapide: bool = False):
    cle = (m.id, tuple(id(o) for o in outils), rapide)
    if cle not in _clients:
        if m.fournisseur == "groq":
            from langchain_groq import ChatGroq
            extra = {"reasoning_effort": "low"} if rapide and "gpt-oss" in m.modele else {}
            c = ChatGroq(model=m.modele, api_key=m.cle, temperature=0 if rapide else TEMPERATURE,
                         max_retries=0, timeout=25 if rapide else 120, **extra)
        else:
            from langchain_openai import ChatOpenAI
            c = ChatOpenAI(model=m.modele, api_key=m.cle, base_url=m.url, temperature=0 if rapide else TEMPERATURE,
                           max_retries=0, timeout=25 if rapide else 120)
        _clients[cle] = c.bind_tools(list(outils)) if outils else c
    return _clients[cle]


def _attente(texte: str, defaut: float) -> float:
    """« try again in 5m34.8s » / « retry in 12s » / retryDelay « 30s » -> secondes."""
    m = re.search(r"(?:try again|retry)[^0-9]{0,12}(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?", texte, re.I)
    if m and any(m.groups()):
        h, mi, s = (float(x) if x else 0.0 for x in m.groups())
        return h * 3600 + mi * 60 + s
    m = re.search(r"retryDelay['\"]?\s*[:=]\s*['\"]?([\d.]+)s", texte)
    return float(m.group(1)) if m else defaut


def classer_erreur(e: Exception) -> tuple[str, float, str]:
    """-> (action, secondes, raison) ; action : 'attendre', 'suivant', 'reformuler' ou 'fatal'."""
    t = f"{type(e).__name__} {e}"
    tl = t.lower()
    if "tool_use_failed" in tl or "failed to call a function" in tl or "failed to parse tool call" in tl:
        return "reformuler", 0, "appel d'outil mal formé"
    if "429" in t or "rate limit" in tl or "rate_limit" in tl or "quota" in tl or "resource_exhausted" in tl \
            or "too many requests" in tl:
        attente = _attente(t, 60)
        par_jour = "per day" in tl or "daily" in tl or "tpd" in tl or "rpd" in tl
        if attente <= 20 and not par_jour:
            return "attendre", attente + 1, "limite par minute"
        return "suivant", max(attente, 3600 if par_jour and attente == 60 else attente), "quota atteint"
    # après le test des quotas : les messages de quota (Groq…) contiennent un lien « …/settings/billing »
    if re.search(r"error code:?\s*402\b|\b402 payment|payment required|no_api_budget|need a subscription", tl):
        return "suivant", 3600, "abonnement ou forfait à activer"
    if "401" in t or "403" in t or "invalid api key" in tl or "invalid_api_key" in tl or "unauthorized" in tl \
            or "permission" in tl:
        return "suivant", 6 * 3600, "clé refusée"
    if "404" in t or "model_not_found" in tl or "does not exist" in tl or "not found" in tl:
        return "suivant", 24 * 3600, "modèle introuvable"
    if any(x in tl for x in ("timeout", "timed out", "connection", "502", "503", "504", "500", "overloaded",
                             "unavailable", "internal server error")):
        return "suivant", 120, "service indisponible"
    if "400" in t or "badrequest" in tl or "invalid_request" in tl:
        return "suivant", 600, "requête refusée par ce modèle"
    return "fatal", 0, t[:200]


def invoquer(messages: list, usage: str = "agent", outils: tuple = (), rapide: bool = False,
             essais_max: int = 8) -> tuple[object, ModeleIA]:
    """Appelle le premier modèle disponible de la chaîne ; bascule sur le suivant en cas de quota ou de panne.

    Renvoie (réponse, modèle utilisé). Lève AucuneIADisponible quand toute la chaîne est épuisée."""
    msgs = list(messages)
    reformulations = 0
    derniere = ""
    for _ in range(essais_max):
        candidats = [m for m in chaine(usage) if disponible(m)]
        if not candidats:
            break
        m = candidats[0]
        try:
            return client(m, outils, rapide).invoke(msgs), m
        except Exception as e:                       # noqa: BLE001 — classée ci-dessous
            action, secondes, raison = classer_erreur(e)
            derniere = f"{m.nom} : {raison}"
            if action == "attendre":
                time.sleep(secondes)
            elif action == "reformuler" and reformulations < 2:
                from langchain_core.messages import HumanMessage
                reformulations += 1
                msgs = msgs + [HumanMessage(content="(Ton dernier appel d'outil était mal formé : "
                                                    "réessaie avec des arguments JSON valides.)")]
            elif action in ("suivant", "reformuler"):
                marquer_indisponible(m, secondes or 300, raison)
            else:
                print(f"[ia] erreur non gérée avec {m.nom} : {str(e)[:300]}", flush=True)
                marquer_indisponible(m, 300, "erreur inattendue")
    raise AucuneIADisponible(derniere or "aucune IA configurée")
