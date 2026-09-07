VOICES = {"hindi": "hi-IN-SwaraNeural", "english": "en-US-AriaNeural"}


def get_voice(language: str, character: str | None = None, emotion: str | None = None) -> str:
    del character, emotion
    return VOICES.get(language, VOICES["english"])
