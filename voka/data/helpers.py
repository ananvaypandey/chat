import json
from pathlib import Path

from voka.config.settings import DATA_DIR


def _load(name: str):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def get_character_rules(character: str) -> dict:
    return _load("character_rules.json").get(character, {})


def find_coping_strategy(situation: str, language: str = "english") -> str | None:
    for entry in _load("coping_strategies.json"):
        if entry["situation"].lower() == situation.lower():
            return entry.get("suggestion_hi" if language == "hindi" else "suggestion_en")
    return None


def find_emotional_support(emotion: str, language: str = "english") -> str | None:
    for entry in _load("emotional_support.json"):
        if entry["emotion"].lower() == emotion.lower():
            return entry.get("reply_hi" if language == "hindi" else "reply_en")
    return None


def load_general_mental_health() -> list[dict]:
    return _load("general_mental_health.json")


def memory_specification() -> list[dict]:
    return _load("preferences_and_memory.json")