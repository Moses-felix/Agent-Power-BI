"""Paramètres du projet (lus dans .env, avec des valeurs par défaut)."""
import os
from pathlib import Path

from dotenv import load_dotenv

DOSSIER_PROJET = Path(__file__).resolve().parent.parent
load_dotenv(DOSSIER_PROJET / ".env")

# Données figées pour la version en ligne (créées par scripts/preparer_deploiement.py) :
#   <DONNEES_DEMO>/tables/<tag>/<table>.parquet, manifeste.json, projets/<dossier>/<modèle>.SemanticModel
_demo = os.getenv("DONNEES_DEMO")
DOSSIER_DEMO = Path(_demo) if _demo else None

# Dossier qui contient les projets Power BI (par défaut : le parent de ce projet)
RACINE_PROJETS = Path(os.getenv("RACINE_PROJETS") or (DOSSIER_DEMO / "projets" if DOSSIER_DEMO else DOSSIER_PROJET.parent))

# Site public : limite les questions par visiteur pour protéger le quota Groq
MODE_PUBLIC = (os.getenv("MODE_PUBLIC") or "").lower() in ("1", "true", "oui", "yes")
QUESTIONS_PAR_HEURE = int(os.getenv("QUESTIONS_PAR_HEURE") or 15)
LONGUEUR_MAX_QUESTION = 800
FICHIER_REGISTRE = DOSSIER_PROJET / "config" / "tableaux.yaml"
FICHIER_ANALYSES = DOSSIER_PROJET / "config" / "analyses.yaml"        # séries et répartitions (catalogue, rapports)
BASE_CONVERSATIONS = Path(os.getenv("AGENT_BASE_CONVERSATIONS") or DOSSIER_PROJET / "data" / "conversations.db")

# LLM (Groq, comme l'Interpréteur de résultats)
MODELE_LLM = os.getenv("LLM_MODEL") or "openai/gpt-oss-120b"
# La chaîne complète des IA (relais quand un quota est atteint) est dans config/modeles.yaml (src/llm.py).
TEMPERATURE = float(os.getenv("LLM_TEMPERATURE") or 0.1)
LIMITE_ETAPES = int(os.getenv("AGENT_LIMITE_ETAPES") or 24)   # nœuds LangGraph max par question
MESSAGES_HISTORIQUE = 12                                        # derniers messages renvoyés au LLM
LIGNES_MAX_RESULTAT = 60                                        # lignes SQL montrées au LLM


def cle_groq() -> str:
    cle = os.getenv("GROQ_API_KEY")
    if not cle:
        try:
            import streamlit as st
            cle = st.secrets.get("GROQ_API_KEY")
        except Exception:
            cle = None
    if not cle:
        raise RuntimeError("Clé API Groq introuvable : renseignez GROQ_API_KEY dans le fichier .env du projet.")
    return cle
