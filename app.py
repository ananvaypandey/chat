import requests
import os
import tempfile
import speech_recognition as sr
import sounddevice as sd
import scipy.io.wavfile as wav
import pyttsx3

from characters import CHARACTERS

OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
MODEL_NAME = "gemma3"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_DIR = os.path.join(BASE_DIR, "memory")
os.makedirs(MEMORY_DIR, exist_ok=True)

MAX_TURNS = 6
conversation_memory = {k: [] for k in CHARACTERS}

def memory_file(character):
    return os.path.join(MEMORY_DIR, f"{character}.txt")

def load_long_memory(character):
    path = memory_file(character)
    if not os.path.exists(path):
        return ""
    with open(path, "r", encoding="utf-8") as f:
        return f.read().strip()

def append_long_memory(character, note):
    with open(memory_file(character), "a", encoding="utf-8") as f:
        f.write(note.strip() + "\n")

tts_engine = pyttsx3.init()
tts_engine.setProperty("rate", 175)
tts_engine.setProperty("volume", 1.0)

voices = tts_engine.getProperty("voices")
for v in voices:
    if "female" in v.name.lower():
        tts_engine.setProperty("voice", v.id)
        break

def speak(text):
    try:
        tts_engine.say(text)
        tts_engine.runAndWait()
    except Exception as e:
        print("❌ TTS error:", e)

def detect_language(text):
    for ch in text:
        if '\u0900' <= ch <= '\u097F':
            return "hindi"

    hinglish = {
        "mujhe", "mera", "meri", "mere", "tum", "aap",
        "kya", "kyu", "kyon", "kaise", "kab", "kahan",
        "chahiye", "batao", "bolo", "accha", "theek",
        "nahi", "haan", "hai", "karna", "karo"
    }

    if any(w in text.lower().split() for w in hinglish):
        return "hindi"

    return "english"

def detect_verbosity(text):
    t = text.lower()
    if any(x in t for x in ["why", "how", "explain", "i feel", "help me", "advice"]):
        return "long"
    if any(x in t for x in ["which", "what should", "recommend", "choose", "eat", "drink"]):
        return "short"
    return "medium"

def build_prompt(system_prompt, history, long_memory, user_input):
    language = detect_language(user_input)
    verbosity = detect_verbosity(user_input)

    language_rule = (
        "Respond ONLY in Hindi. Use simple, natural Hindi."
        if language == "hindi"
        else "Respond ONLY in English. Keep language simple."
    )

    style_rule = (
        "Keep response short (2–3 sentences)." if verbosity == "short"
        else "Give a detailed, thoughtful response." if verbosity == "long"
        else "Keep response balanced and clear."
    )

    dialogue = ""
    for turn in history[-MAX_TURNS:]:
        dialogue += f"USER: {turn['user']}\nASSISTANT: {turn['assistant']}\n"

    return f"""
SYSTEM:
{system_prompt}

LANGUAGE RULE:
{language_rule}

IMPORTANT MEMORY RULE:
If long-term memory contains user preferences or emotions,
you MUST use them when answering or making suggestions.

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

def get_voice_input():
    recognizer = sr.Recognizer()
    duration = 5
    sample_rate = 16000

    print("🎤 Listening (English only)... Speak now")

    try:
        recording = sd.rec(
            int(duration * sample_rate),
            samplerate=sample_rate,
            channels=1,
            dtype="int16"
        )
        sd.wait()

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            temp_path = f.name

        wav.write(temp_path, sample_rate, recording)

        with sr.AudioFile(temp_path) as source:
            audio = recognizer.record(source)

        text = recognizer.recognize_google(audio, language="en-US")
        print(f"You (voice): {text}")

        os.remove(temp_path)
        return text

    except sr.UnknownValueError:
        print("❌ Could not understand audio.")
    except Exception as e:
        print("❌ Voice error:", e)
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except:
            pass

    return None

def main():
    print("\nAvailable characters:")
    for name in CHARACTERS:
        print("-", name)

    character = input("\nSelect character: ").strip().title()
    if character not in CHARACTERS:
        print("Invalid character.")
        return

    print(f"\nChatting with {character}. Type 'exit' to quit.\n")

    while True:
        mode = input("Type 't' for text, 'v' for voice, or 'exit': ").strip().lower()
        if mode == "exit":
            break

        if mode == "v":
            user_input = get_voice_input()
            if not user_input:
                continue
        else:
            user_input = input("You: ").strip()

        history = conversation_memory[character]
        long_memory = load_long_memory(character)

        prompt = build_prompt(
            CHARACTERS[character]["system"],
            history,
            long_memory,
            user_input
        )

        payload = {
            "model": MODEL_NAME,
            "prompt": prompt,
            "stream": False
        }

        try:
            r = requests.post(OLLAMA_URL, json=payload, timeout=60)
            r.raise_for_status()

            reply = r.json()["response"]
            print(f"{character}: {reply}\n")
            speak(reply)

            history.append({"user": user_input, "assistant": reply})

            text = user_input.lower()
            if "i like" in text:
                append_long_memory(character, f"User preference: {user_input}")
            if "i feel" in text:
                append_long_memory(character, f"User emotion: {user_input}")

        except Exception as e:
            print("Error:", e)

if __name__ == "__main__":
    main()