"""Agent LangGraph : le LLM choisit ses outils en boucle (agent -> outils -> agent ...) jusqu'à pouvoir répondre."""
from __future__ import annotations

from typing import Annotated, Callable, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from src.agent import prompts
from src import llm
from src.agent.contexte import nouvelle_session, session
from src.agent.outils import OUTILS
from src.config import LIMITE_ETAPES, MESSAGES_HISTORIQUE


class Etat(TypedDict):
    messages: Annotated[list, add_messages]
    systeme: str


def noeud_agent(etat: Etat) -> dict:
    """Le LLM décide : appeler un ou plusieurs outils, ou répondre.

    Le modèle est le premier disponible de la chaîne de relais (config/modeles.yaml) : quota atteint ou panne
    -> le suivant prend le relais, y compris au milieu d'une analyse."""
    messages = [SystemMessage(content=etat["systeme"])] + etat["messages"]
    reponse, modele = llm.invoquer(messages, usage="agent", outils=tuple(OUTILS))
    session().modeles.append(modele.nom)
    return {"messages": [reponse]}


def suite(etat: Etat) -> str:
    return "outils" if getattr(etat["messages"][-1], "tool_calls", None) else END


def _construire():
    g = StateGraph(Etat)
    g.add_node("agent", noeud_agent)
    g.add_node("outils", ToolNode(OUTILS, handle_tool_errors=lambda e: f"Erreur de l'outil : {e}"))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", suite, {"outils": "outils", END: END})
    g.add_edge("outils", "agent")
    return g.compile()


GRAPHE = _construire()


def repondre(question: str, tags: list[str], historique: list[dict] | None = None,
             rappel: Callable[[dict], None] | None = None) -> dict:
    """Pose une question à l'agent.

    historique : [{"role": "user"|"assistant", "contenu": "..."}] (derniers messages de la conversation).
    rappel : fonction appelée à chaque outil lancé (affichage de la progression dans l'interface).
    Renvoie {"reponse", "graphiques" (JSON Plotly), "etapes", "erreur", "modele" (IA qui a répondu)}.
    """
    sess = nouvelle_session(tags)
    msgs = []
    for m in (historique or [])[-MESSAGES_HISTORIQUE:]:
        if m["role"] == "user":
            msgs.append(HumanMessage(content=m["contenu"]))
        elif m["role"] == "assistant" and m["contenu"]:
            msgs.append(AIMessage(content=m["contenu"]))
    msgs.append(HumanMessage(content=question))
    entree = {"messages": msgs, "systeme": prompts.construire(tags)}

    final, erreur = None, None
    try:
        for maj in GRAPHE.stream(entree, stream_mode="values", config={"recursion_limit": LIMITE_ETAPES}):
            final = maj
            dernier = maj["messages"][-1]
            if rappel and getattr(dernier, "tool_calls", None):
                for tc in dernier.tool_calls:
                    rappel({"outil": tc["name"], "args": tc["args"]})
    except llm.AucuneIADisponible:
        erreur = "quota"
    except Exception as e:
        erreur = str(e)
        print(f"[agent] erreur : {erreur[:500]}", flush=True)

    reponse = ""
    if final:
        dernier = final["messages"][-1]
        if isinstance(dernier, AIMessage) and not dernier.tool_calls:
            reponse = dernier.content
    if not reponse:
        # message lisible, sans détail technique (identifiants, clés...) : le détail reste dans le journal du serveur
        if erreur == "quota":
            reponse = ("Toutes les IA gratuites utilisées par cette démo ont atteint leur limite d'utilisation "
                       "pour le moment. Réessayez dans quelques minutes.")
        elif erreur and "recursion" in erreur.lower():
            reponse = ("L'analyse demandait trop d'étapes. Reformulez la question ou découpez-la "
                       "en questions plus simples.")
        else:
            reponse = ("Je n'ai pas réussi à terminer l'analyse. Reformulez la question ou découpez-la "
                       "en étapes plus simples.")
    nb_outils = sum(isinstance(m, ToolMessage) for m in (final or {}).get("messages", []))
    return {"reponse": reponse, "graphiques": list(sess.graphiques), "etapes": list(sess.etapes),
            "erreur": erreur, "nb_outils": nb_outils, "modele": sess.modeles[-1] if sess.modeles else None,
            "modeles": list(dict.fromkeys(sess.modeles)), "comparaisons": list(sess.comparaisons),
            "cartes": list(sess.cartes)}
