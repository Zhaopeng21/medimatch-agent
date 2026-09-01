from functools import lru_cache
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings


BACKEND_ROOT = Path(__file__).resolve().parents[3]
VECTOR_STORE_PATH = BACKEND_ROOT / "data" / "nz_medicine_faiss"


@lru_cache(maxsize=1)
def load_vector_db() -> FAISS | None:
    embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")
    try:
        return FAISS.load_local(
            str(VECTOR_STORE_PATH),
            embeddings,
            allow_dangerous_deserialization=True,
        )
    except Exception:
        return None
