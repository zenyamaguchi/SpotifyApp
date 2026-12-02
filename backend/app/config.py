from pathlib import Path

from dotenv import load_dotenv
import os

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
# Either file is enough. The repo-root file wins when both define a variable.
load_dotenv(REPO_ROOT / ".env")
load_dotenv(BACKEND_DIR / ".env")

CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
REDIRECT_URI = os.getenv("REDIRECT_URI")
# Secure cookies stay on unless local HTTP opts out with SESSION_HTTPS_ONLY=false.
SESSION_HTTPS_ONLY = os.getenv("SESSION_HTTPS_ONLY", "true").lower() in {"1", "true", "yes"}

# Listening summaries use an OpenAI-compatible chat API.
# LLM_PROVIDER picks the defaults. LLM_MODEL and LLM_BASE_URL override them when set.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "gemini").strip().lower() or "gemini"
LLM_API_KEY = os.getenv("LLM_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "").strip()
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "").strip()

LLM_PROVIDER_DEFAULTS = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        # Listed on https://ai.google.dev/gemini-api/docs/models as Gemini 3.8 Flash.
        "model": "gemini-3.8-flash",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
    },
}

# Used only when Gemini returns 404 for the default model and LLM_MODEL is unset.
GEMINI_FALLBACK_MODEL = "gemini-3.5-flash-lite"

# Discovery map embeddings. "gemini" calls the embeddings API with LLM_API_KEY.
# "fastembed" is recognized but not installed: the free Render instance cannot spare
# the ONNX model. Leave EMBEDDING_MODEL unset to use gemini-embedding-2.
EMBEDDING_PROVIDER = os.getenv("EMBEDDING_PROVIDER", "gemini").strip().lower() or "gemini"
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "").strip()
GEMINI_EMBEDDING_MODEL = "gemini-embedding-2"
# Must match vector(N) in backend/sql/001_artists.sql. The map asks Gemini for this width.
EMBEDDING_DIMENSIONS = 768

# Postgres with pgvector. Empty means the discovery map stays in memory and
# similar-artist queries report that the database is not configured.
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()


def llm_settings() -> tuple[str, str, str]:
    provider = LLM_PROVIDER if LLM_PROVIDER in LLM_PROVIDER_DEFAULTS else "gemini"
    defaults = LLM_PROVIDER_DEFAULTS[provider]
    base_url = LLM_BASE_URL or defaults["base_url"]
    model = LLM_MODEL or defaults["model"]
    return provider, base_url, model