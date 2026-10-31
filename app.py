import requests
import os
import re
import tempfile
import asyncio
import edge_tts
import pygame
import speech_recognition as sr
import sounddevice as sd
import scipy.io.wavfile as wav

from characters import CHARACTERS


# ============================================================
# CONFIGURATION
# ============================================================

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL_NAME = "gemma3"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_DIR = os.path.join(BASE_DIR, "memory")

os.makedirs(MEMORY_DIR, exist_ok=True)

MAX_TURNS = 6

conversation_memory = {
    character: []
    for character in CHARACTERS
}


# ============================================================
# MEMORY
# ============================================================

def memory_file(character):
    return os.path.join(
        MEMORY_DIR,
        f"{character}.txt"
    )


def load_long_memory(character):
    path = memory_file(character)

    if not os.path.exists(path):
        return ""

    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()

    except Exception as e:
        print("❌ Memory loading error:", e)
        return ""


def append_long_memory(character, note):
    try:
        with open(
            memory_file(character),
            "a",
            encoding="utf-8"
        ) as f:
            f.write(note.strip() + "\n")

    except Exception as e:
        print("❌ Memory saving error:", e)


# ==========================    ==================================
# LANGUAGE DETECTION
# ============================================================

def detect_language(text):
    """
    Detect Hindi written in Devanagari or common Hinglish.
    """

    # Hindi / Devanagari
    for ch in text:
        if "\u0900" <= ch <= "\u097F":
            return "hindi"

    # Common Hinglish words
    hinglish = {
        "mujhe",
        "mera",
        "meri",
        "mere",
        "tum",
        "aap",
        "aapko",
        "kya",
        "kyu",
        "kyon",
        "kaise",
        "kab",
        "kahan",
        "kahaan",
        "chahiye",
        "batao",
        "bata",
        "bolo",
        "accha",
        "acha",
        "theek",
        "thik",
        "nahi",
        "nahin",
        "haan",
        "hai",
        "hain",
        "karna",
        "karo",
        "kar",
        "mujhse",
        "tumhara",
        "tumhari",
        "tumhare",
        "mera",
        "meri",
        "mere",
        "kyunki",
        "lekin",
        "phir",
        "abhi",
        "kal",
        "aaj",
        "yaar",
        "bhai",
        "dost",
        "pyaar",
        "pasand",
        "lagta",
        "lagti",
        "raha",
        "rahi",
        "hoon",
        "hun"
    }

    words = text.lower().split()

    if any(word in hinglish for word in words):
        return "hindi"

    return "english"


# ============================================================
# VERBOSITY DETECTION
# ============================================================

def detect_verbosity(text):
    t = text.lower()

    if any(
        x in t
        for x in [
            "why",
            "how",
            "explain",
            "i feel",
            "help me",
            "advice",
            "kyun",
            "kyu",
            "kaise",
            "samjhao",
            "madad"
        ]
    ):
        return "long"

    if any(
        x in t
        for x in [
            "which",
            "what should",
            "recommend",
            "choose",
            "eat",
            "drink",
            "kaunsa",
            "konsa",
            "kya lu",
            "kya khaun"
        ]
    ):
        return "short"

    return "medium"


# ============================================================
# PROMPT
# ============================================================

def build_prompt(
    system_prompt,
    history,
    long_memory,
    user_input
):
    language = detect_language(user_input)
    verbosity = detect_verbosity(user_input)

    # --------------------------------------------------------
    # LANGUAGE RULE
    # --------------------------------------------------------

    if language == "hindi":
        language_rule = (
            "Respond ONLY in Hindi using Devanagari script. "
            "If the user speaks Hinglish, understand it naturally "
            "and respond in natural Hindi. "
            "Do not repeat or transliterate the answer in Latin/Hinglish. "
            "Do not use parentheses or emojis."
        )

    else:
        language_rule = (
            "Respond ONLY in English. "
            "Keep the language simple and natural. "
            "Do not use emojis."
        )

    # --------------------------------------------------------
    # STYLE RULE
    # --------------------------------------------------------

    if verbosity == "short":
        style_rule = (
            "Keep the response short, around 2–3 sentences."
        )

    elif verbosity == "long":
        style_rule = (
            "Give a detailed, thoughtful response. "
            "Explain things clearly but avoid unnecessary repetition."
        )

    else:
        style_rule = (
            "Keep the response balanced, natural, and clear."
        )

    # --------------------------------------------------------
    # RECENT DIALOGUE
    # --------------------------------------------------------

    dialogue = ""

    for turn in history[-MAX_TURNS:]:
        dialogue += (
            f"USER: {turn['user']}\n"
            f"ASSISTANT: {turn['assistant']}\n"
        )

    # --------------------------------------------------------
    # FINAL PROMPT
    # --------------------------------------------------------

    prompt = f"""
SYSTEM:
{system_prompt}

LANGUAGE RULE:
{language_rule}

IMPORTANT MEMORY RULE:
If long-term memory contains user preferences, experiences,
or emotions, use them naturally when relevant.
Do not mention that you are reading a memory file.

STYLE RULE:
{style_rule}

LONG-TERM MEMORY:
{long_memory}

RECENT CONVERSATION:
{dialogue}

USER:
{user_input}

ASSISTANT:
"""

    return prompt.strip()


# ============================================================
# TEXT TO SPEECH
# ============================================================

DEFAULT_VOICE_PROFILES = {
    "english": {
        "voice": "en-US-AriaNeural",
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%"
    },
    "hindi": {
        "voice": "hi-IN-SwaraNeural",
        "rate": "+0%",
        "pitch": "+0Hz",
        "volume": "+0%"
    }
}

CHARACTER_VOICES = {
    "Advit": {
        "english": {
            "voice": "en-GB-ThomasNeural",
            "rate": "-2%",
            "pitch": "+10Hz",
            "volume": "+0%"
        },
        "hindi": {
            "voice": "hi-IN-MadhurNeural",
            "rate": "+5%",
            "pitch": "+18Hz",
            "volume": "+0%"
        }
    },
    "Manya": {
        "english": {
            "voice": "en-US-AnaNeural",
            "rate": "+2%",
            "pitch": "+0Hz",
            "volume": "+0%"
        },
        "hindi": {
            "voice": "hi-IN-SwaraNeural",
            "rate": "+4%",
            "pitch": "+18Hz",
            "volume": "+0%"
        }
    },
    "Umesh": {
        "english": {
            "voice": "en-US-ChristopherNeural",
            "rate": "-10%",
            "pitch": "-12Hz",
            "volume": "+0%"
        },
        "hindi": {
            "voice": "hi-IN-MadhurNeural",
            "rate": "-10%",
            "pitch": "-12Hz",
            "volume": "+0%"
        }
    },
    "Prabhat": {
        "english": {
            "voice": "en-US-GuyNeural",
            "rate": "-3%",
            "pitch": "-4Hz",
            "volume": "+0%"
        },
        "hindi": {
            "voice": "hi-IN-MadhurNeural",
            "rate": "-3%",
            "pitch": "-3Hz",
            "volume": "+0%"
        }
    },
    "Prakriti": {
        "english": {
            "voice": "en-US-EmmaNeural",
            "rate": "-2%",
            "pitch": "-2Hz",
            "volume": "+0%"
        },
        "hindi": {
            "voice": "hi-IN-SwaraNeural",
            "rate": "-4%",
            "pitch": "-5Hz",
            "volume": "+0%"
        }
    }
}


def get_voice_profile(character, language):
    """
    Return the voice profile for a character in a language.
    """

    language = "hindi" if language == "hindi" else "english"

    profiles = CHARACTER_VOICES.get(character, {})
    profile = profiles.get(language)

    if profile is None:
        profile = DEFAULT_VOICE_PROFILES[language]

    return dict(profile)


def get_tts_voice(language):
    """
    Select the default Edge TTS voice according to language.
    """

    return get_voice_profile(None, language)["voice"]


def clean_for_speech(text):
    """
    Remove content that should not be spoken aloud.
    """

    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(
        r"[\U0001F000-\U0001FAFF"
        r"\U00002600-\U000027BF"
        r"\U00002B00-\U00002BFF"
        r"\U0000FE00-\U0000FE0F"
        r"\U0000200D\U000020E3]",
        "",
        text
    )
    text = re.sub(r"[*_`#]+", "", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


async def generate_speech(
    text,
    voice,
    output_file,
    rate="+0%",
    pitch="+0Hz",
    volume="+0%"
):
    """
    Generate speech using Edge TTS.
    """

    communicate = edge_tts.Communicate(
        text=text,
        voice=voice,
        rate=rate,
        pitch=pitch,
        volume=volume
    )

    await communicate.save(output_file)


def speak(text, language, character=None, profile=None):
    """
    Convert text into speech and play it.
    """

    output_file = None

    try:
        text = clean_for_speech(text)

        if not text:
            return

        if profile is None:
            profile = get_voice_profile(character, language)

        voice = profile["voice"]

        print(f"🔊 TTS language: {language}")
        print(f"🔊 TTS character: {character or 'default'}")
        print(
            f"🔊 TTS voice: {voice} "
            f"(rate {profile['rate']}, pitch {profile['pitch']})"
        )

        # Temporary MP3 file
        with tempfile.NamedTemporaryFile(
            suffix=".mp3",
            delete=False
        ) as f:
            output_file = f.name

        # Generate speech
        asyncio.run(
            generate_speech(
                text,
                voice,
                output_file,
                profile["rate"],
                profile["pitch"],
                profile["volume"]
            )
        )

        # Initialize pygame
        pygame.mixer.init()

        pygame.mixer.music.load(output_file)
        pygame.mixer.music.play()

        # Wait until audio finishes
        while pygame.mixer.music.get_busy():
            pygame.time.Clock().tick(10)

        pygame.mixer.music.stop()
        pygame.mixer.quit()

    except Exception as e:
        print("❌ TTS error:", e)

        try:
            pygame.mixer.music.stop()
            pygame.mixer.quit()
        except:
            pass

    finally:
        if output_file and os.path.exists(output_file):
            try:
                os.remove(output_file)
            except:
                pass


# ============================================================
# SPEECH TO TEXT
# ============================================================

def record_audio(duration=5):
    """
    Record microphone audio.
    """

    sample_rate = 16000

    recording = sd.rec(
        int(duration * sample_rate),
        samplerate=sample_rate,
        channels=1,
        dtype="int16"
    )

    sd.wait()

    return recording, sample_rate


def save_temp_wav(recording, sample_rate):
    """
    Save microphone recording to temporary WAV file.
    """

    temp_path = None

    with tempfile.NamedTemporaryFile(
        suffix=".wav",
        delete=False
    ) as f:
        temp_path = f.name

    wav.write(
        temp_path,
        sample_rate,
        recording
    )

    return temp_path


def recognize_audio(recognizer, audio):
    """
    Try Hindi and English recognition.

    First try English because Hinglish spoken in Latin-style
    pronunciation is often recognized reasonably well by
    Google's English recognizer.

    Then try Hindi.
    """

    # --------------------------------------------------------
    # Try English
    # --------------------------------------------------------

    try:
        text = recognizer.recognize_google(
            audio,
            language="en-US"
        )

        if text:
            return text, "english"

    except sr.UnknownValueError:
        pass

    except Exception as e:
        print("English STT error:", e)

    # --------------------------------------------------------
    # Try Hindi
    # --------------------------------------------------------

    try:
        text = recognizer.recognize_google(
            audio,
            language="hi-IN"
        )

        if text:
            return text, "hindi"

    except sr.UnknownValueError:
        pass

    except Exception as e:
        print("Hindi STT error:", e)

    return None, None


def get_voice_input():
    """
    Record microphone input and convert it to text.
    """

    recognizer = sr.Recognizer()

    duration = 5

    print(
        "\n🎤 Listening..."
    )

    print(
        "   Speak in English, Hindi, or Hinglish."
    )

    temp_path = None

    try:

        # ----------------------------------------------------
        # Record audio
        # ----------------------------------------------------

        recording, sample_rate = record_audio(
            duration=duration
        )

        # ----------------------------------------------------
        # Save WAV
        # ----------------------------------------------------

        temp_path = save_temp_wav(
            recording,
            sample_rate
        )

        # ----------------------------------------------------
        # Read WAV
        # ----------------------------------------------------

        with sr.AudioFile(temp_path) as source:

            audio = recognizer.record(source)

        # ----------------------------------------------------
        # Recognize
        # ----------------------------------------------------

        text, detected_language = recognize_audio(
            recognizer,
            audio
        )

        if text:

            # Re-detect based on actual text.
            # This helps with Hinglish.
            detected_language = detect_language(text)

            print(
                f"📝 You (voice): {text}"
            )

            print(
                f"🌐 Detected language: {detected_language}"
            )

            return text

        print(
            "❌ Could not understand audio."
        )

    except sr.UnknownValueError:

        print(
            "❌ Could not understand audio."
        )

    except sr.RequestError as e:

        print(
            "❌ Speech recognition service error:",
            e
        )

    except Exception as e:

        print(
            "❌ Voice error:",
            e
        )

    finally:

        if temp_path and os.path.exists(temp_path):

            try:
                os.remove(temp_path)

            except:
                pass

    return None


# ============================================================
# OLLAMA
# ============================================================

def generate_response(prompt):
    """
    Send prompt to Ollama.
    """

    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False
    }

    response = requests.post(
        OLLAMA_URL,
        json=payload,
        timeout=120
    )

    response.raise_for_status()

    data = response.json()

    return data["response"].strip()


# ============================================================
# LONG-TERM MEMORY EXTRACTION
# ============================================================

def save_relevant_memory(character, user_input):
    """
    Save simple user preferences/emotions.

    This keeps the original behavior of your application.
    """

    text = user_input.lower()

    if "i like" in text:
        append_long_memory(
            character,
            f"User preference: {user_input}"
        )

    if "i love" in text:
        append_long_memory(
            character,
            f"User preference: {user_input}"
        )

    if "i hate" in text:
        append_long_memory(
            character,
            f"User preference: {user_input}"
        )

    if "i feel" in text:
        append_long_memory(
            character,
            f"User emotion: {user_input}"
        )


# ============================================================
# MAIN
# ============================================================

def main():

    print("\nAvailable characters:")

    for name in CHARACTERS:
        print("-", name)

    # --------------------------------------------------------
    # Character selection
    # --------------------------------------------------------

    character = input(
        "\nSelect character: "
    ).strip().title()

    if character not in CHARACTERS:

        print(
            "❌ Invalid character."
        )

        return

    print(
        f"\nChatting with {character}."
    )

    print(
        "Type 'exit' to quit.\n"
    )

    # --------------------------------------------------------
    # Conversation loop
    # --------------------------------------------------------

    while True:

        mode = input(
            "Type 't' for text, "
            "'v' for voice, "
            "or 'exit': "
        ).strip().lower()

        # ----------------------------------------------------
        # Exit
        # ----------------------------------------------------

        if mode == "exit":
            break

        # ----------------------------------------------------
        # Voice input
        # ----------------------------------------------------

        if mode == "v":

            user_input = get_voice_input()

            if not user_input:
                continue

        # ----------------------------------------------------
        # Text input
        # ----------------------------------------------------

        elif mode == "t":

            user_input = input(
                "You: "
            ).strip()

            if not user_input:
                continue

        # ----------------------------------------------------
        # Invalid mode
        # ----------------------------------------------------

        else:

            print(
                "❌ Invalid option. "
                "Use 't', 'v', or 'exit'."
            )

            continue

        # ----------------------------------------------------
        # Determine language
        # ----------------------------------------------------

        language = detect_language(
            user_input
        )

        # ----------------------------------------------------
        # Load conversation data
        # ----------------------------------------------------

        history = conversation_memory[
            character
        ]

        long_memory = load_long_memory(
            character
        )

        # ----------------------------------------------------
        # Build prompt
        # ----------------------------------------------------

        prompt = build_prompt(
            CHARACTERS[character]["system"],
            history,
            long_memory,
            user_input
        )

        # ----------------------------------------------------
        # Send to Ollama
        # ----------------------------------------------------

        try:

            reply = generate_response(
                prompt
            )

            print(
                f"\n{character}: {reply}\n"
            )

            # ------------------------------------------------
            # Speak response
            # ------------------------------------------------

            speak(
                reply,
                language,
                character
            )

            # ------------------------------------------------
            # Save conversation
            # ------------------------------------------------

            history.append(
                {
                    "user": user_input,
                    "assistant": reply
                }
            )

            # ------------------------------------------------
            # Save long-term memory
            # ------------------------------------------------

            save_relevant_memory(
                character,
                user_input
            )

        except requests.exceptions.ConnectionError:

            print(
                "\n❌ Could not connect to Ollama."
            )

            print(
                "Make sure Ollama is running."
            )

        except requests.exceptions.Timeout:

            print(
                "\n❌ Ollama request timed out."
            )

        except Exception as e:

            print(
                "\n❌ Error:",
                e
            )


# ============================================================
# PROGRAM ENTRY
# ============================================================

if __name__ == "__main__":
    main()