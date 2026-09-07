VOICES = {"hindi": "hi-IN-SwaraNeural", "english": "en-US-AriaNeural"}


def get_voice(language: str) -> str:
    return VOICES.get(language, VOICES["english"])
