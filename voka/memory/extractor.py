import re

from voka.memory.manager import append_long_memory
from voka.safety.detector import detect_safety_trigger
from voka.data.helpers import memory_specification

_MEMORY_PATTERNS = {
    entry["type"]: entry["pattern"] for entry in memory_specification()
}


def extract_memory(user_input: str) -> str | None:
    if detect_safety_trigger(user_input):
        return None
    normalized = re.sub(r"[^\w\s]", " ", user_input.lower())
    preference_pattern = _MEMORY_PATTERNS.get("preference", "i like")
    emotion_pattern = _MEMORY_PATTERNS.get("emotion", "i feel")
    if re.search(r"\b(my name is|mera naam)\b", normalized):
        return f"User fact: {user_input}"
    if re.search(rf"\b({re.escape(preference_pattern)}|i love|i hate|mujhe .* pasand hai|mujhe .* accha lagta hai)\b", normalized):
        return f"User preference: {user_input}"
    if re.search(rf"\b({re.escape(emotion_pattern)}|i am feeling|mujhe .* lag raha hai|main .* hoon)\b", normalized):
        return f"User emotion: {user_input}"
    return None


def save_relevant_memory(character: str, user_input: str) -> None:
    note = extract_memory(user_input)
    if note:
        save_memory_note(character, note)


def save_memory_note(character: str, note: str) -> None:
    append_long_memory(character, note)
