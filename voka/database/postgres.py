from __future__ import annotations

import uuid
from pathlib import Path

from voka.config.settings import (
    DATABASE_URL,
    DB_HOST,
    DB_NAME,
    DB_PASSWORD,
    DB_PORT,
    DB_USER,
)


class PostgresDatabase:
    """Small persistence adapter for Voka's structured PostgreSQL data."""

    def __init__(self, connection_url: str | None = None):
        self.connection_url = connection_url or DATABASE_URL
        self.connection = None

    def connect(self):
        import psycopg
        from psycopg.rows import dict_row

        if self.connection_url:
            self.connection = psycopg.connect(self.connection_url, row_factory=dict_row)
        else:
            kwargs = {
                "host": DB_HOST,
                "port": DB_PORT,
                "dbname": DB_NAME,
                "user": DB_USER,
                "row_factory": dict_row,
            }
            if DB_PASSWORD:
                kwargs["password"] = DB_PASSWORD
            self.connection = psycopg.connect(**kwargs)
        return self

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def _require_connection(self):
        if self.connection is None or self.connection.closed:
            raise RuntimeError("PostgreSQL is not connected.")
        return self.connection

    def create_schema(self):
        connection = self._require_connection()
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        with connection.cursor() as cursor:
            cursor.execute(schema)
        connection.commit()

    def create_user(self, user_id: uuid.UUID | None = None) -> uuid.UUID:
        user_id = user_id or uuid.uuid4()
        with self._require_connection().cursor() as cursor:
            cursor.execute(
                "INSERT INTO users (id) VALUES (%s) ON CONFLICT (id) DO UPDATE SET updated_at = CURRENT_TIMESTAMP RETURNING id",
                (user_id,),
            )
            result = cursor.fetchone()["id"]
        self.connection.commit()
        return result

    def get_user(self, user_id: uuid.UUID):
        with self._require_connection().cursor() as cursor:
            cursor.execute("SELECT id, created_at, updated_at FROM users WHERE id = %s", (user_id,))
            return cursor.fetchone()

    def create_character(self, name: str) -> uuid.UUID:
        character_id = uuid.uuid5(uuid.NAMESPACE_URL, f"voka:character:{name}")
        with self._require_connection().cursor() as cursor:
            cursor.execute(
                "INSERT INTO characters (id, name) VALUES (%s, %s) ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name RETURNING id",
                (character_id, name),
            )
            result = cursor.fetchone()["id"]
        self.connection.commit()
        return result

    def create_conversation(self, user_id: uuid.UUID, character_id: uuid.UUID) -> uuid.UUID:
        conversation_id = uuid.uuid4()
        with self._require_connection().cursor() as cursor:
            cursor.execute(
                "INSERT INTO conversations (id, user_id, character_id) VALUES (%s, %s, %s)",
                (conversation_id, user_id, character_id),
            )
        self.connection.commit()
        return conversation_id

    def end_conversation(self, conversation_id: uuid.UUID) -> None:
        with self._require_connection().cursor() as cursor:
            cursor.execute("UPDATE conversations SET ended_at = CURRENT_TIMESTAMP WHERE id = %s", (conversation_id,))
        self.connection.commit()

    def save_message(self, conversation_id, role: str, content: str, language: str | None = None,
                     emotion: str | None = None, emotion_confidence: float | None = None):
        message_id = uuid.uuid4()
        connection = self._require_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO messages
                    (id, conversation_id, role, content, language, emotion, emotion_confidence)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                    (message_id, conversation_id, role, content, language, emotion, emotion_confidence),
                )
                if role == "user" and emotion:
                    cursor.execute(
                        "INSERT INTO emotion_events (id, message_id, emotion, confidence) VALUES (%s, %s, %s, %s)",
                        (uuid.uuid4(), message_id, emotion, emotion_confidence),
                    )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        return message_id

    def get_recent_messages(self, conversation_id, limit: int = 6):
        with self._require_connection().cursor() as cursor:
            cursor.execute(
                """SELECT role, content, language, emotion, created_at
                FROM messages WHERE conversation_id = %s
                ORDER BY created_at DESC LIMIT %s""",
                (conversation_id, limit),
            )
            return list(reversed(cursor.fetchall()))

    def save_memory(self, user_id, character_id, memory_type: str, content: str,
                    source_message_id=None, importance: float = 1.0):
        memory_id = uuid.uuid4()
        with self._require_connection().cursor() as cursor:
            cursor.execute(
                """INSERT INTO memories
                (id, user_id, character_id, memory_type, content, importance, source_message_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (memory_id, user_id, character_id, memory_type, content, importance, source_message_id),
            )
            result = cursor.fetchone()["id"]
        self.connection.commit()
        return result

    def get_memories(self, user_id, character_id, limit: int = 20):
        with self._require_connection().cursor() as cursor:
            cursor.execute(
                """SELECT memory_type, content, importance, source_message_id, updated_at
                FROM memories WHERE user_id = %s AND character_id = %s
                ORDER BY updated_at DESC LIMIT %s""",
                (user_id, character_id, limit),
            )
            return list(cursor.fetchall())

    def save_emotion_event(self, message_id, emotion: str, confidence: float | None = None):
        with self._require_connection().cursor() as cursor:
            cursor.execute(
                "INSERT INTO emotion_events (id, message_id, emotion, confidence) VALUES (%s, %s, %s, %s)",
                (uuid.uuid4(), message_id, emotion, confidence),
            )
        self.connection.commit()
