import asyncio
import tempfile
from pathlib import Path

import edge_tts
import pygame

from voka.config.voices import get_voice


async def generate_speech(text: str, voice: str, output_file: str):
    await edge_tts.Communicate(text=text, voice=voice).save(output_file)


def speak(text: str, character: str = "", language: str = "english", emotion: str | None = None):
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
