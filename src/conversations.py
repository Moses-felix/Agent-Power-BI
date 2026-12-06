"""Conversations sauvegardées (SQLite) : plusieurs conversations, chacune liée à un ou plusieurs tags.

Sur le site public, chaque visiteur (identifiant aléatoire gardé par son navigateur) ne voit que ses conversations.
Titre : provisoire (question nettoyée) dès le premier message, puis remplacé par un titre court généré par le LLM,
sauf si l'utilisateur a renommé la conversation entre-temps.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from src.config import BASE_CONVERSATIONS

_SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY, titre TEXT NOT NULL, tags TEXT NOT NULL DEFAULT '[]',
    cree TEXT NOT NULL, maj TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL, contenu TEXT NOT NULL,
    graphiques TEXT NOT NULL DEFAULT '[]', etapes TEXT NOT NULL DEFAULT '[]', tags TEXT NOT NULL DEFAULT '[]',
    cree TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_messages_conv ON messages(conversation_id, id);
CREATE TABLE IF NOT EXISTS alertes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, visiteur TEXT NOT NULL DEFAULT '',
    tag TEXT NOT NULL, libelle TEXT NOT NULL, condition TEXT NOT NULL, seuil REAL NOT NULL,
    cree TEXT NOT NULL, declenchee_le TEXT);
CREATE TABLE IF NOT EXISTS activite (
    id INTEGER PRIMARY KEY AUTOINCREMENT, visiteur TEXT NOT NULL DEFAULT '',
    genre TEXT NOT NULL, titre TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
    conversation_id TEXT, cree TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_activite ON activite(visiteur, id);
"""
# colonnes ajoutées après coup (migration des bases existantes)
_COLONNES_AJOUTEES = {
    "conversations": {"visiteur": "TEXT NOT NULL DEFAULT ''", "titre_definitif": "INTEGER NOT NULL DEFAULT 0",
                      "partage": "TEXT"},
    "messages": {"suggestions": "TEXT NOT NULL DEFAULT '[]'", "modele": "TEXT",
                 "favori": "TEXT",                         # date d'épinglage (NULL = pas favori)
                 "avis": "INTEGER", "avis_commentaire": "TEXT",   # 1 = utile, -1 = pas utile
                 "extras": "TEXT NOT NULL DEFAULT '{}'"},          # comparaisons...
}
TITRE_DEFAUT = "Nouvelle conversation"

_FORMULES = re.compile(
    r"^(est-ce que|peux-tu|pourrais-tu|peut-on|tu peux|stp|svp|s'il te pla[iî]t|donne-moi|dis-moi|montre-moi|"
    r"j'aimerais|je voudrais|je veux|affiche|donne|montre)\s+", re.I)


def titre_provisoire(question: str) -> str:
    """« /nasdaq peux-tu me donner le cours de NVDA ? » -> « Me donner le cours de NVDA »."""
    t = re.sub(r"(^|\s)/\w+", " ", question)            # retire les tags /nasdaq
    t = " ".join(t.split())
    t = re.split(r"(?<=[?!.])\s", t)[0].strip(" ?!.:;,")  # première phrase seulement
    for _ in range(2):
        t = _FORMULES.sub("", t)
    if len(t) > 48:
        t = t[:48].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return (t[:1].upper() + t[1:]) if t else TITRE_DEFAUT


class Magasin:
    def __init__(self, chemin: Path = BASE_CONVERSATIONS):
        self.chemin = Path(chemin)
        self.chemin.parent.mkdir(parents=True, exist_ok=True)
        with self._cnx() as c:
            c.executescript(_SCHEMA)
            for table, colonnes in _COLONNES_AJOUTEES.items():
                existantes = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
                for nom, definition in colonnes.items():
                    if nom not in existantes:
                        c.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")

    @contextmanager
    def _cnx(self):
        c = sqlite3.connect(self.chemin, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        try:
            yield c
            c.commit()
        finally:
            c.close()

    @staticmethod
    def _maintenant() -> str:
        # heure de Paris avec son décalage (+01:00) : correcte même sur un serveur en UTC
        return datetime.now(ZoneInfo("Europe/Paris")).isoformat(timespec="seconds")

    # ------------------------------------------------------------------ conversations
    def creer(self, tags: list[str] | None = None, titre: str = TITRE_DEFAUT, visiteur: str = "") -> str:
        cid, t = uuid.uuid4().hex, self._maintenant()
        with self._cnx() as c:
            c.execute("INSERT INTO conversations (id, titre, tags, cree, maj, visiteur) VALUES (?, ?, ?, ?, ?, ?)",
                      (cid, titre, json.dumps(tags or []), t, t, visiteur))
        return cid

    def lister(self, visiteur: str | None = None) -> list[dict]:
        """Conversations (d'un seul visiteur si précisé), les plus récentes d'abord."""
        filtre, params = ("WHERE c.visiteur = ?", [visiteur]) if visiteur is not None else ("", [])
        with self._cnx() as c:
            rows = c.execute("SELECT c.*, (SELECT count(*) FROM messages m WHERE m.conversation_id = c.id) AS nb "
                             f"FROM conversations c {filtre} ORDER BY maj DESC", params).fetchall()
        return [{**dict(r), "tags": json.loads(r["tags"])} for r in rows]

    def lire(self, cid: str, visiteur: str | None = None) -> dict | None:
        """La conversation, ou None si elle n'existe pas ou appartient à un autre visiteur."""
        with self._cnx() as c:
            r = c.execute("SELECT * FROM conversations WHERE id = ?", (cid,)).fetchone()
        if not r or (visiteur is not None and r["visiteur"] != visiteur):
            return None
        return {**dict(r), "tags": json.loads(r["tags"])}

    def definir_tags(self, cid: str, tags: list[str]) -> None:
        with self._cnx() as c:
            c.execute("UPDATE conversations SET tags = ?, maj = ? WHERE id = ?",
                      (json.dumps(tags), self._maintenant(), cid))

    def renommer(self, cid: str, titre: str) -> None:
        """Renommage par l'utilisateur : le titre automatique ne l'écrasera plus."""
        with self._cnx() as c:
            c.execute("UPDATE conversations SET titre = ?, titre_definitif = 1 WHERE id = ?",
                      (" ".join(titre.split())[:80] or "Sans titre", cid))

    def titre_automatique(self, cid: str, titre: str) -> bool:
        """Pose le titre généré, sauf si la conversation a déjà un titre définitif."""
        with self._cnx() as c:
            n = c.execute("UPDATE conversations SET titre = ?, titre_definitif = 1 WHERE id = ? AND titre_definitif = 0",
                          (" ".join(titre.split())[:80], cid)).rowcount
        return n > 0

    def supprimer(self, cid: str) -> None:
        with self._cnx() as c:
            c.execute("DELETE FROM conversations WHERE id = ?", (cid,))

    def vider(self, visiteur: str) -> int:
        """Supprime toutes les conversations d'un visiteur."""
        with self._cnx() as c:
            return c.execute("DELETE FROM conversations WHERE visiteur = ?", (visiteur,)).rowcount

    # ------------------------------------------------------------------ messages
    def ajouter(self, cid: str, role: str, contenu: str, graphiques: list | None = None,
                etapes: list | None = None, tags: list[str] | None = None, suggestions: list[str] | None = None,
                modele: str | None = None, extras: dict | None = None) -> int:
        t = self._maintenant()
        with self._cnx() as c:
            mid = c.execute("INSERT INTO messages (conversation_id, role, contenu, graphiques, etapes, tags, cree, "
                            "suggestions, modele, extras) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (cid, role, contenu, json.dumps(graphiques or []),
                             json.dumps(etapes or [], default=str), json.dumps(tags or []), t,
                             json.dumps(suggestions or [], ensure_ascii=False), modele,
                             json.dumps(extras or {}, ensure_ascii=False, default=str))).lastrowid
            c.execute("UPDATE conversations SET maj = ? WHERE id = ?", (t, cid))
            # titre provisoire = première vraie question (pas une commande seule comme /aide ou /nasdaq)
            if role == "user" and titre_provisoire(contenu) != TITRE_DEFAUT:
                c.execute("UPDATE conversations SET titre = ? WHERE id = ? AND titre = ? AND titre_definitif = 0",
                          (titre_provisoire(contenu), cid, TITRE_DEFAUT))
        return mid

    def definir_suggestions(self, mid: int, suggestions: list[str]) -> None:
        with self._cnx() as c:
            c.execute("UPDATE messages SET suggestions = ? WHERE id = ?", (json.dumps(suggestions, ensure_ascii=False), mid))

    def messages(self, cid: str) -> list[dict]:
        with self._cnx() as c:
            rows = c.execute("SELECT * FROM messages WHERE conversation_id = ? ORDER BY id", (cid,)).fetchall()
        return [{**dict(r), "graphiques": json.loads(r["graphiques"]), "etapes": json.loads(r["etapes"]),
                 "tags": json.loads(r["tags"]), "suggestions": json.loads(r["suggestions"] or "[]"),
                 "extras": json.loads(r["extras"] or "{}")} for r in rows]

    # ------------------------------------------------------------------ favoris, avis
    def message(self, mid: int) -> dict | None:
        """Un message avec le visiteur de sa conversation (contrôle d'accès)."""
        with self._cnx() as c:
            r = c.execute("SELECT m.*, c.visiteur FROM messages m JOIN conversations c ON c.id = m.conversation_id "
                          "WHERE m.id = ?", (mid,)).fetchone()
        return dict(r) if r else None

    def definir_favori(self, mid: int, favori: bool) -> None:
        with self._cnx() as c:
            c.execute("UPDATE messages SET favori = ? WHERE id = ?", (self._maintenant() if favori else None, mid))

    def definir_avis(self, mid: int, avis: int | None, commentaire: str | None = None) -> None:
        with self._cnx() as c:
            c.execute("UPDATE messages SET avis = ?, avis_commentaire = ? WHERE id = ?",
                      (avis, (commentaire or "").strip()[:1000] or None, mid))

    def favoris(self, visiteur: str | None = None) -> list[dict]:
        """Réponses épinglées (les plus récentes d'abord), avec la question qui les précède."""
        filtre, params = ("AND c.visiteur = ?", [visiteur]) if visiteur is not None else ("", [])
        with self._cnx() as c:
            rows = c.execute(
                "SELECT m.id, m.conversation_id, m.contenu, m.cree, m.modele, m.favori, m.graphiques, m.tags, "
                "c.titre AS conversation, (SELECT q.contenu FROM messages q WHERE q.conversation_id = m.conversation_id "
                "AND q.role = 'user' AND q.id < m.id ORDER BY q.id DESC LIMIT 1) AS question "
                f"FROM messages m JOIN conversations c ON c.id = m.conversation_id WHERE m.favori IS NOT NULL {filtre} "
                "ORDER BY m.favori DESC", params).fetchall()
        return [{**dict(r), "graphiques": json.loads(r["graphiques"]), "tags": json.loads(r["tags"])} for r in rows]

    def avis(self) -> list[dict]:
        with self._cnx() as c:
            rows = c.execute(
                "SELECT m.id, m.avis, m.avis_commentaire, m.cree, m.modele, m.contenu, (SELECT q.contenu FROM messages q "
                "WHERE q.conversation_id = m.conversation_id AND q.role = 'user' AND q.id < m.id ORDER BY q.id DESC LIMIT 1) "
                "AS question FROM messages m WHERE m.avis IS NOT NULL ORDER BY m.id DESC").fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ partage (lien en lecture seule)
    def partager(self, cid: str) -> str:
        with self._cnx() as c:
            r = c.execute("SELECT partage FROM conversations WHERE id = ?", (cid,)).fetchone()
            if r and r["partage"]:
                return r["partage"]
            jeton = uuid.uuid4().hex + uuid.uuid4().hex[:8]
            c.execute("UPDATE conversations SET partage = ? WHERE id = ?", (jeton, cid))
        return jeton

    def ne_plus_partager(self, cid: str) -> None:
        with self._cnx() as c:
            c.execute("UPDATE conversations SET partage = NULL WHERE id = ?", (cid,))

    def par_partage(self, jeton: str) -> dict | None:
        if not jeton or len(jeton) < 20:
            return None
        with self._cnx() as c:
            r = c.execute("SELECT * FROM conversations WHERE partage = ?", (jeton,)).fetchone()
        return {**dict(r), "tags": json.loads(r["tags"])} if r else None

    # ------------------------------------------------------------------ alertes
    def alertes(self, visiteur: str = "") -> list[dict]:
        with self._cnx() as c:
            return [dict(r) for r in c.execute("SELECT * FROM alertes WHERE visiteur = ? ORDER BY id", (visiteur,))]

    def ajouter_alerte(self, visiteur: str, tag: str, libelle: str, condition: str, seuil: float) -> int:
        with self._cnx() as c:
            return c.execute("INSERT INTO alertes (visiteur, tag, libelle, condition, seuil, cree) VALUES (?, ?, ?, ?, ?, ?)",
                             (visiteur, tag, libelle, condition, seuil, self._maintenant())).lastrowid

    def supprimer_alerte(self, aid: int, visiteur: str = "") -> bool:
        with self._cnx() as c:
            return c.execute("DELETE FROM alertes WHERE id = ? AND visiteur = ?", (aid, visiteur)).rowcount > 0

    def marquer_alerte(self, aid: int, declenchee: bool) -> None:
        with self._cnx() as c:
            if declenchee:
                c.execute("UPDATE alertes SET declenchee_le = coalesce(declenchee_le, ?) WHERE id = ?", (self._maintenant(), aid))
            else:
                c.execute("UPDATE alertes SET declenchee_le = NULL WHERE id = ?", (aid,))

    # ------------------------------------------------------------------ activité récente
    def noter(self, visiteur: str, genre: str, titre: str, detail: str = "", cid: str | None = None) -> None:
        """Ajoute un événement au journal d'activité (200 derniers gardés par visiteur)."""
        with self._cnx() as c:
            c.execute("INSERT INTO activite (visiteur, genre, titre, detail, conversation_id, cree) VALUES (?, ?, ?, ?, ?, ?)",
                      (visiteur, genre, titre, " ".join((detail or "").split())[:200], cid, self._maintenant()))
            c.execute("DELETE FROM activite WHERE visiteur = ? AND id NOT IN "
                      "(SELECT id FROM activite WHERE visiteur = ? ORDER BY id DESC LIMIT 200)", (visiteur, visiteur))

    def activite(self, visiteur: str, limite: int = 30) -> list[dict]:
        """Événements les plus récents d'abord ; le lien vers la conversation n'est gardé que si elle existe encore."""
        with self._cnx() as c:
            rows = c.execute("SELECT a.id, a.genre, a.titre, a.detail, a.cree, "
                             "CASE WHEN EXISTS (SELECT 1 FROM conversations c WHERE c.id = a.conversation_id) "
                             "THEN a.conversation_id END AS conversation_id "
                             "FROM activite a WHERE a.visiteur = ? ORDER BY a.id DESC LIMIT ?", (visiteur, limite)).fetchall()
        return [dict(r) for r in rows]
