import os
from flask import Flask, request, jsonify
from flask_cors import CORS
from chatbot import TranslationError, handle_input, speak_text
from cypher_generator import generate_cypher_query, deterministic_fallback
from graph_query import run_cypher_query, get_gazetteer
import threading
import time

app = Flask(__name__)
CORS(app)


def _warm_up_gazetteer(retries=5, delay_seconds=2):
    """Load the location/department/scheme-by/founder gazetteer at startup, retrying if Neo4j isn't up yet."""
    for attempt in range(1, retries + 1):
        gaz = get_gazetteer(force_reload=True)
        if any(gaz.get(label) for label in gaz):
            print(f"Gazetteer loaded from Neo4j (attempt {attempt}).")
            return
        print(f"Gazetteer load attempt {attempt}/{retries} returned no data. Retrying in {delay_seconds}s...")
        time.sleep(delay_seconds)
    print("Could not load gazetteer after retries; filtering will be limited until Neo4j is reachable.")


_warm_up_gazetteer()


def format_record_to_string(rec):
    """Convert a record to a friendly string, preferring s.name, o.name, desc.text, t.name."""
    try:
        if isinstance(rec, str):
            return rec

        if hasattr(rec, "items") or hasattr(rec, "keys"):
            items = None
            try:
                items = list(rec.items())
            except Exception:
                try:
                    items = [(k, rec[k]) for k in rec.keys()]
                except Exception:
                    items = []

            kv = {str(k): v for k, v in items}

            def find_key(subs):
                for k in kv.keys():
                    if subs in k.lower():
                        return k
                return None

            s_key = find_key("scheme") or find_key("s.name") or find_key(".name") or find_key("name")
            o_key = find_key("o.name") or find_key("objective") or find_key("o")
            desc_key = find_key("desc.text") or find_key("description") or find_key("desc")

            s_val = kv.get(s_key) if s_key else None
            o_val = kv.get(o_key) if o_key else None
            desc_val = kv.get(desc_key) if desc_key else None

            if s_val is not None and o_val is not None:
                return f"{s_val}: {o_val}"
            if s_val is not None and desc_val is not None:
                return f"{s_val}: {desc_val}"
            if s_val is not None:
                return str(s_val)
            if items:
                return str(items[0][1])
            return ""
        if isinstance(rec, (list, tuple)):
            return ", ".join(map(str, rec))
        return str(rec)
    except Exception as e:
        print("format_record_to_string error:", e)
        try:
            return str(rec)
        except Exception:
            return ""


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

        cypher = generate_cypher_query(translated_q)
        print("\nUser Question:", original_q)
        print("Translated Question:", translated_q)
        print("Generated Cypher Query:\n", cypher)

        try:
            answer_data = run_cypher_query(cypher)
        except Exception as exec_err:
            print("Cypher execution failed, retrying with fallback engine:", exec_err)
            cypher = deterministic_fallback(translated_q)
            answer_data = run_cypher_query(cypher)

        if not answer_data:
            fallback_cypher = deterministic_fallback(translated_q)
            if fallback_cypher != cypher:
                fallback_data = run_cypher_query(fallback_cypher)
                if fallback_data:
                    cypher = fallback_cypher
                    answer_data = fallback_data

        if isinstance(answer_data, list):
            if not answer_data:
                response_payload = {
                    "question": original_q,
                    "cypher": cypher,
                    "answer": "I couldn't find any schemes matching that. Try mentioning a "
                               "location, department, or beneficiary group (e.g. "
                               "\"schemes for farmers in Bihar\").",
                    "type": "text",
                    "lang": lang,
                }
            else:
                answer_list = [format_record_to_string(rec) for rec in answer_data]
                response_payload = {
                    "question": original_q,
                    "cypher": cypher,
                    "answer": answer_list,
                    "type": "list",
                    "lang": lang,
                }
        else:
            response_payload = {
                "question": original_q,
                "cypher": cypher,
                "answer": str(answer_data),
                "type": "text",
                "lang": lang,
            }

        if speech_output:
            speak_text_arg = (
                response_payload["answer"]
                if isinstance(response_payload["answer"], str)
                else ", ".join(response_payload["answer"])
            )
            t = threading.Thread(
                target=speak_text,
                args=(speak_text_arg, "mr" if str(lang).startswith("mr") else "en"),
                daemon=True,
            )
            t.start()

        return jsonify(response_payload)

    except TranslationError:
        return jsonify({
            "error": "Couldn't translate your question right now. "
                     "Please try again shortly, or ask in English."
        }), 503
    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=debug_mode)