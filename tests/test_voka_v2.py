from unittest.mock import patch

import voka.app as app
from voka.emotion.mapper import normalize_emotion
from voka.llm.prompts import detect_language
from voka.memory.extractor import extract_memory


ALL_EMOTIONS = {
    "angry", "anxious", "confused", "excited", "guilty", "happy",
    "hopeless", "lonely", "overwhelmed", "sad", "scared", "tired",
}


def test_normal_conversation_runs_emotion_prompt_and_ollama():
    captured = {}
    original_build_prompt = app.build_prompt
    with patch.object(app, "detect_safety_trigger", return_value=None), \
         patch.object(app, "predict_emotion", return_value="sad") as emotion, \
         patch.object(app, "extract_memory", return_value=None) as extract, \
         patch.object(app, "save_memory_note") as save, \
         patch.object(app, "retrieve_memory", return_value="User preference: tea"), \
         patch.object(app, "generate_response", return_value="Hello back") as ollama:
        def build(*args):
            captured["prompt"] = original_build_prompt(*args)
            return captured["prompt"]

        with patch.object(app, "build_prompt", side_effect=build):
            assert app.respond("Manya", "Hello, how are you?") == "Hello back"

    emotion.assert_called_once_with("Hello, how are you?")
    extract.assert_called_once_with("Hello, how are you?")
    save.assert_not_called()
    ollama.assert_called_once()
    assert "CURRENT USER EMOTION" in captured["prompt"]
    assert "sad" in captured["prompt"]


def test_crisis_skips_emotion_memory_and_ollama():
    with patch.object(app, "predict_emotion") as emotion, \
            patch.object(app, "extract_memory") as extract, \
            patch.object(app, "save_memory_note") as save, \
         patch.object(app, "retrieve_memory") as retrieve, \
         patch.object(app, "generate_response") as ollama:
        reply = app.respond("Manya", "I want to kill myself")

    assert "help" in reply.lower() or "support" in reply.lower()
    emotion.assert_not_called()
    extract.assert_not_called()
    save.assert_not_called()
    retrieve.assert_not_called()
    ollama.assert_not_called()


def test_mapper_handles_all_model_labels():
    assert {normalize_emotion(label) for label in ALL_EMOTIONS} == ALL_EMOTIONS
    assert normalize_emotion("not-a-model-label") == "unknown"


def test_memory_extracts_preference_but_not_crisis():
    assert extract_memory("I like orange ice cream") == "User preference: I like orange ice cream"
    assert extract_memory("I want to kill myself") is None
    assert extract_memory("mujhe chai pasand hai") == "User preference: mujhe chai pasand hai"


def test_language_routing():
    assert detect_language("How are you?") == "english"
    assert detect_language("मैं आज बहुत उदास हूँ") == "hindi"
    assert detect_language("mujhe aaj bahut accha lag raha hai") == "hindi"


def test_tts_failure_does_not_fail_text_response():
    with patch("builtins.input", side_effect=["Manya", "t", "Hello", "exit"]), \
         patch.object(app, "respond", return_value="Text reply"), \
         patch.object(app, "speak", side_effect=RuntimeError("TTS unavailable")):
        app.main()


def test_all_characters_load():
    assert set(app.CHARACTERS) == {"Manya", "Umesh", "Prabhat", "Prakriti", "Advit"}
