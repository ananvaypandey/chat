"""Isolated checks for the optional web adapter (no live services)."""
import uuid
from unittest.mock import MagicMock, patch

from voka.database.repositories import LOCAL_USER_ID
from voka_web import server


def make_row():
    return {"id": uuid.uuid4(), "user_id": LOCAL_USER_ID,
            "character_id": uuid.uuid4(), "character": "Manya"}


def test_crisis_stream_skips_external_pipeline():
    row, db = make_row(), MagicMock()
    with (
        patch.object(server, "detect_safety_trigger", return_value={"response_en": "Get help"}),
        patch.object(server, "predict_emotion") as classify,
        patch.object(server, "build_rag_context") as retrieve,
        patch.object(server, "web_generate_response") as generate,
        patch.object(server.PersistenceService, "save_crisis_turn") as save,
    ):
        packets = list(server.run_turn(db, row, "I need help"))
    assert '"step": "ollama", "status": "skipped"' in "".join(packets)
    assert '"type": "result", "reply": "Get help"' in "".join(packets)
    save.assert_called_once()
    classify.assert_not_called()
    retrieve.assert_not_called()
    generate.assert_not_called()


def test_normal_turn_reports_stages_and_saves():
    row, db = make_row(), MagicMock()
    with (
        patch.object(server, "detect_safety_trigger", return_value=None),
        patch.object(server, "predict_emotion", return_value="happy"),
        patch.object(server, "extract_memory", return_value="User preference: tea"),
        patch.object(server, "build_rag_context", return_value={"has_context": False}),
        patch.object(server, "merge_context", return_value="prompt") as merge,
        patch.object(server, "web_generate_response", return_value="Hello") as generate,
        patch.object(server, "recent_history", return_value=[]),
        patch.object(server.PersistenceService, "save_user_message", return_value=uuid.uuid4()),
        patch.object(server.PersistenceService, "get_memory_text", return_value=""),
        patch.object(server.PersistenceService, "save_assistant_message") as assistant,
        patch.object(server.PersistenceService, "save_memory") as memory,
    ):
        packets = list(server.run_turn(db, row, "I like tea"))
    text = "".join(packets)
    for stage in ("input", "emotion", "memory", "context", "ollama", "save"):
        assert f'"step": "{stage}", "status": "done"' in text
    assert '"reply": "Hello"' in text
    generate.assert_called_once_with("prompt")
    merge.assert_called_once()
    assistant.assert_called_once_with("Hello", "english")
    memory.assert_called_once()


def test_chat_validation_rejects_other_users():
    db = MagicMock()
    db._require_connection.return_value.cursor.return_value.__enter__.return_value.fetchone.return_value = None
    try:
        server.chat_row(db, uuid.uuid4())
        assert False, "expected 404"
    except server.HTTPException as error:
        assert error.status_code == 404
    sql_params = db._require_connection.return_value.cursor.return_value.__enter__.return_value.execute.call_args.args[1]
    assert sql_params[1] == LOCAL_USER_ID
