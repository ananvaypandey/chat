import asyncio
import tempfile
from pathlib import Path

import edge_tts
import pygame

from voka.config.voices import get_voice, get_voice_profile


def clean_for_speech(text: str) -> str:
    import re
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


async def generate_speech(text: str, voice: str, output_file: str, rate: str = "+0%", pitch: str = "+0Hz", volume: str = "+0%"):
    await edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch, volume=volume).save(output_file)


def speak(text: str, language: str = "english", character: str | None = None, emotion: str | None = None):
    text = clean_for_speech(text)
    if not text:
        return
    
    profile = get_voice_profile(character, language) if character else get_voice_profile(None, language)
    voice = profile["voice"]
    rate = profile.get("rate", "+0%")
    pitch = profile.get("pitch", "+0Hz")
    volume = profile.get("volume", "+0%")

    print(f"[TTS] language: {language}")
    print(f"[TTS] character: {character or 'default'}")
    print(f"[TTS] voice: {voice} (rate {rate}, pitch {pitch})")

    output = Path(tempfile.mktemp(suffix=".mp3"))
    try:
        asyncio.run(generate_speech(text, voice, str(output), rate, pitch, volume))
        pygame.mixer.init()
        pygame.mixer.music.load(str(output))
        pygame.mixer.music.play()
        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(10)
        pygame.mixer.quit()
    finally:
        output.unlink(missing_ok=True)