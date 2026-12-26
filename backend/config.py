"""Neo4j and Ollama settings, read from backend/.env or real environment variables."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")


def _first_set(*names, default):
    return next((os.environ[n] for n in names if os.environ.get(n)), default)


NEO4J_URI = _first_set("NEO4J_URI", default="bolt://localhost:7687")
NEO4J_USER = _first_set("NEO4J_USERNAME", "NEO4J_USER", default="neo4j")
NEO4J_PASS = _first_set("NEO4J_PASSWORD", "NEO4J_PASS", default="password")
OLLAMA_MODEL = _first_set("OLLAMA_MODEL", default="qwen2.5-coder:7b")
EMBED_MODEL = _first_set("EMBED_MODEL", default="embeddinggemma")
OLLAMA_URL = _first_set("OLLAMA_URL", default="http://127.0.0.1:11434").rstrip("/")
