import speech_recognition as sr


class VoiceInputError(RuntimeError):
    """A recoverable microphone or speech-recognition failure."""


def recognize_audio(recognizer: sr.Recognizer, audio):
    request_error = None
    for language in ("en-US", "hi-IN"):
        try:
            text = recognizer.recognize_google(audio, language=language)
            if text:
                return text, language
        except sr.UnknownValueError:
            continue
        except sr.RequestError as error:
            request_error = error
            continue
    if request_error:
        raise VoiceInputError(f"Speech recognition service error: {request_error}") from request_error
    raise VoiceInputError("Could not understand the audio.")


def get_voice_input(duration: int = 5):
    recognizer = sr.Recognizer()
    try:
        with sr.Microphone() as source:
            audio = recognizer.listen(source, timeout=duration)
        return recognize_audio(recognizer, audio)[0]
    except VoiceInputError:
        raise
    except sr.WaitTimeoutError as error:
        raise VoiceInputError("Listening timed out while waiting for speech.") from error
    except (AttributeError, OSError) as error:
        raise VoiceInputError(f"Microphone is unavailable: {error}") from error
