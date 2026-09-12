"""Retrieval for the isolated seasonal-allergic-rhinitis candidate corpus."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings

from medimatch.core.config import DOCUMENT_EVIDENCE_VECTOR_PATH, EMBEDDING_MODEL_NAME


BACKEND_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class EvidenceChunk:
    chunk_id: str
    document_id: str
    text: str
    title: str
    section: str
    location: str
    source_url: str
    document_date: str
    topic: str
    medicine: str
    document_type: str


@lru_cache(maxsize=2)
def load_candidate_vector_db(path_value: str | None = None) -> FAISS | None:
    path = Path(path_value or DOCUMENT_EVIDENCE_VECTOR_PATH)
    if not path.is_absolute():
        path = BACKEND_ROOT / path
    try:
        model_name = EMBEDDING_MODEL_NAME
        local_model_path = BACKEND_ROOT / model_name
        if not Path(model_name).is_absolute() and local_model_path.exists():
            model_name = str(local_model_path)
        # Runtime must use the image/local cache and remain independent of the HF network.
        embeddings = HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={"local_files_only": True},
        )
        return FAISS.load_local(str(path), embeddings, allow_dangerous_deserialization=True)
    except Exception:
        return None


def retrieve_evidence(
    query: str,
    *,
    topic: str = "seasonal_allergic_rhinitis",
    medicine: str | None = None,
    section: str | None = None,
    limit: int = 4,
) -> list[EvidenceChunk]:
    vector_db = load_candidate_vector_db()
    if vector_db is None:
        return []
    documents = vector_db.similarity_search(query, k=max(limit * 6, 20))
    results = []
    for document in documents:
        metadata = document.metadata
        if metadata.get("topic") != topic:
            continue
        if medicine and metadata.get("medicine") != medicine:
            continue
        if section and section.casefold() not in str(metadata.get("section", "")).casefold():
            continue
        results.append(
            EvidenceChunk(
                chunk_id=str(metadata.get("chunk_id", "")),
                document_id=str(metadata.get("document_id", "")),
                text=document.page_content,
                title=str(metadata.get("title", "")),
                section=str(metadata.get("section", "")),
                location=str(metadata.get("location", "")),
                source_url=str(metadata.get("source_url", "")),
                document_date=str(metadata.get("document_date", "unknown")),
                topic=str(metadata.get("topic", "")),
                medicine=str(metadata.get("medicine", "")),
                document_type=str(metadata.get("document_type", "")),
            )
        )
        if len(results) >= limit:
            break
    return results
