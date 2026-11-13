import requests
import os
import re

import speech_recognition as sr

from characters import CHARACTERS
from voka.config.voices import get_voice_profile
from voka.speech.tts import speak
from voka.speech.stt import get_voice_input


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