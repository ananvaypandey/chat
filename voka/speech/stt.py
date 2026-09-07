import speech_recognition as sr


def recognize_audio(recognizer: sr.Recognizer, audio):
    for language in ("en-US", "hi-IN"):
        try:
            text = recognizer.recognize_google(audio, language=language)
            if text:
                return text, language
        except (sr.UnknownValueError, sr.RequestError):
            continue
    return None, None


def get_voice_input(duration: int = 5):
    with sr.Microphone() as source:
        recognizer = sr.Recognizer()
        audio = recognizer.listen(source, timeout=duration)
    return recognize_audio(recognizer, audio)[0]
