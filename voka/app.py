from voka.config.characters import CHARACTERS
from voka.emotion.classifier import predict_emotion
from voka.emotion.mapper import normalize_emotion
from voka.llm.client import OllamaError, generate_response
from voka.llm.prompts import build_prompt, detect_language
from voka.memory.extractor import extract_memory, save_memory_note
from voka.memory.retriever import retrieve_memory
from voka.safety.detector import detect_safety_trigger
from voka.safety.responses import safety_response
from voka.speech.voice_controller import VoiceInputError, get_voice_input, speak

conversation_memory = {character: [] for character in CHARACTERS}


def respond(character: str, user_input: str) -> str:
    language = detect_language(user_input)
    safety_entry = detect_safety_trigger(user_input)
    reply = safety_response(safety_entry, language)
    if reply is not None:
        conversation_memory[character].append({"user": user_input, "assistant": reply})
        return reply
    emotion = normalize_emotion(predict_emotion(user_input) or "unknown")
    memory_note = extract_memory(user_input)
    prompt = build_prompt(
        CHARACTERS[character]["system"],
        conversation_memory[character],
        retrieve_memory(character),
        user_input,
        emotion,
    )
    reply = generate_response(prompt)
    conversation_memory[character].append({"user": user_input, "assistant": reply})
    if memory_note:
        save_memory_note(character, memory_note)
    return reply


def main():
    print("Available characters:")
    print("- " + "\n- ".join(CHARACTERS))
    character = input("\nSelect character: ").strip().title()
    if character not in CHARACTERS:
        print("Invalid character.")
        return
    print(f"\nChatting with {character}. Type 'exit' to quit.")
    while True:
        mode = input("Type 't' for text, 'v' for voice, or 'exit': ").strip().lower()
        if mode == "exit":
            return
        try:
            user_input = get_voice_input() if mode == "v" else input("You: ").strip() if mode == "t" else None
            if not user_input:
                print("Invalid option or empty input.")
                continue
        except VoiceInputError as error:
            print(f"Voice input error: {error}")
            continue
        except Exception as error:
            print(f"Input error: {error}")
            continue

        language = detect_language(user_input)
        try:
            reply = respond(character, user_input)
        except OllamaError as error:
            print(f"Ollama error: {error}")
            continue
        except Exception as error:
            print(f"Response error: {error}")
            continue

        print(f"\n{character}: {reply}\n")
        try:
            speak(reply, character, language, None)
        except Exception as error:
            print(f"TTS error: {error}")


if __name__ == "__main__":
    main()
