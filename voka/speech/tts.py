import asyncio
import re
import tempfile
from pathlib import Path

import edge_tts
import pygame

from voka.config.voices import get_voice


def clean_for_speech(text: str) -> str:
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(
        r"[\U0001F000-\U0001FAFF"
        r"\U00002600-\U000027BF"
        r"\U00002B00-\U00002BFF"
        r"\U0000FE00-\U0000FE0F"
        r"\U0000200D\U000020E3]",
        "",
        text,
    )
    text = re.sub(r"[*_`#]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


async def generate_speech(text: str, voice: str, output_file: str):
    await edge_tts.Communicate(text=text, voice=voice).save(output_file)


def speak(text: str, character: str = "", language: str = "english", emotion: str | None = None):
    text = clean_for_speech(text)
    if not text:
        return
    output = Path(tempfile.mktemp(suffix=".mp3"))
    try:
        asyncio.run(generate_speech(text, get_voice(language, character, emotion), str(output)))
        pygame.mixer.init()
        pygame.mixer.music.load(str(output))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(10)
        pygame.mixer.quit()
    finally:
        output.unlink(missing_ok=True)
