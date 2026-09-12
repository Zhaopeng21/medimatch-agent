import os

from dotenv import load_dotenv
from langchain_groq import ChatGroq


load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
DATABASE_URL = os.getenv("DATABASE_URL")
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
REDIS_KEY_PREFIX = os.getenv("REDIS_KEY_PREFIX", "medimatch")
CHAT_SESSION_BACKEND = os.getenv("CHAT_SESSION_BACKEND", "memory").strip().lower()
if CHAT_SESSION_BACKEND not in {"memory", "redis"}:
    raise RuntimeError("CHAT_SESSION_BACKEND must be 'memory' or 'redis'.")
CHAT_SESSION_TTL_SECONDS = int(os.getenv("CHAT_SESSION_TTL_SECONDS", "1800"))
RATE_LIMIT_ENABLED = _env_bool("RATE_LIMIT_ENABLED", False)
CHAT_RATE_LIMIT_REQUESTS = int(os.getenv("CHAT_RATE_LIMIT_REQUESTS", "10"))
CHAT_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("CHAT_RATE_LIMIT_WINDOW_SECONDS", "60"))
LOGIN_RATE_LIMIT_REQUESTS = int(os.getenv("LOGIN_RATE_LIMIT_REQUESTS", "10"))
LOGIN_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("LOGIN_RATE_LIMIT_WINDOW_SECONDS", "60"))
REGISTER_RATE_LIMIT_REQUESTS = int(os.getenv("REGISTER_RATE_LIMIT_REQUESTS", "5"))
REGISTER_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("REGISTER_RATE_LIMIT_WINDOW_SECONDS", "300"))
CHAT_IDEMPOTENCY_TTL_SECONDS = int(os.getenv("CHAT_IDEMPOTENCY_TTL_SECONDS", "300"))
AI_MODEL_TIMEOUT_SECONDS = float(os.getenv("AI_MODEL_TIMEOUT_SECONDS", "45"))
AI_MODEL_MAX_RETRIES = int(os.getenv("AI_MODEL_MAX_RETRIES", "1"))
GOOGLE_MAPS_TIMEOUT_SECONDS = float(os.getenv("GOOGLE_MAPS_TIMEOUT_SECONDS", "10"))
GOOGLE_MAPS_MAX_RETRIES = int(os.getenv("GOOGLE_MAPS_MAX_RETRIES", "1"))
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").strip().upper()
EMBEDDING_MODEL_NAME = os.getenv(
    "EMBEDDING_MODEL_NAME",
    "data/models/all-MiniLM-L6-v2",
)
MEDICINE_VECTOR_PATH = os.getenv(
    "MEDICINE_VECTOR_PATH",
    "data/medicine_rag_v1_candidate/faiss_index",
)

llm = ChatGroq(
    model="openai/gpt-oss-120b",
    temperature=0,
    timeout=AI_MODEL_TIMEOUT_SECONDS,
    max_retries=AI_MODEL_MAX_RETRIES,
)
