import re

from voka.memory.manager import append_long_memory


def extract_memory(user_input: str) -> str | None:
    normalized = re.sub(r"[^\w\s]", " ", user_input.lower())
    if re.search(r"\b(i like|i love|i hate|mujhe .* pasand hai|mujhe .* accha lagta hai)\b", normalized):
        return f"User preference: {user_input}"
    if re.search(r"\b(i feel|i am feeling|mujhe .* lag raha hai|main .* hoon)\b", normalized):
        return f"User emotion: {user_input}"
    return None


def save_relevant_memory(character: str, user_input: str) -> None:
    note = extract_memory(user_input)
    if note:
        append_long_memory(character, note)
