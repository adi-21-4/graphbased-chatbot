import truststore

# Verify HTTPS against the operating system's certificates, so translation also
# works behind antivirus or company proxies that scan HTTPS traffic.
truststore.inject_into_ssl()

from deep_translator import GoogleTranslator
from langdetect import detect
import pyttsx3


class TranslationError(Exception):
    """The question could not be translated to English."""


def speak_text(text, lang="en"):
    """TTS is synchronous; app.py runs it in a background thread so it doesn't block responses."""
    try:
        engine = pyttsx3.init()
        voices = engine.getProperty("voices")

        selected_voice = voices[0].id if voices else None

        if lang == "mr":
            for v in voices:
                if "marathi" in v.name.lower() or "hindi" in v.name.lower():
                    selected_voice = v.id
                    break
        else:
            for v in voices:
                if "english" in v.name.lower() and "india" in v.name.lower():
                    selected_voice = v.id
                    break

        if selected_voice:
            engine.setProperty("voice", selected_voice)
        engine.setProperty("rate", 170)
        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        print("Text-to-speech failed:", e)


def handle_input(user_input: str, explicit_lang: str = None):
    """Returns (original_question, translated_question, lang) for typed or frontend-transcribed speech input."""
    if not user_input or not isinstance(user_input, str):
        return None, None, None

    question = user_input.strip()
    if not question:
        return None, None, None

    if question.lower() == "exit" or "बाहेर पडा" in question:
        return "exit", None, None

    lang = explicit_lang
    if not lang:
        try:
            lang = detect(question)
        except Exception:
            lang = "en"

    if lang.startswith("mr"):
        try:
            translated_q = GoogleTranslator(source="mr", target="en").translate(question)
        except Exception as e:
            print("Translation failed:", e)
            raise TranslationError from e
    else:
        translated_q = question

    return question, translated_q, lang