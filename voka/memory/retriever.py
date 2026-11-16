from voka.memory.manager import load_long_memory


def retrieve_memory(character: str) -> str:
    return load_long_memory(character)
