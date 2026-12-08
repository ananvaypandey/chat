"""Run with: python -m uvicorn voka_web.server:app --host 127.0.0.1 --port 8000"""
from __future__ import annotations

import json
import logging
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from voka.config.characters import CHARACTERS
from voka.config.settings import MODEL_NAME, OLLAMA_URL
from voka.database.postgres import PostgresDatabase
from voka.database.repositories import LOCAL_USER_ID, LocalSession, PersistenceService
from voka.emotion.classifier import predict_emotion
from voka.emotion.mapper import normalize_emotion
from voka.llm.client import OllamaError
from voka.llm.prompts import detect_language
from voka.llm.response import clean_response
from voka.memory.extractor import extract_memory
from voka.rag.context import build_rag_context, merge_context
from voka.safety.detector import detect_safety_trigger
from voka.safety.responses import safety_response

logger = logging.getLogger(__name__)
app = FastAPI(title="Voka Studio", docs_url="/api/docs", redoc_url=None)
STATIC = Path(__file__).parent / "static"
_ready = False
_ready_lock = threading.Lock()


class NewChat(BaseModel):
    character: str


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@contextmanager
def database():
    db = PostgresDatabase()
    try:
        db.connect()
        yield db
    except Exception:
        if db.connection is not None:
            db.connection.rollback()
        raise
    finally:
        db.close()


def ensure_ready():
    """Create the schema on the first web request, including for an empty chat list."""
    global _ready
    if _ready:
        return
    with _ready_lock:
        if not _ready:
            store = PersistenceService()
            try:
                _ready = True
            finally:
                store.database.close()


def chat_row(db, chat_id: uuid.UUID):
    with db._require_connection().cursor() as cursor:
        cursor.execute(
            """SELECT c.id, c.user_id, c.character_id, ch.name AS character,
                      c.started_at
               FROM conversations c JOIN characters ch ON ch.id = c.character_id
               WHERE c.id = %s AND c.user_id = %s""",
            (chat_id, LOCAL_USER_ID),
        )
        row = cursor.fetchone()
    if row is None:
        raise HTTPException(404, "Chat not found")
    return row


def get_chat(db, chat_id: uuid.UUID):
    row = chat_row(db, chat_id)
    return {
        "id": str(row["id"]),
        "character": row["character"],
        "started_at": row["started_at"].isoformat(),
    }


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/static/{filename}")
def static_file(filename: str):
    if filename not in {"app.js", "style.css"}:
        raise HTTPException(404)
    return FileResponse(STATIC / filename)


@app.get("/api/characters")
def characters():
    return [
        {"name": name, "role": profile["role"], "personality": profile["personality"]}
        for name, profile in CHARACTERS.items()
    ]


@app.get("/api/chats")
def chats():
    ensure_ready()
    with database() as db:
        with db._require_connection().cursor() as cursor:
            cursor.execute(
                """SELECT c.id, ch.name AS character, c.started_at,
                          (SELECT content FROM messages m WHERE m.conversation_id = c.id
                           ORDER BY created_at DESC, id DESC LIMIT 1) AS preview
                   FROM conversations c JOIN characters ch ON ch.id = c.character_id
                   WHERE c.user_id = %s ORDER BY c.started_at DESC, c.id DESC""",
                (LOCAL_USER_ID,),
            )
            return [
                {"id": str(row["id"]), "character": row["character"],
                 "started_at": row["started_at"].isoformat(), "preview": row["preview"]}
                for row in cursor.fetchall()
            ]


@app.post("/api/chats", status_code=201)
def create_chat(payload: NewChat):
    if payload.character not in CHARACTERS:
        raise HTTPException(422, "Unknown character")
    ensure_ready()
    # The existing persistence service prepares the database and the five personas.
    with database() as db:
        user_id = db.create_user(LOCAL_USER_ID)
        character_id = db.create_character(payload.character)
        chat_id = db.create_conversation(user_id, character_id)
        return get_chat(db, chat_id)


@app.get("/api/chats/{chat_id}")
def chat_detail(chat_id: uuid.UUID):
    with database() as db:
        chat = get_chat(db, chat_id)
        with db._require_connection().cursor() as cursor:
            cursor.execute(
                """SELECT id, role, content, created_at FROM messages
                   WHERE conversation_id = %s
                   ORDER BY created_at ASC,
                     CASE role WHEN 'user' THEN 0 ELSE 1 END, id ASC""",
                (chat_id,),
            )
            chat["messages"] = [
                {"id": str(row["id"]), "role": row["role"], "content": row["content"],
                 "created_at": row["created_at"].isoformat()}
                for row in cursor.fetchall()
            ]
        return chat


@app.get("/api/memories")
def memories():
    ensure_ready()
    with database() as db:
        with db._require_connection().cursor() as cursor:
            cursor.execute(
                """SELECT m.id, ch.name AS character, m.memory_type, m.content, m.updated_at
                   FROM memories m JOIN characters ch ON ch.id = m.character_id
                   WHERE m.user_id = %s ORDER BY m.updated_at DESC LIMIT 150""",
                (LOCAL_USER_ID,),
            )
            return [
                {"id": str(row["id"]), "character": row["character"],
                 "type": row["memory_type"], "content": row["content"],
                 "updated_at": row["updated_at"].isoformat()}
                for row in cursor.fetchall()
            ]


def event(kind: str, **data):
    return f"data: {json.dumps({'type': kind, **data})}\n\n"


def recent_history(db, store, conversation_id):
    """Use the newest completed turns (the CLI's oldest-first LIMIT is not suitable here)."""
    with db._require_connection().cursor() as cursor:
        cursor.execute(
            """SELECT role, content FROM (
                 SELECT role, content, created_at, id
                 FROM messages WHERE conversation_id = %s
                 ORDER BY created_at DESC, id DESC LIMIT 13
               ) latest
               ORDER BY created_at ASC, id ASC""",
            (conversation_id,),
        )
        rows = list(cursor.fetchall())
    # The current user's message was just saved; it is already included in the prompt.
    if rows and rows[-1]["role"] == "user":
        rows.pop()
    return store._rows_to_turns(rows)


def web_generate_response(prompt: str) -> str:
    """Same local model as the CLI, with room for slow first-loads on a web request."""
    try:
        response = requests.post(
            OLLAMA_URL,
            json={"model": MODEL_NAME, "prompt": prompt, "stream": False},
            timeout=600,
        )
        response.raise_for_status()
        result = response.json()
        text = result.get("response") if isinstance(result, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise OllamaError("Ollama returned an invalid or empty response.")
        return clean_response(text)
    except OllamaError:
        raise
    except requests.exceptions.Timeout as exc:
        raise OllamaError("Ollama did not respond within 10 minutes.") from exc
    except requests.exceptions.RequestException as exc:
        raise OllamaError(f"Could not reach Ollama: {exc}") from exc


def run_turn(db, row, text: str):
    """Yield real pipeline progress, without the CLI's process-wide session."""
    character = row["character"]
    session = LocalSession(row["user_id"], row["character_id"], row["id"], character)
    # __new__ avoids re-running migrations/creating characters on every message.
    store = PersistenceService.__new__(PersistenceService)
    store.database = db
    store.session = session
    store.using_postgres = True

    yield event("stage", step="input", status="active", detail="Language and safety")
    language = detect_language(text)
    safety_entry = detect_safety_trigger(text)
    reply = safety_response(safety_entry, language)
    yield event("stage", step="input", status="done", detail=language.title())
    if reply is not None:
        for step in ("emotion", "memory", "context", "ollama"):
            yield event("stage", step=step, status="skipped", detail="Safety redirect")
        yield event("stage", step="save", status="active", detail="Recording crisis turn")
        store.save_crisis_turn(text, reply, language)
        yield event("stage", step="save", status="done", detail="Saved safely")
        yield event("result", reply=reply, crisis=True)
        return

    yield event("stage", step="emotion", status="active", detail="Classifying emotion")
    emotion = normalize_emotion(predict_emotion(text) or "unknown")
    yield event("stage", step="emotion", status="done", detail=emotion.title())
    user_message_id = store.save_user_message(text, language, emotion if emotion != "unknown" else None)

    yield event("stage", step="memory", status="active", detail="Extracting a memory")
    note = extract_memory(text)
    yield event("stage", step="memory", status="done", detail="Noted" if note else "No new fact")

    yield event("stage", step="context", status="active", detail="Looking up context")
    rag = build_rag_context(text, session.user_id, session.character_id)
    prompt = merge_context(
        system_prompt=CHARACTERS[character]["system"],
        history=recent_history(db, store, session.conversation_id),
        user_input=text, emotion=emotion, rag_context=rag,
        long_memory=store.get_memory_text(),
    )
    yield event("stage", step="context", status="done",
                detail="Context ready" if rag["has_context"] else "Using saved memories")

    yield event("stage", step="ollama", status="active", detail="Generating reply")
    reply = web_generate_response(prompt)
    yield event("stage", step="ollama", status="done", detail="Reply ready")

    yield event("stage", step="save", status="active", detail="Saving conversation")
    store.save_assistant_message(reply, language)
    if note:
        store.save_memory(note, user_message_id)
    yield event("stage", step="save", status="done", detail="Saved")
    yield event("result", reply=reply, crisis=False)


@app.post("/api/chats/{chat_id}/messages")
def send_message(chat_id: uuid.UUID, payload: Message):
    text = payload.text.strip()
    if not text:
        raise HTTPException(422, "Message cannot be empty")
    # Validate before opening a stream, so unknown chats receive a proper 404.
    with database() as db:
        chat_row(db, chat_id)

    def stream():
        try:
            with database() as db:
                row = chat_row(db, chat_id)
                yield from run_turn(db, row, text)
        except OllamaError as exc:
            yield event("error", message=str(exc))
        except Exception:
            logger.exception("Web chat failed")
            yield event("error", message="Could not complete this turn. Check the server and try again.")

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
