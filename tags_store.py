"""Stockage des tags (notes) en SQLite, par serveur Discord.

Aucune dépendance à discord.py : toute la logique est testable sans bot.
Les tags de l'ancien ``tags.json`` (globaux) sont importés au premier
lancement avec ``guild_id = 0`` : ils restent lisibles depuis tous les
serveurs, et un tag local du même nom les masque.

A moderator can hide an inherited tag on one server: a local row with
``hidden = 1`` (tombstone) shadows it there without touching other servers.
"""
import json
import os
import sqlite3
from typing import Optional

LEGACY_GUILD = 0
MAX_TITLE = 100
MAX_CONTENT = 2000  # limite d'un message Discord

SCHEMA = """
CREATE TABLE IF NOT EXISTS tags (
    guild_id   INTEGER NOT NULL,
    title      TEXT    NOT NULL COLLATE NOCASE,
    content    TEXT    NOT NULL,
    author_id  INTEGER,
    created_at TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT    NOT NULL DEFAULT (datetime('now')),
    hidden     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, title)
);
"""


class TagError(Exception):
    """Erreur destinée à l'utilisateur (message en français)."""


class TagStore:
    def __init__(self, path: str):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        if path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(SCHEMA)
        columns = {row["name"] for row in self.conn.execute("PRAGMA table_info(tags)")}
        if "hidden" not in columns:  # database created before tombstones existed
            self.conn.execute("ALTER TABLE tags ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
        self.conn.commit()

    # ── Import de l'ancien format ────────────────────────────────────────────

    def import_legacy_json(self, json_path: str) -> int:
        """Importe tags.json une seule fois (le fichier est renommé ensuite)."""
        if not os.path.exists(json_path):
            return 0
        try:
            with open(json_path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise TagError(f"Import de {json_path} impossible : {exc}") from exc
        if not isinstance(data, dict):
            raise TagError(f"Import de {json_path} impossible : format inattendu.")
        count = 0
        with self.conn:
            for title, content in data.items():
                if not (isinstance(title, str) and isinstance(content, str)):
                    continue
                if not title.strip() or not content.strip():
                    continue  # an empty tag would make ;tag send an empty message
                cursor = self.conn.execute(
                    "INSERT OR IGNORE INTO tags (guild_id, title, content) VALUES (?, ?, ?)",
                    (LEGACY_GUILD, title.strip()[:MAX_TITLE], content[:MAX_CONTENT]),
                )
                count += cursor.rowcount
        os.replace(json_path, json_path + ".imported")
        return count

    # ── Lecture ──────────────────────────────────────────────────────────────

    def get(self, guild_id: int, title: str) -> Optional[sqlite3.Row]:
        """Tag local en priorité, sinon tag hérité (global)."""
        row = self.conn.execute(
            "SELECT * FROM tags WHERE guild_id IN (?, ?) AND title = ? "
            "ORDER BY guild_id = ? DESC LIMIT 1",
            (guild_id, LEGACY_GUILD, title, guild_id),
        ).fetchone()
        return None if row is None or row["hidden"] else row

    def list_titles(self, guild_id: int) -> list:
        rows = self.conn.execute(
            "SELECT title FROM tags WHERE guild_id = ? AND hidden = 0 "
            "UNION "
            "SELECT title FROM tags WHERE guild_id = ? AND title NOT IN "
            "(SELECT title FROM tags WHERE guild_id = ?) "
            "ORDER BY title",
            (guild_id, LEGACY_GUILD, guild_id),
        ).fetchall()
        return [row["title"] for row in rows]

    def _legacy(self, title: str):
        return self.conn.execute(
            "SELECT * FROM tags WHERE guild_id = ? AND title = ?", (LEGACY_GUILD, title)
        ).fetchone()

    # ── Écriture ─────────────────────────────────────────────────────────────

    @staticmethod
    def _check(title: str, content: Optional[str] = None):
        if not title or not title.strip():
            raise TagError("Le titre ne peut pas être vide.")
        if len(title) > MAX_TITLE:
            raise TagError(f"Le titre dépasse {MAX_TITLE} caractères.")
        if content is not None:
            if not content.strip():
                raise TagError("Le contenu ne peut pas être vide.")
            if len(content) > MAX_CONTENT:
                raise TagError(f"Le contenu dépasse {MAX_CONTENT} caractères.")

    def _local(self, guild_id: int, title: str, include_hidden: bool = False):
        row = self.conn.execute(
            "SELECT * FROM tags WHERE guild_id = ? AND title = ?", (guild_id, title)
        ).fetchone()
        if row is not None and row["hidden"] and not include_hidden:
            return None
        return row

    def _drop_tombstone(self, guild_id: int, title: str):
        self.conn.execute(
            "DELETE FROM tags WHERE guild_id = ? AND title = ? AND hidden = 1", (guild_id, title)
        )

    def add(self, guild_id: int, title: str, content: str, author_id: int):
        self._check(title, content)
        if self._local(guild_id, title):
            raise TagError(f"Le tag « {title} » existe déjà sur ce serveur.")
        with self.conn:
            self._drop_tombstone(guild_id, title)
            self.conn.execute(
                "INSERT INTO tags (guild_id, title, content, author_id) VALUES (?, ?, ?, ?)",
                (guild_id, title.strip(), content, author_id),
            )

    def can_modify(self, guild_id: int, title: str, user_id: int, is_moderator: bool) -> bool:
        """Un tag local est modifiable par son auteur ou un modérateur ;
        un tag hérité (global) seulement par un modérateur."""
        if is_moderator:
            return True
        row = self._local(guild_id, title)
        return row is not None and row["author_id"] == user_id

    def edit(self, guild_id: int, title: str, content: str, author_id: int):
        """Modifie un tag local ; un tag hérité est copié sur ce serveur."""
        self._check(title, content)
        if self._local(guild_id, title):
            with self.conn:
                self.conn.execute(
                    "UPDATE tags SET content = ?, updated_at = datetime('now') "
                    "WHERE guild_id = ? AND title = ?",
                    (content, guild_id, title),
                )
            return
        if self.get(guild_id, title) is None:
            raise TagError(f"Aucun tag « {title} ».")
        with self.conn:
            self.conn.execute(
                "INSERT INTO tags (guild_id, title, content, author_id) VALUES (?, ?, ?, ?)",
                (guild_id, title, content, author_id),
            )

    def _hide_or_delete(self, guild_id: int, title: str):
        """Remove the tag on this server; an inherited tag of the same name
        stays hidden here (tombstone) instead of reappearing."""
        if self._legacy(title) is None:
            self.conn.execute("DELETE FROM tags WHERE guild_id = ? AND title = ?", (guild_id, title))
        else:
            self.conn.execute(
                "INSERT INTO tags (guild_id, title, content, hidden) VALUES (?, ?, '', 1) "
                "ON CONFLICT (guild_id, title) DO UPDATE SET "
                "content = '', hidden = 1, updated_at = datetime('now')",
                (guild_id, title),
            )

    def remove(self, guild_id: int, title: str):
        if self.get(guild_id, title) is None:
            raise TagError(f"Aucun tag « {title} ».")
        with self.conn:
            self._hide_or_delete(guild_id, title)

    def rename(self, guild_id: int, old: str, new: str, author_id: Optional[int] = None):
        """Rename on this server; an inherited tag is copied under the new name
        and hidden under the old one."""
        self._check(new)
        row = self.get(guild_id, old)
        if row is None:
            raise TagError(f"Aucun tag « {old} ».")
        if old.lower() != new.lower() and self.get(guild_id, new) is not None:
            raise TagError(f"Le tag « {new} » existe déjà.")
        with self.conn:
            if old.lower() != new.lower():
                self._drop_tombstone(guild_id, new)
            same_name = old.lower() == new.lower()
            if row["guild_id"] == guild_id and (same_name or self._legacy(old) is None):
                # Plain local rename (a case-only change keeps shadowing the legacy tag).
                self.conn.execute(
                    "UPDATE tags SET title = ?, updated_at = datetime('now') "
                    "WHERE guild_id = ? AND title = ?",
                    (new.strip(), guild_id, old),
                )
                return
            if same_name:
                raise TagError(f"« {old} » est un tag hérité : seule la casse change, rien à faire.")
            self.conn.execute(
                "INSERT INTO tags (guild_id, title, content, author_id) VALUES (?, ?, ?, ?)",
                (guild_id, new.strip(), row["content"],
                 row["author_id"] if row["guild_id"] == guild_id else author_id),
            )
            self._hide_or_delete(guild_id, old)


def paginate(lines: list, limit: int = 4000) -> list:
    """Découpe une liste de lignes en pages d'au plus `limit` caractères."""
    pages, current = [], ""
    for line in lines:
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) > limit and current:
            pages.append(current)
            current = line
        else:
            current = candidate
    if current:
        pages.append(current)
    return pages
