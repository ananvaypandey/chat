import requests
import os

import speech_recognition as sr

from characters import CHARACTERS
from voka.config.voices import get_voice_profile
from voka.speech.tts import speak
from voka.speech.stt import get_voice_input
from voka.llm.prompts import build_prompt, detect_language
from voka.memory.extractor import save_relevant_memory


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