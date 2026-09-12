from functools import lru_cache
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings

from medimatch.core.config import EMBEDDING_MODEL_NAME, MEDICINE_VECTOR_PATH


BACKEND_ROOT = Path(__file__).resolve().parents[3]
VECTOR_STORE_PATH = Path(MEDICINE_VECTOR_PATH)
if not VECTOR_STORE_PATH.is_absolute():
    VECTOR_STORE_PATH = BACKEND_ROOT / VECTOR_STORE_PATH


@lru_cache(maxsize=1)
def load_vector_db() -> FAISS | None:
    model_name = EMBEDDING_MODEL_NAME
    local_model_path = BACKEND_ROOT / model_name
    if not Path(model_name).is_absolute() and local_model_path.exists():
        model_name = str(local_model_path)
    embeddings = HuggingFaceEmbeddings(
        model_name=model_name,
        model_kwargs={"local_files_only": True},
    )
    try:
        return FAISS.load_local(
            str(VECTOR_STORE_PATH),
            embeddings,
            allow_dangerous_deserialization=True,
        )
    except Exception:
        return None
