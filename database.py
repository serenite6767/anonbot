"""Работа с SQLite-базой бота."""
from __future__ import annotations

import logging
import secrets
import sqlite3
import threading
from pathlib import Path
from typing import Any, Optional

from config import DB_PATH, OWNER_ID

logger = logging.getLogger(__name__)

UserRow = dict[str, Any]


class Database:
    """Потокобезопасная обёртка над SQLite."""

    def __init__(self, path: str | Path = DB_PATH) -> None:
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        logger.info("База данных открыта: %s", path)

    # ------------------------------------------------------------------ #
    #  Схема и миграции
    # ------------------------------------------------------------------ #
    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    link_code TEXT UNIQUE,
                    role TEXT DEFAULT 'user',
                    first_name TEXT,
                    username TEXT,
                    created_at TEXT
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pending (
                    sender_id INTEGER PRIMARY KEY,
                    target_id INTEGER NOT NULL,
                    kind TEXT DEFAULT 'user'
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS targets (
                    code TEXT PRIMARY KEY,
                    chat_id INTEGER NOT NULL UNIQUE,
                    title TEXT,
                    created_by INTEGER,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS messages_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender_id INTEGER NOT NULL,
                    target_id INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
                )
                """
            )
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS deliveries (
                    chat_id INTEGER, message_id INTEGER, code TEXT NOT NULL,
                    sender_id INTEGER NOT NULL, original_id INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, message_id)
                )
            """)
            self._conn.execute("""
                CREATE TABLE IF NOT EXISTS link_blocks (
                    code TEXT, sender_id INTEGER, PRIMARY KEY (code, sender_id)
                )
            """)
            # Мягкая миграция старой базы: добавляем недостающие колонки
            columns = {
                row["name"]
                for row in self._conn.execute("PRAGMA table_info(users)")
            }
            for column in ("first_name", "username", "created_at"):
                if column not in columns:
                    self._conn.execute(f"ALTER TABLE users ADD COLUMN {column} TEXT")

            pending_columns = {
                row["name"]
                for row in self._conn.execute("PRAGMA table_info(pending)")
            }
            if "kind" not in pending_columns:
                self._conn.execute(
                    "ALTER TABLE pending ADD COLUMN kind TEXT DEFAULT 'user'"
                )

    # ------------------------------------------------------------------ #
    #  Внутренние помощники
    # ------------------------------------------------------------------ #
    def _fetchone(self, sql: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def _fetchall(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._conn.execute(sql, params).fetchall()

    # ------------------------------------------------------------------ #
    #  Пользователи
    # ------------------------------------------------------------------ #
    def touch_user(
        self,
        user_id: int,
        first_name: Optional[str],
        username: Optional[str],
    ) -> None:
        """Создаёт запись о пользователе или обновляет имя/юзернейм."""
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT user_id FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO users (user_id, first_name, username, created_at)
                    VALUES (?, ?, ?, datetime('now', 'localtime'))
                    """,
                    (user_id, first_name, username),
                )
            else:
                self._conn.execute(
                    "UPDATE users SET first_name = ?, username = ? WHERE user_id = ?",
                    (first_name, username, user_id),
                )

    def get_user(self, user_id: int) -> Optional[UserRow]:
        row = self._fetchone(
            "SELECT user_id, link_code, role, first_name, username "
            "FROM users WHERE user_id = ?",
            (user_id,),
        )
        return dict(row) if row else None

    def is_admin(self, user_id: int) -> bool:
        if user_id == OWNER_ID:
            return True
        row = self._fetchone(
            "SELECT role FROM users WHERE user_id = ?", (user_id,)
        )
        return bool(row and row["role"] == "admin")

    def set_role(self, user_id: int, role: str) -> None:
        # гарантируем, что у пользователя есть запись и личная ссылка
        self.get_or_create_code(user_id)
        with self._lock, self._conn:
            self._conn.execute(
                "UPDATE users SET role = ? WHERE user_id = ?", (role, user_id)
            )

    def list_admins(self) -> list[UserRow]:
        rows = self._fetchall(
            """
            SELECT user_id, first_name, username, role
            FROM users
            WHERE role = 'admin'
            ORDER BY user_id
            """
        )
        return [dict(row) for row in rows]

    # ------------------------------------------------------------------ #
    #  Личные ссылки
    # ------------------------------------------------------------------ #
    def get_or_create_code(self, user_id: int) -> str:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT link_code FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if row and row["link_code"] and row["link_code"] != str(user_id):
                return row["link_code"]

            while True:
                code = secrets.token_urlsafe(8)
                busy = self._conn.execute(
                    "SELECT 1 FROM users WHERE link_code = ?", (code,)
                ).fetchone()
                if not busy:
                    break

            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO users (user_id, link_code, created_at)
                    VALUES (?, ?, datetime('now', 'localtime'))
                    """,
                    (user_id, code),
                )
            else:
                self._conn.execute(
                    "UPDATE users SET link_code = ? WHERE user_id = ?",
                    (code, user_id),
                )
            return code

    def get_owner_by_code(self, code: str) -> Optional[int]:
        row = self._fetchone(
            "SELECT user_id FROM users WHERE link_code = ?", (code,)
        )
        return row["user_id"] if row else None

    # ------------------------------------------------------------------ #
    #  Активные диалоги (кто сейчас может отправить сообщение)
    # ------------------------------------------------------------------ #
    def save_delivery(self, chat_id, message_id, code, sender_id, original_id):
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO deliveries VALUES (?, ?, ?, ?, ?)",
                (chat_id, message_id, code, sender_id, original_id),
            )

    def delivery(self, chat_id, message_id):
        row = self._fetchone(
            "SELECT * FROM deliveries WHERE chat_id = ? AND message_id = ?",
            (chat_id, message_id),
        )
        return dict(row) if row else None

    def block_sender(self, code: str, sender_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO link_blocks VALUES (?, ?)", (code, sender_id)
            )

    def list_blocks(self, user_id: int, offset: int, limit: int) -> list[UserRow]:
        rows = self._fetchall("""
            SELECT b.sender_id, t.title, t.chat_id, s.first_name, s.username,
                   (SELECT MAX(d.message_id) FROM deliveries d
                    WHERE d.code = b.code AND d.sender_id = b.sender_id) AS last_message
            FROM link_blocks b
            LEFT JOIN targets t ON t.code = b.code
            LEFT JOIN users s ON s.user_id = b.sender_id
            WHERE b.code = (SELECT link_code FROM users WHERE user_id = ?)
               OR (? AND t.chat_id IS NOT NULL)
            ORDER BY t.chat_id IS NOT NULL, t.chat_id, b.rowid DESC
            LIMIT ? OFFSET ?
        """, (user_id, self.is_admin(user_id), limit, offset))
        return [dict(row) for row in rows]

    def username_candidates(self, username: str) -> list[int]:
        return [row[0] for row in self._fetchall(
            "SELECT user_id FROM users WHERE username = ? COLLATE NOCASE LIMIT 6",
            (username,),
        )]

    def unblock_options(self, actor: int, sender: int) -> list[UserRow]:
        rows = self._fetchall("""
            SELECT b.code, t.chat_id, t.title FROM link_blocks b
            LEFT JOIN targets t ON b.code = t.code
            WHERE b.sender_id = ? AND (
                b.code = (SELECT link_code FROM users WHERE user_id = ?)
                OR (? AND t.chat_id IS NOT NULL))
        """, (sender, actor, self.is_admin(actor)))
        return [dict(row) for row in rows]

    def unblock(self, actor: int, sender: int, code: str) -> bool:
        with self._lock, self._conn:
            if not any(r['code'] == code for r in self.unblock_options(actor, sender)):
                return False
            return self._conn.execute(
                "DELETE FROM link_blocks WHERE code = ? AND sender_id = ?", (code, sender)
            ).rowcount == 1

    def blocked(self, code: str, sender_id: int) -> bool:
        return self._fetchone(
            "SELECT 1 FROM link_blocks WHERE code = ? AND sender_id = ?",
            (code, sender_id),
        ) is not None

    def set_pending(self, sender_id: int, target_id: int, kind: str = "user") -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO pending (sender_id, target_id, kind) "
                "VALUES (?, ?, ?)",
                (sender_id, target_id, kind),
            )

    def get_pending(self, sender_id: int) -> Optional[dict[str, Any]]:
        """Возвращает {'id': ..., 'kind': 'user' | 'chat'} или None."""
        row = self._fetchone(
            "SELECT target_id, kind FROM pending WHERE sender_id = ?", (sender_id,)
        )
        if not row:
            return None
        return {"id": row["target_id"], "kind": row["kind"] or "user"}

    def clear_pending(self, sender_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "DELETE FROM pending WHERE sender_id = ?", (sender_id,)
            )

    # ------------------------------------------------------------------ #
    #  Привязанные чаты (каналы и группы)
    # ------------------------------------------------------------------ #
    def _generate_target_code(self) -> str:
        while True:
            code = secrets.token_urlsafe(8)
            busy_user = self._conn.execute(
                "SELECT 1 FROM users WHERE link_code = ?", (code,)
            ).fetchone()
            busy_target = self._conn.execute(
                "SELECT 1 FROM targets WHERE code = ?", (code,)
            ).fetchone()
            if not busy_user and not busy_target:
                return code

    def create_target_code(
        self,
        chat_id: int,
        title: Optional[str],
        created_by: Optional[int] = None,
    ) -> str:
        """Привязывает чат и возвращает код ссылки (для чата — один код)."""
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT code FROM targets WHERE chat_id = ?", (chat_id,)
            ).fetchone()
            if row:
                self._conn.execute(
                    "UPDATE targets SET title = ?, "
                    "created_by = COALESCE(?, created_by) WHERE chat_id = ?",
                    (title, created_by, chat_id),
                )
                return row["code"]

            code = self._generate_target_code()
            self._conn.execute(
                """
                INSERT INTO targets (code, chat_id, title, created_by, created_at)
                VALUES (?, ?, ?, ?, datetime('now', 'localtime'))
                """,
                (code, chat_id, title, created_by),
            )
            return code

    def get_target_by_code(self, code: str) -> Optional[dict[str, Any]]:
        row = self._fetchone(
            "SELECT code, chat_id, title FROM targets WHERE code = ?", (code,)
        )
        return dict(row) if row else None

    def get_target_by_chat(self, chat_id: int) -> Optional[dict[str, Any]]:
        row = self._fetchone(
            "SELECT code, chat_id, title FROM targets WHERE chat_id = ?", (chat_id,)
        )
        return dict(row) if row else None

    def list_targets(self) -> list[dict[str, Any]]:
        rows = self._fetchall(
            "SELECT code, chat_id, title, created_by, created_at "
            "FROM targets ORDER BY created_at, chat_id"
        )
        return [dict(row) for row in rows]

    def delete_target(self, chat_id: int) -> None:
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM targets WHERE chat_id = ?", (chat_id,))
            self._conn.execute(
                "DELETE FROM pending WHERE kind = 'chat' AND target_id = ?",
                (chat_id,),
            )

    # ------------------------------------------------------------------ #
    #  Журнал сообщений и статистика
    # ------------------------------------------------------------------ #
    def log_message(self, sender_id: int, target_id: int, kind: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO messages_log (sender_id, target_id, kind, created_at)
                VALUES (?, ?, ?, datetime('now', 'localtime'))
                """,
                (sender_id, target_id, kind),
            )

    def stats(self) -> dict[str, int]:
        def scalar(sql: str) -> int:
            row = self._fetchone(sql)
            return int(row[0]) if row else 0

        return {
            "users": scalar("SELECT COUNT(*) FROM users"),
            "admins": scalar("SELECT COUNT(*) FROM users WHERE role = 'admin'"),
            "messages": scalar("SELECT COUNT(*) FROM messages_log"),
            "messages_today": scalar(
                "SELECT COUNT(*) FROM messages_log "
                "WHERE date(created_at) = date('now', 'localtime')"
            ),
            "pending": scalar("SELECT COUNT(*) FROM pending"),
        }


# Единый экземпляр базы для всего бота
db = Database()
