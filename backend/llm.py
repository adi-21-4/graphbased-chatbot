"""Small client for the local Ollama server.

Loading the model from cold can take over a minute, and Ollama abandons the load
if the request that started it is cancelled. So loading happens in a background
thread with a long timeout, and questions only use the model once it is ready.
"""
import json
import threading
import time

import requests

from config import OLLAMA_ALL_ON_GPU, OLLAMA_MODEL, OLLAMA_URL

KEEP_ALIVE_SECONDS = 30 * 60
LOAD_TIMEOUT = 300
ANSWER_TIMEOUT = 60
# Must be the same on every call: a different context size makes Ollama reload.
CONTEXT_TOKENS = 4096
# Ollama leaves part of the model off a 6 GB graphics card to be safe, which makes answers take 1.6 times as long.
ALL_ON_GPU = {"num_gpu": 99}


class LLMUnavailable(Exception):
    """The model is not installed, still loading, or failed to answer."""


_lock = threading.Lock()
_loader = None
_last_success = 0.0
_gpu = ALL_ON_GPU if OLLAMA_ALL_ON_GPU else {}


def _chat(messages, timeout, max_tokens, schema=None):
    global _last_success
    body = {
        "model": OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": KEEP_ALIVE_SECONDS,
        "options": {"temperature": 0, "num_ctx": CONTEXT_TOKENS, "num_predict": max_tokens, **_gpu},
    }
    if schema:
        body["format"] = schema
    try:
        res = requests.post(f"{OLLAMA_URL}/api/chat", json=body, timeout=(3, timeout))
        res.raise_for_status()
        content = res.json()["message"]["content"].strip()
    except (requests.RequestException, KeyError, ValueError) as e:
        _last_success = 0.0
        raise LLMUnavailable(str(e)) from e
    _last_success = time.monotonic()
    return content


def _load():
    global _gpu
    # If the whole model doesn't fit on the graphics card, let Ollama decide how much goes there.
    wanted = _gpu
    for _gpu in ([wanted, {}] if wanted else [{}]):
        try:
            _chat([{"role": "user", "content": "hi"}], LOAD_TIMEOUT, 1)
            print(f"LLM ready: {OLLAMA_MODEL}")
            return
        except LLMUnavailable as e:
            print("LLM could not be loaded:", e)
    _gpu = wanted


def warm_up(wait_seconds=0):
    """Start loading the model if needed. Returns True if it is ready to use."""
    global _loader
    # Ollama unloads an idle model, so stop trusting it a little before then.
    if _last_success and time.monotonic() - _last_success < KEEP_ALIVE_SECONDS - 60:
        return True
    with _lock:
        if _loader is None or not _loader.is_alive():
            _loader = threading.Thread(target=_load, daemon=True)
            _loader.start()
        loader = _loader
    loader.join(wait_seconds)
    return bool(_last_success) and not loader.is_alive()


def ask_json(messages, schema):
    try:
        return json.loads(_chat(messages, ANSWER_TIMEOUT, 200, schema))
    except json.JSONDecodeError as e:
        raise LLMUnavailable(f"Invalid JSON from the model: {e}") from e


def ask_text(messages):
    return _chat(messages, ANSWER_TIMEOUT, 220)
