"""Search by meaning: "buy a cow" finds dairy schemes that never use those words.

embeddinggemma, a small model in Ollama, turns text into a vector. Texts that mean similar things get similar vectors.
import_schemes.py stores one on every scheme, and Neo4j compares them with the question's.
"""
import hashlib
import re
from functools import lru_cache
from pathlib import Path

import numpy as np
import requests
from neo4j.exceptions import ClientError

from config import EMBED_MODEL, OLLAMA_URL
from graph_query import run_read_query

VECTOR_FILE = Path(__file__).parent / "data" / "vectors.npz"
KEEP_ALIVE_SECONDS = 30 * 60
BATCH = 32
# How many of the closest schemes Neo4j's vector index looks up, before places are filtered.
LOOK_AT = 500
# A question takes 0.1 seconds without the graphics card, which leaves the card to the larger model.
ON_PROCESSOR = {"num_gpu": 0}

# Below this, even the closest scheme has nothing to do with the question. Set with practice questions:
# real ones score 0.31 to 0.46 with their best scheme, and nonsense such as "wizards" at most 0.31.
MIN_SIMILARITY = 0.33
# From here up, the closest schemes are as good as the ones the LLM would find, so it isn't asked.
SURE = 0.40
# Schemes much further away than the closest one are left out.
SHARE_OF_BEST = 0.75
MAX_SIMILAR = 30


class MeaningUnavailable(Exception):
    """The model isn't installed or didn't answer. Searches carry on without it."""


def _embed(texts, timeout, **options):
    try:
        res = requests.post(f"{OLLAMA_URL}/api/embed", timeout=(3, timeout), json={
            "model": EMBED_MODEL, "input": texts, "keep_alive": KEEP_ALIVE_SECONDS, "options": options})
        res.raise_for_status()
        return res.json()["embeddings"]
    except (requests.RequestException, KeyError, ValueError) as e:
        raise MeaningUnavailable(str(e)) from e


# ---------- For import_schemes.py ----------

def scheme_text(name, objective):
    return f"title: {name} | text: {' '.join(objective.split())[:300]}"


def text_key(text):
    """Changes when the text or the model does, so only those vectors are made again."""
    return hashlib.sha256(f"{EMBED_MODEL}\n{text}".encode()).hexdigest()[:24]


def make_vectors(texts):
    """{key: vector} for every text. Vectors are saved, because each one takes about 0.1 seconds to make."""
    saved = {}
    if VECTOR_FILE.exists():
        with np.load(VECTOR_FILE) as stored:
            saved = dict(zip(stored["keys"].tolist(), stored["vectors"]))
    wanted = {text_key(t): t for t in texts}
    missing = [k for k in wanted if k not in saved]
    try:
        for start in range(0, len(missing), BATCH):
            keys = missing[start:start + BATCH]
            saved.update(zip(keys, np.array(_embed([wanted[k] for k in keys], 120), dtype="float32")))
            print(f"\rReading schemes for search by meaning: {start + len(keys)} of {len(missing)}", end="", flush=True)
    finally:
        if missing:
            print()
        kept = {k: saved[k] for k in wanted if k in saved}
        if kept and missing:
            VECTOR_FILE.parent.mkdir(exist_ok=True)
            np.savez(VECTOR_FILE, keys=np.array(list(kept)), vectors=np.array(list(kept.values())))
    return {k: v.tolist() for k, v in kept.items()}


# ---------- For questions ----------

def topic_of(question, place_words=()):
    """The question without words that every scheme shares, or that the place filter already covers."""
    text = re.sub(r"\b(?:schemes?|yojanas?)\b(?:\s+(?:for|about|on)\b)?", " ", question, flags=re.I)
    for word in place_words:
        text = re.sub(rf"\b(?:(?:in|from|at|near)\s+)?{re.escape(word)}\b", " ", text, flags=re.I)
    text = re.sub(r"\b(?:and\s+)?(?:i|we) (?:live|am from|are from|stay)\b", " ", text, flags=re.I)
    return " ".join(text.split()).strip(" ?.!,")


@lru_cache(maxsize=500)
def _question_vector(topic):
    return _embed([f"task: search result | query: {topic}"], 20, **ON_PROCESSOR)[0]


def _missing_vectors(error):
    return MeaningUnavailable(f"run import_schemes.py to add the vectors ({error.code})")


def is_sure(topic):
    """Whether some scheme is clearly about this."""
    try:
        rows = run_read_query("CALL db.index.vector.queryNodes('scheme_meaning', 1, $vector) YIELD score "
                              "RETURN 2 * score - 1 AS similarity", vector=_question_vector(topic))
    except ClientError as e:
        raise _missing_vectors(e) from e
    return bool(rows) and rows[0]["similarity"] >= SURE


def similarities(topic, where="", **params):
    """{scheme name: similarity} twice: for the closest schemes anywhere, and for those of them that pass the filter."""
    vector = _question_vector(topic)
    try:
        rows = run_read_query(
            "CALL db.index.vector.queryNodes('scheme_meaning', $look_at, $vector) YIELD node AS s, score "
            # Neo4j's score runs from 0 to 1. This puts it back on the usual scale from -1 to 1.
            f"RETURN s.name AS name, 2 * score - 1 AS similarity, {where or 'true'} AS fits", vector=vector, look_at=LOOK_AT, **params)
    except ClientError as e:
        raise _missing_vectors(e) from e
    return {r["name"]: r["similarity"] for r in rows}, {r["name"]: r["similarity"] for r in rows if r["fits"]}


def closest(scores):
    """The names close enough to the question to show, closest first."""
    best = max(scores.values(), default=0)
    if best < MIN_SIMILARITY:
        return []
    cut = max(MIN_SIMILARITY, SHARE_OF_BEST * best)
    return sorted((n for n, s in scores.items() if s >= cut), key=lambda n: -scores[n])[:MAX_SIMILAR]


def warm_up():
    try:
        _embed(["hello"], 120, **ON_PROCESSOR)
        print(f"Search by meaning ready: {EMBED_MODEL}")
    except MeaningUnavailable as e:
        print("Search by meaning is off:", e)
