from voka.config.settings import MEMORY_DIR


def memory_file(character: str):
    return MEMORY_DIR / f"{character}.txt"


def load_long_memory(character: str) -> str:
    path = memory_file(character)
    return path.read_text(encoding="utf-8").strip() if path.exists() else ""


def append_long_memory(character: str, note: str) -> None:
    with memory_file(character).open("a", encoding="utf-8") as file:
        file.write(note.strip() + "\n")
