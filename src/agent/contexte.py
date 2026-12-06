"""État partagé entre l'agent et ses outils pendant une question.

Stocké dans une ContextVar : chaque question (chaque visiteur du site) a sa propre session, même quand
plusieurs questions tournent en parallèle dans le serveur web."""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field

import pandas as pd

from src.registre import tableaux


@dataclass
class Session:
    tags: list[str] = field(default_factory=list)          # tableaux de la conversation
    dernier_resultat: pd.DataFrame | None = None           # résultat du dernier requete_sql (pour graphiques / stats)
    derniere_requete: str = ""
    graphiques: list[str] = field(default_factory=list)    # figures Plotly (JSON)
    etapes: list[dict] = field(default_factory=list)       # outils appelés (affichés dans l'interface)
    modeles: list[str] = field(default_factory=list)       # IA utilisées (chaîne de relais)
    comparaisons: list[dict] = field(default_factory=list) # tableaux A / B / écarts (comparaison, simulation)
    cartes: list[dict] = field(default_factory=list)       # tableaux de prévision et de risque

    def portee(self, tableau: str = "") -> list[str]:
        """Tags concernés par un appel d'outil : celui demandé, sinon ceux de la conversation, sinon tous."""
        from src.registre import trouver
        if tableau:
            tb = trouver(tableau)
            if not tb:
                raise ValueError(f"Tableau inconnu : {tableau}. Tags disponibles : {', '.join(tableaux())}")
            return [tb.tag]
        return list(self.tags) or list(tableaux())


_SESSION: ContextVar[Session] = ContextVar("session_agent")


def nouvelle_session(tags: list[str]) -> Session:
    s = Session(tags=list(tags))
    _SESSION.set(s)
    return s


def session() -> Session:
    try:
        return _SESSION.get()
    except LookupError:                      # outil appelé hors d'une question (tests)
        return nouvelle_session([])
