import os
from flask import Flask, request, jsonify
from flask_cors import CORS
from chatbot import TranslationError, handle_input, speak_text
from neo4j.exceptions import AuthError, ServiceUnavailable
import llm
from assistant import answer_question
from graph_query import get_vocabulary
import threading
import time

app = Flask(__name__)
CORS(app)


def _load_vocabulary(retries=5, delay_seconds=2):
    """Read the graph's tags, places and departments at startup, retrying if Neo4j isn't up yet."""
    for attempt in range(1, retries + 1):
        try:
            if get_vocabulary(reload=True)["tags"]:
                print("Connected to Neo4j.")
                return
            print("Neo4j has no schemes. Run import_schemes.py.")
            return
        except (ServiceUnavailable, AuthError) as e:
            print(f"Neo4j not ready ({attempt}/{retries}): {e}")
            time.sleep(delay_seconds)


_load_vocabulary()
llm.warm_up()


def clean_history(raw):
    """Keep only well-formed earlier turns sent by the frontend."""
    history = []
    for turn in raw if isinstance(raw, list) else []:
        if isinstance(turn, dict) and turn.get("question"):
            schemes = turn.get("schemes")
            history.append({
                "question": str(turn["question"])[:300],
                "answer": str(turn.get("answer") or ""),
                "schemes": [str(n)[:150] for n in schemes[:5]] if isinstance(schemes, list) else [],
            })
    return history[-3:]


@app.route("/health", methods=["GET"])
def health():
    """Simple health check for deployment platforms (Render/Railway/etc.)."""
    return jsonify({"status": "ok"})


@app.route("/ask", methods=["POST"])
def ask():
    data = request.get_json() or {}
    question = (data.get("question") or "").strip()
    speech_output = data.get("speech_output", data.get("speech_mode", False))
    speech_lang = data.get("speech_lang", "en-IN")

    if not question:
        return jsonify({"error": "Empty question"}), 400

    try:
        base_lang = speech_lang.split('-')[0] if speech_lang else None
        original_q, translated_q, lang = handle_input(question, explicit_lang=base_lang)

        if original_q == "exit":
            return jsonify({"answer": "Goodbye!", "type": "text"})

        print("\nUser Question:", original_q)
        print("Translated Question:", translated_q)

        history = clean_history(data.get("history"))
        try:
            if not llm.warm_up(wait_seconds=5):
                raise llm.LLMUnavailable("model is still loading or not installed")
            result = answer_question(translated_q, history)
            mode = "llm"
        except llm.LLMUnavailable as e:
            print("Using basic search:", e)
            result = answer_question(translated_q, history, use_llm=False)
            mode = "basic"

        response_payload = {"question": original_q, "type": "text", "lang": lang, "mode": mode, **result}

        if speech_output:
            threading.Thread(
                target=speak_text,
                args=(result["answer"], "mr" if str(lang).startswith("mr") else "en"),
                daemon=True,
            ).start()

        return jsonify(response_payload)

    except TranslationError:
        return jsonify({
            "error": "Couldn't translate your question right now. "
                     "Please try again shortly, or ask in English."
        }), 503
    except (ServiceUnavailable, AuthError) as e:
        print("Neo4j error:", e)
        return jsonify({"error": "Can't reach the scheme database. Check that Neo4j is running."}), 503
    except Exception:
        app.logger.exception("Failed to answer: %s", question)
        return jsonify({"error": "Something went wrong answering that. Please try rephrasing it."}), 500


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=debug_mode)
